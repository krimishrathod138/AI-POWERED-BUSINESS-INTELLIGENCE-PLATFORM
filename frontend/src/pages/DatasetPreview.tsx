import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Brush, ChevronLeft, ChevronRight, Download, Loader2, RefreshCw, ScanSearch, Search, Table2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { DataTable } from '../components/DataTable'
import { Badge, Card, ErrorState, PageHeader, Spinner, Tabs } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { useDataset } from '../hooks/useData'
import { api, downloadFile, errorMessage } from '../services/api'
import type { Version } from '../types'
import { fmtDate, fmtNumber, titleCase } from '../utils/format'
import { kindTone } from './Datasets'

const ROLES = ['date', 'revenue', 'cost', 'expense', 'profit', 'quantity', 'unit_price', 'product', 'category', 'region', 'customer', 'vendor',
  'department', 'expense_category', 'order_id', 'channel', 'segment']

export function MetricConfig({ datasetId }: { datasetId: string }) {
  const { wsId, can } = useWorkspace()
  const { data: ds } = useDataset(datasetId)
  const qc = useQueryClient()
  const toast = useToast()
  const [roles, setRoles] = useState<Record<string, string | null>>({})
  useEffect(() => { if (ds?.metric_config) setRoles(Object.fromEntries(ROLES.map((r) => [r, ds.metric_config?.[r] ?? null]))) }, [ds?.metric_config])
  const save = useMutation({
    mutationFn: () => api.put(`/workspaces/${wsId}/datasets/${datasetId}/metric-config`, { roles }),
    onSuccess: () => { toast('success', 'Metric configuration saved'); qc.invalidateQueries() },
    onError: (e) => toast('error', errorMessage(e)),
  })
  if (!ds?.columns) return <Spinner />
  const manual = new Set<string>(ds.metric_config?._manual ?? [])
  return (
    <div>
      <p className="text-sm text-muted mb-4">InsightIQ detected these business roles from column names and types. Adjust them if your columns use different names –
        KPIs, dashboards, forecasting and the AI analyst all use this mapping. Revenue = SUM(revenue), Gross profit = Revenue − Cost.</p>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {ROLES.map((r) => (
          <label key={r} className="block">
            <span className="label flex items-center gap-1">{titleCase(r)} {manual.has(r) && <Badge tone="indigo">manual</Badge>}</span>
            <select className="input py-1.5" value={roles[r] ?? ''} disabled={!can('analyst')} onChange={(e) => setRoles({ ...roles, [r]: e.target.value || null })}>
              <option value="">— not set —</option>
              {ds.columns!.map((c) => <option key={c.name} value={c.name}>{c.name} ({c.semantic_type})</option>)}
            </select>
          </label>
        ))}
      </div>
      {can('analyst') && <div className="flex justify-end mt-4"><button className="btn-primary" onClick={() => save.mutate()} disabled={save.isPending}>{save.isPending && <Loader2 className="h-4 w-4 animate-spin" />}Save mapping</button></div>}
    </div>
  )
}

