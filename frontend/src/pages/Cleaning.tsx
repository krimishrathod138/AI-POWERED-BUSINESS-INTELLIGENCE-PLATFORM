import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Brush, Eye, History, Loader2, RotateCcw, Wand2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { DataTable } from '../components/DataTable'
import { DatasetPicker } from '../components/DatasetPicker'
import { Badge, Card, EmptyState, Field, PageHeader, Spinner, Tabs, severityTone } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { pickDefault, useDataset, useDatasets } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import type { Version } from '../types'
import { fmtDate, fmtNumber, titleCase } from '../utils/format'

const OPS: Record<string, string> = {
  fill_missing: 'Handle missing values', drop_duplicates: 'Remove duplicates', rename_columns: 'Rename column', convert_type: 'Convert data type',
  normalize_dates: 'Normalize dates', standardize_text: 'Standardize text', trim_whitespace: 'Trim whitespace', replace_values: 'Replace / fix invalid values',
  filter_rows: 'Filter rows', drop_columns: 'Remove columns', handle_outliers: 'Handle outliers',
}

function MultiCols({ cols, value, onChange }: { cols: string[]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="max-h-36 overflow-y-auto rounded-lg border border-line p-2 grid grid-cols-2 gap-1">
      {cols.map((c) => (
        <label key={c} className="flex items-center gap-2 text-xs truncate">
          <input type="checkbox" checked={value.includes(c)} onChange={(e) => onChange(e.target.checked ? [...value, c] : value.filter((x) => x !== c))} />{c}
        </label>
      ))}
    </div>
  )
}

function ParamsForm({ op, cols, p, set }: { op: string; cols: string[]; p: any; set: (p: any) => void }) {
  const u = (k: string, v: any) => set({ ...p, [k]: v })
  const colSel = (k = 'column') => (
    <Field label="Column"><select className="input" value={p[k] ?? ''} onChange={(e) => u(k, e.target.value)}><option value="">Select…</option>{cols.map((c) => <option key={c}>{c}</option>)}</select></Field>
  )
  const multi = (label = 'Columns', optional = false) => <Field label={label + (optional ? ' (empty = all)' : '')}><MultiCols cols={cols} value={p.columns ?? []} onChange={(v) => u('columns', v)} /></Field>
  switch (op) {
    case 'fill_missing': return <div className="space-y-3">{multi()}<Field label="Strategy"><select className="input" value={p.strategy ?? 'median'} onChange={(e) => u('strategy', e.target.value)}>
      {['mean', 'median', 'mode', 'constant', 'ffill', 'bfill', 'drop_rows'].map((s) => <option key={s} value={s}>{s === 'drop_rows' ? 'remove rows with missing values' : s}</option>)}</select></Field>
      {p.strategy === 'constant' && <Field label="Fill value"><input className="input" value={p.value ?? ''} onChange={(e) => u('value', e.target.value)} /></Field>}</div>
    case 'drop_duplicates': return <div className="space-y-3"><Field label="Compare on columns (empty = all columns)"><MultiCols cols={cols} value={p.subset ?? []} onChange={(v) => u('subset', v)} /></Field>
      <Field label="Keep"><select className="input" value={p.keep ?? 'first'} onChange={(e) => u('keep', e.target.value)}><option>first</option><option>last</option></select></Field></div>
    case 'rename_columns': return <div className="grid grid-cols-2 gap-3">{colSel('_from')}<Field label="New name"><input className="input" value={p._to ?? ''} onChange={(e) => u('_to', e.target.value)} /></Field></div>
    case 'convert_type': return <div className="space-y-3">{colSel()}<Field label="Convert to"><select className="input" value={p.to ?? 'numeric'} onChange={(e) => u('to', e.target.value)}>
      {['numeric', 'integer', 'text', 'date', 'boolean'].map((s) => <option key={s}>{s}</option>)}</select></Field>
      {p.to === 'date' && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!p.dayfirst} onChange={(e) => u('dayfirst', e.target.checked)} /> Day first (DD/MM/YYYY)</label>}</div>
    case 'normalize_dates': return <div className="space-y-3">{multi()}<label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!p.dayfirst} onChange={(e) => u('dayfirst', e.target.checked)} /> Day first (DD/MM/YYYY)</label>
      <Field label="Granularity"><select className="input" value={p.granularity ?? ''} onChange={(e) => u('granularity', e.target.value || undefined)}><option value="">keep time</option><option value="day">day</option><option value="month">month</option></select></Field></div>
    case 'standardize_text': return <div className="space-y-3">{multi()}<Field label="Case"><select className="input" value={p.case ?? 'title'} onChange={(e) => u('case', e.target.value)}>{['none', 'lower', 'upper', 'title'].map((s) => <option key={s}>{s}</option>)}</select></Field></div>
    case 'trim_whitespace': return multi('Columns', true)
    case 'replace_values': return <div className="space-y-3">{colSel()}<div className="grid grid-cols-2 gap-3"><Field label="Find value"><input className="input" value={p._from ?? ''} onChange={(e) => u('_from', e.target.value)} /></Field>
      <Field label="Replace with (empty = null)"><input className="input" value={p._to ?? ''} onChange={(e) => u('_to', e.target.value)} /></Field></div></div>
    case 'filter_rows': return <div className="space-y-3"><div className="grid grid-cols-3 gap-2">{colSel()}<Field label="Operator"><select className="input" value={p._op ?? 'eq'} onChange={(e) => u('_op', e.target.value)}>
      {['eq', 'neq', 'gt', 'gte', 'lt', 'lte', 'contains', 'is_null', 'not_null'].map((s) => <option key={s}>{s}</option>)}</select></Field>
      <Field label="Value"><input className="input" value={p._value ?? ''} onChange={(e) => u('_value', e.target.value)} /></Field></div>
      <Field label="Mode"><select className="input" value={p.mode ?? 'remove'} onChange={(e) => u('mode', e.target.value)}><option value="remove">Remove matching rows</option><option value="keep">Keep only matching rows</option></select></Field></div>
    case 'drop_columns': return multi()
    case 'handle_outliers': return <div className="space-y-3">{colSel()}<div className="grid grid-cols-3 gap-2"><Field label="Method"><select className="input" value={p.method ?? 'iqr'} onChange={(e) => u('method', e.target.value)}><option value="iqr">IQR</option><option value="zscore">Z-score</option></select></Field>
      <Field label="Threshold"><input className="input" type="number" step="0.1" placeholder={p.method === 'zscore' ? '3' : '1.5'} value={p.threshold ?? ''} onChange={(e) => u('threshold', e.target.value ? Number(e.target.value) : undefined)} /></Field>
      <Field label="Action"><select className="input" value={p.action ?? 'flag'} onChange={(e) => u('action', e.target.value)}><option value="flag">Flag (new column)</option><option value="cap">Cap to bounds</option><option value="remove">Remove rows</option></select></Field></div>
      <p className="text-xs text-muted">Flagging is recommended: outliers are often legitimate business records (e.g. bulk orders).</p></div>
    default: return null
  }
}

