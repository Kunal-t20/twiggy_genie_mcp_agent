import { useQuery } from '@tanstack/react-query'
import { orderApi } from '../services/order.service'
import { readKey } from '../services/api'
import { useAuthStore } from '../stores/auth.store'
export function canCancel(order) {
  return order.cancellation_eligible ?? ['PLACED', 'ACCEPTED', 'PREPARING'].includes(order.status)
}
export function useOrderTracking(id) {
  const scope = useAuthStore((state) => state.scope)
  return useQuery({
    queryKey: readKey(scope, 'order', id),
    queryFn: ({ signal }) => orderApi.get(id, signal),
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return !status || status === 'DELIVERED' || status === 'CANCELLED' ? false : 5_000
    },
  })
}
