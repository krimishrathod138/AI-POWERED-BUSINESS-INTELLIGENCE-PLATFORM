import clsx from 'clsx'
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Inbox, Loader2, Minus, X } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'
import { fmtPct } from '../utils/format'

export function PageHeader({ title, subtitle, actions, icon }: { title: string; subtitle?: ReactNode; actions?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between mb-6">
      <div className="flex items-start gap-3 min-w-0">
        {icon && <div className="mt-0.5 rounded-lg bg-indigo-500/10 p-2 text-indigo-600 dark:text-indigo-300">{icon}</div>}
        <div className="min-w-0">
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight">{title}</h1>
          {subtitle && <p className="text-sm text-muted mt-1">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function Card({ title, subtitle, actions, children, className, bodyClass }: {
  title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string
}) {
  return (
    <section className={clsx('card', className)}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 px-4 pt-4">
          <div className="min-w-0">
            {title && <h2 className="text-sm font-semibold truncate">{title}</h2>}
            {subtitle && <p className="text-xs text-muted mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex items-center gap-1 shrink-0">{actions}</div>}
        </header>
      )}
      <div className={clsx('p-4', bodyClass)}>{children}</div>
    </section>
  )
}

/** Delta chip: arrow icon + signed value + label – direction never encoded by colour alone. */
export function Delta({ value, label, inverse = false }: { value: number | null | undefined; label?: string; inverse?: boolean }) {
  if (value === null || value === undefined) return <span className="text-xs text-muted">{label ? `${label}: n/a` : 'n/a'}</span>
  const up = value > 0
  const good = inverse ? !up : up
  const Icon = Math.abs(value) < 0.05 ? Minus : up ? ArrowUpRight : ArrowDownRight
  return (
    <span className={clsx('inline-flex items-center gap-0.5 text-xs font-medium num', Math.abs(value) < 0.05 ? 'text-muted' : good ? 'text-emerald-700 dark:text-emerald-400' : 'text-red-600 dark:text-red-400')}>
      <Icon className="h-3.5 w-3.5" aria-hidden />{fmtPct(value, 1, true)}{label && <span className="text-muted font-normal ml-1">{label}</span>}
    </span>
  )
}

export function KpiCard({ label, value, delta, deltaLabel, hint, icon, inverse }: {
  label: string; value: ReactNode; delta?: number | null; deltaLabel?: string; hint?: ReactNode; icon?: ReactNode; inverse?: boolean
}) {
  return (
    <div className="card p-4 flex flex-col gap-1 min-w-0" data-testid="kpi-card">
      <div className="flex items-center justify-between text-muted">
        <span className="text-xs font-medium uppercase tracking-wide truncate">{label}</span>
        {icon}
      </div>
      <div className="text-2xl font-semibold tracking-tight truncate">{value}</div>
      <div className="flex flex-wrap items-center gap-2 min-h-[18px]">
        {delta !== undefined && <Delta value={delta} label={deltaLabel} inverse={inverse} />}
        {hint && <span className="text-xs text-muted">{hint}</span>}
      </div>
    </div>
  )
}

export function Spinner({ label = 'Loading…', className }: { label?: string; className?: string }) {
  return (
    <div className={clsx('flex items-center justify-center gap-2 text-sm text-muted py-10', className)} role="status">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden />{label}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx('animate-pulse rounded-lg bg-surface2', className)} />
}

export function EmptyState({ title, text, action, icon }: { title: string; text?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-12 px-4">
      <div className="rounded-full bg-surface2 p-3 text-muted mb-3">{icon ?? <Inbox className="h-6 w-6" />}</div>
      <h3 className="font-semibold">{title}</h3>
      {text && <p className="text-sm text-muted mt-1 max-w-md">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="flex flex-col items-center text-center py-10 px-4" role="alert">
      <AlertTriangle className="h-6 w-6 text-red-500 mb-2" aria-hidden />
      <p className="text-sm">{message}</p>
      {retry && <button className="btn-secondary mt-3" onClick={retry}>Try again</button>}
    </div>
  )
}

export function Badge({ children, tone = 'gray' }: { children: ReactNode; tone?: 'gray' | 'indigo' | 'green' | 'amber' | 'red' | 'cyan' }) {
  const tones = {
    gray: 'bg-ink-100 text-ink-700 dark:bg-ink-800 dark:text-ink-300',
    indigo: 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300',
    green: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300',
    amber: 'bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
    red: 'bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300',
    cyan: 'bg-cyan-50 text-cyan-800 dark:bg-cyan-500/15 dark:text-cyan-300',
  }
  return <span className={clsx('chip', tones[tone])}>{children}</span>
}

export function Modal({ open, onClose, title, children, footer, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return
    const fn = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', fn)
    return () => window.removeEventListener('keydown', fn)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-0 sm:p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-ink-950/50 backdrop-blur-[1px]" onClick={onClose} />
      <div className={clsx('relative card shadow-pop w-full max-h-[90vh] flex flex-col animate-fadein rounded-b-none sm:rounded-xl', wide ? 'sm:max-w-3xl' : 'sm:max-w-lg')}>
        <div className="flex items-center justify-between px-5 py-4 border-b border-line">
          <h2 className="font-semibold">{title}</h2>
          <button className="btn-ghost p-1" onClick={onClose} aria-label="Close"><X className="h-4 w-4" /></button>
        </div>
        <div className="p-5 overflow-y-auto">{children}</div>
        {footer && <div className="px-5 py-3 border-t border-line flex justify-end gap-2">{footer}</div>}
      </div>
    </div>
  )
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { value: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="flex gap-1 border-b border-line overflow-x-auto" role="tablist">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={value === t.value} onClick={() => onChange(t.value)}
          className={clsx('px-3 py-2 text-sm font-medium border-b-2 -mb-px whitespace-nowrap transition-colors',
            value === t.value ? 'border-indigo-600 text-indigo-600 dark:text-indigo-300 dark:border-indigo-400' : 'border-transparent text-muted hover:text-fg')}>
          {t.label}
        </button>
      ))}
    </div>
  )
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="text-xs text-muted mt-1 block">{hint}</span>}
    </label>
  )
}

export const severityTone = (s: string) => (s === 'critical' || s === 'high' ? 'red' : s === 'warning' || s === 'medium' ? 'amber' : s === 'positive' ? 'green' : 'gray') as 'red' | 'amber' | 'green' | 'gray'
