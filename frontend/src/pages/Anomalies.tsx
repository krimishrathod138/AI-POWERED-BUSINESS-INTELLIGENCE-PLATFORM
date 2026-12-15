import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, ShieldAlert } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { EChart } from '../charts/EChart'
import { base } from '../charts/options'
import { chrome, series, STATUS } from '../charts/palette'
import { DatasetPicker } from '../components/DatasetPicker'
import { measureColumns } from '../components/QueryBuilder'
import { DataTable } from '../components/DataTable'
import { Badge, Card, EmptyState, ErrorState, KpiCard, PageHeader, Spinner, severityTone } from '../components/ui'
import { useTheme } from '../context/ThemeContext'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { pickDefault, useDataset, useDatasets } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import { fmtCompact, fmtDate, fmtNumber, fmtPct } from '../utils/format'

interface Anom { row: number; score: number; severity: 'high' | 'medium' | 'low'; max_abs_z: number; explanation: string; record: Record<string, any> }
interface Result {
  id: string; dataset_id: string; total_records: number; anomaly_count: number; created_at: string; params: { features: string[]; contamination: number }
  summary: { features: string[]; severity_counts: Record<string, number>; returned: number; note: string
    scatter: { x: string; y: string; normal: number[][]; anomalies: number[][] }
    timeseries: { value_column?: string; series: { period: string; value: number; baseline?: number }[]; anomalies: { period: string; value: number; baseline: number; z: number; direction: string; severity: string; explanation: string }[]; message?: string } }
  anomalies: Anom[]
}

