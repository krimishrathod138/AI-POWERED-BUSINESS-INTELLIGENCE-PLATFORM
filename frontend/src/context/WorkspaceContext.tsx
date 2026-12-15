import { useQuery } from '@tanstack/react-query'
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../services/api'
import type { Role, Workspace } from '../types'

interface WsState {
  workspaces: Workspace[]
  current: Workspace | null
  wsId: string | null
  role: Role | null
  can: (min: Role) => boolean
  select: (id: string) => void
  loading: boolean
  refetch: () => void
}

const RANK: Record<Role, number> = { viewer: 1, analyst: 2, workspace_admin: 3 }
const Ctx = createContext<WsState | null>(null)

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const q = useQuery({ queryKey: ['workspaces'], queryFn: async () => (await api.get<Workspace[]>('/workspaces')).data })
  const [selected, setSelected] = useState<string | null>(() => {
    try { return localStorage.getItem('iq-workspace') } catch { return null }
  })
  const workspaces = useMemo(() => q.data ?? [], [q.data])
  const current = workspaces.find((w) => w.id === selected) ?? workspaces[0] ?? null

  useEffect(() => {
    if (current && current.id !== selected) setSelected(current.id)
  }, [current, selected])

  const value = useMemo<WsState>(() => ({
    workspaces,
    current,
    wsId: current?.id ?? null,
    role: current?.my_role ?? null,
    can: (min) => !!current && RANK[current.my_role] >= RANK[min],
    select: (id) => {
      setSelected(id)
      try { localStorage.setItem('iq-workspace', id) } catch { /* ignore */ }
    },
    loading: q.isLoading,
    refetch: () => { q.refetch() },
  }), [workspaces, current, q])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useWorkspace() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useWorkspace outside WorkspaceProvider')
  return c
}
