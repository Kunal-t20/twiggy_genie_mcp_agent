import { create } from 'zustand'
const storageKey = 'twiggy.session'
function savedToken() {
  try {
    return sessionStorage.getItem(storageKey)
  } catch {
    return null
  }
}
export const useAuthStore = create((set) => ({
  token: savedToken(),
  scope: 0,
  expired: false,
  signIn: (token) => {
    try {
      sessionStorage.setItem(storageKey, token)
    } catch {
      /* keep the in-memory session */
    }
    set((state) => ({ token, scope: state.scope + 1, expired: false }))
  },
  signOut: (expired = false) => {
    try {
      sessionStorage.removeItem(storageKey)
    } catch {
      /* in-memory state is still cleared */
    }
    set((state) => ({ token: null, scope: state.scope + 1, expired }))
  },
}))
