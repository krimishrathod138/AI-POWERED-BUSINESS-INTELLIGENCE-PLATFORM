import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, CalendarDays, Hash, KeyRound, ScanSearch, ToggleLeft, Type } from 'lucide-react'
import { useEffect, useMemo } from 'react'
import { useSearchParams } from 'react-router-dom'
import { EChart } from '../charts/EChart'
import { base } from '../charts/options'
import { chrome, series } from '../charts/palette'
import { DatasetPicker } from '../components/DatasetPicker'
import { Badge, Card, EmptyState, ErrorState, KpiCard, PageHeader, Spinner } from '../components/ui'
import { useTheme } from '../context/ThemeContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { pickDefault, useDatasets } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import { fmtCompact, fmtNumber } from '../utils/format'

const ICON: Record<string, any> = { numeric: Hash, categorical: Type, text: Type, date: CalendarDays, identifier: KeyRound, boolean: ToggleLeft }

function MiniHist({ counts, edges }: { counts: number[]; edges: number[] }) {
  const { dark } = useTheme()
  const opt = useMemo(() => ({
    ...base(dark), grid: { left: 2, right: 2, top: 4, bottom: 2, containLabel: false },
    tooltip: { ...base(dark).tooltip, trigger: 'axis' },
    xAxis: { type: 'category', show: false, data: counts.map((_, i) => `${fmtCompact(edges[i])} – ${fmtCompact(edges[i + 1])}`) },
    yAxis: { type: 'value', show: false },
    series: [{ type: 'bar', data: counts, barCategoryGap: '8%', itemStyle: { color: series(dark)[0], borderRadius: [2, 2, 0, 0] } }],
  }), [counts, edges, dark])
  return <EChart option={opt} height={70} ariaLabel="Distribution histogram" />
}

function TopValues({ values, total }: { values: { value: string; count: number }[]; total: number }) {
  const { dark } = useTheme()
  const max = Math.max(...values.map((v) => v.count), 1)
  return (
    <ul className="space-y-1">
      {values.slice(0, 5).map((v) => (
        <li key={v.value} className="text-xs">
          <div className="flex justify-between gap-2"><span className="truncate">{v.value}</span><span className="text-muted num">{fmtNumber(v.count)} · {((100 * v.count) / total).toFixed(1)}%</span></div>
          <div className="h-1 rounded bg-surface2 mt-0.5"><div className="h-1 rounded" style={{ width: `${(100 * v.count) / max}%`, background: series(dark)[0] }} /></div>
        </li>
      ))}
    </ul>
  )
}

