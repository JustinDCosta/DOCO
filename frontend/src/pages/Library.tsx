import { Search, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { Doc, Overview } from '../api'
import DocList from '../components/DocList'
import UploadButton from '../components/UploadButton'
import { useApp } from '../context'
import { useGet } from '../hooks'

const PAGE = 60

export default function Library() {
  const { types, family } = useApp()
  const [params, setParams] = useSearchParams()
  const [text, setText] = useState(params.get('q') ?? '')
  const [limit, setLimit] = useState(PAGE)
  const trash = params.get('trash') === 'true'

  const set = (key: string, value: string) => {
    setLimit(PAGE)
    setParams((p) => {
      if (value) p.set(key, value)
      else p.delete(key)
      return p
    }, { replace: true })
  }

  useEffect(() => {
    const timer = setTimeout(() => { if (text !== (params.get('q') ?? '')) set('q', text) }, 250)
    return () => clearTimeout(timer)
  }, [text])

  const query = new URLSearchParams(params)
  query.set('limit', String(limit))
  const { data, error, reload } = useGet<{ total: number; items: Doc[] }>(
    `/documents?${query}`, (d) => (d.items.some((i) => i.status === 'queued' || i.status === 'processing') ? 2500 : false))
  const { data: overview } = useGet<Overview>('/overview')

  return (
    <>
      <header className="head">
        <h1>{trash ? 'Bin' : 'Library'}</h1>
        <div className="actions">{!trash && <UploadButton onDone={reload} />}</div>
      </header>

      <label className="search">
        <Search size={18} aria-hidden />
        <input type="search" placeholder="Search names, senders or any words inside" value={text}
               onChange={(e) => setText(e.target.value)} aria-label="Search documents" />
      </label>

      <div className="chips">
        <select value={params.get('type') ?? ''} onChange={(e) => set('type', e.target.value)} aria-label="Type">
          <option value="">All types</option>
          {Object.entries(types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={params.get('owner') ?? ''} onChange={(e) => set('owner', e.target.value)} aria-label="Person">
          <option value="">Everyone</option>
          {family.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select>
        <select value={params.get('year') ?? ''} onChange={(e) => set('year', e.target.value)} aria-label="Year">
          <option value="">Any year</option>
          {overview?.years.map((y) => <option key={y}>{y}</option>)}
        </select>
        <button className={`chip ${params.get('shared') ? 'on' : ''}`} aria-pressed={!!params.get('shared')}
                onClick={() => set('shared', params.get('shared') ? '' : 'true')}>Family</button>
        <button className={`chip ${trash ? 'on' : ''}`} aria-pressed={trash}
                onClick={() => set('trash', trash ? '' : 'true')}><Trash2 size={14} aria-hidden /> Bin</button>
      </div>

      {error && <p className="error">{error}</p>}
      {data && (
        <>
          <p className="muted small">{data.total} {data.total === 1 ? 'document' : 'documents'}</p>
          {data.items.length ? <DocList docs={data.items} /> : (
            <div className="empty">
              <h2>{trash ? 'The bin is empty' : 'Nothing matches'}</h2>
              {!trash && <p className="muted">Try fewer words, or clear the filters.</p>}
            </div>
          )}
          {data.items.length < data.total && limit < 200 && (
            <button className="button quiet wide" onClick={() => setLimit(limit + PAGE)}>Show more</button>
          )}
        </>
      )}
    </>
  )
}
