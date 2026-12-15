import { useMutation, useQuery } from '@tanstack/react-query'
import { BarChart3, Code2, Loader2, Play, Undo2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { EChart } from '../charts/EChart'
import { base } from '../charts/options'
import { chrome } from '../charts/palette'
import { ChartView } from '../components/ChartView'
import { DatasetPicker } from '../components/DatasetPicker'
import { defaultSpec, measureAlias, QueryBuilder } from '../components/QueryBuilder'
import { Badge, Card, EmptyState, ErrorState, PageHeader, Spinner, Tabs } from '../components/ui'
import { useTheme } from '../context/ThemeContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { pickDefault, useDataset, useDatasets } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import type { ChartType, QueryResult, QuerySpec } from '../types'
import { fmtNumber } from '../utils/format'

function StatsPanel({ dsId }: { dsId: string }) {
  const { wsId } = useWorkspace()
  const ds = useDataset(dsId)
  const nums = useMemo(() => ds.data?.columns?.filter((c) => c.semantic_type === 'numeric') ?? [], [ds.data])
  const [col, setCol] = useState('')
  useEffect(() => { if (!col && nums[0]) setCol(nums[0].name) }, [nums, col])
  const stats = useQuery({ queryKey: ['stats', dsId, col], enabled: !!col, queryFn: async () => (await api.get(`/workspaces/${wsId}/analytics/datasets/${dsId}/stats`, { params: { column: col } })).data })
  const s = stats.data
  return (
    <div>
      <select className="input w-auto mb-4" value={col} onChange={(e) => setCol(e.target.value)} aria-label="Column">{nums.map((c) => <option key={c.name}>{c.name}</option>)}</select>
      {stats.isLoading ? <Spinner /> : s && (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
          {[['Count', s.count], ['Sum', s.sum], ['Average', s.mean], ['Median', s.median], ['Min', s.min], ['Max', s.max], ['Std deviation', s.std], ['Variance', s.variance], ['Skew', s.skew], ['Missing', s.missing],
            ...Object.entries(s.percentiles).map(([k, v]) => [k.toUpperCase(), v])].map(([k, v]) => (
            <div key={k as string} className="rounded-lg bg-surface2 px-3 py-2"><div className="text-xs text-muted">{k as string}</div><div className="font-semibold num truncate">{fmtNumber(v, Math.abs(Number(v)) < 100 ? 3 : 2)}</div></div>
          ))}
        </div>
      )}
    </div>
  )
}

function CorrelationPanel({ dsId }: { dsId: string }) {
  const { wsId } = useWorkspace()
  const { dark } = useTheme()
  const corr = useQuery({ queryKey: ['corr', dsId], queryFn: async () => (await api.get(`/workspaces/${wsId}/analytics/datasets/${dsId}/correlation`)).data })
  const opt = useMemo(() => {
    const c = corr.data
    if (!c?.columns?.length) return null
    const data: any[] = []
    c.matrix.forEach((row: number[], i: number) => row.forEach((v, j) => data.push([j, i, v])))
    return {
      ...base(dark), tooltip: { ...base(dark).tooltip, trigger: 'item', formatter: (p: any) => `${c.columns[p.value[1]]} × ${c.columns[p.value[0]]}<br/>r = ${p.value[2]?.toFixed(3)}` },
      grid: { left: 8, right: 8, top: 8, bottom: 56, containLabel: true },
      xAxis: { type: 'category', data: c.columns, axisLabel: { color: chrome(dark).muted, rotate: 30, fontSize: 10 } },
      yAxis: { type: 'category', data: c.columns, axisLabel: { color: chrome(dark).muted, fontSize: 10 } },
      visualMap: { min: -1, max: 1, calculable: true, orient: 'horizontal', left: 'center', bottom: 0, textStyle: { color: chrome(dark).muted },
        inRange: { color: dark ? ['#eb6263', '#383838', '#338ced'] : ['#dc3c3d', '#efefef', '#257de0'] } },
      series: [{ type: 'heatmap', data, label: { show: c.columns.length <= 8, formatter: (p: any) => p.value[2]?.toFixed(2), color: chrome(dark).text, fontSize: 10 },
        itemStyle: { borderColor: chrome(dark).surface, borderWidth: 2 } }],
    }
  }, [corr.data, dark])
  if (corr.isLoading) return <Spinner />
  if (!opt) return <p className="text-sm text-muted">At least two numeric columns are needed.</p>
  return (
    <div className="grid lg:grid-cols-3 gap-4">
      <div className="lg:col-span-2"><EChart option={opt} height={420} ariaLabel="Correlation matrix" /></div>
      <div>
        <h3 className="text-sm font-semibold mb-2">Strongest pairs (Pearson r)</h3>
        <ul className="text-sm space-y-1">{corr.data.pairs.slice(0, 10).map((p: any) => (
          <li key={p.a + p.b} className="flex justify-between gap-2"><span className="truncate">{p.a} × {p.b}</span><span className="num font-medium">{p.r.toFixed(3)}</span></li>
        ))}</ul>
        <p className="text-xs text-muted mt-3">Correlation measures linear association only and does not imply causation.</p>
      </div>
    </div>
  )
}

export default function Explorer() {
  const { wsId } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const datasets = useDatasets()
  const dsId = params.get('ds') || pickDefault(datasets.data, 'sales')
  const ds = useDataset(dsId)
  const [spec, setSpec] = useState<QuerySpec>({})
  const [chart, setChart] = useState<ChartType>('bar')
  const [tab, setTab] = useState<'query' | 'stats' | 'corr'>('query')
  const [drill, setDrill] = useState<{ spec: QuerySpec; label: string }[]>([])
  const [drillDim, setDrillDim] = useState('')
  const [showSql, setShowSql] = useState(false)

  useEffect(() => {
    if (ds.data?.columns) { const d = defaultSpec(ds.data.columns, ds.data.metric_config); setSpec(d.spec); setChart(d.chart); setDrill([]) }
  }, [ds.data?.id, ds.data?.columns, ds.data?.metric_config])

  const run = useMutation({ mutationFn: async (s: QuerySpec) => (await api.post<QueryResult>(`/workspaces/${wsId}/analytics/query`, { dataset_id: dsId, ...s })).data })
  useEffect(() => { if (dsId && spec.measures?.length) run.mutate(spec) }, [spec, dsId]) // eslint-disable-line react-hooks/exhaustive-deps

  const measures = (spec.measures ?? []).map(measureAlias)
  const dimCols = ds.data?.columns?.filter((c) => ['categorical', 'text'].includes(c.semantic_type)) ?? []
  const onPoint = (name: string) => {
    const dim = spec.dimensions?.[0]
    if (!dim || !drillDim || drillDim === dim) return
    setDrill([...drill, { spec, label: `${dim} = ${name}` }])
    setSpec({ ...spec, dimensions: [drillDim], filters: [...(spec.filters ?? []), { column: dim, op: 'eq', value: name }] })
  }

  return (
    <div>
      <PageHeader icon={<BarChart3 className="h-5 w-5" />} title="Analytics explorer" subtitle="Ad-hoc analysis computed live by DuckDB on the current dataset version."
        actions={<DatasetPicker value={dsId} onChange={(id) => setParams({ ds: id })} />} />
      {!dsId ? <Card><EmptyState title="No dataset" text="Upload a dataset to explore it." /></Card> : !ds.data?.columns ? <Spinner /> : (
        <>
          <Tabs tabs={[{ value: 'query', label: 'Query builder' }, { value: 'stats', label: 'Statistics' }, { value: 'corr', label: 'Correlation' }]} value={tab} onChange={setTab} />
          <div className="mt-4">
            {tab === 'query' && (
              <div className="grid lg:grid-cols-[340px_1fr] gap-4">
                <Card title="Build query"><QueryBuilder columns={ds.data.columns} spec={spec} onChange={setSpec} chart={chart} onChart={setChart} /></Card>
                <div className="space-y-4 min-w-0">
                  <Card title={<span className="flex items-center gap-2">Result {run.isPending && <Loader2 className="h-4 w-4 animate-spin text-muted" />}</span>}
                    subtitle={run.data ? `${fmtNumber(run.data.row_count)} rows` : undefined}
                    actions={<>
                      <button className="btn-ghost text-xs" onClick={() => setShowSql(!showSql)}><Code2 className="h-4 w-4" /> SQL</button>
                      <button className="btn-ghost text-xs" onClick={() => run.mutate(spec)}><Play className="h-4 w-4" /> Run</button>
                    </>}>
                    {spec.dimensions?.[0] && (
                      <div className="flex flex-wrap items-center gap-2 mb-3 text-xs">
                        <span className="text-muted">Drill down on click into</span>
                        <select className="input py-1 w-auto text-xs" value={drillDim} onChange={(e) => setDrillDim(e.target.value)} aria-label="Drill-down dimension">
                          <option value="">(off)</option>{dimCols.filter((c) => c.name !== spec.dimensions?.[0]).map((c) => <option key={c.name}>{c.name}</option>)}
                        </select>
                        {drill.map((d, i) => <Badge key={i} tone="accent">{d.label}</Badge>)}
                        {drill.length > 0 && <button className="btn-ghost text-xs py-0.5" onClick={() => { setSpec(drill[drill.length - 1].spec); setDrill(drill.slice(0, -1)) }}><Undo2 className="h-3.5 w-3.5" /> Back</button>}
                      </div>
                    )}
                    {run.isError ? <ErrorState message={errorMessage(run.error)} /> : run.data ? (
                      <ChartView type={chart} columns={run.data.columns} rows={run.data.rows} measures={measures} height={400} title="explorer_result" onPointClick={onPoint} />
                    ) : <Spinner />}
                    {showSql && run.data && <pre className="mt-3 text-xs bg-surface2 rounded-lg p-3 overflow-x-auto whitespace-pre-wrap">{run.data.sql.replace('FROM data', `FROM ${ds.data.table_name}`)}</pre>}
                  </Card>
                </div>
              </div>
            )}
            {tab === 'stats' && <Card><StatsPanel dsId={dsId} /></Card>}
            {tab === 'corr' && <Card><CorrelationPanel dsId={dsId} /></Card>}
          </div>
        </>
      )}
    </div>
  )
}
