import { ChevronLeft, Download, RefreshCw, RotateCcw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, type Doc } from '../api'
import { useApp } from '../context'
import { day, due, size } from '../format'
import { useGet } from '../hooks'

const busy = (d: Doc) => d.status === 'queued' || d.status === 'processing'

export default function Document() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { user, family, types, toast } = useApp()
  const { data: doc, error, reload, setData } = useGet<Doc>(`/documents/${id}`, (d) => (busy(d) ? 2000 : false))

  if (error) return <p className="error">{error}</p>
  if (!doc) return null
  const mine = doc.owner_id === user.id
  const editable = mine && !doc.deleted_at

  async function save(changes: Partial<Doc>) {
    try {
      setData(await api.patch<Doc>(`/documents/${id}`, changes))
      toast('Saved')
    } catch (e) {
      toast((e as Error).message)
      void reload()
    }
  }

  async function act(run: () => Promise<unknown>, message: string, leave = false) {
    try {
      await run()
      toast(message)
      if (leave) navigate(-1)
      else void reload()
    } catch (e) {
      toast((e as Error).message)
    }
  }

  // Uncontrolled inputs that save when you leave them; the key resets them
  // whenever the server has a newer value.
  const field = (name: 'correspondent' | 'amount' | 'doc_date' | 'expiry_date', label: string, type = 'text') => (
    <label key={name + (doc[name] ?? '')}>{label}
      <input type={type} defaultValue={doc[name] ?? ''} disabled={!editable}
             onBlur={(e) => e.target.value !== (doc[name] ?? '') && save({ [name]: e.target.value })} />
    </label>
  )

  return (
    <>
      <button className="back" onClick={() => navigate(-1)}><ChevronLeft size={18} aria-hidden /> Back</button>
      <div className="document">
        <div className="sheets">
          {busy(doc) && <div className="reading"><i className="pulse" /> Reading this document…</div>}
          {!busy(doc) && doc.mime === 'text/plain' && <pre className="plain">{doc.text}</pre>}
          {!busy(doc) && doc.mime !== 'text/plain' && Array.from({ length: Math.min(doc.pages, 40) }, (_, n) => (
            <img key={n} src={`/api/documents/${doc.id}/pages/${n}`} alt={`Page ${n + 1}`} loading="lazy" />
          ))}
          {doc.pages > 40 && <p className="muted">Download to see all {doc.pages} pages.</p>}
        </div>

        <div className="details">
          <textarea key={doc.title} className="title" rows={2} defaultValue={doc.title} disabled={!editable}
                    aria-label="Title"
                    onBlur={(e) => e.target.value.trim() && e.target.value !== doc.title && save({ title: e.target.value.trim() })} />
          {doc.summary && <p className="summary">{doc.summary}</p>}
          {doc.error && <p className="error">{doc.error}</p>}
          {doc.expiry_date && <p className="due">Expires or due <b>{due(doc.expiry_date)}</b></p>}

          <div className="actions">
            <a className="button" href={`/api/documents/${doc.id}/file`}><Download size={17} aria-hidden /> Download</a>
            <a className="button quiet" href={`/api/documents/${doc.id}/file?inline=true`} target="_blank" rel="noreferrer">Open</a>
          </div>

          <div className="form grouped">
            <label>Type
              <select value={doc.doc_type} disabled={!editable} onChange={(e) => save({ doc_type: e.target.value })}>
                {Object.entries(types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            {field('correspondent', 'From')}
            {field('doc_date', 'Dated', 'date')}
            {field('expiry_date', 'Expires / due', 'date')}
            {field('amount', 'Amount')}
            <label key={doc.tags.join()}>Tags
              <input defaultValue={doc.tags.join(', ')} disabled={!editable} placeholder="comma, separated"
                     onBlur={(e) => e.target.value !== doc.tags.join(', ') && save({ tags: e.target.value.split(',') })} />
            </label>
            <label key={doc.notes}>Notes
              <textarea rows={2} defaultValue={doc.notes} disabled={!editable}
                        onBlur={(e) => e.target.value !== doc.notes && save({ notes: e.target.value })} />
            </label>
            {mine && (
              <label className="switch">Keep private
                <input type="checkbox" checked={doc.private || !!doc.folder_private}
                       disabled={!editable || doc.folder_private}
                       onChange={(e) => save({ private: e.target.checked })} />
              </label>
            )}
          </div>
          {mine && doc.folder_private && (
            <p className="muted small">Private because your {types[doc.doc_type]} folder is private.</p>
          )}

          <p className="muted small">
            {family.find((f) => f.id === doc.owner_id)?.name} added this on {day(null, doc.created_at)} · {size(doc.size)}
            {doc.sorted_by && ` · sorted by ${doc.sorted_by === 'rules' ? 'DOCO' : doc.sorted_by}`}
          </p>
          {doc.text && doc.mime !== 'text/plain' && (
            <details><summary>Recognised text</summary><pre className="plain">{doc.text}</pre></details>
          )}

          {mine && (
            <div className="actions">
              {doc.deleted_at ? (
                <button className="button quiet" onClick={() => act(() => api.post(`/documents/${id}/restore`), 'Restored')}>
                  <RotateCcw size={16} aria-hidden /> Put back
                </button>
              ) : (
                <>
                  <button className="button quiet" disabled={busy(doc)}
                          onClick={() => act(() => api.post(`/documents/${id}/reprocess`), 'Reading it again')}>
                    <RefreshCw size={16} aria-hidden /> Read again
                  </button>
                  <button className="button quiet danger"
                          onClick={() => act(() => api.del(`/documents/${id}`), 'Moved to the bin', true)}>
                    <Trash2 size={16} aria-hidden /> Move to bin
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </>
  )
}
