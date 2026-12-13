import { useState, type FormEvent } from 'react'
import { api } from '../api'

export default function Welcome({ setup, onDone }: { setup: boolean; onDone: () => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      await api.post(setup ? '/setup' : '/login', form)
      onDone()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="centred">
      <p className="wordmark big">DOCO<i /></p>
      <p className="muted">
        {setup ? 'Make the first account. It will look after the family and the backups.'
               : 'Your family’s papers, in one safe place.'}
      </p>
      <form className="form" onSubmit={submit}>
        {setup && <label>Your name<input name="name" required autoComplete="name" /></label>}
        <label>Username
          <input name="username" required minLength={2} autoCapitalize="none" autoCorrect="off"
                 autoComplete="username" />
        </label>
        <label>Password
          <input name="password" type="password" required minLength={setup ? 8 : 1}
                 autoComplete={setup ? 'new-password' : 'current-password'} />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button" disabled={busy}>{setup ? 'Create account' : 'Sign in'}</button>
      </form>
    </main>
  )
}
