import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Info, Play, TrendingUp, Trophy } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { EChart } from '../charts/EChart'
import { forecastOption } from '../charts/options'
import { DatasetPicker } from '../components/DatasetPicker'
import { mainMeasure, measureColumns } from '../components/QueryBuilder'
import { DataTable } from '../components/DataTable'
import { Badge, Card, EmptyState, ErrorState, KpiCard, PageHeader, Spinner } from '../components/ui'
import { useTheme } from '../context/ThemeContext'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { pickDefault, useDataset, useDatasets } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import { fmtCompact, fmtDate, fmtNumber, fmtPct } from '../utils/format'

interface ModelRes { model: string; label: string; status: 'ok' | 'failed'; mae?: number; rmse?: number; mape?: number | null; error?: string }
interface Fc {
  id: string; dataset_id: string; target_column: string; date_column: string; frequency: string; horizon: number; created_at: string
  status: 'ok' | 'insufficient_data' | 'failed'; message?: string; disclaimer: string; points: number; partial_period_dropped?: boolean
  history: { period: string; actual: number }[]; forecast?: { period: string; value: number; lower: number; upper: number }[]
  test?: Record<string, any>[]; models?: ModelRes[]; best_model?: string; best_model_label?: string
  metrics?: { mae: number; rmse: number; mape: number | null }; interval_method?: string; forecast_total?: number; warnings?: string[]; train_size?: number; test_size?: number
}

