import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, LayoutDashboard, Plus, Trash2, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Card, EmptyState, ErrorState, Field, Modal, PageHeader, Skeleton } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { api, errorMessage } from '../services/api'
import type { Dashboard } from '../types'
import { fmtDate } from '../utils/format'

export default function Dashboards() {
  const { wsId, can } = useWorkspace()
  const qc = useQueryClient()
  const nav = useNavigate()
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)
  const key = ['dashboards', wsId]
  const list = useQuery({ queryKey: key, enabled: !!wsId, queryFn: async () => (await api.get<Dashboard[]>(`/workspaces/${wsId}/dashboards`)).data })
  const done = () => qc.invalidateQueries({ queryKey: key })

  const create = useMutation({
    mutationFn: async () => (await api.post<Dashboard>(`/workspaces/${wsId}/dashboards`, { name, description: desc || null, widgets: [] })).data,
    onSuccess: (d) => { done(); setOpen(false); nav(`/app/dashboards/${d.id}?edit=1`) },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const dup = useMutation({
    mutationFn: async (id: string) => (await api.post(`/workspaces/${wsId}/dashboards/${id}/duplicate`)).data,
    onSuccess: () => { done(); toast('success', 'Dashboard duplicated') }, onError: (e) => toast('error', errorMessage(e)),
  })
  const del = useMutation({
    mutationFn: async (id: string) => api.delete(`/workspaces/${wsId}/dashboards/${id}`),
    onSuccess: () => { done(); toast('success', 'Dashboard deleted') }, onError: (e) => toast('error', errorMessage(e)),
  })
  const imp = useMutation({
    mutationFn: async (file: File) => {
      let body: unknown
      try { body = JSON.parse(await file.text()) } catch { throw new Error('File is not valid JSON') }
      return (await api.post<Dashboard>(`/workspaces/${wsId}/dashboards/import`, body)).data
    },
    onSuccess: (d) => { done(); toast('success', `Imported "${d.name}"`) }, onError: (e) => toast('error', errorMessage(e)),
  })

  return (
    <div>
      <PageHeader icon={<LayoutDashboard className="h-5 w-5" />} title="Dashboard builder" subtitle="Build, save and share interactive dashboards. Configurations are stored server-side."
        actions={can('analyst') && <>
          <input ref={fileRef} type="file" accept="application/json,.json" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) imp.mutate(f); e.target.value = '' }} />
          <button className="btn-secondary" onClick={() => fileRef.current?.click()}><Upload className="h-4 w-4" /> Import</button>
          <button className="btn-primary" onClick={() => { setName(''); setDesc(''); setOpen(true) }}><Plus className="h-4 w-4" /> New dashboard</button>
        </>} />
      {list.isLoading ? <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-32" />)}</div>
        : list.isError ? <Card><ErrorState message={errorMessage(list.error)} retry={() => list.refetch()} /></Card>
        : !list.data?.length ? <Card><EmptyState title="No dashboards yet" text="Create a dashboard and add charts from any dataset in this workspace."
            action={can('analyst') && <button className="btn-primary" onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> New dashboard</button>} /></Card>
        : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {list.data.map((d) => (
              <div key={d.id} className="card p-4 flex flex-col hover:border-fg/60 transition-shadow">
                <Link to={`/app/dashboards/${d.id}`} className="font-semibold hover:text-accent-600 dark:hover:text-accent-300 truncate">{d.name}</Link>
                <p className="text-sm text-muted mt-1 line-clamp-2 min-h-[2.5rem]">{d.description || 'No description'}</p>
                <div className="flex items-center justify-between mt-3 text-xs text-muted">
                  <span>{d.widget_count} widgets · updated {fmtDate(d.updated_at)}</span>
                  {can('analyst') && (
                    <span className="flex gap-1">
                      <button className="btn-ghost p-1.5" title="Duplicate" aria-label={`Duplicate ${d.name}`} onClick={() => dup.mutate(d.id)}><Copy className="h-4 w-4" /></button>
                      <button className="btn-ghost p-1.5 text-red-600" title="Delete" aria-label={`Delete ${d.name}`}
                        onClick={() => { if (confirm(`Delete dashboard "${d.name}"? This cannot be undone.`)) del.mutate(d.id) }}><Trash2 className="h-4 w-4" /></button>
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      <Modal open={open} onClose={() => setOpen(false)} title="New dashboard"
        footer={<><button className="btn-secondary" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn-primary" disabled={!name.trim() || create.isPending} onClick={() => create.mutate()}>Create</button></>}>
        <div className="space-y-3">
          <Field label="Name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} autoFocus maxLength={160} /></Field>
          <Field label="Description (optional)"><textarea className="input" rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} /></Field>
        </div>
      </Modal>
    </div>
  )
}
