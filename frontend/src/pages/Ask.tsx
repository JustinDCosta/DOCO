import { ArrowUp } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context'
import { useGet } from '../hooks'

type Turn = { question: string; answer?: string; error?: string; sources?: { n: number; id: number; title: string }[] }

const EXAMPLES = ['When does my passport expire?', 'How much was the last electricity bill?', 'Which insurance policies do we have?']

export default function Ask() {
  const { data } = useGet<{ available: boolean; provider: string | null; enabled_for_you: boolean }>('/ask')
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState('')
  const { user, family } = useApp()
  const [owner, setOwner] = useState(user.id)
  const end = useRef<HTMLDivElement>(null)
  const waiting = turns.some((t) => t.answer === undefined && !t.error)

  useEffect(() => end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }), [turns])

  async function ask(question: string) {
    if (question.trim().length < 3 || waiting) return
    setText('')
    setTurns((t) => [...t, { question }])
    const finish = (patch: Partial<Turn>) => setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, ...patch } : x)))
    try {
      finish(await api.post<Turn>('/ask', { question, owner }))
    } catch (e) {
      finish({ error: (e as Error).message })
    }
  }

  const submit = (e: FormEvent) => { e.preventDefault(); void ask(text) }

  if (data && !data.available) {
    return (
      <div className="empty">
        <h2>Ask is switched off</h2>
        <p className="muted">
          {data.enabled_for_you ? 'An admin needs to add an AI provider first.' : 'Turn on AI for your account to use it.'}
        </p>
        <Link className="button" to="/settings">Open settings</Link>
      </div>
    )
  }

  return (
    <div className="ask">
      <header className="head">
        <h1>Ask</h1>
        {family.length > 1 && (
          <div className="chips">
            <select value={owner} onChange={(e) => setOwner(Number(e.target.value))} aria-label="Whose documents">
              {family.map((f) => <option key={f.id} value={f.id}>{f.id === user.id ? 'My documents' : `${f.name}’s documents`}</option>)}
            </select>
          </div>
        )}
      </header>
      {!turns.length && (
        <>
          <p className="muted">Ask about your documents, or pick someone else above. The matching text is sent to {data?.provider ?? 'your AI provider'}.</p>
          <ul className="list compact">
            {EXAMPLES.map((q) => <li key={q}><button className="row" onClick={() => ask(q)}>{q}</button></li>)}
          </ul>
        </>
      )}
      <div className="turns">
        {turns.map((t, i) => (
          <article key={i}>
            <p className="question">{t.question}</p>
            {t.error ? <p className="error">{t.error}</p>
              : t.answer === undefined ? <p className="muted"><i className="pulse" /> Looking through your documents…</p>
              : <p className="answer">{t.answer}</p>}
            {t.sources?.map((s) => <Link key={s.n} className="chip" to={`/documents/${s.id}`}>[{s.n}] {s.title}</Link>)}
          </article>
        ))}
        <div ref={end} />
      </div>
      <form className="composer" onSubmit={submit}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Ask a question" aria-label="Question" maxLength={500} />
        <button disabled={waiting || text.trim().length < 3} aria-label="Ask"><ArrowUp size={19} /></button>
      </form>
    </div>
  )
}
