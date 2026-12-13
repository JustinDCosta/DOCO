import { useState, type FormEvent } from 'react'
import { api } from '../../api'
import { useApp } from '../../context'

export default function Profile() {
  const { user, refreshUser, toast } = useApp()
  const [error, setError] = useState('')

  async function save(body: object, message = 'Saved') {
    setError('')
    try {
      await api.patch('/me', body)
      await refreshUser()
      toast(message)
      return true
    } catch (e) {
      setError((e as Error).message)
      return false
    }
  }

  async function password(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    if (await save(Object.fromEntries(new FormData(form)), 'Password changed')) form.reset()
  }

  return (
    <>
      <div className="form grouped">
        <label>Name<input defaultValue={user.name} onBlur={(e) => e.target.value && e.target.value !== user.name && save({ name: e.target.value })} /></label>
        <label className="switch">Use AI on my documents
          <input type="checkbox" checked={user.ai_enabled} onChange={(e) => save({ ai_enabled: e.target.checked })} />
        </label>
      </div>
      <p className="muted small">With AI on, the text of your documents is sent to the provider to name and sort them, and to answer questions.</p>
      <h2>Change password</h2>
      <form className="form" onSubmit={password}>
        <label>Current password<input name="current_password" type="password" required autoComplete="current-password" /></label>
        <label>New password<input name="password" type="password" required minLength={8} autoComplete="new-password" /></label>
        <button className="button">Change password</button>
      </form>
      {error && <p className="error">{error}</p>}
    </>
  )
}
