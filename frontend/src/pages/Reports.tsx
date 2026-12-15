import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FileBarChart, FileSpreadsheet, FileText, Loader2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, EmptyState, Field, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { api, downloadFile, errorMessage } from '../services/api'
import { fmtBytes, fmtDate, titleCase } from '../utils/format'

export interface Report { id: string; title: string; format: 'pdf' | 'xlsx' | 'csv'; file_size: number; sections: string[]; created_at: string; created_by: string | null }

export const FORMATS = {
  pdf: { label: 'PDF', icon: FileText, desc: 'Formatted executive report with charts and tables' },
  xlsx: { label: 'Excel', icon: FileSpreadsheet, desc: 'One worksheet per section, ready for further analysis' },
  csv: { label: 'CSV', icon: FileBarChart, desc: 'Flat metric/value export' },
} as const

export const reportFilename = (r: Report) => `${r.title.replace(/[^\w-]+/g, '_')}_${r.created_at.slice(0, 10).replace(/-/g, '')}.${r.format}`

export default function Reports() {
  const { wsId, can } = useWorkspace()
  const qc = useQueryClient()
  const toast = useToast()
  const [title, setTitle] = useState('Executive Business Report')
  const [format, setFormat] = useState<Report['format']>('pdf')
  const [chosen, setChosen] = useState<string[] | null>(null)
  const sections = useQuery({ queryKey: ['report-sections'], enabled: !!wsId, queryFn: async () => (await api.get<string[]>(`/workspaces/${wsId}/reports/sections`)).data, staleTime: Infinity })
  const recent = useQuery({ queryKey: ['reports', wsId], enabled: !!wsId, queryFn: async () => (await api.get<Report[]>(`/workspaces/${wsId}/reports`)).data })
  const selected = chosen ?? sections.data ?? []
  const gen = useMutation({
    mutationFn: async () => (await api.post<Report>(`/workspaces/${wsId}/reports`, { title, format, sections: selected })).data,
    onSuccess: async (r) => {
      qc.invalidateQueries({ queryKey: ['reports', wsId] })
      toast('success', `Report generated (${fmtBytes(r.file_size)})`)
      try { await downloadFile(`/workspaces/${wsId}/reports/${r.id}/download`, reportFilename(r)) } catch (e) { toast('error', errorMessage(e)) }
    },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const toggle = (s: string) => setChosen(selected.includes(s) ? selected.filter((x) => x !== s) : [...selected, s])

  return (
    <div>
      <PageHeader icon={<FileBarChart className="h-5 w-5" />} title="Reports" subtitle="Generate PDF, Excel or CSV reports from live workspace data. Every number is computed at generation time." />
      <div className="grid lg:grid-cols-[1fr_380px] gap-4">
        <Card title="Generate a report">
          {!can('analyst') ? <p className="text-sm text-muted">Viewers can download existing reports. Ask an analyst to generate new ones.</p> : (
            <div className="space-y-4">
              <Field label="Title"><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} /></Field>
              <div>
                <span className="label">Format</span>
                <div className="grid sm:grid-cols-3 gap-2">
                  {(Object.keys(FORMATS) as Report['format'][]).map((k) => {
                    const F = FORMATS[k]
                    return (
                      <button key={k} type="button" onClick={() => setFormat(k)} aria-pressed={format === k}
                        className={`text-left rounded-lg border p-3 ${format === k ? 'border-accent-500 bg-accent-500/5 ring-1 ring-accent-500' : 'border-line hover:border-accent-300'}`}>
                        <F.icon className="h-5 w-5 text-accent-600 dark:text-accent-300 mb-1" /><div className="font-medium text-sm">{F.label}</div><div className="text-xs text-muted">{F.desc}</div>
                      </button>
                    )
                  })}
                </div>
              </div>
              <div>
                <span className="label flex justify-between">Sections
                  <span className="space-x-2"><button type="button" className="text-accent-600 dark:text-accent-300" onClick={() => setChosen(sections.data ?? [])}>All</button>
                    <button type="button" className="text-accent-600 dark:text-accent-300" onClick={() => setChosen([])}>None</button></span></span>
                {sections.isLoading ? <Spinner /> : (
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
                    {sections.data?.map((s) => (
                      <label key={s} className="flex items-center gap-2 text-sm rounded-md border border-line px-2.5 py-1.5 cursor-pointer hover:bg-surface2">
                        <input type="checkbox" checked={selected.includes(s)} onChange={() => toggle(s)} />{titleCase(s)}
                      </label>
                    ))}
                  </div>
                )}
                <p className="text-xs text-muted mt-2">Sections without supporting data (e.g. expenses with no expense dataset) are skipped with a note rather than filled with placeholders.</p>
              </div>
              <button className="btn-primary" disabled={gen.isPending || !selected.length || title.trim().length < 2} onClick={() => gen.mutate()}>
                {gen.isPending ? <><Loader2 className="h-4 w-4 animate-spin" /> Generating…</> : <><Download className="h-4 w-4" /> Generate &amp; download</>}
              </button>
            </div>
          )}
        </Card>
        <Card title="Recent reports" actions={<Link to="/app/exports" className="text-xs text-accent-600 dark:text-accent-300">View all</Link>}>
          {recent.isLoading ? <Spinner /> : !recent.data?.length ? <EmptyState title="No reports yet" /> : (
            <ul className="divide-y divide-line -my-2">
              {recent.data.slice(0, 8).map((r) => (
                <li key={r.id} className="py-2 flex items-center gap-3">
                  <Badge tone="accent">{r.format.toUpperCase()}</Badge>
                  <div className="min-w-0 flex-1"><div className="text-sm truncate">{r.title}</div><div className="text-xs text-muted">{fmtDate(r.created_at, true)} · {fmtBytes(r.file_size)}</div></div>
                  <button className="btn-ghost p-1.5" aria-label={`Download ${r.title}`} onClick={() => downloadFile(`/workspaces/${wsId}/reports/${r.id}/download`, reportFilename(r)).catch((e) => toast('error', errorMessage(e)))}><Download className="h-4 w-4" /></button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  )
}
