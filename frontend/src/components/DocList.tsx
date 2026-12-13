import { FileText, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Doc } from '../api'
import { useApp } from '../context'
import { day, due } from '../format'

export function Thumb({ doc }: { doc: Doc }) {
  const ready = (doc.status === 'ready' || doc.status === 'failed') && doc.mime !== 'text/plain'
  return (
    <span className="thumb">
      <FileText size={18} strokeWidth={1.5} aria-hidden />
      {ready && (
        <img src={`/api/documents/${doc.id}/pages/0?small=true`} alt="" loading="lazy"
             onError={(e) => e.currentTarget.remove()} />
      )}
    </span>
  )
}

export default function DocList({ docs, expiry = false }: { docs: Doc[]; expiry?: boolean }) {
  const { types, family, user } = useApp()
  return (
    <ul className="list">
      {docs.map((doc) => {
        const reading = doc.status === 'queued' || doc.status === 'processing'
        const owner = doc.owner_id !== user.id ? family.find((f) => f.id === doc.owner_id)?.name : ''
        return (
          <li key={doc.id}>
            <Link to={`/documents/${doc.id}`} className="row">
              <Thumb doc={doc} />
              <span className="row-main">
                <span className="row-title">{doc.title}</span>
                <span className="row-sub">
                  {reading ? <><i className="pulse" /> Reading…</>
                    : [types[doc.doc_type], doc.correspondent, owner].filter(Boolean).join(' · ')}
                </span>
              </span>
              <span className="row-end">
                {expiry && doc.expiry_date
                  ? <b className="accent">{due(doc.expiry_date)}</b>
                  : <span>{day(doc.doc_date, doc.created_at)}</span>}
                {doc.shared && <Users size={14} aria-label="Shared with family" />}
              </span>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