export default function Anomalies() {
  const { wsId, can } = useWorkspace()
  const { dark } = useTheme()
  const toast = useToast()
  const qc = useQueryClient()
  const [params, setParams] = useSearchParams()
  const datasets = useDatasets()
  const dsId = params.get('ds') || pickDefault(datasets.data, 'sales')
  const ds = useDataset(dsId)
  const nums = measureColumns(ds.data?.columns ?? [])
  const [features, setFeatures] = useState<string[]>([])
  const [contam, setContam] = useState(0.01)
  const [sev, setSev] = useState('all')
  const [resultId, setResultId] = useState<string | null>(null)
  useEffect(() => { setFeatures([]); setResultId(null) }, [dsId])

  const history = useQuery({ queryKey: ['anomalies', wsId], enabled: !!wsId, queryFn: async () => (await api.get<Result[]>(`/workspaces/${wsId}/anomalies`)).data })
  const latestForDs = history.data?.find((r) => r.dataset_id === dsId)?.id ?? null
  const activeId = resultId ?? latestForDs
  const result = useQuery({ queryKey: ['anomaly', wsId, activeId], enabled: !!activeId, queryFn: async () => (await api.get<Result>(`/workspaces/${wsId}/anomalies/${activeId}`)).data })
  const run = useMutation({
    mutationFn: async () => (await api.post<Result>(`/workspaces/${wsId}/anomalies`, { dataset_id: dsId, features: features.length ? features : null, contamination: contam })).data,
    onSuccess: (r) => { qc.setQueryData(['anomaly', wsId, r.id], r); setResultId(r.id); qc.invalidateQueries({ queryKey: ['anomalies', wsId] }); toast('success', `Flagged ${r.anomaly_count} of ${r.total_records.toLocaleString()} records for review`) },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const r = result.data

  const scatterOpt = useMemo(() => {
    if (!r?.summary.scatter) return null
    const s = r.summary.scatter
    const c = chrome(dark)
    const b = base(dark)
    // Business measures are heavy-tailed: use log axes when all values are positive so normal records stay visible.
    const all = [...s.normal, ...s.anomalies]
    const logX = all.every((p) => p[0] > 0)
    const logY = all.every((p) => p[1] > 0)
    const ax = (name: string, log: boolean, x: boolean) => ({
      type: log ? 'log' : 'value', name: log ? `${name} (log scale)` : name, nameLocation: 'middle', nameGap: x ? 26 : 44,
      nameTextStyle: { color: c.muted }, axisLabel: { color: c.muted, formatter: fmtCompact }, splitLine: { lineStyle: { color: c.grid } }, scale: true,
    })
    return {
      ...b, tooltip: { ...b.tooltip, trigger: 'item', formatter: (p: any) => `${p.seriesName}<br/>${s.x}: ${fmtNumber(p.value[0], 2)}<br/>${s.y}: ${fmtNumber(p.value[1], 2)}` },
      legend: { ...b.legend, data: ['Normal (sample)', 'Flagged'] }, grid: { ...b.grid, top: 36, bottom: 28, left: 24 },
      xAxis: ax(s.x, logX, true),
      yAxis: ax(s.y, logY, false),
      series: [
        { name: 'Normal (sample)', type: 'scatter', symbolSize: 5, data: s.normal, itemStyle: { color: series(dark)[0], opacity: 0.35 }, large: true },
        { name: 'Flagged', type: 'scatter', symbol: 'diamond', symbolSize: 10, data: s.anomalies, itemStyle: { color: STATUS.critical, borderColor: c.surface, borderWidth: 2 } },
      ],
    }
  }, [r, dark])

  const tsOpt = useMemo(() => {
    const t = r?.summary.timeseries
    if (!t?.series?.length) return null
    const c = chrome(dark)
    const b = base(dark)
    const pal = series(dark)
    const flagged = new Map(t.anomalies.map((a) => [a.period, a]))
    return {
      ...b, tooltip: { ...b.tooltip, trigger: 'axis' }, legend: { ...b.legend, data: ['Actual', 'Rolling baseline', 'Unusual period'] }, grid: { ...b.grid, top: 36 },
      xAxis: { type: 'category', data: t.series.map((p) => p.period.slice(0, 10)), axisLabel: { color: c.muted }, axisLine: { lineStyle: { color: c.axis } } },
      yAxis: { type: 'value', axisLabel: { color: c.muted, formatter: fmtCompact }, splitLine: { lineStyle: { color: c.grid } } },
      series: [
        { name: 'Actual', type: 'line', data: t.series.map((p) => p.value), showSymbol: false, lineStyle: { width: 2 }, itemStyle: { color: pal[0] } },
        { name: 'Rolling baseline', type: 'line', data: t.series.map((p) => p.baseline ?? null), showSymbol: false, lineStyle: { width: 2, type: 'dashed' }, itemStyle: { color: c.muted } },
        { name: 'Unusual period', type: 'scatter', symbolSize: 11, data: t.series.map((p) => (flagged.has(p.period) ? p.value : null)),
          itemStyle: { color: STATUS.critical, borderColor: c.surface, borderWidth: 2 } },
      ],
    }
  }, [r, dark])

  const rows = (r?.anomalies ?? []).filter((a) => sev === 'all' || a.severity === sev)
  const recCols = r?.anomalies[0] ? Object.keys(r.anomalies[0].record) : []

  return (
    <div>
      <PageHeader icon={<ShieldAlert className="h-5 w-5" />} title="Anomaly detection"
        subtitle="Isolation Forest with robust z-score explanations. Flagged records are unusual, not necessarily wrong or fraudulent."
        actions={<DatasetPicker value={dsId} onChange={(id) => setParams({ ds: id })} />} />
      {!dsId ? <Card><EmptyState title="No dataset" text="Upload a dataset first." /></Card> : (
        <>
          {can('analyst') && (
            <Card className="mb-4" title="Run detection">
              <div className="flex flex-wrap items-end gap-4">
                <div>
                  <span className="label">Features (default: detected revenue / expense amount, quantity, cost)</span>
                  <div className="flex flex-wrap gap-1.5 max-w-2xl">
                    {nums.map((c) => (
                      <button key={c.name} type="button" aria-pressed={features.includes(c.name)} onClick={() => setFeatures(features.includes(c.name) ? features.filter((f) => f !== c.name) : [...features, c.name].slice(0, 8))}
                        className={`chip border ${features.includes(c.name) ? 'border-indigo-500 bg-indigo-500/10 text-indigo-700 dark:text-indigo-300' : 'border-line text-muted'}`}>{c.name}</button>
                    ))}
                  </div>
                </div>
                <label><span className="label">Expected share of anomalies</span>
                  <select className="input py-1.5 w-36" value={contam} onChange={(e) => setContam(Number(e.target.value))}>
                    {[0.005, 0.01, 0.02, 0.05, 0.1].map((v) => <option key={v} value={v}>{fmtPct(v * 100, 1)}</option>)}
                  </select></label>
                <button className="btn-primary" onClick={() => run.mutate()} disabled={run.isPending}><Play className="h-4 w-4" /> {run.isPending ? 'Analysing…' : 'Detect anomalies'}</button>
              </div>
            </Card>
          )}
          {result.isLoading || run.isPending ? <Spinner label="Analysing records…" /> : result.isError ? <Card><ErrorState message={errorMessage(result.error)} /></Card>
            : !r ? <Card><EmptyState title="No results yet" text={can('analyst') ? 'Run detection to find unusual records.' : 'An analyst has not run detection on this dataset yet.'} /></Card>
            : (
              <div className="space-y-4">
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                  <KpiCard label="Records analysed" value={fmtNumber(r.total_records)} hint={`run ${fmtDate(r.created_at, true)}`} />
                  <KpiCard label="Flagged for review" value={fmtNumber(r.anomaly_count)} hint={`${fmtPct((r.anomaly_count / r.total_records) * 100, 2)} of records`} />
                  <KpiCard label="High severity" value={fmtNumber(r.summary.severity_counts.high ?? 0)} hint={`${r.summary.severity_counts.medium ?? 0} medium · ${r.summary.severity_counts.low ?? 0} low`} />
                  <KpiCard label="Features" value={<span className="text-base">{r.summary.features.join(', ')}</span>} />
                </div>
                <p className="text-xs rounded-md bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300 p-3">{r.summary.note}</p>
                <div className="grid lg:grid-cols-2 gap-4">
                  {scatterOpt && <Card title="Record distribution" subtitle="Normal records are sampled; every flagged record is shown"><EChart option={scatterOpt} height={320} ariaLabel="Anomaly scatter" /></Card>}
                  <Card title="Unusual periods" subtitle={r.summary.timeseries.value_column ? `${r.summary.timeseries.value_column} vs rolling median baseline` : undefined}>
                    {tsOpt ? <EChart option={tsOpt} height={320} ariaLabel="Time-series anomalies" /> : <p className="text-sm text-muted py-10 text-center">{r.summary.timeseries.message ?? 'No date column available for time-series detection.'}</p>}
                    {r.summary.timeseries.anomalies.length > 0 && (
                      <ul className="mt-2 text-xs space-y-1">{r.summary.timeseries.anomalies.slice(0, 5).map((a) => (
                        <li key={a.period} className="flex gap-2"><Badge tone={severityTone(a.severity)}>{a.direction}</Badge><span>{a.period}: {a.explanation}</span></li>
                      ))}</ul>
                    )}
                  </Card>
                </div>
                <Card title="Flagged records" subtitle={`Top ${r.summary.returned} by anomaly score. Severity is relative within this set: top 10% high, next 30% medium, rest low.`}
                  actions={<select className="input py-1 text-xs w-auto" value={sev} onChange={(e) => setSev(e.target.value)} aria-label="Severity filter">
                    <option value="all">All severities</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select>}>
                  <DataTable columns={['severity', 'score', ...recCols, 'explanation']} maxHeight={480} dense
                    rows={rows.map((a) => ({ severity: a.severity, score: a.score, ...a.record, explanation: a.explanation }))}
                    render={{ severity: (v: string) => <Badge tone={severityTone(v)}>{v}</Badge>, explanation: (v: string) => <span className="text-xs text-muted whitespace-normal block min-w-[260px]">{v}</span> }} />
                </Card>
              </div>
            )}
        </>
      )}
    </div>
  )
}
