import { ScanLine } from 'lucide-react'
import { useState, type DragEvent } from 'react'
import { Link } from 'react-router-dom'
import type { Overview } from '../api'
import DocList from '../components/DocList'
import UploadButton, { useUpload } from '../components/UploadButton'
import { useApp } from '../context'
import { useGet } from '../hooks'

function greeting() {
  const hour = new Date().getHours()
  return hour < 5 ? 'Still up' : hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
}

export default function Home() {
  const { user, types } = useApp()
  const mine = `/library/${user.id}`
  const { data, error, reload } = useGet<Overview>('/overview', (o) => (o.processing ? 2500 : false))
  const [over, setOver] = useState(false)
  const { run } = useUpload(reload)

  function drop(event: DragEvent) {
    event.preventDefault()
    setOver(false)
    void run(event.dataTransfer.files)
  }

  return (
    <div className={over ? 'dropping' : ''} onDrop={drop} onDragLeave={() => setOver(false)}
         onDragOver={(e) => { e.preventDefault(); setOver(true) }}>
      <header className="head">
        <div>
          <p className="eyebrow">{new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })}</p>
          <h1>{greeting()}, {user.name.split(' ')[0]}</h1>
        </div>
        <div className="actions">
          <UploadButton onDone={reload} />
          <Link to="/scan" className="button"><ScanLine size={17} aria-hidden /> Scan</Link>
        </div>
      </header>
      {error && <p className="error">{error}</p>}
      {data && data.total === 0 && (
        <div className="empty">
          <p className="numeral">0</p>
          <h2>Nothing filed yet</h2>
          <p className="muted">Scan your first document with the camera, or drop in PDFs and photos you already have.</p>
          <Link to="/scan" className="button">Scan a document</Link>
        </div>
      )}
      {data && data.total > 0 && (
        <div className="columns">
          <div>
            {data.expiring.length > 0 && (
              <section>
                <h2>Coming up</h2>
                <DocList docs={data.expiring} expiry />
              </section>
            )}
            {data.attention.length > 0 && (
              <section>
                <h2>Needs a look</h2>
                <DocList docs={data.attention} />
              </section>
            )}
            <section>
              <h2>Recently added</h2>
              <DocList docs={data.recent} />
            </section>
          </div>
          <aside>
            <Link to={mine} className="total">
              <span className="numeral">{data.total}</span>
              <span className="muted">{data.total === 1 ? 'document' : 'documents'} kept</span>
            </Link>
            <ul className="list compact">
              {Object.entries(data.types).sort((a, b) => b[1] - a[1]).map(([key, count]) => (
                <li key={key}>
                  <Link to={`${mine}/${key}`} className="row">
                    <span className="row-main">{types[key]}</span>
                    <span className="row-end">{count}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </aside>
        </div>
      )}
    </div>
  )
}
