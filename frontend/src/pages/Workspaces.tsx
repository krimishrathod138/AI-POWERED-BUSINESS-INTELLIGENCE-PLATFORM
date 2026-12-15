import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Briefcase, Pencil, Plus, Trash2, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { Badge, Card, EmptyState, Field, Modal, PageHeader, Spinner, Tabs } from '../components/ui'
import { DataTable } from '../components/DataTable'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { api, errorMessage } from '../services/api'
import type { Member, Page, Role } from '../types'
import { fmtDate } from '../utils/format'

export default function Workspaces() {
  const { workspaces, current, select, can, refetch } = useWorkspace()
  const qc = useQueryClient()
  const toast = useToast()
  const [modal, setModal] = useState<null | 'create' | 'rename' | 'delete' | 'invite'>(null)
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const [invite, setInvite] = useState<{ email: string; role: Role }>({ email: '', role: 'analyst' })
  const [tab, setTab] = useState<'members' | 'activity'>('members')
  const wsId = current?.id

  const members = useQuery({ queryKey: ['members', wsId], enabled: !!wsId, queryFn: async () => (await api.get<Member[]>(`/workspaces/${wsId}/members`)).data })
  const activity = useQuery({ queryKey: ['activity', wsId], enabled: !!wsId && tab === 'activity',
    queryFn: async () => (await api.get<Page<any>>(`/workspaces/${wsId}/activity`, { params: { page_size: 50 } })).data })

  const done = (msg: string) => { toast('success', msg); setModal(null); refetch(); qc.invalidateQueries({ queryKey: ['members'] }) }
  const fail = (e: unknown) => toast('error', errorMessage(e))

  const create = useMutation({ mutationFn: () => api.post('/workspaces', { name, description: desc || null }),
    onSuccess: (r) => { select(r.data.id); done('Workspace created') }, onError: fail })
  const rename = useMutation({ mutationFn: () => api.patch(`/workspaces/${wsId}`, { name, description: desc || null }), onSuccess: () => done('Workspace updated'), onError: fail })
  const del = useMutation({ mutationFn: () => api.delete(`/workspaces/${wsId}`), onSuccess: () => { localStorage.removeItem('iq-workspace'); done('Workspace deleted') }, onError: fail })
  const add = useMutation({ mutationFn: () => api.post(`/workspaces/${wsId}/members`, invite), onSuccess: () => done('Member added'), onError: fail })
  const setRole = useMutation({ mutationFn: (p: { id: string; role: Role }) => api.patch(`/workspaces/${wsId}/members/${p.id}`, { role: p.role }),
    onSuccess: () => { toast('success', 'Role updated'); qc.invalidateQueries({ queryKey: ['members'] }) }, onError: fail })
  const remove = useMutation({ mutationFn: (id: string) => api.delete(`/workspaces/${wsId}/members/${id}`),
    onSuccess: () => { toast('success', 'Member removed'); qc.invalidateQueries({ queryKey: ['members'] }) }, onError: fail })

  const isAdmin = can('workspace_admin')
  return (
    <div>
      <PageHeader icon={<Briefcase className="h-5 w-5" />} title="Workspaces" subtitle="Each workspace has its own datasets, dashboards, reports and members."
        actions={<button className="btn-primary" onClick={() => { setName(''); setDesc(''); setModal('create') }}><Plus className="h-4 w-4" /> New workspace</button>} />
      {!workspaces.length ? (
        <Card><EmptyState title="No workspaces yet" text="Create a workspace for your company or team to start uploading data." action={<button className="btn-primary" onClick={() => setModal('create')}>Create workspace</button>} /></Card>
      ) : (
        <div className="grid lg:grid-cols-3 gap-4">
          <div className="space-y-3">
            {workspaces.map((w) => (
              <button key={w.id} onClick={() => select(w.id)} className={`card w-full text-left p-4 transition-shadow hover:border-fg/60 ${w.id === wsId ? 'ring-2 ring-accent-500' : ''}`}>
                <div className="flex items-center justify-between gap-2"><span className="font-semibold truncate">{w.name}</span><Badge tone="accent">{w.my_role.replace('_', ' ')}</Badge></div>
                {w.description && <p className="text-xs text-muted mt-1 line-clamp-2">{w.description}</p>}
                <div className="flex gap-4 mt-3 text-xs text-muted"><span>{w.dataset_count} datasets</span><span>{w.dashboard_count} dashboards</span><span>{w.member_count} members</span></div>
              </button>
            ))}
          </div>
          {current && (
            <Card className="lg:col-span-2" title={current.name} subtitle={`Created ${fmtDate(current.created_at)}`}
              actions={isAdmin && <>
                <button className="btn-ghost p-2" aria-label="Rename" onClick={() => { setName(current.name); setDesc(current.description ?? ''); setModal('rename') }}><Pencil className="h-4 w-4" /></button>
                <button className="btn-ghost p-2 text-red-600" aria-label="Delete" onClick={() => setModal('delete')}><Trash2 className="h-4 w-4" /></button>
              </>}>
              <Tabs tabs={[{ value: 'members', label: 'Members & permissions' }, { value: 'activity', label: 'Activity history' }]} value={tab} onChange={setTab} />
              <div className="mt-4">
                {tab === 'members' && (
                  <>
                    {isAdmin && <div className="flex justify-end mb-3"><button className="btn-secondary" onClick={() => setModal('invite')}><UserPlus className="h-4 w-4" /> Add member</button></div>}
                    {members.isLoading ? <Spinner /> : (
                      <div className="divide-y divide-line">
                        {members.data?.map((m) => (
                          <div key={m.id} className="flex flex-wrap items-center gap-3 py-3">
                            <span className="h-8 w-8 rounded-[3px] bg-surface2 grid place-items-center text-sm font-semibold">{m.full_name[0]}</span>
                            <div className="flex-1 min-w-0"><div className="text-sm font-medium truncate">{m.full_name}</div><div className="text-xs text-muted truncate">{m.email}</div></div>
                            {isAdmin ? (
                              <select className="input py-1 w-auto" value={m.role} aria-label={`Role for ${m.email}`} onChange={(e) => setRole.mutate({ id: m.id, role: e.target.value as Role })}>
                                <option value="workspace_admin">Workspace admin</option><option value="analyst">Analyst</option><option value="viewer">Viewer</option>
                              </select>
                            ) : <Badge>{m.role.replace('_', ' ')}</Badge>}
                            {isAdmin && <button className="btn-ghost p-2 text-red-600" aria-label={`Remove ${m.email}`} onClick={() => remove.mutate(m.id)}><Trash2 className="h-4 w-4" /></button>}
                          </div>
                        ))}
                      </div>
                    )}
                    <p className="text-xs text-muted mt-3"><b>Admin</b>: manage members & workspace · <b>Analyst</b>: upload, clean, build dashboards, run models · <b>Viewer</b>: read-only access and AI questions.</p>
                  </>
                )}
                {tab === 'activity' && (activity.isLoading ? <Spinner /> : (
                  <DataTable columns={['when', 'action', 'user', 'details']} dense maxHeight={420}
                    rows={(activity.data?.items ?? []).map((a) => ({ when: fmtDate(a.created_at, true), action: a.action, user: a.user_email ?? '—', details: a.details ? JSON.stringify(a.details).slice(0, 80) : '' }))} />
                ))}
              </div>
            </Card>
          )}
        </div>
      )}

      <Modal open={modal === 'create' || modal === 'rename'} onClose={() => setModal(null)} title={modal === 'create' ? 'New workspace' : 'Edit workspace'}
        footer={<><button className="btn-secondary" onClick={() => setModal(null)}>Cancel</button>
          <button className="btn-primary" disabled={name.trim().length < 2} onClick={() => (modal === 'create' ? create.mutate() : rename.mutate())}>Save</button></>}>
        <div className="space-y-3">
          <Field label="Name"><input className="input" autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Acme Retail" /></Field>
          <Field label="Description"><textarea className="input" rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} /></Field>
        </div>
      </Modal>
      <Modal open={modal === 'delete'} onClose={() => setModal(null)} title="Delete workspace"
        footer={<><button className="btn-secondary" onClick={() => setModal(null)}>Cancel</button><button className="btn-danger" onClick={() => del.mutate()}>Delete permanently</button></>}>
        <p className="text-sm">This permanently deletes <b>{current?.name}</b> including all datasets, uploaded files, dashboards, conversations and reports. This cannot be undone.</p>
      </Modal>
      <Modal open={modal === 'invite'} onClose={() => setModal(null)} title="Add member"
        footer={<><button className="btn-secondary" onClick={() => setModal(null)}>Cancel</button><button className="btn-primary" onClick={() => add.mutate()}>Add</button></>}>
        <div className="space-y-3">
          <Field label="Email of a registered user"><input className="input" type="email" value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} /></Field>
          <Field label="Role"><select className="input" value={invite.role} onChange={(e) => setInvite({ ...invite, role: e.target.value as Role })}>
            <option value="viewer">Viewer</option><option value="analyst">Analyst</option><option value="workspace_admin">Workspace admin</option></select></Field>
        </div>
      </Modal>
    </div>
  )
}
