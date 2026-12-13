import { createContext, useContext } from 'react'
import type { User } from './api'

export type App = {
  user: User
  family: User[]
  types: Record<string, string>
  refreshUser: () => Promise<void>
  signOut: () => Promise<void>
  toast: (message: string) => void
}

export const AppContext = createContext<App>(null!)
export const useApp = () => useContext(AppContext)
