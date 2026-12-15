import { useMutation } from '@tanstack/react-query'
import { KeyRound, UserCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Badge, Card, Field, PageHeader } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { api, errorMessage } from '../services/api'
import type { User } from '../types'
import { fmtDate, titleCase } from '../utils/format'

export default function Profile() {
  const { user, setUser, logout } = useAuth()
  const { workspaces } = useWorkspace()
  const toast = useToast()
  const [name, setName] = useState(user?.full_name ?? '')
  const [job, setJob] = useState(user?.job_title ?? '')
  const [cur, setCur] = useState('')
  const [pw, setPw] = useState('')
  const [pw2, setPw2] = useState('')
  useEffect(() => { setName(user?.full_name ?? ''); setJob(user?.job_title ?? '') }, [user])

  const save = useMutation({
    mutationFn: async () => (await api.patch<User>('/users/me', { full_name: name.trim(), job_title: job.trim() || null })).data,
    onSuccess: (u) => { setUser(u); toast('success', 'Profile updated') }, onError: (e) => toast('error', errorMessage(e)),
  })
  const change = useMutation({
    mutationFn: async () => api.post('/auth/change-password', { current_password: cur, new_password: pw }),
    onSuccess: async () => { toast('success', 'Password changed. Please sign in again.'); await logout() },
    onError: (e) => toast('error', errorMessage(e)),
  })
  if (!user) return null
  const pwError = pw && pw.length < 8 ? 'At least 8 characters' : pw2 && pw !== pw2 ? 'Passwords do not match' : null

  return (
    <div className="max-w-3xl">
      <PageHeader icon={<UserCircle className="h-5 w-5" />} title="Your profile" subtitle={user.email} />
      <div className="space-y-4">
        <Card title="Account">
          <div className="flex flex-wrap gap-2 mb-4 text-xs">
            <Badge tone={user.role === 'super_admin' ? 'accent' : 'gray'}>{user.role === 'super_admin' ? 'Super admin' : 'User'}</Badge>
            <span className="text-muted">Member since {fmtDate(user.created_at)}{user.last_login_at ? ` · last sign-in ${fmtDate(user.last_login_at, true)}` : ''}</span>
          </div>
          <form className="grid sm:grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
            <Field label="Full name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} minLength={2} maxLength={120} required /></Field>
            <Field label="Job title"><input className="input" value={job} onChange={(e) => setJob(e.target.value)} maxLength={120} /></Field>
            <Field label="Email"><input className="input" value={user.email} disabled /></Field>
            <div className="flex items-end"><button className="btn-primary" disabled={save.isPending || name.trim().length < 2}>Save changes</button></div>
          </form>
        </Card>
        <Card title={<span className="flex items-center gap-2"><KeyRound className="h-4 w-4" /> Change password</span>} subtitle="All other sessions are signed out when you change your password.">
          <form className="grid sm:grid-cols-3 gap-3" onSubmit={(e) => { e.preventDefault(); if (!pwError) change.mutate() }}>
            <Field label="Current password"><input type="password" className="input" value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" required /></Field>
            <Field label="New password"><input type="password" className="input" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" required /></Field>
            <Field label="Confirm new password" hint={pwError ?? undefined}><input type="password" className="input" value={pw2} onChange={(e) => setPw2(e.target.value)} autoComplete="new-password" required /></Field>
            <div><button className="btn-primary" disabled={change.isPending || !cur || !pw || pw !== pw2 || !!pwError}>Update password</button></div>
          </form>
        </Card>
        <Card title="Workspace memberships">
          <ul className="divide-y divide-line -my-2">
            {workspaces.map((w) => <li key={w.id} className="py-2 flex justify-between text-sm"><span>{w.name}</span><Badge>{titleCase(w.my_role)}</Badge></li>)}
            {!workspaces.length && <li className="py-2 text-sm text-muted">No workspaces.</li>}
          </ul>
        </Card>
      </div>
    </div>
  )
}
