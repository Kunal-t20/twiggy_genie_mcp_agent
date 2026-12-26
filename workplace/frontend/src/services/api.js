import { useAuthStore } from '../stores/auth.store'
import { ApiError, apiError } from '../utils/errors'
const base = import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, '') ?? ''
export const readKey = (scope, ...parts) => ['session', scope, ...parts]
export function params(values) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== '') query.set(key, String(value))
  }
  return query.size ? '?' + query.toString() : ''
}
export async function request(path, options = {}) {
  const { authenticated = true, method = 'GET', body, signal, stream } = options
  const { token, scope } = useAuthStore.getState()
  if (authenticated && !token) throw new ApiError('Sign in to continue.', 401)
  const headers = new Headers({ Accept: stream ? 'text/event-stream' : 'application/json' })
  if (authenticated) headers.set('Authorization', 'Bearer ' + token)
  if (body !== undefined) headers.set('Content-Type', 'application/json')
  let response
  try {
    response = await fetch(base + path, {
      method,
      headers,
      signal,
      redirect: 'error',
      cache: 'no-store',
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError('Could not reach Twiggy. Check your connection and try again.', 0)
  }
  if (authenticated && scope !== useAuthStore.getState().scope)
    throw new ApiError('The session has changed.', 401)
  if (!response.ok) {
    if (authenticated && response.status === 401) useAuthStore.getState().signOut(true)
    throw apiError(response.status, await response.json().catch(() => null), authenticated)
  }
  return response
}
export async function json(path, options) {
  const response = await request(path, options)
  try {
    return await response.json()
  } catch {
    throw new ApiError('Twiggy returned an invalid response.', 502)
  }
}
