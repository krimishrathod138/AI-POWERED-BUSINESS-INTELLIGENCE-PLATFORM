import { useQuery } from '@tanstack/react-query'
import { AlertOctagon, AlertTriangle, CheckCircle2, Info, Lightbulb, RefreshCw, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton } from '../components/ui'
import { useWorkspace } from '../context/WorkspaceContext'
import { api, errorMessage } from '../services/api'
import type { Insight } from '../types'
import { fmtCell, titleCase } from '../utils/format'

const SEV = {
  critical: { icon: AlertOctagon, tone: 'red', label: 'Critical' },
  warning: { icon: AlertTriangle, tone: 'amber', label: 'Warning' },
  positive: { icon: CheckCircle2, tone: 'green', label: 'Positive' },
  info: { icon: Info, tone: 'gray', label: 'Info' },
} as const

export function InsightCard({ i }: { i: Insight }) {
  const s = SEV[i.severity] ?? SEV.info
  const Icon = s.icon
  return (
    <div className="card p-4" data-testid="insight-card">
      <div className="flex items-start gap-3">
        <Icon className={`h-5 w-5 shrink-0 mt-0.5 ${{ red: 'text-red-600', amber: 'text-amber-600', green: 'text-emerald-600', gray: 'text-muted' }[s.tone]}`} aria-hidden />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5 mb-1">
            <Badge tone={s.tone}>{s.label}</Badge>
            <Badge>{titleCase(i.category)}</Badge>
            {i.dataset && <span className="text-xs text-muted">{i.dataset.name}</span>}
          </div>
          <h3 className="font-semibold">{i.title}</h3>
          <p className="text-sm text-muted mt-1">{i.explanation}</p>
          {Object.keys(i.metrics ?? {}).length > 0 && (
            <dl className="mt-3 grid grid-cols-2 sm:grid-cols-3 gap-2">
              {Object.entries(i.metrics).slice(0, 6).map(([k, v]) => (
                <div key={k} className="rounded-md bg-surface2 px-2 py-1.5"><dt className="text-[11px] text-muted truncate">{titleCase(k)}</dt><dd className="text-sm font-medium num truncate">{fmtCell(v)}</dd></div>
              ))}
            </dl>
          )}
          {i.suggested_investigation && <p className="text-xs mt-3 flex gap-1.5"><Search className="h-3.5 w-3.5 shrink-0 mt-0.5 text-indigo-500" /><span><span className="font-medium">Investigate:</span> {i.suggested_investigation}</span></p>}
        </div>
      </div>
    </div>
  )
}

export default function Insights() {
  const { wsId } = useWorkspace()
  const [sev, setSev] = useState<string>('all')
  const [cat, setCat] = useState<string>('all')
  const q = useQuery({ queryKey: ['insights', wsId], enabled: !!wsId, queryFn: async () => (await api.get<{ insights: Insight[]; counts: Record<string, number> }>(`/workspaces/${wsId}/insights`)).data })
  const cats = useMemo(() => [...new Set(q.data?.insights.map((i) => i.category) ?? [])], [q.data])
  const items = (q.data?.insights ?? []).filter((i) => (sev === 'all' || i.severity === sev) && (cat === 'all' || i.category === cat))

  return (
    <div>
      <PageHeader icon={<Lightbulb className="h-5 w-5" />} title="Automated insights"
        subtitle="Statistically detected trends, changes, concentration risks and anomalies, computed from your data with rule-based checks."
        actions={<button className="btn-secondary" onClick={() => q.refetch()} disabled={q.isFetching}><RefreshCw className={`h-4 w-4 ${q.isFetching ? 'animate-spin' : ''}`} /> Refresh</button>} />
      {q.isLoading ? <div className="space-y-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-28" />)}</div>
        : q.isError ? <Card><ErrorState message={errorMessage(q.error)} retry={() => q.refetch()} /></Card>
        : !q.data?.insights.length ? <Card><EmptyState title="No insights yet" text="Upload a sales or expense dataset with a date column to generate insights." /></Card>
        : (
          <>
            <div className="flex flex-wrap gap-2 mb-4">
              {(['all', 'critical', 'warning', 'positive', 'info'] as const).map((s) => (
                <button key={s} onClick={() => setSev(s)} aria-pressed={sev === s}
                  className={`chip border ${sev === s ? 'border-indigo-500 bg-indigo-500/10 text-indigo-700 dark:text-indigo-300' : 'border-line text-muted'}`}>
                  {s === 'all' ? 'All' : SEV[s].label} <span className="num">({s === 'all' ? q.data.insights.length : q.data.counts?.[s] ?? 0})</span>
                </button>
              ))}
              <select className="input py-1 w-auto text-sm ml-auto" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="Category">
                <option value="all">All categories</option>{cats.map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}
              </select>
            </div>
            <div className="grid lg:grid-cols-2 gap-4">{items.map((i) => <InsightCard key={i.id} i={i} />)}</div>
            {!items.length && <p className="text-sm text-muted">No insights match these filters.</p>}
            <p className="text-xs text-muted mt-6">Insights describe statistical patterns. They point to where to look, not to proven causes.</p>
          </>
        )}
    </div>
  )
}
