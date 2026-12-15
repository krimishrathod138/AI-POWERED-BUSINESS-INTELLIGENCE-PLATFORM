import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, History, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { DataTable } from '../components/DataTable'
import { Badge, Card, EmptyState, ErrorState, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { api, downloadFile, errorMessage } from '../services/api'
import { fmtBytes, fmtDate, titleCase } from '../utils/format'
import { reportFilename, type Report } from './Reports'

export default function ExportHistory() {
  const { wsId, can } = useWorkspace()
  const qc = useQueryClient()
  const toast = useToast()
  const [fmt, setFmt] = useState('all')
  const q = useQuery({ queryKey: ['reports', wsId], enabled: !!wsId, queryFn: async () => (await api.get<Report[]>(`/workspaces/${wsId}/reports`)).data })
  const del = useMutation({
    mutationFn: async (id: string) => api.delete(`/workspaces/${wsId}/reports/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['reports', wsId] }); toast('success', 'Report deleted') },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const rows = (q.data ?? []).filter((r) => fmt === 'all' || r.format === fmt)
  const byId = new Map(rows.map((r) => [r.id, r]))

  return (
    <div>
      <PageHeader icon={<History className="h-5 w-5" />} title="Export history" subtitle="Every generated report in this workspace, with who created it and when."
        actions={<select className="input py-1.5 w-auto" value={fmt} onChange={(e) => setFmt(e.target.value)} aria-label="Format filter">
          <option value="all">All formats</option><option value="pdf">PDF</option><option value="xlsx">Excel</option><option value="csv">CSV</option></select>} />
      <Card>
        {q.isLoading ? <Spinner /> : q.isError ? <ErrorState message={errorMessage(q.error)} retry={() => q.refetch()} />
          : !rows.length ? <EmptyState title="No exports" text="Reports you generate appear here." />
          : <DataTable columns={['title', 'format', 'sections', 'size', 'created_by', 'created', 'actions']} maxHeight={640}
              rows={rows.map((r) => ({ id: r.id, title: r.title, format: r.format, sections: r.sections?.length ?? 0, size: fmtBytes(r.file_size), created_by: r.created_by ?? '—', created: fmtDate(r.created_at, true), actions: r.id }))}
              render={{
                format: (v: string) => <Badge tone="accent">{v.toUpperCase()}</Badge>,
                sections: (v: number, row) => <span title={byId.get(row.id)?.sections.map(titleCase).join(', ')}>{v}</span>,
                actions: (id: string) => {
                  const r = byId.get(id)!
                  return (
                    <span className="flex gap-1">
                      <button className="btn-ghost p-1.5" aria-label={`Download ${r.title}`} onClick={() => downloadFile(`/workspaces/${wsId}/reports/${id}/download`, reportFilename(r)).catch((e) => toast('error', errorMessage(e)))}><Download className="h-4 w-4" /></button>
                      {can('analyst') && <button className="btn-ghost p-1.5 text-red-600" aria-label={`Delete ${r.title}`} onClick={() => { if (confirm(`Delete "${r.title}"?`)) del.mutate(id) }}><Trash2 className="h-4 w-4" /></button>}
                    </span>
                  )
                },
              }} />}
      </Card>
    </div>
  )
}
