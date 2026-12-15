import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'

export type ThemePref = 'light' | 'dark' | 'system'
interface ThemeState { pref: ThemePref; dark: boolean; setPref: (p: ThemePref) => void }
const ThemeCtx = createContext<ThemeState | null>(null)

const read = (): ThemePref => {
  try { return (localStorage.getItem('iq-theme') as ThemePref) || 'system' } catch { return 'system' }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [pref, setPrefState] = useState<ThemePref>(read)
  const [systemDark, setSystemDark] = useState(() => window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false)

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)')
    if (!mq) return
    const fn = (e: MediaQueryListEvent) => setSystemDark(e.matches)
    mq.addEventListener('change', fn)
    return () => mq.removeEventListener('change', fn)
  }, [])

  const dark = pref === 'dark' || (pref === 'system' && systemDark)
  useEffect(() => { document.documentElement.classList.toggle('dark', dark) }, [dark])

  const setPref = (p: ThemePref) => {
    setPrefState(p)
    try { localStorage.setItem('iq-theme', p) } catch { /* storage unavailable */ }
  }
  return <ThemeCtx.Provider value={{ pref, dark, setPref }}>{children}</ThemeCtx.Provider>
}

export function useTheme() {
  const c = useContext(ThemeCtx)
  if (!c) throw new Error('useTheme outside ThemeProvider')
  return c
}
