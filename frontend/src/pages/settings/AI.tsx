import { useState, type FormEvent } from 'react'
import { api } from '../../api'
import { useApp } from '../../context'
import { useGet } from '../../hooks'

type Provider = { id: number; name: string; kind: string; base_url: string; model: string; effort: string; enabled: boolean; is_default: boolean; has_key: boolean }

const DEFAULTS: Record<string, string> = {
  openai: 'https://api.openai.com/v1',
  anthropic: 'https://api.anthropic.com',
  gemini: 'https://generativelanguage.googleapis.com/v1beta',
}

export default function AI() {
  const { toast } = useApp()
  const { data, reload } = useGet<{ kinds: Record<string, string>; items: Provider[] }>('/providers')
  const [editing, setEditing] = useState<Partial<Provider> | null>(null)
  const [error, setError] = useState('')

  async function run(action: () => Promise<unknown>, message: string | ((r: any) => string)) {
    setError('')
    try {
      const result = await action()
      toast(typeof message === 'string' ? message : message(result))
      await reload()
      return true
    } catch (e) {
      setError((e as Error).message)
      return false
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const body = {
      ...Object.fromEntries(form), api_key: form.get('api_key') || null,
      is_default: form.has('is_default'), enabled: form.has('enabled'),
    }
    const ok = await run(() => editing?.id ? api.put(`/providers/${editing.id}`, body) : api.post('/providers', body), 'Saved')
    if (ok) setEditing(null)
  }

  if (!data) return null

  if (editing) {
    return (
      <form className="form" onSubmit={submit}>
        <label>Name<input name="name" required defaultValue={editing.name} /></label>
        <label>Kind
          <select name="kind" value={editing.kind} onChange={(e) => setEditing({ ...editing, kind: e.target.value, base_url: DEFAULTS[e.target.value] })}>
            {Object.entries(data.kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label>Address<input name="base_url" key={editing.kind} type="url" required defaultValue={editing.base_url} /></label>
        <label>Model<input name="model" required defaultValue={editing.model} autoCapitalize="none" /></label>
        <label>API key<input name="api_key" type="password" autoComplete="off" placeholder={editing.has_key ? 'Saved. Leave empty to keep it' : ''} /></label>
        <label>Thinking effort
          <select name="effort" defaultValue={editing.effort}>
            <option value="">Provider default</option><option value="low">Low</option>
            <option value="medium">Medium</option><option value="high">High</option>
          </select>
        </label>
        <label className="switch">Use this one<input type="checkbox" name="is_default" defaultChecked={editing.is_default} /></label>
        <label className="switch">Enabled<input type="checkbox" name="enabled" defaultChecked={editing.enabled} /></label>
        {error && <p className="error">{error}</p>}
        <div className="actions">
          <button className="button">Save</button>
          <button type="button" className="button quiet" onClick={() => setEditing(null)}>Cancel</button>
        </div>
      </form>
    )
  }

  return (
    <>
      <ul className="list boxed">
        {data.items.map((p) => (
          <li key={p.id} className="row">
            <span className="row-main">
              <span className="row-title">{p.name} {p.is_default && <span className="tag">in use</span>}</span>
              <span className="row-sub">{p.model}{!p.enabled && ' · off'}</span>
            </span>
            <span className="row-end">
              <button className="link" onClick={() => run(() => api.post(`/providers/${p.id}/test`), (r) => `It replied: ${r.reply}`)}>Test</button>
              <button className="link" onClick={() => setEditing(p)}>Edit</button>
              <button className="link danger" onClick={() => window.confirm(`Remove ${p.name}?`) && run(() => api.del(`/providers/${p.id}`), 'Removed')}>Remove</button>
            </span>
          </li>
        ))}
      </ul>
      {error && <p className="error">{error}</p>}
      <button className="button" onClick={() => setEditing({ kind: 'openai', base_url: DEFAULTS.openai, effort: '', enabled: true, is_default: !data.items.length })}>
        Add a provider
      </button>
      <p className="muted small">DOCO sorts documents on its own. A provider adds better names, summaries and the Ask screen.</p>
    </>
  )
}
