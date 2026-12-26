import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Sparkles } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { useCart } from '../hooks/useCart'
import { useChat, useConversation } from '../hooks/useChat'
import { useChatStore } from '../stores/chat.store'
import { useUiStore } from '../stores/ui.store'
import { chatApi } from '../services/chat.service'
import { ApiError, errorText } from '../utils/errors'
import { isCheckoutPreview, recommendationItems } from '../utils/sse'
import { AssistantText, Composer, RichContent, Welcome } from '../components/chat/ChatContent'
import { storedTrace, ToolActivity } from '../components/chat/ToolActivity'
import { CheckoutCard } from '../components/checkout/CheckoutCard'
import { ErrorNotice, Spinner } from '../components/ui/Primitives'
function Transcript({ id }) {
  const query = useConversation(id)
  const { profile } = useAuth()
  const cart = useCart()
  const { send, stop, decide, checkLatest } = useChat()
  const { activity, turn, recent, notice, reconciliationId } = useChatStore()
  const cartBusy = useUiStore((state) => state.cartBusy)
  const current = turn?.id === id ? turn : null
  const rich = id ? recent[id] : undefined
  const blocked = activity !== 'idle' || Boolean(reconciliationId) || cartBusy || Boolean(id && !query.data)
  const [older, setOlder] = useState([])
  const [hasEarlier, setHasEarlier] = useState(true)
  const [earlierError, setEarlierError] = useState('')
  const [loadingEarlier, setLoadingEarlier] = useState(false)
  const panel = useRef(null)
  const shouldFollow = useRef(true)
  const scrollKey = current?.text.length ?? 0
  const latestMessage = query.data?.messages.at(-1)?.id
  const toolCount = current?.tools.length ?? 0
  const pending = current?.pending !== undefined ? current.pending : query.data?.pending_checkout
  const preview = isCheckoutPreview(pending) ? pending : null
  const hasContent = Boolean(query.data?.messages.length || current?.action || preview)
  const messages = [
    ...new Map([...older, ...(query.data?.messages ?? [])].map((message) => [message.id, message])).values(),
  ].filter(
    (message) =>
      !current ||
      (current.userMessageId ? message.id < current.userMessageId : message.id <= current.baselineId),
  )
  function follow() {
    const element = panel.current
    if (element) {
      shouldFollow.current = element.scrollHeight - element.scrollTop - element.clientHeight < 90
    }
  }
  useEffect(() => {
    if (shouldFollow.current && panel.current) panel.current.scrollTop = panel.current.scrollHeight
  }, [latestMessage, scrollKey, toolCount, preview?.approval_id, hasContent, current?.notice])
  async function loadEarlier() {
    if (!id || !messages[0] || loadingEarlier) return
    shouldFollow.current = false
    setEarlierError('')
    setLoadingEarlier(true)
    try {
      const page = await chatApi.detail(id, undefined, messages[0].id)
      setOlder((previous) => [...page.messages, ...previous])
      setHasEarlier(page.messages.length === 40)
    } catch (error) {
      setEarlierError(errorText(error))
    } finally {
      setLoadingEarlier(false)
    }
  }
  function sendFromPage(message) {
    shouldFollow.current = true
    void send(message, id)
  }
  const conversationMissing = query.error instanceof ApiError && query.error.status === 404
  return (
    <main className="genie-page" id="main-content">
      <div className="chat-scroll" ref={panel} onScroll={follow}>
        <div className={'chat-inner' + (hasContent ? ' has-transcript' : '')}>
          {id && query.isPending && <Spinner label="Opening conversation…" />}
          {id && query.isError && (
            <ErrorNotice retry={conversationMissing ? undefined : () => void query.refetch()}>
              {errorText(query.error)}{' '}
              {conversationMissing && (
                <Link className="text-button" to="/genie">
                  Start a new chat
                </Link>
              )}
            </ErrorNotice>
          )}
          {!hasContent && (!id || query.isSuccess) && (
            <Welcome name={profile.data?.name} disabled={blocked} send={sendFromPage} />
          )}
          {hasContent && (
            <div className="transcript">
              {hasEarlier && (older.length || query.data?.messages.length === 40) ? (
                <button
                  className="button secondary earlier-button"
                  onClick={() => void loadEarlier()}
                  disabled={loadingEarlier}
                >
                  {loadingEarlier ? 'Loading…' : 'Load earlier messages'}
                </button>
              ) : null}
              {earlierError && <ErrorNotice>{earlierError}</ErrorNotice>}
              {messages.map((message) => {
                const recentResult = rich?.messageId === message.id ? rich : undefined
                const recommendations =
                  recommendationItems(message.details?.recommendations) ?? recentResult?.recommendations
                return (
                  <div key={message.id} className="transcript-item">
                    {message.role === 'user' ? (
                      <div className="user-message">{message.content}</div>
                    ) : message.role === 'tool' ? (
                      <ToolActivity trace={storedTrace(message)} />
                    ) : (
                      <AssistantText text={message.content} />
                    )}
                    {(recommendations || recentResult?.order) && (
                      <RichContent result={{ recommendations, order: recentResult?.order }} />
                    )}
                  </div>
                )
              })}
              {current?.action.kind === 'message' && (
                <div className="user-message">{current.action.message}</div>
              )}
              {current?.tools.map((trace) => (
                <ToolActivity trace={trace} key={trace.id} />
              ))}
              {current && (
                <>
                  <AssistantText text={current.text || current.error} />
                  <RichContent result={current} />
                </>
              )}
              {activity === 'streaming' && current && !current.text && !current.tools.length && (
                <div className="assistant-progress" role="status">
                  <Sparkles size={17} /> Genie is working on it…
                </div>
              )}
              {preview && id && (
                <CheckoutCard
                  key={preview.approval_id}
                  preview={preview}
                  busy={blocked}
                  stale={Boolean(cart.data && cart.data.version !== preview.cart_version)}
                  decide={(decision) => {
                    shouldFollow.current = true
                    void decide(id, preview, decision)
                  }}
                  refresh={() => sendFromPage('Checkout.')}
                />
              )}
            </div>
          )}
          {reconciliationId ? (
            <div className="notice warning reconcile" role="alert">
              <div>
                <p>{notice}</p>
                <Link to="/orders" className="text-button">
                  View order history
                </Link>
              </div>
              <button
                className="button secondary"
                disabled={activity !== 'idle'}
                onClick={() => void checkLatest()}
              >
                Check latest state
              </button>
            </div>
          ) : (
            (current?.notice || notice) && (
              <div className="chat-notice" role="status">
                {current?.notice || notice}
              </div>
            )
          )}
        </div>
      </div>
      <Composer
        send={sendFromPage}
        disabled={blocked}
        streaming={activity === 'streaming' && current !== null}
        stop={stop}
      />
    </main>
  )
}
export function GeniePage() {
  const { conversationId } = useParams()
  return <Transcript key={conversationId ?? 'new'} id={conversationId} />
}
