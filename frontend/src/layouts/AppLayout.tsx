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
      <select aria-label="Active workspace" className="input py-1.5 pr-8 max-w-[220px] appearance-none" value={current?.id ?? ''} onChange={(e) => select(e.target.value)}>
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
      <div className={clsx('flex items-center h-16 px-4 border-b border-white/10', collapsed && !mobile ? 'justify-center' : 'justify-between')}>
        <Link to="/app" className="flex items-center gap-2 text-white"><Logo compact={collapsed && !mobile} /></Link>
        {mobile && <button className="text-white/70 hover:text-white" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X className="h-5 w-5" /></button>}
      </div>
      <div className="flex-1 overflow-y-auto py-3">
        {NAV.map((g) => (
          <div key={g.section} className="mb-3">
            {(!collapsed || mobile) && <div className="px-5 pb-1 text-[10px] font-semibold tracking-widest uppercase text-white/60">{g.section}</div>}
            {g.items.filter((i) => !('admin' in i && i.admin) || user?.role === 'super_admin').map((i) => (
              <NavLink key={i.to} to={i.to} end={'end' in i ? i.end : false} title={i.label}
                className={({ isActive }) => clsx('mx-2 flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
                  collapsed && !mobile && 'justify-center',
                  isActive ? 'bg-white/10 text-white font-medium shadow-[inset_2px_0_0_#22d3ee]' : 'text-white/65 hover:text-white hover:bg-white/5')}>
                <i.icon className="h-4 w-4 shrink-0" aria-hidden />
                {(!collapsed || mobile) && <span className="truncate">{i.label}</span>}
              </NavLink>
            ))}
          </div>
        ))}
      </div>
      {!mobile && (
        <button className="flex items-center justify-center gap-2 h-11 border-t border-white/10 text-white/60 hover:text-white text-xs" onClick={() => setCollapsed(!collapsed)}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? <ChevronsRight className="h-4 w-4" /> : <><ChevronsLeft className="h-4 w-4" /> Collapse</>}
        </button>
      )}
    </nav>
  )

  return (
    <div className="flex h-full">
      <aside className={clsx('hidden lg:flex flex-col shrink-0 bg-navy-900 dark:bg-[#0a1020] border-r border-navy-950 transition-[width] duration-200', collapsed ? 'w-[72px]' : 'w-64')}>
        {sidebar(false)}
      </aside>
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-40">
          <div className="absolute inset-0 bg-black/50" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-navy-900 shadow-pop animate-fadein">{sidebar(true)}</aside>
        </div>
      )}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 shrink-0 bg-surface/90 backdrop-blur border-b border-line flex items-center gap-3 px-4 sm:px-6 sticky top-0 z-30">
          <button className="lg:hidden btn-ghost p-2 -ml-2" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <WorkspaceSwitcher />
          {current && <span className="hidden md:inline chip bg-surface2 text-muted capitalize">{current.my_role.replace('_', ' ')}</span>}
          <div className="flex-1" />
          <Link to="/app/ai" className="hidden sm:inline-flex btn-secondary py-1.5"><Bot className="h-4 w-4 text-indigo-500" /> Ask AI</Link>
          <ThemeToggle />
          <div className="relative">
            <button className="flex items-center gap-2 rounded-full pl-1 pr-2 py-1 hover:bg-surface2" onClick={() => setMenu(!menu)} aria-haspopup="menu" aria-expanded={menu}>
              {/* Accessible name = visible name + "account menu" (WCAG 2.5.3 label in name). */}
              <span aria-hidden="true" className="h-8 w-8 rounded-full bg-indigo-600 text-white grid place-items-center text-sm font-semibold">{user?.full_name?.[0]?.toUpperCase()}</span>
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
          <div className="max-w-[1500px] mx-auto px-4 sm:px-6 py-6 animate-fadein" key={loc.pathname}>
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
