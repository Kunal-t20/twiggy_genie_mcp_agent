import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { useChatStore } from '../stores/chat.store'
import { useAuthStore } from '../stores/auth.store'
import { useUiStore } from '../stores/ui.store'
import { readKey } from '../services/api'
import { chatApi } from '../services/chat.service'
import { cartApi } from '../services/cart.service'
import { orderApi } from '../services/order.service'
import { readChatEvents, StreamInterrupted } from '../utils/sse'
import { ApiError, errorText } from '../utils/errors'
export function useConversations() {
  const scope = useAuthStore((state) => state.scope)
  return useInfiniteQuery({
    queryKey: readKey(scope, 'conversations'),
    queryFn: ({ pageParam, signal }) => chatApi.list(pageParam, signal),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last.length === 20 ? pages.length * 20 : undefined),
  })
}
export function useConversation(id) {
  const scope = useAuthStore((state) => state.scope)
  return useQuery({
    queryKey: readKey(scope, 'conversation', id ?? ''),
    queryFn: ({ signal }) => chatApi.detail(id ?? '', signal),
    enabled: Boolean(id),
  })
}
export function useChat() {
  const navigate = useNavigate()
  const cache = useQueryClient()
  const scope = useAuthStore((state) => state.scope)
  const currentScope = () => useAuthStore.getState().scope === scope
  async function reconcile(id, checkOrders) {
    const conversationKey = readKey(scope, 'conversation', id)
    const cartKey = readKey(scope, 'cart')
    await Promise.all([
      cache.cancelQueries({ queryKey: conversationKey, exact: true }),
      cache.cancelQueries({ queryKey: cartKey, exact: true }),
    ])
    const [detail, cart, orders] = await Promise.all([
      chatApi.detail(id),
      cartApi.get(),
      checkOrders ? orderApi.list() : Promise.resolve(null),
    ])
    if (!currentScope()) return
    cache.setQueryData(conversationKey, detail)
    cache.setQueryData(cartKey, cart)
    if (orders) {
      cache.setQueryData(readKey(scope, 'orders', 0), orders)
      void cache.invalidateQueries({ queryKey: readKey(scope, 'order') })
    }
    const turn = useChatStore.getState().turn
    const assistant = detail.messages.findLast(
      (message) =>
        message.role === 'assistant' &&
        (turn?.assistantMessageId
          ? message.id === turn.assistantMessageId
          : message.id > (turn?.baselineId ?? 0)),
    )
    if (turn?.id === id && assistant && (turn.recommendations || turn.order)) {
      useChatStore.setState((state) => ({
        recent: {
          ...state.recent,
          [id]: { messageId: assistant.id, recommendations: turn.recommendations, order: turn.order },
        },
      }))
    }
    useChatStore.setState({ turn: null, reconciliationId: null })
    void cache.invalidateQueries({ queryKey: readKey(scope, 'conversations') })
  }
  async function run(action, conversationId) {
    const chat = useChatStore.getState()
    if (chat.activity !== 'idle' || chat.reconciliationId || useUiStore.getState().cartBusy) return
    useChatStore.setState({ activity: 'creating', notice: '' })
    useUiStore.setState({ drawer: null })
    let id = conversationId
    let controller
    let connected = false
    let checkOrders = action.kind === 'approval'
    try {
      if (!id) {
        const created = await chatApi.create()
        if (!currentScope()) return
        id = created.id
        cache.setQueryData(readKey(scope, 'conversation', id), {
          ...created,
          messages: [],
          pending_checkout: null,
        })
        void navigate('/genie/' + id)
      } else {
        void navigate('/genie/' + id, { replace: true })
      }
      const key = readKey(scope, 'conversation', id)
      const detail =
        cache.getQueryData(key) ??
        (await cache.fetchQuery({ queryKey: key, queryFn: () => chatApi.detail(id) }))
      if (!currentScope()) return
      const baselineId = detail.messages.at(-1)?.id ?? 0
      controller = new AbortController()
      useChatStore.setState({
        activity: 'streaming',
        controller,
        turn: {
          id,
          action,
          baselineId,
          text: '',
          tools: [],
          pending: action.kind === 'message' && action.message === 'Checkout.' ? null : undefined,
        },
      })
      const response = await chatApi.stream(id, action, controller.signal)
      connected = true
      await readChatEvents(response, (event) => {
        if (!currentScope()) return
        if (event.event === 'message_start' && event.data.conversation_id !== id)
          throw new StreamInterrupted()
        useChatStore.getState().apply(event)
        if (event.event === 'cart_updated') {
          void cache.cancelQueries({ queryKey: readKey(scope, 'cart'), exact: true })
          cache.setQueryData(readKey(scope, 'cart'), event.data.cart)
        }
        if (event.event === 'order_placed' || event.event === 'order_status') {
          checkOrders = true
          cache.setQueryData(readKey(scope, 'order', event.data.order.id), event.data.order)
        }
      })
      if (!currentScope()) return
      useChatStore.setState({ activity: 'syncing', notice: useChatStore.getState().turn?.notice ?? '' })
      await reconcile(id, checkOrders)
    } catch (error) {
      if (!currentScope()) return
      const rejectedBeforeStream =
        !connected &&
        error instanceof ApiError &&
        error.status > 0 &&
        error.status < 500 &&
        error.status !== 409
      if (id && controller && !rejectedBeforeStream) {
        useChatStore.setState({
          reconciliationId: id,
          notice: 'The turn was interrupted. Check the latest cart and order history before continuing.',
        })
      } else {
        useChatStore.setState({ notice: errorText(error), turn: null })
      }
    } finally {
      if (currentScope()) useChatStore.setState({ activity: 'idle', controller: null })
    }
  }
  async function checkLatest() {
    const { reconciliationId, activity } = useChatStore.getState()
    if (!reconciliationId || activity !== 'idle') return
    useChatStore.setState({ activity: 'syncing' })
    try {
      const response = await chatApi.stream(
        reconciliationId,
        { kind: 'message', message: 'Show my cart.' },
        AbortSignal.timeout(45_000),
      )
      let status
      await readChatEvents(response, (event) => {
        if (event.event === 'message_end') status = event.data.status
      })
      if (status !== 'completed') throw new ApiError('The chat state could not be verified.', 409)
      await reconcile(reconciliationId, true)
      if (currentScope()) useChatStore.setState({ notice: 'Cart and order history refreshed.' })
    } catch {
      if (currentScope())
        useChatStore.setState({
          notice: 'Could not refresh your cart and orders. Check your connection and try again.',
        })
    } finally {
      if (currentScope()) useChatStore.setState({ activity: 'idle' })
    }
  }
  function send(message, id) {
    const clean = message.trim()
    if (clean.length > 0 && clean.length <= 2000) return run({ kind: 'message', message: clean }, id)
  }
  function decide(id, preview, decision) {
    if (Date.parse(preview.expires_at) <= Date.now()) return
    const detail = cache.getQueryData(readKey(scope, 'conversation', id))
    if (detail?.pending_checkout?.approval_id !== preview.approval_id) return
    return run({ kind: 'approval', approval_id: preview.approval_id, decision }, id)
  }
  return { send, decide, checkLatest, stop: () => useChatStore.getState().controller?.abort() }
}