/** Convert UI params to API params. */
function toApi(op: string, p: any) {
  const { _from, _to, _op, _value, ...rest } = p
  if (op === 'rename_columns') return { mapping: { [_from]: _to } }
  if (op === 'replace_values') return { column: p.column, mapping: { [_from]: _to === '' ? null : _to } }
  if (op === 'filter_rows') return { conditions: [{ column: p.column, op: _op ?? 'eq', value: _value }], mode: p.mode ?? 'remove' }
  if (op === 'fill_missing') return { strategy: 'median', ...rest }
  if (op === 'standardize_text') return { case: 'title', ...rest }
  if (op === 'convert_type') return { to: 'numeric', ...rest }
  if (op === 'handle_outliers') return { method: 'iqr', action: 'flag', ...rest }
  return rest
}

export default function Cleaning() {
  const { wsId, can } = useWorkspace()
  const toast = useToast()
  const qc = useQueryClient()
  const [params, setParams] = useSearchParams()
  const datasets = useDatasets()
  const dsId = params.get('ds') || pickDefault(datasets.data)
  const ds = useDataset(dsId)
  const [op, setOp] = useState('trim_whitespace')
  const [p, setP] = useState<any>({})
  const [preview, setPreview] = useState<any>(null)
  const [tab, setTab] = useState<'clean' | 'outliers'>('clean')
  const [outCol, setOutCol] = useState('')
  useEffect(() => { setPreview(null) }, [op, p, dsId])
  const cols = ds.data?.columns?.map((c) => c.name) ?? []
  const numCols = ds.data?.columns?.filter((c) => c.semantic_type === 'numeric').map((c) => c.name) ?? []
  const ver = ds.data?.current_version_id
  const base = `/workspaces/${wsId}/datasets/${dsId}/cleaning`
  const issues = useQuery({ queryKey: ['issues', dsId, ver], enabled: !!dsId && !!ver, queryFn: async () => (await api.get(`${base}/issues`)).data.issues as any[] })
  const history = useQuery({ queryKey: ['clean-history', dsId, ver], enabled: !!dsId && !!ver, queryFn: async () => (await api.get(`${base}/history`)).data as any[] })
  const versions = useQuery({ queryKey: ['versions', wsId, dsId, ver], enabled: !!dsId && !!ver, queryFn: async () => (await api.get<Version[]>(`/workspaces/${wsId}/datasets/${dsId}/versions`)).data })
  const outliers = useQuery({ queryKey: ['outliers', dsId, ver, outCol], enabled: !!outCol && tab === 'outliers', queryFn: async () => (await api.get(`${base}/outliers`, { params: { column: outCol } })).data })

  const doPreview = useMutation({ mutationFn: async () => (await api.post(`${base}/preview`, { operation: op, params: toApi(op, p) })).data, onSuccess: setPreview, onError: (e) => toast('error', errorMessage(e)) })
  const apply = useMutation({
    mutationFn: async () => (await api.post(`${base}/apply`, { operation: op, params: toApi(op, p) })).data,
    onSuccess: (r) => { toast('success', `Created version v${r.version}: ${r.summary}`); setPreview(null); setP({}); qc.invalidateQueries() },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const revert = useMutation({
    mutationFn: async (version_id: string) => (await api.post(`${base}/revert`, { version_id })).data,
    onSuccess: (r) => { toast('success', `Version v${r.version} is now current`); qc.invalidateQueries() }, onError: (e) => toast('error', errorMessage(e)),
  })

  const applySuggestion = (s: any) => {
    const sp = s.params
    if (s.operation === 'filter_rows') setP({ column: sp.conditions[0].column, _op: sp.conditions[0].op, _value: sp.conditions[0].value, mode: sp.mode })
    else setP(sp)
    setOp(s.operation)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <div>
      <PageHeader icon={<Brush className="h-5 w-5" />} title="Data cleaning" subtitle="Every operation is previewed first and creates a new version. Nothing is removed unless you choose to."
        actions={<DatasetPicker value={dsId} onChange={(id) => setParams({ ds: id })} />} />
      {!dsId ? <Card><EmptyState title="No dataset" text="Upload a dataset first." /></Card> : !ds.data?.columns ? <Spinner /> : (
        <>
          <Tabs tabs={[{ value: 'clean', label: 'Clean & transform' }, { value: 'outliers', label: 'Outlier investigation' }]} value={tab} onChange={setTab} />
          {tab === 'clean' && (
            <div className="grid xl:grid-cols-3 gap-4 mt-4">
              <div className="xl:col-span-2 space-y-4">
                <Card title="Transformation" subtitle={`Applies to current version v${ds.data.version} (${fmtNumber(ds.data.row_count)} rows)`}>
                  {!can('analyst') ? <p className="text-sm text-muted">Viewers can review issues and history but cannot modify data.</p> : (
                    <div className="space-y-4">
                      <Field label="Operation"><select className="input" value={op} onChange={(e) => { setOp(e.target.value); setP({}) }}>{Object.entries(OPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
                      <ParamsForm op={op} cols={cols} p={p} set={setP} />
                      <div className="flex justify-end gap-2">
                        <button className="btn-secondary" onClick={() => doPreview.mutate()} disabled={doPreview.isPending}>{doPreview.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Eye className="h-4 w-4" />} Preview</button>
                        <button className="btn-primary" onClick={() => apply.mutate()} disabled={!preview || apply.isPending}>{apply.isPending && <Loader2 className="h-4 w-4 animate-spin" />} Apply & create version</button>
                      </div>
                    </div>
                  )}
                </Card>
                {preview && (
                  <Card title="Before / after preview" subtitle={preview.summary}>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4 text-sm">
                      {[['Rows before', preview.rows_before], ['Rows after', preview.rows_after], ['Columns', `${preview.columns_before} → ${preview.columns_after}`], ['Cells changed', preview.cells_changed]].map(([k, v]) => (
                        <div key={k} className="rounded-lg bg-surface2 px-3 py-2"><div className="text-xs text-muted">{k}</div><div className="font-semibold num">{typeof v === 'number' ? fmtNumber(v) : v}</div></div>
                      ))}
                    </div>
                    {preview.rows_after < preview.rows_before && <p className="text-sm text-amber-700 dark:text-amber-300 flex items-center gap-1 mb-3"><AlertTriangle className="h-4 w-4" /> {fmtNumber(preview.rows_before - preview.rows_after)} rows will be removed from the new version (the original stays intact).</p>}
                    <div className="grid lg:grid-cols-2 gap-3">
                      <div><div className="text-xs font-semibold text-muted mb-1">Before {preview.comparison.mode === 'changed' ? '(changed rows)' : '(sample)'}</div>
                        <DataTable columns={Object.keys(preview.comparison.before[0] ?? {})} rows={preview.comparison.before} dense maxHeight={300} /></div>
                      <div><div className="text-xs font-semibold text-muted mb-1">After</div>
                        <DataTable columns={Object.keys(preview.comparison.after[0] ?? {})} rows={preview.comparison.after} dense maxHeight={300} /></div>
                    </div>
                  </Card>
                )}
                <Card title={`Detected issues (${issues.data?.length ?? '…'})`} subtitle="Suggestions only – review before applying">
                  {issues.isLoading ? <Spinner /> : !issues.data?.length ? <p className="text-sm text-muted">No issues detected in the current version.</p> : (
                    <ul className="divide-y divide-line -my-2">
                      {issues.data.map((i, k) => (
                        <li key={k} className="py-2.5 flex flex-wrap items-center gap-2">
                          <Badge tone={severityTone(i.severity === 'high' ? 'critical' : i.severity === 'medium' ? 'warning' : 'info')}>{i.type.replace('_', ' ')}</Badge>
                          {i.column && <span className="text-sm font-medium">{i.column}</span>}
                          <span className="text-sm text-muted flex-1 min-w-[200px]">{i.message}</span>
                          {i.suggestion && can('analyst') && <button className="btn-ghost text-xs py-1" onClick={() => applySuggestion(i.suggestion)}><Wand2 className="h-3.5 w-3.5" /> {OPS[i.suggestion.operation]}</button>}
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>
              </div>
              <div className="space-y-4">
                <Card title={<span className="flex items-center gap-2"><History className="h-4 w-4" /> Cleaning history</span>}>
                  {!history.data?.length ? <p className="text-sm text-muted">No transformations yet.</p> : (
                    <ol className="space-y-3">
                      {history.data.slice().reverse().map((h) => (
                        <li key={h.id} className="text-sm border-l-2 border-indigo-500/40 pl-3">
                          <div className="font-medium">{titleCase(h.operation)} <span className="text-muted font-normal">→ v{h.output_version}</span></div>
                          <div className="text-xs text-muted">{h.summary}</div>
                          <div className="text-xs text-muted">{fmtNumber(h.rows_before)} → {fmtNumber(h.rows_after)} rows · {fmtDate(h.created_at, true)}</div>
                        </li>
                      ))}
                    </ol>
                  )}
                </Card>
                <Card title="Versions" subtitle="Revert makes an earlier version current; nothing is deleted">
                  <ul className="divide-y divide-line -my-2">
                    {versions.data?.slice().reverse().map((v) => (
                      <li key={v.id} className="py-2 flex items-center gap-2">
                        <div className="flex-1 min-w-0"><div className="text-sm font-medium">v{v.version} {v.id === ver && <Badge tone="green">current</Badge>}</div>
                          <div className="text-xs text-muted truncate">{v.note} · {fmtNumber(v.row_count)} rows</div></div>
                        {v.id !== ver && can('analyst') && <button className="btn-ghost text-xs py-1" onClick={() => revert.mutate(v.id)}><RotateCcw className="h-3.5 w-3.5" /> Revert</button>}
                      </li>
                    ))}
                  </ul>
                </Card>
              </div>
            </div>
          )}
          {tab === 'outliers' && (
            <div className="mt-4 space-y-4">
              <Card>
                <label className="flex items-center gap-2"><span className="text-sm font-medium">Numeric column</span>
                  <select className="input w-auto" value={outCol} onChange={(e) => setOutCol(e.target.value)}><option value="">Select…</option>{numCols.map((c) => <option key={c}>{c}</option>)}</select></label>
              </Card>
              {outliers.isLoading && <Spinner />}
              {outliers.data && (
                <Card title={`${fmtNumber(outliers.data.outlier_count)} potential outliers in ${outliers.data.column}`}
                  subtitle={`IQR bounds ${fmtNumber(outliers.data.lower_bound, 2)} – ${fmtNumber(outliers.data.upper_bound, 2)} · median ${fmtNumber(outliers.data.stats.median, 2)} · max ${fmtNumber(outliers.data.stats.max, 2)}`}>
                  <p className="text-xs text-muted mb-3">Investigate before acting – large values are often genuine (bulk orders, annual payments). Use “Handle outliers → Flag” to keep them visible.</p>
                  <DataTable columns={Object.keys(outliers.data.rows[0] ?? {})} rows={outliers.data.rows} dense maxHeight={420} />
                </Card>
              )}
            </div>
          )}
        </>
      )}
    </div>
  )
}
