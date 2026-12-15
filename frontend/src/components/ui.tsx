import clsx from 'clsx'
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Inbox, Loader2, Minus, X } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'
import { fmtPct } from '../utils/format'

/** Page title, its basis line, and the page's actions. Titles are set large and plain; no icon tiles. */
export function PageHeader({ title, subtitle, actions, icon: _icon }: { title: string; subtitle?: ReactNode; actions?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between mb-7">
      <div className="min-w-0">
        <h1 className="text-[26px] sm:text-[30px] font-semibold tracking-[-0.02em] leading-tight text-balance">{title}</h1>
        {subtitle && <p className="text-sm text-muted mt-1.5 max-w-[75ch]">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2 shrink-0">{actions}</div>}
    </div>
  )
}

/** A sheet: hairline edge, its title set over a one-pixel ink rule. */
export function Card({ title, subtitle, actions, children, className, bodyClass, section = false, source }: {
  title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string
  /** Unboxed report section: no edge or fill, just the title over an ink rule. */
  section?: boolean
  /** Source line set under the content, as in a printed report. */
  source?: ReactNode
}) {
  if (section) {
    return (
      <section className={clsx('min-w-0', className)}>
        {(title || actions) && (
          <header className="pb-2.5 border-b border-fg flex items-end justify-between gap-3">
            <div className="min-w-0">
              {title && <h2 className="text-[15px] font-semibold truncate">{title}</h2>}
              {subtitle && <p className="text-xs text-muted mt-0.5">{subtitle}</p>}
            </div>
            {actions && <div className="flex items-center gap-1 shrink-0 -mb-1">{actions}</div>}
          </header>
        )}
        <div className={clsx('pt-4', bodyClass)}>{children}</div>
        {source && <p className="mt-3 pt-2 border-t border-line text-[11.5px] text-muted">{source}</p>}
      </section>
    )
  }
  return (
    <section className={clsx('card', className)}>
      {(title || actions) && (
        <header className="mx-5 pt-4 pb-2.5 border-b border-fg/80 flex items-end justify-between gap-3">
          <div className="min-w-0">
            {title && <h2 className="text-[13.5px] font-semibold truncate">{title}</h2>}
            {subtitle && <p className="text-xs text-muted mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex items-center gap-1 shrink-0 -mb-1">{actions}</div>}
        </header>
      )}
      <div className={clsx('p-5', bodyClass)}>{children}</div>
      {source && <p className="mx-5 mb-4 -mt-1 pt-2 border-t border-line text-[11.5px] text-muted">{source}</p>}
    </section>
  )
}

/** Delta: arrow icon + signed value + label – direction never encoded by colour alone. */
export function Delta({ value, label, inverse = false }: { value: number | null | undefined; label?: string; inverse?: boolean }) {
  if (value === null || value === undefined) return <span className="text-xs text-muted">{label ? `${label}: n/a` : 'n/a'}</span>
  const up = value > 0
  const good = inverse ? !up : up
  const Icon = Math.abs(value) < 0.05 ? Minus : up ? ArrowUpRight : ArrowDownRight
  return (
    <span className={clsx('inline-flex items-center gap-0.5 text-xs font-semibold num', Math.abs(value) < 0.05 ? 'text-muted' : good ? 'text-emerald-700 dark:text-emerald-400' : 'text-red-600 dark:text-red-400')}>
      <Icon className="h-3.5 w-3.5" aria-hidden />{fmtPct(value, 1, true)}{label && <span className="text-muted font-normal ml-1">{label}</span>}
    </span>
  )
}

/** A figure in a report strip: ink rule above, tracked caption, the number, then its working. */
export function KpiCard({ label, value, delta, deltaLabel, hint, icon: _icon, inverse, note }: {
  label: string; value: ReactNode; delta?: number | null; deltaLabel?: string; hint?: ReactNode; icon?: ReactNode; inverse?: boolean; note?: ReactNode
}) {
  return (
    <div className="border-t-2 border-fg pt-3 pb-1 flex flex-col gap-1 min-w-0" data-testid="kpi-card">
      <span className="caption truncate">{label}</span>
      <div className="text-[26px] font-semibold tracking-[-0.02em] leading-tight truncate num">{value}{note}</div>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 min-h-[18px]">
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
  return <div className={clsx('animate-pulse rounded-[2px] bg-surface2', className)} />
}

export function EmptyState({ title, text, action, icon }: { title: string; text?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-4">
      <div className="text-muted mb-3" aria-hidden>{icon ?? <Inbox className="h-7 w-7" strokeWidth={1.5} />}</div>
      <h3 className="text-base font-semibold">{title}</h3>
      {text && <p className="text-sm text-muted mt-1.5 max-w-md text-pretty">{text}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="flex flex-col items-center text-center py-10 px-4" role="alert">
      <AlertTriangle className="h-6 w-6 text-red-600 dark:text-red-400 mb-2" aria-hidden />
      <p className="text-sm max-w-md">{message}</p>
      {retry && <button className="btn-secondary mt-4" onClick={retry}>Try again</button>}
    </div>
  )
}

export function Badge({ children, tone = 'gray' }: { children: ReactNode; tone?: 'gray' | 'accent' | 'green' | 'amber' | 'red' | 'cyan' }) {
  const tones = {
    gray: 'bg-ink-100 text-ink-700 dark:bg-ink-800 dark:text-ink-300',
    accent: 'bg-accent-50 text-accent-700 dark:bg-accent-500/15 dark:text-accent-300',
    green: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300',
    amber: 'bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
    red: 'bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300',
    cyan: 'bg-[#E6F2F6] text-[#155E73] dark:bg-[#22AFC6]/15 dark:text-[#8FD3E0]',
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
      <div className="absolute inset-0 bg-ink-950/45" onClick={onClose} />
      <div className={clsx('relative card shadow-pop w-full max-h-[90vh] flex flex-col animate-fadein', wide ? 'sm:max-w-3xl' : 'sm:max-w-lg')}>
        <div className="flex items-center justify-between mx-5 pt-4 pb-3 border-b border-fg">
          <h2 className="text-base font-semibold">{title}</h2>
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
    <div className="flex gap-5 border-b border-line overflow-x-auto" role="tablist">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={value === t.value} onClick={() => onChange(t.value)}
          className={clsx('py-2.5 text-sm border-b-2 -mb-px whitespace-nowrap transition-colors focus:outline-none focus-visible:text-fg focus-visible:border-accent-500',
            value === t.value ? 'border-fg text-fg font-semibold' : 'border-transparent text-muted font-medium hover:text-fg')}>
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

export const severityTone = (s: string) => (s === 'critical' || s === 'high' ? 'red' : s === 'warning' || s === 'medium' ? 'gray' : s === 'positive' ? 'green' : 'gray') as 'red' | 'amber' | 'green' | 'gray'
