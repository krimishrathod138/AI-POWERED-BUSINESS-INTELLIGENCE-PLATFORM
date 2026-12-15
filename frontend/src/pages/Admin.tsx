import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Search, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { DataTable } from '../components/DataTable'
import { Badge, Card, ErrorState, KpiCard, PageHeader, Spinner, Tabs } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { api, errorMessage } from '../services/api'
import type { Page, User } from '../types'
import { fmtBytes, fmtDate, fmtNumber } from '../utils/format'

interface Audit { id: string; action: string; user_email: string | null; entity_type: string | null; entity_id: string | null; details: any; ip_address: string | null; created_at: string }

export default function Admin() {
  const { user } = useAuth()
  const qc = useQueryClient()
  const toast = useToast()
  const [tab, setTab] = useState<'users' | 'audit'>('users')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [apage, setApage] = useState(1)
  const isAdmin = user?.role === 'super_admin'
  const stats = useQuery({ queryKey: ['admin-stats'], enabled: isAdmin, queryFn: async () => (await api.get('/admin/stats')).data })
  const users = useQuery({ queryKey: ['admin-users', q, page], enabled: isAdmin, placeholderData: keepPreviousData,
    queryFn: async () => (await api.get<Page<User>>('/admin/users', { params: { q: q || undefined, page, page_size: 25 } })).data })
  const audit = useQuery({ queryKey: ['admin-audit', apage], enabled: isAdmin && tab === 'audit', placeholderData: keepPreviousData,
    queryFn: async () => (await api.get<Page<Audit>>('/admin/audit-logs', { params: { page: apage, page_size: 50 } })).data })
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: string; body: Partial<Pick<User, 'role' | 'is_active'>> }) => (await api.patch(`/admin/users/${id}`, body)).data,
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-users'] }); qc.invalidateQueries({ queryKey: ['admin-stats'] }); toast('success', 'User updated') },
    onError: (e) => toast('error', errorMessage(e)),
  })
  if (!isAdmin) return <Navigate to="/app" replace />
  const pager = (p: number, total: number, size: number, set: (n: number) => void) => (
    <div className="flex items-center justify-end gap-2 mt-3 text-sm">
      <span className="text-muted">Page {p} of {Math.max(1, Math.ceil(total / size))}</span>
      <button className="btn-secondary py-1" disabled={p <= 1} onClick={() => set(p - 1)}>Previous</button>
      <button className="btn-secondary py-1" disabled={p * size >= total} onClick={() => set(p + 1)}>Next</button>
    </div>
  )

  return (
    <div>
      <PageHeader icon={<ShieldCheck className="h-5 w-5" />} title="Administration" subtitle="Platform-wide users and audit trail (super admin only)." />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <KpiCard label="Users" value={fmtNumber(stats.data?.users)} hint={`${fmtNumber(stats.data?.active_users)} active`} />
        <KpiCard label="Workspaces" value={fmtNumber(stats.data?.workspaces)} />
        <KpiCard label="Datasets" value={fmtNumber(stats.data?.datasets)} />
        <KpiCard label="Uploaded data" value={stats.data ? fmtBytes(stats.data.storage_bytes) : '—'} />
      </div>
      <Tabs tabs={[{ value: 'users', label: 'Users' }, { value: 'audit', label: 'Audit log' }]} value={tab} onChange={setTab} />
      <Card className="mt-4">
        {tab === 'users' ? (
          <>
            <div className="relative max-w-sm mb-3">
              <Search className="h-4 w-4 absolute left-3 top-2.5 text-muted" />
              <input className="input pl-9" placeholder="Search name or email" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} aria-label="Search users" />
            </div>
            {users.isLoading ? <Spinner /> : users.isError ? <ErrorState message={errorMessage(users.error)} /> : (
              <>
                <DataTable columns={['name', 'email', 'role', 'status', 'last_login', 'created', 'actions']}
                  rows={users.data!.items.map((u) => ({ id: u.id, name: u.full_name, email: u.email, role: u.role, status: u.is_active, last_login: fmtDate(u.last_login_at, true), created: fmtDate(u.created_at), actions: u.id }))}
                  render={{
                    role: (v: string) => <Badge tone={v === 'super_admin' ? 'accent' : 'gray'}>{v === 'super_admin' ? 'Super admin' : 'User'}</Badge>,
                    status: (v: boolean) => <Badge tone={v ? 'green' : 'red'}>{v ? 'Active' : 'Disabled'}</Badge>,
                    actions: (id: string) => {
                      const u = users.data!.items.find((x) => x.id === id)!
                      if (u.id === user!.id) return <span className="text-xs text-muted">You</span>
                      return (
                        <span className="flex gap-1">
                          <button className="btn-ghost text-xs py-1" onClick={() => update.mutate({ id, body: { role: u.role === 'super_admin' ? 'user' : 'super_admin' } })}>
                            {u.role === 'super_admin' ? 'Revoke admin' : 'Make admin'}</button>
                          <button className={`btn-ghost text-xs py-1 ${u.is_active ? 'text-red-600' : ''}`} onClick={() => update.mutate({ id, body: { is_active: !u.is_active } })}>
                            {u.is_active ? 'Disable' : 'Enable'}</button>
                        </span>
                      )
                    },
                  }} />
                {pager(page, users.data!.total, 25, setPage)}
              </>
            )}
          </>
        ) : audit.isLoading ? <Spinner /> : audit.isError ? <ErrorState message={errorMessage(audit.error)} /> : (
          <>
            <DataTable dense maxHeight={640} columns={['time', 'action', 'user', 'entity', 'details', 'ip']}
              rows={audit.data!.items.map((a) => ({ time: fmtDate(a.created_at, true), action: a.action, user: a.user_email ?? '—', entity: a.entity_type ? `${a.entity_type}` : '—', details: a.details ? JSON.stringify(a.details) : '', ip: a.ip_address ?? '—' }))}
              render={{ action: (v: string) => <code className="text-xs">{v}</code>, details: (v: string) => <span className="text-xs text-muted block max-w-[360px] truncate" title={v}>{v}</span> }} />
            {pager(apage, audit.data!.total, 50, setApage)}
          </>
        )}
      </Card>
    </div>
  )
}
