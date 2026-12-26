import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { cartApi } from '../services/cart.service'
import { readKey } from '../services/api'
import { useAuthStore } from '../stores/auth.store'
import { useUiStore } from '../stores/ui.store'
import { useChatStore } from '../stores/chat.store'
import { ApiError } from '../utils/errors'
export function useCart() {
  const scope = useAuthStore((state) => state.scope)
  const token = useAuthStore((state) => state.token)
  const turnBusy = useChatStore((state) => state.activity !== 'idle' || state.reconciliationId !== null)
  const cartBusy = useUiStore((state) => state.cartBusy)
  const cache = useQueryClient()
  const key = readKey(scope, 'cart')
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => cartApi.get(signal),
    enabled: Boolean(token),
  })
  const mutation = useMutation({
    retry: false,
    mutationFn: async (change) => {
      try {
        await cache.cancelQueries({ queryKey: key })
        if (useAuthStore.getState().scope !== scope) throw new ApiError('The session has changed.', 401)
        let cart
        switch (change.kind) {
          case 'add':
            cart = await cartApi.add(change.id)
            break
          case 'remove':
            cart = await cartApi.remove(change.id)
            break
          case 'quantity':
            cart = await cartApi.update(change.id, change.quantity)
            break
          case 'clear':
            cart = await cartApi.clear()
            break
        }
        if (useAuthStore.getState().scope === scope) {
          cache.setQueryData(key, cart)
          await cache.invalidateQueries({ queryKey: readKey(scope, 'conversation') })
        }
        return cart
      } finally {
        if (useAuthStore.getState().scope === scope) {
          await cache.invalidateQueries({ queryKey: key })
          useUiStore.setState({ cartBusy: false })
        }
      }
    },
  })
  function change(input) {
    const chat = useChatStore.getState()
    if (useUiStore.getState().cartBusy || chat.activity !== 'idle' || chat.reconciliationId) return
    useUiStore.setState({ cartBusy: true })
    mutation.mutate(input)
  }
  return { ...query, change, mutation, locked: turnBusy || cartBusy }
}
