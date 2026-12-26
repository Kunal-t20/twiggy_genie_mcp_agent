import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, SlidersHorizontal } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { readKey } from '../services/api'
import { authApi } from '../services/auth.service'
import { useAuthStore } from '../stores/auth.store'
import { useChatStore } from '../stores/chat.store'
import { ProfileFields, profileInput } from '../components/auth/ProfileFields'
import { ErrorNotice, Spinner } from '../components/ui/Primitives'
import { errorText } from '../utils/errors'
export function ProfilePage() {
  const { profile, scope } = useAuth()
  const cache = useQueryClient()
  const chatBusy = useChatStore((state) => state.activity !== 'idle' || Boolean(state.reconciliationId))
  const [formError, setFormError] = useState('')
  const update = useMutation({
    mutationFn: authApi.update,
    onSuccess: async (value) => {
      if (scope !== useAuthStore.getState().scope) return
      cache.setQueryData(readKey(scope, 'profile'), value)
      await Promise.all(
        ['restaurants', 'menu', 'cart', 'conversation'].map((key) =>
          cache.invalidateQueries({ queryKey: readKey(scope, key) }),
        ),
      )
    },
  })
  function save(event) {
    event.preventDefault()
    setFormError('')
    try {
      update.mutate(profileInput(event))
    } catch (error) {
      setFormError(errorText(error))
    }
  }
  return (
    <main className="content-page narrow-page" id="main-content">
      <div className="page-heading">
        <span className="icon-tile">
          <SlidersHorizontal size={22} />
        </span>
        <h1>Preferences</h1>
        <p>Your saved delivery details, diet, allergens, and budget guide Genie and the catalog.</p>
      </div>
      {profile.isPending && <Spinner label="Loading preferences…" />}
      {profile.isError && (
        <ErrorNotice retry={() => void profile.refetch()}>{errorText(profile.error)}</ErrorNotice>
      )}
      {profile.data && (
        <section className="paper profile-paper">
          <p className="profile-email">
            <strong>{profile.data.name}</strong>
            <span>{profile.data.email}</span>
          </p>
          <form onSubmit={save} className="form-stack">
            <ProfileFields profile={profile.data} key={profile.data.id} />
            {(formError || update.error) && <ErrorNotice>{formError || errorText(update.error)}</ErrorNotice>}
            {update.isSuccess && (
              <div className="notice success" role="status">
                <Check size={17} />
                Preferences saved.
              </div>
            )}
            <button className="button primary self-start" disabled={update.isPending || chatBusy}>
              {update.isPending ? 'Saving…' : 'Save preferences'}
            </button>
          </form>
        </section>
      )}
    </main>
  )
}