export default function Forecasting() {
  const { wsId, can } = useWorkspace()
  const { dark } = useTheme()
  const toast = useToast()
  const qc = useQueryClient()
  const [params, setParams] = useSearchParams()
  const datasets = useDatasets()
  const dsId = params.get('ds') || pickDefault(datasets.data, 'sales')
  const ds = useDataset(dsId)
  const roles = (ds.data?.metric_config ?? {}) as Record<string, string>
  const nums = measureColumns(ds.data?.columns ?? [])
  const dates = ds.data?.columns?.filter((c) => c.semantic_type === 'date') ?? []
  const [target, setTarget] = useState('')
  const [dateCol, setDateCol] = useState('')
  const [freq, setFreq] = useState('month')
  const [horizon, setHorizon] = useState(6)
  const [fcId, setFcId] = useState<string | null>(null)
  useEffect(() => {
    setTarget(mainMeasure(ds.data?.columns ?? [], roles)?.name ?? '')
    setDateCol(roles.date && dates.some((c) => c.name === roles.date) ? roles.date : dates[0]?.name ?? '')
    setFcId(null)
  }, [ds.data?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const history = useQuery({ queryKey: ['forecasts', wsId], enabled: !!wsId, queryFn: async () => (await api.get<Fc[]>(`/workspaces/${wsId}/forecasts`)).data })
  const activeId = fcId ?? history.data?.find((f) => f.dataset_id === dsId)?.id ?? null
  const fc = useQuery({ queryKey: ['forecast', wsId, activeId], enabled: !!activeId, queryFn: async () => (await api.get<Fc>(`/workspaces/${wsId}/forecasts/${activeId}`)).data })
  const run = useMutation({
    mutationFn: async () => (await api.post<Fc>(`/workspaces/${wsId}/forecasts`, { dataset_id: dsId, target_column: target, date_column: dateCol, frequency: freq, horizon })).data,
    onSuccess: (f) => { qc.setQueryData(['forecast', wsId, f.id], f); setFcId(f.id); qc.invalidateQueries({ queryKey: ['forecasts', wsId] }) },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const f = fc.data
  const opt = useMemo(() => (f?.status === 'ok' && f.forecast ? forecastOption(f.history, f.forecast, f.test, f.best_model, dark) : null), [f, dark])

  return (
    <div>
      <PageHeader icon={<TrendingUp className="h-5 w-5" />} title="Predictive analytics"
        subtitle="Several models are compared on a chronological holdout and the most accurate one is chosen. All forecasts are estimates."
        actions={<DatasetPicker value={dsId} onChange={(id) => setParams({ ds: id })} />} />
      {!dsId ? <Card><EmptyState title="No dataset" text="Upload a dataset with a date column first." /></Card> : (
        <>
          {can('analyst') && (
            <Card className="mb-4" title="Configure forecast">
              <div className="flex flex-wrap items-end gap-3">
                <label><span className="label">Target (value to forecast)</span><select className="input py-1.5" value={target} onChange={(e) => setTarget(e.target.value)}>{nums.map((c) => <option key={c.name}>{c.name}</option>)}</select></label>
                <label><span className="label">Date column</span><select className="input py-1.5" value={dateCol} onChange={(e) => setDateCol(e.target.value)}>{dates.length ? dates.map((c) => <option key={c.name}>{c.name}</option>) : <option value="">No date column</option>}</select></label>
                <label><span className="label">Frequency</span><select className="input py-1.5" value={freq} onChange={(e) => setFreq(e.target.value)}><option value="month">Monthly</option><option value="week">Weekly</option><option value="day">Daily</option></select></label>
                <label><span className="label">Horizon (periods)</span><input type="number" min={1} max={freq === 'month' ? 24 : 90} className="input py-1.5 w-24" value={horizon} onChange={(e) => setHorizon(Math.max(1, Math.min(90, Number(e.target.value) || 1)))} /></label>
                <button className="btn-primary" disabled={!target || !dateCol || run.isPending} onClick={() => run.mutate()}><Play className="h-4 w-4" /> {run.isPending ? 'Training models…' : 'Run forecast'}</button>
              </div>
            </Card>
          )}
          {fc.isLoading || run.isPending ? <Spinner label="Training and evaluating models…" />
            : fc.isError ? <Card><ErrorState message={errorMessage(fc.error)} /></Card>
            : !f ? <Card><EmptyState title="No forecast yet" text={can('analyst') ? 'Configure and run a forecast above.' : 'An analyst has not created a forecast for this dataset yet.'} /></Card>
            : f.status !== 'ok' ? (
              <Card><div className="flex gap-3 items-start" role="alert"><AlertTriangle className="h-5 w-5 text-amber-600 shrink-0" />
                <div><h3 className="font-semibold">{f.status === 'insufficient_data' ? 'Not enough history for a reliable forecast' : 'Forecast could not be produced'}</h3>
                  <p className="text-sm text-muted mt-1">{f.message}</p>
                  <p className="text-xs text-muted mt-2">InsightIQ refuses to forecast when the data cannot support it rather than showing an unreliable projection.</p></div></div></Card>
            ) : (
              <div className="space-y-4">
                <div className="flex gap-2 items-start text-sm rounded-lg border border-amber-300/60 bg-amber-50 text-amber-900 dark:bg-amber-500/10 dark:text-amber-200 dark:border-amber-500/30 p-3" role="note">
                  <Info className="h-4 w-4 shrink-0 mt-0.5" /><span><strong>Estimate:</strong> {f.disclaimer}</span>
                </div>
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                  <KpiCard label={`Forecast total (${f.horizon} ${f.frequency}s)`} value={fmtCompact(f.forecast_total)} hint="estimate" />
                  <KpiCard label="Best model" value={<span className="text-base">{f.best_model_label}</span>} icon={<Trophy className="h-4 w-4" />} />
                  <KpiCard label="Holdout RMSE" value={fmtCompact(f.metrics?.rmse)} hint={`MAE ${fmtCompact(f.metrics?.mae)}`} />
                  <KpiCard label="Holdout MAPE" value={f.metrics?.mape == null ? 'n/a' : fmtPct(f.metrics.mape, 1)} hint={`${f.train_size} train / ${f.test_size} test periods`} />
                </div>
                <Card title={`${f.target_column}: actuals and forecast`} subtitle={`Shaded band: approximate interval (${f.interval_method}). Dashed line: forecast. Run ${fmtDate(f.created_at, true)}.`}>
                  {opt && <EChart option={opt} height={380} ariaLabel="Forecast chart" />}
                </Card>
                {(f.warnings?.length || f.partial_period_dropped) ? (
                  <ul className="text-xs text-muted space-y-1">
                    {f.partial_period_dropped && <li>• The last, incomplete period was excluded from training.</li>}
                    {f.warnings?.map((w) => <li key={w}>• {w}</li>)}
                  </ul>
                ) : null}
                <div className="grid lg:grid-cols-2 gap-4">
                  <Card title="Model comparison" subtitle="Evaluated on the most recent periods held out from training (lower is better)">
                    <DataTable dense columns={['model', 'MAE', 'RMSE', 'MAPE', 'status']}
                      rows={(f.models ?? []).map((m) => ({ model: m.label, MAE: m.mae, RMSE: m.rmse, MAPE: m.mape == null ? null : `${m.mape.toFixed(1)}%`, status: m.status === 'ok' ? (m.model === f.best_model ? 'best' : 'ok') : `failed: ${m.error}` }))}
                      render={{ status: (v: string) => v === 'best' ? <Badge tone="green"><Trophy className="h-3 w-3" /> best</Badge> : v === 'ok' ? <Badge>ok</Badge> : <span className="text-xs text-red-600">{v}</span> }} />
                  </Card>
                  <Card title="Forecast values" subtitle="Estimates with approximate lower and upper bounds">
                    <DataTable dense maxHeight={320} columns={['period', 'forecast', 'lower', 'upper']}
                      rows={(f.forecast ?? []).map((p) => ({ period: p.period.slice(0, 10), forecast: p.value, lower: p.lower, upper: p.upper }))}
                      render={{ forecast: (v: number) => <span className="num">{fmtNumber(v, 2)}</span> }} />
                  </Card>
                </div>
              </div>
            )}
        </>
      )}
    </div>
  )
}
