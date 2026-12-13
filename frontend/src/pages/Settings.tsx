import { ChevronLeft, ChevronRight, HardDrive, LogOut, Sparkles, UserRound, UsersRound } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { useApp } from '../context'
import AI from './settings/AI'
import Backup from './settings/Backup'
import Family from './settings/Family'
import Profile from './settings/Profile'

const SECTIONS = {
  account: { label: 'Your account', icon: UserRound, view: Profile, admin: false },
  family: { label: 'Family', icon: UsersRound, view: Family, admin: true },
  ai: { label: 'AI providers', icon: Sparkles, view: AI, admin: true },
  backup: { label: 'Storage and backup', icon: HardDrive, view: Backup, admin: true },
}

export default function Settings() {
  const { section } = useParams()
  const { user, signOut } = useApp()
  const allowed = Object.entries(SECTIONS).filter(([, s]) => !s.admin || user.role === 'admin')
  const open = allowed.find(([key]) => key === section)?.[1]

  if (open) {
    const View = open.view
    return (
      <div className="narrow">
        <Link className="back" to="/settings"><ChevronLeft size={18} aria-hidden /> Settings</Link>
        <header className="head"><h1>{open.label}</h1></header>
        <View />
      </div>
    )
  }

  return (
    <div className="narrow">
      <header className="head"><h1>Settings</h1></header>
      <ul className="list boxed">
        {allowed.map(([key, { label, icon: Icon }]) => (
          <li key={key}>
            <Link to={`/settings/${key}`} className="row">
              <Icon size={19} strokeWidth={1.6} aria-hidden /><span className="row-main">{label}</span>
              <ChevronRight size={17} aria-hidden />
            </Link>
          </li>
        ))}
        <li><button className="row" onClick={signOut}><LogOut size={19} strokeWidth={1.6} aria-hidden /><span className="row-main">Sign out</span></button></li>
      </ul>
      <p className="muted small">
        To install DOCO: on iPhone, open it in Safari, tap Share, then Add to Home Screen. On Android, open the
        Chrome menu and choose Install app.
      </p>
    </div>
  )
}
