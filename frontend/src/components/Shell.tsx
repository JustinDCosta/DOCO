import { FolderClosed, House, MessageCircle, ScanLine, Settings } from 'lucide-react'
import type { ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useApp } from '../context'

const LINKS = [
  { to: '/', label: 'Home', icon: House },
  { to: '/library', label: 'Library', icon: FolderClosed },
  { to: '/scan', label: 'Scan', icon: ScanLine },
  { to: '/ask', label: 'Ask', icon: MessageCircle },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function Shell({ children }: { children: ReactNode }) {
  const { user } = useApp()
  const { pathname } = useLocation()
  return (
    <div className="shell">
      <nav className="nav" aria-label="Main">
        <span className="wordmark">DOCO</span>
        {LINKS.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'} className={to === '/scan' ? 'nav-scan' : ''}>
            <span className="nav-icon"><Icon size={21} strokeWidth={1.7} aria-hidden /></span>
            <span>{label}</span>
          </NavLink>
        ))}
        <span className="nav-user">{user.name}</span>
      </nav>
      <main className="page" key={pathname}>{children}</main>
    </div>
  )
}
