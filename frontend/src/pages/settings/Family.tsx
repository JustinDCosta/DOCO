import { useState, type FormEvent } from 'react'
import { api, type User } from '../../api'
import { useApp } from '../../context'

export default function Family() {
  const { family, user, refreshUser, toast } = useApp()
  const [error, setError] = useState('')

  async function run(action: () => Promise<unknown>, message: string) {
    setError('')
    try {
      await action()
      await refreshUser()
      toast(message)
      return true
    } catch (e) {
      setError((e as Error).message)
      return false
    }
  }

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const body = Object.fromEntries(new FormData(form))
    if (await run(() => api.post('/family', body), `${body.name} can now sign in`)) form.reset()
  }

  function reset(member: User) {
    const password = window.prompt(`New password for ${member.name} (8 characters or more)`)
    if (password) void run(() => api.patch(`/family/${member.id}`, { password }), 'Password reset')
  }

  return (
    <>
      <ul className="list boxed">
        {family.map((m) => (
          <li key={m.id} className="row">
            <span className="avatar">{m.name[0]?.toUpperCase()}</span>
            <span className="row-main">
              <span className="row-title">{m.name}</span>
              <span className="row-sub">{m.username} · {m.disabled ? 'blocked' : m.role}</span>
            </span>
            {m.id !== user.id && (
              <span className="row-end">
                <button className="link" onClick={() => reset(m)}>Reset password</button>
                <button className="link" onClick={() => run(() => api.patch(`/family/${m.id}`, { disabled: !m.disabled }), m.disabled ? 'Unblocked' : 'Blocked')}>
                  {m.disabled ? 'Unblock' : 'Block'}
                </button>
              </span>
            )}
          </li>
        ))}
      </ul>
      <h2>Add someone</h2>
      <form className="form" onSubmit={add}>
        <label>Name<input name="name" required /></label>
        <label>Username<input name="username" required minLength={2} pattern="[A-Za-z0-9._\-]+" autoCapitalize="none" /></label>
        <label>First password<input name="password" required minLength={8} autoComplete="off" /></label>
        <button className="button">Add to family</button>
      </form>
      {error && <p className="error">{error}</p>}
      <p className="muted small">The family can see each other’s documents. Anyone can keep a document or a folder private, which hides it from others in the app, admins included. Whoever runs the server can still reach the files.</p>
    </>
  )
}
