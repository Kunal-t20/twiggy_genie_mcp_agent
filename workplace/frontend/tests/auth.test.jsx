import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from '../src/routes/ProtectedRoute'
import { useAuthStore } from '../src/stores/auth.store'
import { json } from '../src/services/api'

beforeEach(() => useAuthStore.getState().signOut())

describe('session and API errors', () => {
  it('stores only the tab session token and clears it on logout', () => {
    useAuthStore.getState().signIn('tab-session')
    expect(sessionStorage.getItem('twiggy.session')).toBe('tab-session')
    expect(localStorage.getItem('twiggy.session')).toBeNull()
    useAuthStore.getState().signOut()
    expect(sessionStorage.getItem('twiggy.session')).toBeNull()
  })

  it('redirects unauthenticated access to login', async () => {
    render(
      <MemoryRouter initialEntries={['/genie']}>
        <Routes>
          <Route path="/login" element={<p>Sign in required</p>} />
          <Route element={<ProtectedRoute />}>
            <Route path="/genie" element={<p>Private Genie</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )
    expect(await screen.findByText('Sign in required')).toBeVisible()
    expect(screen.queryByText('Private Genie')).toBeNull()
  })

  it('renders protected content for an authenticated tab', () => {
    useAuthStore.getState().signIn('tab-session')
    render(
      <MemoryRouter initialEntries={['/genie']}>
        <Routes>
          <Route element={<ProtectedRoute />}>
            <Route path="/genie" element={<p>Private Genie</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )
    expect(screen.getByText('Private Genie')).toBeVisible()
  })

  it('attaches authorization and clears the matching token on 401', async () => {
    useAuthStore.getState().signIn('tab-session')
    const fetch = vi.fn(async (_, options) => {
      expect(options.headers.get('Authorization')).toBe('Bearer tab-session')
      return Response.json({ detail: 'Unauthorized' }, { status: 401 })
    })
    vi.stubGlobal('fetch', fetch)
    await expect(json('/api/users/me')).rejects.toMatchObject({
      status: 401,
      message: expect.stringContaining('expired'),
    })
    expect(useAuthStore.getState().expired).toBe(true)
    expect(sessionStorage.getItem('twiggy.session')).toBeNull()
  })

  it('preserves structured commerce error messages and strips server failure internals', async () => {
    useAuthStore.getState().signIn('tab-session')
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        Response.json(
          { detail: { code: 'RESTAURANT_CONFLICT', message: 'Your cart is from another restaurant.' } },
          { status: 409 },
        ),
      )
      .mockResolvedValueOnce(Response.json({ detail: 'Traceback: private details' }, { status: 500 }))
    vi.stubGlobal('fetch', fetch)
    await expect(json('/api/cart')).rejects.toMatchObject({
      code: 'RESTAURANT_CONFLICT',
      message: expect.stringContaining('another restaurant'),
    })
    await expect(json('/api/cart')).rejects.toMatchObject({
      status: 500,
      message: expect.not.stringContaining('Traceback'),
    })
  })
})
