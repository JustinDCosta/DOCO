import { Cloud, HardDrive } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../api'
import { useApp } from '../../context'
import { size } from '../../format'
import { useGet } from '../../hooks'

type Place = { id: string; kind: 'disk' | 'drive'; name: string; available: boolean; copied: number; total: number; failed: number; error?: string; free?: number; size?: number }
type Storage = { places: Place[]; google: { configured: boolean; client_id: string; redirect_uri: string }; last_verify: number | null; repaired: number }

function state(p: Place) {
  if (!p.available) return p.kind === 'disk' ? 'Not connected' : 'Needs attention'
  if (p.failed) return `${p.failed} failed`
  return p.copied < p.total ? `Copying, ${p.total - p.copied} to go` : 'Up to date'
}

export default function Backup() {
  const { toast } = useApp()
  const { data, reload } = useGet<Storage>('/storage', () => 5000)
  const [params, setParams] = useSearchParams()
  const [error, setError] = useState('')

  useEffect(() => {
    const result = params.get('drive')
    if (!result) return
    toast(result === 'connected' ? 'Google Drive connected' : 'Google Drive was not connected')
    setParams({}, { replace: true })
  }, [])

  async function run(action: () => Promise<unknown>) {
    setError('')
    try {
      await action()
      await reload()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  function saveApp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    void run(async () => { await api.put('/drive/app', Object.fromEntries(new FormData(form))); toast('Saved'); form.reset() })
  }

  const connect = () => run(async () => { window.location.href = (await api.get<{ url: string }>('/drive/start')).url })

  if (!data) return null
  const address = new URL(data.google.redirect_uri).origin
  const secure = address.startsWith('https://') && address === window.location.origin

  return (
    <>
      <ul className="list boxed">
        {data.places.map((p) => (
          <li key={p.id} className="place">
            {p.kind === 'disk' ? <HardDrive size={19} strokeWidth={1.6} /> : <Cloud size={19} strokeWidth={1.6} />}
            <div>
              <div className="place-head">
                <span className="row-title">{p.name}</span>
                <span className={!p.available || p.failed ? 'accent' : 'muted'}>{state(p)}</span>
              </div>
              <div className="meter"><i style={{ width: `${p.total ? (p.copied / p.total) * 100 : p.available ? 100 : 0}%` }} /></div>
              <span className="row-sub">
                {p.copied} of {p.total} documents{p.free !== undefined && ` · ${size(p.free)} free of ${size(p.size!)}`}
              </span>
              {p.error && <p className="error small">{p.error}</p>}
              {p.kind === 'drive' && (
                <button className="link danger" onClick={() => window.confirm(`Stop backing up to ${p.name}? Files already there stay.`) && run(() => api.del(`/drive/${p.id.split(':')[1]}`))}>Disconnect</button>
              )}
            </div>
          </li>
        ))}
      </ul>
      <div className="actions">
        <button className="button quiet" onClick={() => run(async () => { const r = await api.post<{ repaired: number }>('/storage/verify'); toast(r.repaired ? `Repairing ${r.repaired} copies` : 'Every copy checks out') })}>Check all copies</button>
        <button className="button quiet" onClick={() => run(async () => { await api.post('/storage/retry'); toast('Trying again') })}>Retry failed</button>
      </div>
      {data.last_verify && <p className="muted small">Last checked {new Date(data.last_verify * 1000).toLocaleString()}</p>}

      <h2>Google Drive</h2>
      {data.google.configured && (
        <>
          <button className="button" onClick={connect} disabled={!secure}>Connect a Google account</button>
          <p className="muted small">You can connect more than one. Everyone’s documents go to each connected account, so only connect accounts you trust with them.</p>
        </>
      )}
      {!secure && <p className="error">To connect Google, open DOCO at its https address{address.startsWith('https://') && <>: <a href={`${address}/settings/backup`}>{address}</a></>}.</p>}
      <details open={!data.google.configured}>
        <summary>{data.google.configured ? 'Change Google keys' : 'One-time setup, about 5 minutes'}</summary>
        <ol className="steps">
          <li>Open <a href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noreferrer">Google Cloud</a> and create a project called DOCO.</li>
          <li>Enable the <a href="https://console.cloud.google.com/apis/library/drive.googleapis.com" target="_blank" rel="noreferrer">Google Drive API</a>.</li>
          <li>Under <a href="https://console.cloud.google.com/auth/overview" target="_blank" rel="noreferrer">Google Auth Platform</a>, set it up as External, then press <b>Publish app</b>. Left in testing, access expires every week.</li>
          <li>Create a client of type <b>Web application</b> with this redirect address:<code>{data.google.redirect_uri}</code></li>
          <li>Paste the two values here.</li>
        </ol>
        <form className="form" onSubmit={saveApp}>
          <label>Client ID<input name="client_id" required minLength={10} autoCapitalize="none" /></label>
          <label>Client secret<input name="client_secret" type="password" required minLength={6} autoComplete="off" /></label>
          <button className="button">Save</button>
        </form>
      </details>
      {error && <p className="error">{error}</p>}
    </>
  )
}
