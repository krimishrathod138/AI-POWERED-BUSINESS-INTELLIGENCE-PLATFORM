import { useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { AlertTriangle, CheckCircle2, FileSpreadsheet, Loader2, Upload, UploadCloud, X } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { DataTable } from '../components/DataTable'
import { Badge, Card, EmptyState, Field, PageHeader } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { api, errorMessage } from '../services/api'
import { fmtBytes, fmtDate } from '../utils/format'

const MAX_MB = 50
const ALLOWED = ['.csv', '.xlsx', '.xls']

interface Staged {
  upload_id: string; filename: string; file_type: string; file_size: number; sheets: string[]; selected_sheet: string | null
  duplicate_of: { id: string; name: string } | null; columns: { name: string; semantic_type: string; dtype: string }[]; rows: any[]; preview_row_count: number
  ingestion_notes?: string[]
}

export default function UploadData() {
  const { wsId, can } = useWorkspace()
  const toast = useToast()
  const qc = useQueryClient()
  const nav = useNavigate()
  const input = useRef<HTMLInputElement>(null)
  const [drag, setDrag] = useState(false)
  const [progress, setProgress] = useState<number | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [staged, setStaged] = useState<Staged | null>(null)
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const [sheet, setSheet] = useState<string | null>(null)
  const [importing, setImporting] = useState(false)
  const history = useQuery({ queryKey: ['upload-history', wsId], enabled: !!wsId, queryFn: async () => (await api.get(`/workspaces/${wsId}/uploads/history`)).data as any[] })

  const handle = async (file: File) => {
    setErr(null); setStaged(null)
    const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
    if (!ALLOWED.includes(ext)) return setErr(`Unsupported file type ${ext}. Use CSV, XLSX or XLS.`)
    if (file.size > MAX_MB * 1024 * 1024) return setErr(`File is ${fmtBytes(file.size)}; the limit is ${MAX_MB} MB.`)
    const fd = new FormData()
    fd.append('file', file)
    setProgress(0)
    try {
      const r = await api.post<Staged>(`/workspaces/${wsId}/uploads`, fd, { onUploadProgress: (e) => setProgress(e.total ? Math.round((100 * e.loaded) / e.total) : null) })
      setStaged(r.data)
      setSheet(r.data.selected_sheet)
      setName(file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '))
    } catch (e) { setErr(errorMessage(e, 'Upload failed')) } finally { setProgress(null) }
  }

  const changeSheet = async (s: string) => {
    setSheet(s)
    try {
      const r = await api.get(`/workspaces/${wsId}/uploads/${staged!.upload_id}/preview`, { params: { sheet: s } })
      setStaged({ ...staged!, ...r.data })
    } catch (e) { toast('error', errorMessage(e)) }
  }

  const doImport = async () => {
    if (!staged) return
    setImporting(true)
    try {
      const r = await api.post(`/workspaces/${wsId}/uploads/${staged.upload_id}/import`, { name, description: desc || null, sheet, allow_duplicate: !!staged.duplicate_of })
      toast('success', `“${name}” imported – profiling in progress`)
      qc.invalidateQueries()
      nav(`/app/datasets/${r.data.id}`)
    } catch (e) { toast('error', errorMessage(e)) } finally { setImporting(false) }
  }

  const onDrop = (e: DragEvent) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f) handle(f) }

  if (!can('analyst')) return <EmptyState title="Read-only access" text="Viewers cannot upload data. Ask a workspace admin for the Analyst role." />
  return (
    <div>
      <PageHeader icon={<Upload className="h-5 w-5" />} title="Upload data" subtitle="CSV, XLSX or XLS up to 50 MB. Your original file is stored unchanged." />
      <div className="grid xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 space-y-4">
          {!staged && (
            <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={onDrop}
              className={clsx('card border-2 border-dashed flex flex-col items-center justify-center text-center p-10 transition-colors', drag ? 'border-indigo-500 bg-indigo-500/5' : 'border-line')}>
              <UploadCloud className="h-10 w-10 text-indigo-500" />
              <h2 className="mt-3 font-semibold">Drag & drop your file here</h2>
              <p className="text-sm text-muted mt-1">Sales reports, expenses, customer or product lists…</p>
              <button className="btn-primary mt-4" onClick={() => input.current?.click()} disabled={progress !== null}>
                {progress !== null ? <><Loader2 className="h-4 w-4 animate-spin" /> Uploading {progress}%</> : 'Choose file'}
              </button>
              <input ref={input} type="file" accept=".csv,.xlsx,.xls" className="hidden" data-testid="file-input" onChange={(e) => { const f = e.target.files?.[0]; if (f) handle(f); e.target.value = '' }} />
              {progress !== null && <div className="w-full max-w-xs h-1.5 bg-surface2 rounded-full mt-4 overflow-hidden"><div className="h-full bg-indigo-500 transition-all" style={{ width: `${progress}%` }} /></div>}
              <p className="text-xs text-muted mt-4">Sample files: <code>data/sample/Sales_Report.xlsx</code>, <code>Expenses.xlsx</code>, <code>Customer_Data.xlsx</code>, <code>Product_Data.xlsx</code></p>
            </div>
          )}
          {err && <div className="card p-4 flex gap-3 text-sm text-red-700 dark:text-red-300" role="alert"><AlertTriangle className="h-5 w-5 shrink-0" />{err}</div>}
          {staged && (
            <Card title={<span className="flex items-center gap-2"><FileSpreadsheet className="h-4 w-4 text-emerald-600" />{staged.filename}</span>}
              subtitle={`${staged.file_type.toUpperCase()} · ${fmtBytes(staged.file_size)} · previewing first ${staged.preview_row_count} rows`}
              actions={<button className="btn-ghost p-2" aria-label="Cancel" onClick={() => setStaged(null)}><X className="h-4 w-4" /></button>}>
              {staged.duplicate_of && (
                <div className="mb-4 rounded-lg bg-amber-50 dark:bg-amber-500/10 text-amber-900 dark:text-amber-200 text-sm px-3 py-2 flex gap-2">
                  <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" /> This exact file was already imported as “{staged.duplicate_of.name}”. Importing again creates a separate dataset.
                </div>
              )}
              <div className="grid sm:grid-cols-2 gap-3 mb-4">
                <Field label="Dataset name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
                {staged.sheets.length > 0 && (
                  <Field label="Worksheet"><select className="input" value={sheet ?? ''} onChange={(e) => changeSheet(e.target.value)}>{staged.sheets.map((s) => <option key={s}>{s}</option>)}</select></Field>
                )}
                <div className="sm:col-span-2"><Field label="Description (optional)"><input className="input" value={desc} onChange={(e) => setDesc(e.target.value)} /></Field></div>
              </div>
              {!!staged.ingestion_notes?.length && (
                <div className="mb-3 rounded-lg bg-indigo-500/5 border border-indigo-500/20 text-sm px-3 py-2" data-testid="ingestion-notes">
                  <div className="font-medium mb-0.5">Sheet layout detected</div>
                  <ul className="list-disc pl-5 text-muted">{staged.ingestion_notes.map((n) => <li key={n}>{n}</li>)}</ul>
                </div>
              )}
              <div className="flex flex-wrap gap-1.5 mb-3">
                {staged.columns.map((c) => <Badge key={c.name} tone={c.semantic_type === 'numeric' ? 'indigo' : c.semantic_type === 'date' ? 'cyan' : c.semantic_type === 'identifier' ? 'amber' : 'gray'}>{c.name}: {c.semantic_type}</Badge>)}
              </div>
              <DataTable columns={staged.columns.map((c) => c.name)} rows={staged.rows} maxHeight={320} dense />
              <div className="flex justify-end gap-2 mt-4">
                <button className="btn-secondary" onClick={() => setStaged(null)}>Cancel</button>
                <button className="btn-primary" disabled={!name.trim() || importing} onClick={doImport}>{importing && <Loader2 className="h-4 w-4 animate-spin" />} Import dataset</button>
              </div>
            </Card>
          )}
        </div>
        <Card title="Upload history" subtitle="Most recent first">
          {!history.data?.length ? <p className="text-sm text-muted">No uploads yet.</p> : (
            <ul className="divide-y divide-line -my-2">
              {history.data.slice(0, 12).map((h) => (
                <li key={h.dataset_id} className="py-2 flex items-start gap-2">
                  {h.status === 'ready' ? <CheckCircle2 className="h-4 w-4 text-emerald-600 mt-0.5" /> : h.status === 'failed' ? <AlertTriangle className="h-4 w-4 text-red-500 mt-0.5" /> : <Loader2 className="h-4 w-4 animate-spin text-indigo-500 mt-0.5" />}
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium truncate">{h.name}</div>
                    <div className="text-xs text-muted truncate">{h.filename} · {fmtBytes(h.file_size)} · {fmtDate(h.uploaded_at, true)}</div>
                    {h.error && <div className="text-xs text-red-600">{h.error}</div>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  )
}