export default function Profiling() {
  const { wsId } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const datasets = useDatasets()
  const dsId = params.get('ds') || pickDefault(datasets.data)
  const { dark } = useTheme()
  useEffect(() => { if (!params.get('ds') && dsId) setParams({ ds: dsId }, { replace: true }) }, [dsId, params, setParams])
  const prof = useQuery({ queryKey: ['profile', wsId, dsId, datasets.data?.find((d) => d.id === dsId)?.current_version_id], enabled: !!dsId,
    queryFn: async () => (await api.get(`/workspaces/${wsId}/datasets/${dsId}/profile`)).data })
  const p = prof.data
  const typeOpt = useMemo(() => {
    if (!p) return null
    const entries = Object.entries(p.type_summary as Record<string, number>).filter(([, v]) => v > 0)
    return { ...base(dark), tooltip: { ...base(dark).tooltip, trigger: 'item' }, legend: { ...base(dark).legend, bottom: 0, top: undefined },
      series: [{ type: 'pie', radius: ['50%', '75%'], center: ['50%', '45%'], data: entries.map(([k, v], i) => ({ name: k, value: v, itemStyle: { color: series(dark)[i] } })),
        label: { color: chrome(dark).muted, formatter: '{b}: {c}' }, itemStyle: { borderColor: chrome(dark).surface, borderWidth: 2 } }] }
  }, [p, dark])

  return (
    <div>
      <PageHeader icon={<ScanSearch className="h-5 w-5" />} title="Data profiling" subtitle="Structure, completeness, distributions and quality warnings for a dataset version."
        actions={<DatasetPicker value={dsId} onChange={(id) => setParams({ ds: id })} />} />
      {!dsId ? <Card><EmptyState title="No dataset selected" text="Upload a dataset to see its profile." /></Card>
        : prof.isLoading ? <Spinner /> : prof.isError ? <ErrorState message={errorMessage(prof.error)} /> : p && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
              <KpiCard label="Rows" value={fmtNumber(p.row_count)} />
              <KpiCard label="Columns" value={fmtNumber(p.column_count)} />
              <KpiCard label="Missing cells" value={fmtNumber(p.missing_cells)} hint={`${p.missing_pct}% of all cells`} />
              <KpiCard label="Duplicate rows" value={fmtNumber(p.duplicate_rows)} />
              <KpiCard label="Quality score" value={`${p.quality_score}%`} hint="Weighted 60% completeness · 25% uniqueness · 15% validity" />
            </div>
            <div className="grid lg:grid-cols-3 gap-4">
              <Card title="Column types">{typeOpt && <EChart option={typeOpt} height={220} ariaLabel="Column types" />}</Card>
              <Card title={`Quality warnings (${p.warnings.length})`} className="lg:col-span-2">
                {p.warnings.length === 0 ? <p className="text-sm text-muted">No issues detected.</p> : (
                  <ul className="space-y-2 max-h-60 overflow-y-auto">
                    {p.warnings.map((w: any, i: number) => (
                      <li key={i} className="flex items-start gap-2 text-sm"><AlertTriangle className="h-4 w-4 text-amber-500 mt-0.5 shrink-0" />
                        <span><Badge tone="amber">{w.type}</Badge> {w.column && <b>{w.column}</b>} {w.message}</span></li>
                    ))}
                  </ul>
                )}
                <div className="mt-4 text-xs text-muted">Detected business roles: {Object.entries(p.roles).map(([r, c]) => <Badge key={r} tone="green">{r} → {String(c)}</Badge>)}</div>
              </Card>
            </div>
            <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
              {p.columns.map((c: any) => {
                const I = ICON[c.semantic_type] ?? Type
                return (
                  <div key={c.name} className="card p-4" data-testid="column-profile">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0"><div className="font-medium truncate flex items-center gap-1.5"><I className="h-4 w-4 text-muted shrink-0" />{c.name}</div>
                        <div className="text-xs text-muted">{c.dtype}{c.business_role && <> · role <b>{c.business_role}</b></>}</div></div>
                      <Badge tone={c.semantic_type === 'numeric' ? 'accent' : c.semantic_type === 'date' ? 'cyan' : c.semantic_type === 'identifier' ? 'gray' : 'gray'}>{c.semantic_type}</Badge>
                    </div>
                    <div className="grid grid-cols-3 gap-2 my-3 text-xs">
                      <div><div className="text-muted">Missing</div><div className="font-medium num">{fmtNumber(c.null_count)} <span className="text-muted">({c.null_pct}%)</span></div></div>
                      <div><div className="text-muted">Unique</div><div className="font-medium num">{fmtNumber(c.unique_count)}</div></div>
                      {c.semantic_type === 'numeric' && <div><div className="text-muted">Outliers</div><div className="font-medium num">{fmtNumber(c.stats.outliers_iqr)}</div></div>}
                      {c.semantic_type === 'date' && <div><div className="text-muted">Span</div><div className="font-medium num">{fmtNumber(c.stats.span_days)} d</div></div>}
                    </div>
                    {c.semantic_type === 'numeric' && c.stats.histogram && (
                      <>
                        <MiniHist counts={c.stats.histogram.counts} edges={c.stats.histogram.edges} />
                        <div className="grid grid-cols-4 gap-1 text-[11px] mt-2 num">
                          {(['min', 'median', 'mean', 'max'] as const).map((k) => <div key={k}><div className="text-muted">{k}</div><div>{fmtCompact(c.stats[k])}</div></div>)}
                        </div>
                      </>
                    )}
                    {c.semantic_type === 'date' && <div className="text-xs">From <b>{c.stats.min?.slice(0, 10)}</b> to <b>{c.stats.max?.slice(0, 10)}</b></div>}
                    {c.stats.top_values && <TopValues values={c.stats.top_values} total={p.row_count} />}
                  </div>
                )
              })}
            </div>
          </div>
        )}
    </div>
  )
}
