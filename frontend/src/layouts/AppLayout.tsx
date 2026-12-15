import clsx from 'clsx'
import {
  Activity, BarChart3, Bot, Brush, ChevronsLeft, ChevronsRight, Database, FileClock, FileText, FolderKanban, Gauge,
  LayoutDashboard, Lightbulb, LogOut, Menu, Monitor, Moon, ScanSearch, Settings, Shield, Sparkles, Sun, TrendingUp,
  Upload, User as UserIcon, X, ChevronDown, Briefcase,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { useWorkspace } from '../context/WorkspaceContext'

const NAV = [
  { section: 'Overview', items: [
    { to: '/app', label: 'Dashboard', icon: Gauge, end: true },
    { to: '/app/workspaces', label: 'Workspaces', icon: Briefcase },
  ] },
  { section: 'Data Management', items: [
    { to: '/app/datasets', label: 'Datasets', icon: Database },
    { to: '/app/upload', label: 'Upload Data', icon: Upload },
    { to: '/app/profiling', label: 'Data Profiling', icon: ScanSearch },
    { to: '/app/cleaning', label: 'Data Cleaning', icon: Brush },
  ] },
  { section: 'Analytics', items: [
    { to: '/app/explorer', label: 'Analytics Explorer', icon: BarChart3 },
    { to: '/app/dashboards', label: 'Dashboard Builder', icon: LayoutDashboard },
    { to: '/app/insights', label: 'Automated Insights', icon: Lightbulb },
    { to: '/app/anomalies', label: 'Anomaly Detection', icon: Activity },
    { to: '/app/forecasting', label: 'Predictive Analytics', icon: TrendingUp },
  ] },
  { section: 'AI Intelligence', items: [
    { to: '/app/ai', label: 'AI Data Analyst', icon: Bot },
    { to: '/app/executive-summary', label: 'Executive Summary', icon: Sparkles },
  ] },
  { section: 'Reporting', items: [
    { to: '/app/reports', label: 'Reports', icon: FileText },
    { to: '/app/exports', label: 'Export History', icon: FileClock },
  ] },
  { section: 'System', items: [
    { to: '/app/settings', label: 'Settings', icon: Settings },
    { to: '/app/admin', label: 'Administration', icon: Shield, admin: true },
  ] },
]

function ThemeToggle() {
  const { pref, setPref } = useTheme()
  const next = pref === 'light' ? 'dark' : pref === 'dark' ? 'system' : 'light'
  const Icon = pref === 'light' ? Sun : pref === 'dark' ? Moon : Monitor
  return (
    <button className="btn-ghost p-2" onClick={() => setPref(next)} title={`Theme: ${pref} (click for ${next})`} aria-label={`Theme: ${pref}`}>
      <Icon className="h-4 w-4" />
    </button>
  )
}

function WorkspaceSwitcher() {
  const { workspaces, current, select } = useWorkspace()
  const navigate = useNavigate()
  if (!workspaces.length) {
    return <button className="btn-secondary py-1.5 text-xs" onClick={() => navigate('/app/workspaces')}>Create a workspace</button>
  }
  return (
    <label className="relative flex items-center gap-2 min-w-0">
      <FolderKanban className="h-4 w-4 text-muted shrink-0" aria-hidden />
      <select aria-label="Active workspace" className="input py-1.5 pr-8 max-w-[280px] appearance-none" value={current?.id ?? ''} onChange={(e) => select(e.target.value)}>
        {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
      </select>
      <ChevronDown className="h-3.5 w-3.5 absolute right-2.5 text-muted pointer-events-none" aria-hidden />
    </label>
  )
}

export function AppLayout() {
  const { user, logout } = useAuth()
  const { current } = useWorkspace()
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('iq-sidebar') === '1')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [menu, setMenu] = useState(false)
  const loc = useLocation()
  const navigate = useNavigate()

  useEffect(() => { setMobileOpen(false); setMenu(false) }, [loc.pathname])
  useEffect(() => { try { localStorage.setItem('iq-sidebar', collapsed ? '1' : '0') } catch { /* ignore */ } }, [collapsed])

  const sidebar = (mobile: boolean) => (
    <nav className="flex flex-col h-full" aria-label="Main">
      <div className={clsx('flex items-center h-16 px-5 border-b border-white/10', collapsed && !mobile ? 'justify-center' : 'justify-between')}>
        <Link to="/app" className="flex items-center gap-2 text-white"><Logo compact={collapsed && !mobile} /></Link>
        {mobile && <button className="text-white/70 hover:text-white" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X className="h-5 w-5" /></button>}
      </div>
      <div className="flex-1 overflow-y-auto py-3 [scrollbar-color:rgba(255,255,255,.2)_transparent]">
        {NAV.map((g) => (
          <div key={g.section} className="mb-3">
            {(!collapsed || mobile) && <div className="px-5 pt-2 pb-1.5 text-[10.5px] font-semibold tracking-[0.14em] uppercase text-[#A9C4B8]">{g.section}</div>}
            {g.items.filter((i) => !('admin' in i && i.admin) || user?.role === 'super_admin').map((i) => (
              <NavLink key={i.to} to={i.to} end={'end' in i ? i.end : false} title={i.label}
                className={({ isActive }) => clsx('mx-2 flex items-center gap-3 rounded-[3px] px-3 py-[7px] text-[13.5px] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-white/70',
                  collapsed && !mobile && 'justify-center',
                  isActive ? 'bg-[#E7EEE9] text-rail font-semibold' : 'text-white/75 hover:text-white hover:bg-white/[0.07]')}>
                <i.icon className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden />
                {(!collapsed || mobile) && <span className="truncate">{i.label}</span>}
              </NavLink>
            ))}
          </div>
        ))}
      </div>
      {!mobile && (
        <button className="flex items-center justify-center gap-2 h-11 border-t border-white/10 text-white/70 hover:text-white text-xs" onClick={() => setCollapsed(!collapsed)}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? <ChevronsRight className="h-4 w-4" /> : <><ChevronsLeft className="h-4 w-4" /> Collapse</>}
        </button>
      )}
    </nav>
  )

  return (
    <div className="flex h-full">
      <aside className={clsx('hidden lg:flex flex-col shrink-0 bg-rail border-r border-black/20 transition-[width] duration-200', collapsed ? 'w-[72px]' : 'w-[232px]')}>
        {sidebar(false)}
      </aside>
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-40">
          <div className="absolute inset-0 bg-black/50" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-rail shadow-pop animate-fadein">{sidebar(true)}</aside>
        </div>
      )}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 shrink-0 bg-page border-b border-line flex items-center gap-3 px-4 sm:px-8 sticky top-0 z-30">
          <button className="lg:hidden btn-ghost p-2 -ml-2" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <WorkspaceSwitcher />
          {current && <span className="hidden md:inline chip bg-surface2 text-muted">{current.my_role.replace('_', ' ')}</span>}
          <div className="flex-1" />
          <Link to="/app/ai" className="hidden sm:inline-flex btn-secondary py-1.5"><Bot className="h-4 w-4" strokeWidth={1.75} /> Ask AI</Link>
          <ThemeToggle />
          <div className="relative">
            <button className="flex items-center gap-2 rounded-[3px] pl-1 pr-2 py-1 hover:bg-fg/[0.06] focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500" onClick={() => setMenu(!menu)} aria-haspopup="menu" aria-expanded={menu}>
              {/* Accessible name = visible name + "account menu" (WCAG 2.5.3 label in name). */}
              <span aria-hidden="true" className="h-8 w-8 rounded-[3px] bg-rail text-white grid place-items-center text-sm font-semibold">{user?.full_name?.[0]?.toUpperCase()}</span>
              <span className="hidden md:block text-sm font-medium max-w-[140px] truncate">{user?.full_name}</span>
              <span className="sr-only">account menu</span>
            </button>
            {menu && (
              <div className="absolute right-0 mt-2 w-56 card shadow-pop py-1 animate-fadein" role="menu">
                <div className="px-3 py-2 border-b border-line">
                  <div className="text-sm font-medium truncate">{user?.full_name}</div>
                  <div className="text-xs text-muted truncate">{user?.email}</div>
                </div>
                <Link to="/app/profile" className="flex items-center gap-2 px-3 py-2 text-sm hover:bg-surface2" role="menuitem"><UserIcon className="h-4 w-4" /> Profile</Link>
                <Link to="/app/settings" className="flex items-center gap-2 px-3 py-2 text-sm hover:bg-surface2" role="menuitem"><Settings className="h-4 w-4" /> Settings</Link>
                <button className="w-full flex items-center gap-2 px-3 py-2 text-sm hover:bg-surface2 text-red-600" role="menuitem"
                  onClick={async () => { await logout(); navigate('/login') }}><LogOut className="h-4 w-4" /> Sign out</button>
              </div>
            )}
          </div>
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="max-w-[1500px] mx-auto px-4 sm:px-8 py-7 animate-fadein" key={loc.pathname}>
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
