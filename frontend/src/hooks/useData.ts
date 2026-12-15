import { useQuery } from '@tanstack/react-query'
import { useWorkspace } from '../context/WorkspaceContext'
import { api } from '../services/api'
import type { Dataset, Page } from '../types'

export function useDatasets() {
  const { wsId } = useWorkspace()
  return useQuery({
    queryKey: ['datasets', wsId],
    enabled: !!wsId,
    queryFn: async () => (await api.get<Page<Dataset>>(`/workspaces/${wsId}/datasets`, { params: { page_size: 200 } })).data.items,
    refetchInterval: (q) => (q.state.data?.some((d) => d.status === 'processing') ? 1500 : false),
  })
}

export function useDataset(id: string | null | undefined) {
  const { wsId } = useWorkspace()
  return useQuery({
    queryKey: ['dataset', wsId, id],
    enabled: !!wsId && !!id,
    queryFn: async () => (await api.get<Dataset>(`/workspaces/${wsId}/datasets/${id}`)).data,
    refetchInterval: (q) => (q.state.data?.status === 'processing' ? 1500 : false),
  })
}

export function useOverview() {
  const { wsId } = useWorkspace()
  return useQuery({ queryKey: ['overview', wsId], enabled: !!wsId, queryFn: async () => (await api.get(`/workspaces/${wsId}/analytics/overview`)).data })
}

/** Selected dataset id persisted in the URL search param `ds` or picks the first ready dataset. */
export function pickDefault(datasets: Dataset[] | undefined, preferKind?: string): string | null {
  // Prefer the largest dataset of the requested kind (e.g. the main sales table over a small test extract).
  const ready = (datasets ?? []).filter((d) => d.status === 'ready').sort((a, b) => (b.row_count ?? 0) - (a.row_count ?? 0))
  return (preferKind && ready.find((d) => d.kind === preferKind)?.id) || ready[0]?.id || null
}
