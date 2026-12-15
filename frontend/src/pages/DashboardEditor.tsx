import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowLeft, ArrowUp, Download, Filter, Pencil, Plus, RefreshCw, Save, Trash2, Undo2, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ChartView } from '../components/ChartView'
import { defaultSpec, measureAlias, QueryBuilder } from '../components/QueryBuilder'
import { Badge, Card, EmptyState, ErrorState, Field, Modal, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { useDataset, useDatasets } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import type { ChartType, Dashboard, Filter as F, QueryResult, QuerySpec, Widget } from '../types'
import { saveText } from '../utils/format'

interface GlobalFilters { date_range?: { start?: string; end?: string } | null; filters?: F[] }

const WIDTHS = [[3, 'Quarter'], [4, 'Third'], [6, 'Half'], [8, 'Two thirds'], [12, 'Full']] as const
const span = (w: number) => ({ 3: 'lg:col-span-3', 4: 'lg:col-span-4', 6: 'lg:col-span-6', 8: 'lg:col-span-8', 12: 'lg:col-span-12' } as Record<number, string>)[w] ?? 'lg:col-span-6'

/** One widget. Uses the batch result when available; otherwise (unsaved edit or drill-down) queries directly. */
function WidgetCard({ w, batch, global, editing, onEdit, onRemove, onMove }: {
  w: Widget; batch?: QueryResult; global: GlobalFilters; editing: boolean
  onEdit: () => void; onRemove: () => void; onMove: (d: -1 | 1) => void
}) {
  const { wsId } = useWorkspace()
  const ds = useDataset(w.dataset_id)
  const [path, setPath] = useState<{ dim: string; value: string }[]>([])
  const hierarchy = useMemo(() => w.config.drill_hierarchy ?? [], [w.config.drill_hierarchy])
  const level = path.length
  const needsOwn = !batch || level > 0
  const spec: QuerySpec = useMemo(() => {
    const { drill_hierarchy: _ignored, ...cfg } = w.config
    if (!level) return cfg
    return { ...cfg, dimensions: [hierarchy[level]], filters: [...(cfg.filters ?? []), ...path.map((p) => ({ column: p.dim, op: 'eq', value: p.value }))] }
  }, [w.config, level, path, hierarchy])
  const cols = new Set(ds.data?.columns?.map((c) => c.name) ?? [])
  const own = useQuery({
    queryKey: ['widget', wsId, w.dataset_id, spec, global, ds.data?.columns?.length],
    enabled: needsOwn && !!ds.data?.columns,
    queryFn: async () => {
      const body: any = { dataset_id: w.dataset_id, ...spec, filters: [...(spec.filters ?? []), ...(global.filters ?? []).filter((f) => cols.has(f.column))] }
      const dcol = spec.date_dimension?.column ?? ds.data?.columns?.find((c) => c.semantic_type === 'date')?.name
      if (dcol && (global.date_range?.start || global.date_range?.end)) body.date_range = { column: dcol, ...global.date_range }
      return (await api.post<QueryResult>(`/workspaces/${wsId}/analytics/query`, body)).data
    },
  })
  const res = needsOwn ? own.data : batch
  const err = needsOwn ? (own.error ? errorMessage(own.error) : null) : batch?.error
  const canDrill = !editing && hierarchy.length > level + 1 && (level > 0 || w.config.dimensions?.[0] === hierarchy[0])
  return (
    <Card className={`col-span-12 ${span(w.width)}`} title={w.title}
      subtitle={<span className="flex flex-wrap gap-1 items-center">{ds.data?.name}
        {path.map((p) => <Badge key={p.dim} tone="indigo">{p.dim}: {p.value}</Badge>)}
        {canDrill && !level && <span className="text-[11px]">· click a mark to drill into {hierarchy[1]}</span>}</span>}
      actions={<>
        {level > 0 && <button className="btn-ghost p-1.5" title="Drill up" aria-label="Drill up" onClick={() => setPath(path.slice(0, -1))}><Undo2 className="h-4 w-4" /></button>}
        {editing && <>
          <button className="btn-ghost p-1.5" aria-label="Move up" onClick={() => onMove(-1)}><ArrowUp className="h-4 w-4" /></button>
          <button className="btn-ghost p-1.5" aria-label="Move down" onClick={() => onMove(1)}><ArrowDown className="h-4 w-4" /></button>
          <button className="btn-ghost p-1.5" aria-label="Edit widget" onClick={onEdit}><Pencil className="h-4 w-4" /></button>
          <button className="btn-ghost p-1.5 text-red-600" aria-label="Remove widget" onClick={onRemove}><Trash2 className="h-4 w-4" /></button>
        </>}
      </>}>
      {err ? <ErrorState message={err} /> : !res ? <Spinner /> : (
        <ChartView type={w.chart_type} columns={res.columns} rows={res.rows} measures={(spec.measures ?? []).map(measureAlias)} title={w.title}
          height={w.chart_type === 'kpi' ? 120 : 280}
          onPointClick={canDrill ? (name) => setPath([...path, { dim: hierarchy[level], value: name }]) : undefined} />
      )}
    </Card>
  )
}

function WidgetModal({ initial, onClose, onSave }: { initial: Widget | null; onClose: () => void; onSave: (w: Widget) => void }) {
  const datasets = useDatasets()
  const ready = (datasets.data ?? []).filter((d) => d.status === 'ready')
  const [dsId, setDsId] = useState(initial?.dataset_id ?? ready[0]?.id ?? '')
  const ds = useDataset(dsId)
  const [title, setTitle] = useState(initial?.title ?? '')
  const [width, setWidth] = useState(initial?.width ?? 6)
  const [chart, setChart] = useState<ChartType>(initial?.chart_type ?? 'bar')
  const [spec, setSpec] = useState<QuerySpec>(() => { if (!initial) return {}; const { drill_hierarchy: _d, ...c } = initial.config; return c })
  const [drill, setDrill] = useState<string[]>(initial?.config.drill_hierarchy ?? [])
  useEffect(() => { if (!dsId && ready[0]) setDsId(ready[0].id) }, [ready, dsId])
  useEffect(() => {
    if (ds.data?.columns && (!initial || initial.dataset_id !== dsId) && !spec.measures?.length) {
      const d = defaultSpec(ds.data.columns, ds.data.metric_config); setSpec(d.spec); setChart(d.chart)
    }
  }, [ds.data?.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const preview = useQuery({
    queryKey: ['widget-preview', dsId, spec], enabled: !!dsId && !!spec.measures?.length,
    queryFn: async () => (await api.post<QueryResult>(`/workspaces/${ds.data!.workspace_id}/analytics/query`, { dataset_id: dsId, ...spec })).data,
  })
  const cats = ds.data?.columns?.filter((c) => ['categorical', 'text', 'boolean'].includes(c.semantic_type)) ?? []
  const valid = !!dsId && !!title.trim() && !!spec.measures?.length

  return (
    <Modal open wide onClose={onClose} title={initial ? 'Edit widget' : 'Add widget'}
      footer={<><button className="btn-secondary" onClick={onClose}>Cancel</button>
        <button className="btn-primary" disabled={!valid} onClick={() => onSave({ ...initial, dataset_id: dsId, title: title.trim(), chart_type: chart, width,
          config: { ...spec, drill_hierarchy: drill.filter(Boolean).length > 1 ? drill.filter(Boolean) : undefined } })}>{initial ? 'Update' : 'Add'} widget</button></>}>
      <div className="grid md:grid-cols-[320px_1fr] gap-5">
        <div className="space-y-3">
          <Field label="Title"><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={160} placeholder="e.g. Revenue by region" /></Field>
          <Field label="Dataset">
            <select className="input" value={dsId} onChange={(e) => { setDsId(e.target.value); setSpec({}) }}>
              {ready.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </Field>
          <Field label="Width"><select className="input" value={width} onChange={(e) => setWidth(Number(e.target.value))}>{WIDTHS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          {ds.data?.columns ? <QueryBuilder columns={ds.data.columns} spec={spec} onChange={setSpec} chart={chart} onChart={setChart} /> : <Spinner />}
          <div>
            <span className="label">Drill-down hierarchy (optional)</span>
            <p className="text-xs text-muted mb-1">Level 1 should match the first dimension. Clicking a mark filters to it and shows the next level.</p>
            {[0, 1, 2].map((i) => (
              <select key={i} className="input py-1.5 mb-1" value={drill[i] ?? ''} aria-label={`Drill level ${i + 1}`}
                onChange={(e) => { const d = [...drill]; d[i] = e.target.value; setDrill(d.slice(0, e.target.value ? undefined : i)) }}>
                <option value="">{`Level ${i + 1}: none`}</option>{cats.map((c) => <option key={c.name}>{c.name}</option>)}
              </select>
            ))}
          </div>
        </div>
        <div className="min-w-0">
          <span className="label">Live preview</span>
          <div className="rounded-lg border border-line p-3">
            {preview.isError ? <ErrorState message={errorMessage(preview.error)} /> : preview.data
              ? <ChartView type={chart} columns={preview.data.columns} rows={preview.data.rows} measures={(spec.measures ?? []).map(measureAlias)} height={320} toolbar={false} />
              : <p className="text-sm text-muted py-10 text-center">{spec.measures?.length ? 'Loading…' : 'Add at least one measure.'}</p>}
          </div>
        </div>
      </div>
    </Modal>
  )
}

export default function DashboardEditor() {
  const { id } = useParams()
  const { wsId, can } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const editing = params.get('edit') === '1' && can('analyst')
  const qc = useQueryClient()
  const toast = useToast()
  const dash = useQuery({ queryKey: ['dashboard', wsId, id], enabled: !!wsId, queryFn: async () => (await api.get<Dashboard>(`/workspaces/${wsId}/dashboards/${id}`)).data })
  const [draft, setDraft] = useState<{ name: string; description: string; widgets: Widget[] } | null>(null)
  const [dirtyIdx, setDirtyIdx] = useState<Set<Widget>>(new Set())
  const [modal, setModal] = useState<{ index: number | null } | null>(null)
  const [global, setGlobal] = useState<GlobalFilters>({})
  const [fCol, setFCol] = useState('')
  const [fVal, setFVal] = useState('')

  useEffect(() => {
    if (dash.data) {
      setDraft({ name: dash.data.name, description: dash.data.description ?? '', widgets: dash.data.widgets })
      setGlobal((dash.data.filters as GlobalFilters) ?? {})
      setDirtyIdx(new Set())
    }
  }, [dash.data])

  const batch = useQuery({
    queryKey: ['dashboard-data', wsId, id, global, dash.data?.updated_at], enabled: !!dash.data?.widgets.length,
    queryFn: async () => (await api.post<Record<string, QueryResult>>(`/workspaces/${wsId}/dashboards/${id}/data`, {
      filters: global.filters ?? [], date_range: global.date_range?.start || global.date_range?.end ? global.date_range : null,
    })).data,
  })

  const firstDs = useDataset(draft?.widgets[0]?.dataset_id)
  const filterCols = firstDs.data?.columns?.filter((c) => ['categorical', 'boolean'].includes(c.semantic_type)) ?? []
  const distinct = useQuery({
    queryKey: ['distinct', firstDs.data?.id, fCol], enabled: !!fCol && !!firstDs.data,
    queryFn: async () => (await api.get<{ value: string; count: number }[]>(`/workspaces/${wsId}/analytics/datasets/${firstDs.data!.id}/distinct`, { params: { column: fCol, limit: 300 } })).data,
  })

  const save = useMutation({
    mutationFn: async () => (await api.put<Dashboard>(`/workspaces/${wsId}/dashboards/${id}`, {
      name: draft!.name, description: draft!.description || null, filters: global,
      widgets: draft!.widgets.map(({ config, ...w }) => {
        const { drill_hierarchy, ...cfg } = config
        return { id: w.id, dataset_id: w.dataset_id, title: w.title, chart_type: w.chart_type, width: w.width, config: cfg, drill_hierarchy: drill_hierarchy ?? [] }
      }),
    })).data,
    onSuccess: (d) => { qc.setQueryData(['dashboard', wsId, id], d); qc.invalidateQueries({ queryKey: ['dashboards', wsId] }); toast('success', 'Dashboard saved'); setParams({}) },
    onError: (e) => toast('error', errorMessage(e)),
  })

  const exportJson = async () => {
    try {
      const r = await api.get(`/workspaces/${wsId}/dashboards/${id}/export`)
      saveText(JSON.stringify(r.data, null, 2), `${(draft?.name || 'dashboard').replace(/[^\w]+/g, '_')}.json`, 'application/json')
    } catch (e) { toast('error', errorMessage(e)) }
  }

  if (dash.isLoading || !draft) return dash.isError ? <Card><ErrorState message={errorMessage(dash.error)} /></Card> : <Spinner />
  const setWidgets = (widgets: Widget[]) => setDraft({ ...draft, widgets })
  const addFilter = () => {
    if (!fCol || !fVal) return
    setGlobal({ ...global, filters: [...(global.filters ?? []).filter((f) => f.column !== fCol), { column: fCol, op: 'eq', value: fVal }] })
    setFVal('')
  }
  const dirty = editing && (dirtyIdx.size > 0 || draft.name !== dash.data!.name || draft.widgets.length !== dash.data!.widgets.length || draft.widgets.some((w, i) => w !== dash.data!.widgets[i]))

  return (
    <div>
      <Link to="/app/dashboards" className="text-sm text-muted hover:text-fg inline-flex items-center gap-1 mb-3"><ArrowLeft className="h-4 w-4" /> All dashboards</Link>
      <PageHeader
        title={editing ? '' : draft.name}
        subtitle={editing ? undefined : draft.description || undefined}
        actions={<>
          <button className="btn-ghost" onClick={() => { batch.refetch(); qc.invalidateQueries({ queryKey: ['widget'] }) }} aria-label="Refresh"><RefreshCw className="h-4 w-4" /></button>
          <button className="btn-secondary" onClick={exportJson}><Download className="h-4 w-4" /> Export</button>
          {can('analyst') && (editing ? <>
            <button className="btn-secondary" onClick={() => { setDraft({ name: dash.data!.name, description: dash.data!.description ?? '', widgets: dash.data!.widgets }); setParams({}) }}><X className="h-4 w-4" /> Cancel</button>
            <button className="btn-secondary" onClick={() => setModal({ index: null })}><Plus className="h-4 w-4" /> Add widget</button>
            <button className="btn-primary" disabled={save.isPending || !draft.name.trim()} onClick={() => save.mutate()}><Save className="h-4 w-4" /> {save.isPending ? 'Saving…' : 'Save'}</button>
          </> : <button className="btn-primary" onClick={() => setParams({ edit: '1' })}><Pencil className="h-4 w-4" /> Edit</button>)}
        </>} />
      {editing && (
        <Card className="mb-4">
          <div className="grid md:grid-cols-2 gap-3">
            <Field label="Dashboard name"><input className="input" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} maxLength={160} /></Field>
            <Field label="Description"><input className="input" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></Field>
          </div>
          {dirty && <p className="text-xs text-amber-700 dark:text-amber-300 mt-2">Unsaved changes. Global filters are also saved as the dashboard default.</p>}
        </Card>
      )}

      {draft.widgets.length > 0 && (
        <div className="card p-3 mb-4 flex flex-wrap items-end gap-3 text-sm">
          <Filter className="h-4 w-4 text-muted mb-2.5" aria-hidden />
          <label><span className="label">From</span><input type="date" className="input py-1.5" value={global.date_range?.start ?? ''} onChange={(e) => setGlobal({ ...global, date_range: { ...global.date_range, start: e.target.value || undefined } })} /></label>
          <label><span className="label">To</span><input type="date" className="input py-1.5" value={global.date_range?.end ?? ''} onChange={(e) => setGlobal({ ...global, date_range: { ...global.date_range, end: e.target.value || undefined } })} /></label>
          {filterCols.length > 0 && <>
            <label><span className="label">Filter</span>
              <select className="input py-1.5" value={fCol} onChange={(e) => { setFCol(e.target.value); setFVal('') }}><option value="">Column…</option>{filterCols.map((c) => <option key={c.name}>{c.name}</option>)}</select></label>
            <label><span className="label">Value</span>
              <select className="input py-1.5 max-w-[200px]" value={fVal} disabled={!fCol} onChange={(e) => setFVal(e.target.value)}><option value="">Value…</option>{distinct.data?.map((d) => <option key={d.value}>{d.value}</option>)}</select></label>
            <button className="btn-secondary py-1.5" disabled={!fCol || !fVal} onClick={addFilter}>Apply</button>
          </>}
          <div className="flex flex-wrap gap-1 items-center">
            {(global.filters ?? []).map((f) => (
              <span key={f.column} className="chip bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">{f.column} = {String(f.value)}
                <button aria-label={`Remove filter ${f.column}`} onClick={() => setGlobal({ ...global, filters: global.filters!.filter((x) => x.column !== f.column) })}><X className="h-3 w-3" /></button></span>
            ))}
            {(global.filters?.length || global.date_range?.start || global.date_range?.end) ? <button className="text-xs text-muted hover:text-fg ml-1" onClick={() => setGlobal({})}>Clear all</button> : null}
          </div>
        </div>
      )}

      {draft.widgets.length === 0 ? (
        <Card><EmptyState title="This dashboard is empty" text="Add widgets: KPI cards, line, bar, pie, donut, area, scatter, heatmap or tables, from any dataset."
          action={can('analyst') && <button className="btn-primary" onClick={() => { if (!editing) setParams({ edit: '1' }); setModal({ index: null }) }}><Plus className="h-4 w-4" /> Add widget</button>} /></Card>
      ) : (
        <div className="grid grid-cols-12 gap-4">
          {draft.widgets.map((w, i) => (
            <WidgetCard key={w.id ?? `new-${i}`} w={w} global={global} editing={editing}
              batch={w.id && !dirtyIdx.has(w) ? batch.data?.[w.id] : undefined}
              onEdit={() => setModal({ index: i })}
              onRemove={() => setWidgets(draft.widgets.filter((_, j) => j !== i))}
              onMove={(d) => { const ws = [...draft.widgets]; const j = i + d; if (j < 0 || j >= ws.length) return; [ws[i], ws[j]] = [ws[j], ws[i]]; setWidgets(ws) }} />
          ))}
        </div>
      )}
      {modal && (
        <WidgetModal initial={modal.index === null ? null : draft.widgets[modal.index]} onClose={() => setModal(null)}
          onSave={(w) => {
            const ws = [...draft.widgets]
            if (modal.index === null) ws.push(w); else ws[modal.index] = w
            setDirtyIdx(new Set([...dirtyIdx, w])); setWidgets(ws); setModal(null)
          }} />
      )}
    </div>
  )
}
