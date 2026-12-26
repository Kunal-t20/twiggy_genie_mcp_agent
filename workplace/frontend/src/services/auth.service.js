import { json } from './api'
import { ApiError } from '../utils/errors'
export const authApi = {
  signup: (body) => json('/api/auth/signup', { method: 'POST', authenticated: false, body }),
  login: async (body) => {
    const session = await json('/api/auth/login', { method: 'POST', authenticated: false, body })
    if (typeof session?.access_token !== 'string' || !session.access_token.trim()) {
      throw new ApiError('Twiggy returned an invalid sign-in response.', 502)
    }
    return session
  },
  profile: (signal) => json('/api/users/me', { signal }),
  update: (body) => json('/api/users/me', { method: 'PATCH', body }),
}
