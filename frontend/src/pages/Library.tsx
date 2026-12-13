import { ChevronLeft, ChevronRight, Folder, Lock, Search, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api, type Doc } from '../api'
import DocList from '../components/DocList'
import UploadButton from '../components/UploadButton'
import { useApp } from '../context'
import { useGet } from '../hooks'

const PAGE = 60

/** The family first; then one person's folders; then what's inside one. */
export default function Library() {
  const { person, folder } = useParams()
  return person ? <Person key={`${person}/${folder}`} id={Number(person)} folder={folder} /> : <People />
}

function People() {
  const { user } = useApp()
  const { data, error } = useGet<{ id: number; name: string; count: number }[]>('/people')
  return (
    <div className="narrow">
      <header className="head"><h1>Library</h1></header>
      {error && <p className="error">{error}</p>}
      <ul className="list boxed">
        {data?.map((p) => (
          <li key={p.id}>
            <Link to={`/library/${p.id}`} className="row">
              <span className="avatar">{p.name[0]?.toUpperCase()}</span>
              <span className="row-main">
                <span className="row-title">{p.name}</span>
                <span className="row-sub">{p.id === user.id ? 'You · ' : ''}{p.count} {p.count === 1 ? 'document' : 'documents'}</span>
              </span>
              <ChevronRight size={17} aria-hidden />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

type FolderInfo = { type: string; count: number; private: boolean }
type Results = { total: number; items: Doc[] }

function Person({ id, folder }: { id: number; folder?: string }) {
  const { user, family, types, toast } = useApp()
  const [params, setParams] = useSearchParams()
  const [text, setText] = useState(params.get('q') ?? '')
  const [limit, setLimit] = useState(PAGE)
  const mine = id === user.id
  const name = family.find((f) => f.id === id)?.name ?? ''
  const trash = mine && params.get('bin') === 'true'
  const q = params.get('q') ?? ''
  const year = params.get('year') ?? ''

  const set = (key: string, value: string) => {
    setLimit(PAGE)
    setParams((p) => {
      if (value) p.set(key, value)
      else p.delete(key)
      return p
    }, { replace: true })
  }

  useEffect(() => {
    const timer = setTimeout(() => { if (text !== q) set('q', text) }, 250)
    return () => clearTimeout(timer)
  }, [text])

  // The front of someone's section shows folders; searching shows documents.
  const listing = !!(folder || q || year || trash)
  const query = new URLSearchParams({ owner: String(id), limit: String(limit), q, year })
  if (folder) query.set('type', folder)
  if (trash) query.set('trash', 'true')

  const folders = useGet<FolderInfo[]>(`/folders?owner=${id}`)
  const docs = useGet<Results>(`/documents?${query}`,
    (d) => (d.items.some((i) => i.status === 'queued' || i.status === 'processing') ? 2500 : false))
  const { data: all } = useGet<Results>(`/documents?owner=${id}&limit=200${folder ? `&type=${folder}` : ''}`)
  const years = [...new Set(all?.items.map((d) => (d.doc_date ?? new Date(d.created_at * 1000).toISOString()).slice(0, 4)))].sort().reverse()

  const reload = () => { void docs.reload(); void folders.reload() }
  const closed = folders.data?.find((f) => f.type === folder)?.private ?? false

  async function setPrivate(value: boolean) {
    try {
      await api.put(`/folders/${folder}`, { private: value })
      toast(value ? 'Only you can see this folder now' : 'The family can see this folder')
      reload()
    } catch (e) {
      toast((e as Error).message)
    }
  }

  const title = trash ? 'Bin' : folder ? types[folder] : mine ? 'Your documents' : name
  const byType = new Map(folders.data?.map((f) => [f.type, f]))
  // Your own empty folders are listed too, so one can be closed before anything goes in.
  const shown = mine ? Object.keys(types) : Object.keys(types).filter((t) => byType.has(t))

  return (
    <div className="narrow">
      <Link className="back" to={folder || trash ? `/library/${id}` : '/library'}>
        <ChevronLeft size={18} aria-hidden /> {folder || trash ? (mine ? 'Your documents' : name) : 'Library'}
      </Link>
      <header className="head">
        <h1>{title}</h1>
        {mine && !trash && <div className="actions"><UploadButton onDone={reload} /></div>}
      </header>

      {!trash && (
        <label className="search">
          <Search size={18} aria-hidden />
          <input type="search" value={text} onChange={(e) => setText(e.target.value)}
                 placeholder={`Search ${folder ? types[folder] : mine ? 'your documents' : `${name}’s documents`}`}
                 aria-label="Search" />
        </label>
      )}

      {!trash && years.length > 0 && (
        <div className="chips">
          <select value={year} onChange={(e) => set('year', e.target.value)} aria-label="Year">
            <option value="">Any year</option>
            {years.map((y) => <option key={y}>{y}</option>)}
          </select>
        </div>
      )}

      {folder && mine && (
        <div className="form grouped">
          <label className="switch">Keep this folder private
            <input type="checkbox" checked={closed} onChange={(e) => setPrivate(e.target.checked)} />
          </label>
        </div>
      )}

      {docs.error && <p className="error">{docs.error}</p>}

      {!listing && (
        <>
          {!shown.length && <div className="empty"><h2>Nothing here yet</h2></div>}
          <ul className="list boxed folders">
            {shown.map((t) => {
              const f = byType.get(t)
              return (
                <li key={t}>
                  <Link to={`/library/${id}/${t}`} className={`row ${f?.count ? '' : 'bare'}`}>
                    <Folder size={19} strokeWidth={1.6} aria-hidden />
                    <span className="row-main">{types[t]}</span>
                    <span className="row-end">
                      {f?.private && <Lock size={14} aria-label="Private" />}
                      {f?.count || ''}
                      <ChevronRight size={17} aria-hidden />
                    </span>
                  </Link>
                </li>
              )
            })}
          </ul>
          {mine && (
            <button className="chip" onClick={() => set('bin', 'true')}><Trash2 size={14} aria-hidden /> Bin</button>
          )}
        </>
      )}

      {listing && docs.data && (
        <>
          <p className="muted small">{docs.data.total} {docs.data.total === 1 ? 'document' : 'documents'}</p>
          {docs.data.items.length ? <DocList docs={docs.data.items} /> : (
            <div className="empty">
              <h2>{trash ? 'The bin is empty' : q || year ? 'Nothing matches' : 'This folder is empty'}</h2>
              {(q || year) && <p className="muted">Try fewer words, or another year.</p>}
            </div>
          )}
          {docs.data.items.length < docs.data.total && limit < 200 && (
            <button className="button quiet wide" onClick={() => setLimit(limit + PAGE)}>Show more</button>
          )}
        </>
      )}
    </div>
  )
}
