import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Database, Download, Eye, Loader2, Search, Trash2, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, EmptyState, ErrorState, Modal, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { useDatasets } from '../hooks/useData'
import { api, downloadFile, errorMessage } from '../services/api'
import type { Dataset } from '../types'
import { fmtBytes, fmtDate, fmtNumber } from '../utils/format'

export const kindTone = (k?: string | null) => (k === 'sales' ? 'indigo' : k === 'expenses' ? 'amber' : k === 'customers' ? 'cyan' : k === 'products' ? 'green' : 'gray') as any

export default function Datasets() {
  const { wsId, can } = useWorkspace()
  const { data, isLoading, isError, error, refetch } = useDatasets()
  const [q, setQ] = useState('')
  const [del, setDel] = useState<Dataset | null>(null)
  const qc = useQueryClient()
  const toast = useToast()
  const remove = useMutation({
    mutationFn: (id: string) => api.delete(`/workspaces/${wsId}/datasets/${id}`),
    onSuccess: () => { toast('success', 'Dataset deleted'); setDel(null); qc.invalidateQueries() },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const rows = (data ?? []).filter((d) => !q || `${d.name} ${d.original_filename}`.toLowerCase().includes(q.toLowerCase()))
  return (
    <div>
      <PageHeader icon={<Database className="h-5 w-5" />} title="Dataset library" subtitle="All datasets in this workspace. Originals are preserved; cleaning creates new versions."
        actions={can('analyst') && <Link to="/app/upload" className="btn-primary"><Upload className="h-4 w-4" /> Upload data</Link>} />
      <Card bodyClass="p-0">
        <div className="p-4 border-b border-line">
          <label className="relative block max-w-sm">
            <Search className="h-4 w-4 absolute left-3 top-2.5 text-muted" aria-hidden />
            <input className="input pl-9" placeholder="Search datasets…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search datasets" />
          </label>
        </div>
        {isLoading ? <Spinner /> : isError ? <ErrorState message={errorMessage(error)} retry={refetch} /> : rows.length === 0 ? (
          <EmptyState title="No datasets" text="Upload CSV or Excel files to get started." action={can('analyst') && <Link to="/app/upload" className="btn-primary">Upload data</Link>} />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-left">
              <thead className="bg-surface2 text-xs text-muted">
                <tr>{['Name', 'Type', 'Rows', 'Columns', 'Quality', 'Version', 'Source file', 'Uploaded', ''].map((h) => <th key={h} className="px-4 py-2 font-semibold whitespace-nowrap">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((d) => (
                  <tr key={d.id} className="hover:bg-surface2/60">
                    <td className="px-4 py-3">
                      <Link to={`/app/datasets/${d.id}`} className="font-medium hover:text-indigo-600">{d.name}</Link>
                      <div className="text-xs text-muted font-mono">{d.table_name}</div>
                    </td>
                    <td className="px-4 py-3">
                      {d.status === 'processing' ? <Badge tone="indigo"><Loader2 className="h-3 w-3 animate-spin" /> processing</Badge>
                        : d.status === 'failed' ? <Badge tone="red">failed</Badge> : <Badge tone={kindTone(d.kind)}>{d.kind}</Badge>}
                    </td>
                    <td className="px-4 py-3 text-sm num">{fmtNumber(d.row_count)}</td>
                    <td className="px-4 py-3 text-sm num">{fmtNumber(d.column_count)}</td>
                    <td className="px-4 py-3 text-sm num">{d.quality_score != null ? `${d.quality_score}%` : '—'}</td>
                    <td className="px-4 py-3 text-sm">{d.version ? `v${d.version}` : '—'}</td>
                    <td className="px-4 py-3 text-xs text-muted">{d.original_filename}{d.sheet_name && ` · ${d.sheet_name}`}<br />{fmtBytes(d.file_size)}</td>
                    <td className="px-4 py-3 text-xs text-muted whitespace-nowrap">{fmtDate(d.created_at)}</td>
                    <td className="px-4 py-3">
                      <div className="flex gap-1 justify-end">
                        <Link to={`/app/datasets/${d.id}`} className="btn-ghost p-2" aria-label="Preview"><Eye className="h-4 w-4" /></Link>
                        <button className="btn-ghost p-2" aria-label="Download original" title="Download original file" onClick={() => downloadFile(`/workspaces/${wsId}/datasets/${d.id}/download?original=true`)}><Download className="h-4 w-4" /></button>
                        {can('analyst') && <button className="btn-ghost p-2 text-red-600" aria-label="Delete" onClick={() => setDel(d)}><Trash2 className="h-4 w-4" /></button>}
                      </div>
                      {d.error && <div className="text-xs text-red-600 max-w-xs">{d.error}</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Modal open={!!del} onClose={() => setDel(null)} title="Delete dataset"
        footer={<><button className="btn-secondary" onClick={() => setDel(null)}>Cancel</button><button className="btn-danger" onClick={() => del && remove.mutate(del.id)}>Delete</button></>}>
        <p className="text-sm">Delete <b>{del?.name}</b>, its original file and all versions? Dashboard widgets using it will also be removed.</p>
      </Modal>
    </div>
  )
}