export default function DatasetPreview() {
  const { id } = useParams()
  const { wsId, can } = useWorkspace()
  const ds = useDataset(id)
  const qc = useQueryClient()
  const toast = useToast()
  const reimport = useMutation({
    mutationFn: async () => (await api.post<Version>(`/workspaces/${wsId}/datasets/${id}/reimport`)).data,
    onSuccess: (v) => { toast('success', `Re-imported as v${v.version}${v.note?.includes('(') ? ' – sheet layout corrected' : ''}`); setVersionId(null); qc.invalidateQueries() },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const [tab, setTab] = useState<'data' | 'columns' | 'metrics' | 'versions'>('data')
  const [offset, setOffset] = useState(0)
  const [search, setSearch] = useState('')
  const [term, setTerm] = useState('')
  const [sort, setSort] = useState<{ by: string; desc: boolean } | null>(null)
  const [versionId, setVersionId] = useState<string | null>(null)
  const limit = 50
  const ready = ds.data?.status === 'ready'
  const versions = useQuery({ queryKey: ['versions', wsId, id], enabled: ready, queryFn: async () => (await api.get<Version[]>(`/workspaces/${wsId}/datasets/${id}/versions`)).data })
  const preview = useQuery({
    queryKey: ['preview', wsId, id, offset, term, sort, versionId, ds.data?.current_version_id], enabled: ready,
    queryFn: async () => (await api.get(`/workspaces/${wsId}/datasets/${id}/preview`, { params: { offset, limit, search: term || undefined, sort: sort?.by, desc: sort?.desc, version_id: versionId || undefined } })).data,
  })
  useEffect(() => { const t = setTimeout(() => { setTerm(search); setOffset(0) }, 350); return () => clearTimeout(t) }, [search])

  if (ds.isLoading) return <Spinner />
  if (ds.isError) return <ErrorState message={errorMessage(ds.error)} />
  const d = ds.data!
  const genericCols = (d.columns ?? []).length > 0 && (d.columns ?? []).filter((c) => /^column_\d+$/.test(c.name)).length >= (d.columns ?? []).length / 2
  const reimportBtn = can('analyst') && (
    <button className="btn-secondary" onClick={() => reimport.mutate()} disabled={reimport.isPending} title="Parse the stored original file again with the latest parser (creates a new version)">
      {reimport.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />} Re-import
    </button>
  )
  return (
    <div>
      <Link to="/app/datasets" className="text-sm text-muted hover:text-fg inline-flex items-center gap-1 mb-3"><ArrowLeft className="h-4 w-4" /> Datasets</Link>
      <PageHeader icon={<Table2 className="h-5 w-5" />} title={d.name}
        subtitle={<>{d.original_filename}{d.sheet_name && ` · sheet ${d.sheet_name}`} · table <code>{d.table_name}</code>{d.description && ` · ${d.description}`}</>}
        actions={ready && <>
          <Link className="btn-secondary" to={`/app/profiling?ds=${d.id}`}><ScanSearch className="h-4 w-4" /> Profile</Link>
          <Link className="btn-secondary" to={`/app/cleaning?ds=${d.id}`}><Brush className="h-4 w-4" /> Clean</Link>
          <button className="btn-secondary" onClick={() => downloadFile(`/workspaces/${wsId}/datasets/${d.id}/download${versionId ? `?version_id=${versionId}` : ''}`)}><Download className="h-4 w-4" /> CSV</button>
          {reimportBtn}
        </>} />
      {d.status === 'processing' && <Card><Spinner label="Reading file and profiling dataset…" /></Card>}
      {d.status === 'failed' && <Card><ErrorState message={`Processing failed: ${d.error}`} />{reimportBtn && <div className="flex justify-center pb-4">{reimportBtn}</div>}</Card>}
      {ready && (
        <>
          {genericCols && (
            <div className="mb-4 rounded-lg bg-amber-50 dark:bg-amber-500/10 text-amber-900 dark:text-amber-200 text-sm px-3 py-2 flex gap-2 items-center flex-wrap" role="status">
              The column names look generic (column_1, column_2…). The header row was probably not found when this file was imported. Re-import it to use the improved header detection.
              {reimportBtn}
            </div>
          )}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4">
            {[['Rows', fmtNumber(d.row_count)], ['Columns', fmtNumber(d.column_count)], ['Quality score', `${d.quality_score ?? '—'}%`], ['Current version', `v${d.version}`], ['Detected type', d.kind]].map(([k, v]) => (
              <div key={k} className="card px-4 py-3"><div className="text-xs text-muted">{k}</div><div className="text-lg font-semibold capitalize">{v}</div></div>
            ))}
          </div>
          <Card bodyClass="p-4">
            <Tabs tabs={[{ value: 'data', label: 'Data preview' }, { value: 'columns', label: 'Columns' }, { value: 'metrics', label: 'Business metric mapping' }, { value: 'versions', label: `Versions (${versions.data?.length ?? '…'})` }]} value={tab} onChange={setTab} />
            <div className="mt-4">
              {tab === 'data' && (
                <>
                  <div className="flex flex-wrap items-center gap-2 mb-3">
                    <label className="relative flex-1 min-w-[200px] max-w-sm">
                      <Search className="h-4 w-4 absolute left-3 top-2.5 text-muted" aria-hidden />
                      <input className="input pl-9" placeholder="Search all columns…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search rows" />
                    </label>
                    <select className="input w-auto py-1.5" value={versionId ?? ''} onChange={(e) => { setVersionId(e.target.value || null); setOffset(0) }} aria-label="Version">
                      <option value="">Current version (v{d.version})</option>
                      {versions.data?.map((v) => <option key={v.id} value={v.id}>v{v.version} – {v.note}</option>)}
                    </select>
                    <div className="flex-1" />
                    <span className="text-xs text-muted">{preview.data ? `${fmtNumber(offset + 1)}–${fmtNumber(Math.min(offset + limit, preview.data.total))} of ${fmtNumber(preview.data.total)}` : ''}</span>
                    <button className="btn-secondary p-2" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
                    <button className="btn-secondary p-2" disabled={!preview.data || offset + limit >= preview.data.total} onClick={() => setOffset(offset + limit)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
                  </div>
                  {preview.isLoading ? <Spinner /> : preview.data && (
                    <DataTable columns={preview.data.columns} rows={preview.data.rows} sort={sort} maxHeight={560}
                      onSort={(c) => setSort(sort?.by === c ? { by: c, desc: !sort.desc } : { by: c, desc: false })} />
                  )}
                </>
              )}
              {tab === 'columns' && (
                <DataTable columns={['name', 'type', 'role', 'dtype', 'missing', 'unique', 'identifier']}
                  rows={(d.columns ?? []).map((c) => ({ name: c.name, type: c.semantic_type, role: c.business_role ?? '', dtype: c.dtype, missing: c.null_count, unique: c.unique_count, identifier: c.is_identifier ? 'yes' : '' }))}
                  render={{ type: (v) => <Badge tone={v === 'numeric' ? 'indigo' : v === 'date' ? 'cyan' : v === 'identifier' ? 'amber' : 'gray'}>{v}</Badge>, role: (v) => (v ? <Badge tone="green">{v}</Badge> : '') }} />
              )}
              {tab === 'metrics' && <MetricConfig datasetId={d.id} />}
              {tab === 'versions' && (
                <DataTable columns={['version', 'note', 'rows', 'columns', 'created']}
                  rows={(versions.data ?? []).map((v) => ({ version: `v${v.version}${v.id === d.current_version_id ? ' (current)' : ''}`, note: v.note, rows: v.row_count, columns: v.column_count, created: fmtDate(v.created_at, true) }))} />
              )}
            </div>
          </Card>
          {d.kind && <p className="text-xs text-muted mt-3">Detected dataset type: <Badge tone={kindTone(d.kind)}>{d.kind}</Badge></p>}
        </>
      )}
    </div>
  )
}
