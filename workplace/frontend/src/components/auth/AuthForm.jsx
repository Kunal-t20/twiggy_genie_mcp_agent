import { ArrowRight, Sparkles } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuthStore } from '../../stores/auth.store'
import { authApi } from '../../services/auth.service'
import { errorText } from '../../utils/errors'
import { Brand, ErrorNotice } from '../ui/Primitives'
import { ProfileFields, profileInput } from './ProfileFields'
export function AuthForm({ signup = false }) {
  const { token, signIn, expired } = useAuthStore()
  const location = useLocation()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const inFlight = useRef(false)
  const from =
    typeof location.state?.from === 'string' &&
    /^\/(genie|restaurants|orders|profile)(?:[/?]|$)/.test(location.state.from)
      ? location.state.from
      : '/genie'
  async function submit(event) {
    event.preventDefault()
    if (inFlight.current) return
    inFlight.current = true
    setSubmitting(true)
    setError('')
    const form = new FormData(event.currentTarget)
    const credentials = { email: String(form.get('email')).trim(), password: String(form.get('password')) }
    try {
      if (signup) {
        await authApi.signup({ ...profileInput(event), ...credentials })
        void navigate('/login', {
          replace: true,
          state: { from, created: true, email: credentials.email },
        })
      } else {
        const response = await authApi.login(credentials)
        signIn(response.access_token)
        void navigate(from, { replace: true })
      }
    } catch (failure) {
      setError(errorText(failure))
    } finally {
      setSubmitting(false)
      inFlight.current = false
    }
  }
  if (token) return <Navigate to={from} replace />
  return (
    <main className="auth-layout">
      <div className="auth-aside">
        <Link to="/" aria-label="Twiggy home">
          <Brand />
        </Link>
        <div className="auth-aside-copy">
          <span className="eyebrow">
            <Sparkles size={16} /> Order with Genie
          </span>
          <p>
            Good food.
            <br />
            <em>Just ask.</em>
          </p>
        </div>
      </div>
      <section className="auth-main">
        <Link to="/" className="auth-mobile-brand" aria-label="Twiggy home">
          <Brand />
        </Link>
        <div className="auth-panel">
          <h1>{signup ? 'Create your account' : 'Welcome back'}</h1>
          <p className="muted">
            {signup ? 'Set your food preferences to get started.' : 'Sign in to get back to your table.'}
          </p>
          {expired && !signup && (
            <div className="notice warning" role="status">
              Your session expired. Sign in to resume your conversations.
            </div>
          )}
          {location.state?.created && !signup && (
            <div className="notice success" role="status">
              Account created. Sign in to continue.
            </div>
          )}
          {error && <ErrorNotice>{error}</ErrorNotice>}
          <form className="form-stack" onSubmit={submit}>
            <label>
              Email
              <input
                type="email"
                name="email"
                autoComplete="email"
                defaultValue={location.state?.email ?? ''}
                placeholder="you@example.com"
                required
              />
            </label>
            <label>
              Password
              <input
                type="password"
                name="password"
                autoComplete={signup ? 'new-password' : 'current-password'}
                minLength={signup ? 12 : 1}
                maxLength={128}
                required
                placeholder={signup ? 'At least 12 characters' : 'Your password'}
              />
            </label>
            {signup && <ProfileFields coordinates={false} />}
            <button className="button primary" disabled={submitting}>
              {submitting ? 'Please wait…' : signup ? 'Create account' : 'Sign in'} <ArrowRight size={17} />
            </button>
          </form>
          <p className="auth-switch">
            {signup ? 'Already have an account? ' : 'New to Twiggy? '}
            <Link className="text-button" to={signup ? '/login' : '/signup'} state={{ from }}>
              {signup ? 'Sign in' : 'Create an account'}
            </Link>
          </p>
        </div>
      </section>
    </main>
  )
}
