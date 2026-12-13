import { useCallback, useEffect, useMemo, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { api, type User } from './api'
import Shell from './components/Shell'
import { AppContext } from './context'
import Ask from './pages/Ask'
import Document from './pages/Document'
import Home from './pages/Home'
import Library from './pages/Library'
import Scan from './pages/Scan'
import Settings from './pages/Settings'
import Welcome from './pages/Welcome'

type Session = { user: User | null; needs_setup: boolean }

export default function App() {
  const [session, setSession] = useState<Session>()
  const [offline, setOffline] = useState(false)
  const [family, setFamily] = useState<User[]>([])
  const [types, setTypes] = useState<Record<string, string>>({})
  const [message, setMessage] = useState('')

  const refreshUser = useCallback(async () => {
    try {
      const next = await api.get<Session>('/session')
      setSession(next)
      setOffline(false)
      if (next.user) {
        setFamily(await api.get<User[]>('/family'))
        setTypes(await api.get('/types'))
      }
    } catch {
      setOffline(true)
    }
  }, [])

  useEffect(() => {
    void refreshUser()
    const out = () => setSession({ user: null, needs_setup: false })
    window.addEventListener('doco:signed-out', out)
    return () => window.removeEventListener('doco:signed-out', out)
  }, [refreshUser])

  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => setMessage(''), 3500)
    return () => clearTimeout(timer)
  }, [message])

  const context = useMemo(() => session?.user && {
    user: session.user,
    family,
    types,
    refreshUser,
    toast: setMessage,
    signOut: async () => {
      await api.post('/logout')
      setSession({ user: null, needs_setup: false })
    },
  }, [session, family, types, refreshUser])

  if (offline) {
    return (
      <main className="centred">
        <p className="wordmark">DOCO</p>
        <p className="muted">Can't reach your server. Is Tailscale on?</p>
        <button className="button" onClick={refreshUser}>Try again</button>
      </main>
    )
  }
  if (!session) return null
  if (!context) return <Welcome setup={session.needs_setup} onDone={refreshUser} />

  return (
    <AppContext.Provider value={context}>
      <Shell>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/library/:person?/:folder?" element={<Library />} />
          <Route path="/documents/:id" element={<Document />} />
          <Route path="/scan" element={<Scan />} />
          <Route path="/ask" element={<Ask />} />
          <Route path="/settings/:section?" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Shell>
      {message && <div className="toast" role="status">{message}</div>}
    </AppContext.Provider>
  )
}
