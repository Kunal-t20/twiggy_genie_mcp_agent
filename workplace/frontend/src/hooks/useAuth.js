import { useQuery } from '@tanstack/react-query'
import { readKey } from '../services/api'
import { authApi } from '../services/auth.service'
import { useAuthStore } from '../stores/auth.store'
export function useAuth() {
  const state = useAuthStore()
  const profile = useQuery({
    queryKey: readKey(state.scope, 'profile'),
    queryFn: ({ signal }) => authApi.profile(signal),
    enabled: Boolean(state.token),
    staleTime: 60_000,
  })
  return { ...state, profile }
}
