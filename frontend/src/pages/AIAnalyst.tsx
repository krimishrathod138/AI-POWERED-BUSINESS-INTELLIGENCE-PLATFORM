import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Bot, ChevronDown, Code2, Cpu, MessageSquarePlus, Send, Sparkles, Trash2, User as UserIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { ChartView } from '../components/ChartView'
import { DataTable } from '../components/DataTable'
import { Badge, EmptyState, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { useDatasets } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import type { AIMessage, AIPayload, ChartType } from '../types'
import { fmtDate, miniMarkdown } from '../utils/format'

interface Conv { id: string; title: string; dataset_ids: string[]; updated_at?: string; messages?: AIMessage[] }

// Shown only until the backend returns suggestions tailored to the selected datasets.
const EXAMPLES = [
  'Describe my data',
  'What is my total revenue and profit margin?',
  'Which product generates the highest revenue?',
  'What are my biggest expenses?',
  'Are there unusual transactions?',
  'What could be the expected revenue next quarter?',
]

function Answer({ p }: { p: AIPayload }) {
  const [showSql, setShowSql] = useState(false)
  const chartType = (p.chart?.type as ChartType) || 'bar'
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {p.engine === 'llm' ? <Badge tone="accent"><Sparkles className="h-3 w-3" /> AI ({p.model ?? 'local LLM'})</Badge>
          : <Badge tone="cyan"><Cpu className="h-3 w-3" /> Deterministic engine</Badge>}
        {p.datasets.map((d) => <Badge key={d.id}>{d.name}</Badge>)}
        {p.unanswerable && <Badge tone="amber">Not answerable from data</Badge>}
      </div>
      {p.warning && <p className="flex gap-2 text-xs rounded-md bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300 p-2"><AlertTriangle className="h-4 w-4 shrink-0" />{p.warning}</p>}
      <div className="prose-sm text-sm leading-relaxed" dangerouslySetInnerHTML={{ __html: miniMarkdown(p.answer) }} />
      {p.chart && p.rows.length > 1 && (
        <div className="rounded-lg border border-line p-2">
          <ChartView type={chartType} columns={[p.chart.x, ...p.chart.y.filter((y) => y !== p.chart!.x)]} rows={p.rows} measures={p.chart.y} height={260} title="ai_answer" />
        </div>
      )}
      {p.rows.length > 0 && (
        <details className="group"><summary className="cursor-pointer text-xs text-muted inline-flex items-center gap-1"><ChevronDown className="h-3.5 w-3.5 group-open:rotate-180 transition-transform" /> Result table ({p.rows.length} rows)</summary>
          <div className="mt-2"><DataTable columns={p.columns} rows={p.rows} maxHeight={260} dense /></div></details>
      )}
      {(p.plan.length > 0 || p.calculation) && (
        <details className="group"><summary className="cursor-pointer text-xs text-muted inline-flex items-center gap-1"><ChevronDown className="h-3.5 w-3.5 group-open:rotate-180 transition-transform" /> How this was calculated</summary>
          <div className="mt-2 text-xs space-y-2">
            {p.plan.length > 0 && <ol className="list-decimal pl-5 space-y-0.5">{p.plan.map((s, i) => <li key={i}>{s}</li>)}</ol>}
            {p.calculation && <p className="text-muted">{p.calculation}</p>}
          </div></details>
      )}
      {p.sql && (
        <div>
          <button className="text-xs text-muted inline-flex items-center gap-1 hover:text-fg" onClick={() => setShowSql(!showSql)}><Code2 className="h-3.5 w-3.5" /> {showSql ? 'Hide' : 'Show'} SQL (validated, read-only)</button>
          {showSql && <pre className="mt-1 text-xs bg-surface2 rounded-lg p-3 overflow-x-auto whitespace-pre-wrap">{p.sql}</pre>}
        </div>
      )}
      {p.notice && <p className="text-[11px] text-muted">{p.notice}</p>}
    </div>
  )
}

export default function AIAnalyst() {
  const { wsId } = useWorkspace()
  const qc = useQueryClient()
  const toast = useToast()
  const datasets = useDatasets()
  const ready = (datasets.data ?? []).filter((d) => d.status === 'ready')
  const [convId, setConvId] = useState<string | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [input, setInput] = useState('')
  const [pending, setPending] = useState<string | null>(null)
  const endRef = useRef<HTMLDivElement>(null)

  const status = useQuery({
    queryKey: ['ai-status', wsId, selected], enabled: !!wsId, staleTime: 30_000, placeholderData: (prev) => prev,
    queryFn: async () => {
      const qs = new URLSearchParams()
      selected.forEach((id) => qs.append('dataset_ids', id))
      return (await api.get(`/workspaces/${wsId}/ai/status${selected.length ? `?${qs}` : ''}`)).data
    },
  })
  const convs = useQuery({ queryKey: ['convs', wsId], enabled: !!wsId, queryFn: async () => (await api.get<Conv[]>(`/workspaces/${wsId}/ai/conversations`)).data })
  const conv = useQuery({ queryKey: ['conv', wsId, convId], enabled: !!convId, queryFn: async () => (await api.get<Conv>(`/workspaces/${wsId}/ai/conversations/${convId}`)).data })
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [conv.data?.messages?.length, pending])
  useEffect(() => { setConvId(null) }, [wsId])

  const ask = useMutation({
    mutationFn: async (q: string) => {
      let id = convId
      if (!id) {
        const c = (await api.post<Conv>(`/workspaces/${wsId}/ai/conversations`, { title: q.slice(0, 80), dataset_ids: selected })).data
        id = c.id
        setConvId(id)
      }
      await api.post(`/workspaces/${wsId}/ai/conversations/${id}/messages`, { question: q, dataset_ids: selected.length ? selected : null })
      return id
    },
    onMutate: (q) => { setPending(q); setInput('') },
    onSettled: (id) => { setPending(null); qc.invalidateQueries({ queryKey: ['convs', wsId] }); if (id) qc.invalidateQueries({ queryKey: ['conv', wsId, id] }) },
    onError: (e) => toast('error', errorMessage(e)),
  })
  const del = useMutation({
    mutationFn: async (id: string) => api.delete(`/workspaces/${wsId}/ai/conversations/${id}`),
    onSuccess: (_r, id) => { if (id === convId) setConvId(null); qc.invalidateQueries({ queryKey: ['convs', wsId] }) },
  })
  const submit = (q: string) => { if (q.trim().length >= 2 && !ask.isPending) ask.mutate(q.trim()) }
  const messages = convId ? conv.data?.messages ?? [] : []
  const lastFollowups = [...messages].reverse().find((m) => m.role === 'assistant')?.payload?.followups ?? []
  const st = status.data
  const examples: string[] = st?.suggested_questions?.length ? st.suggested_questions : EXAMPLES

  return (
    <div className="flex flex-col h-[calc(100vh-7.5rem)]">
      <PageHeader icon={<Bot className="h-5 w-5" />} title="AI data analyst"
        subtitle={<span className="inline-flex items-center gap-2 flex-wrap">Ask business questions in plain English. Every number comes from a validated, read-only query.
          {st && (st.available
            ? <Badge tone="green">LLM online · {st.model}</Badge>
            : <Badge tone="gray" >LLM offline: using the deterministic engine</Badge>)}</span>} />
      <div className="flex-1 min-h-0 grid lg:grid-cols-[260px_1fr] gap-4">
        <aside className="hidden lg:flex flex-col card p-3 min-h-0">
          <button className="btn-primary w-full mb-3" onClick={() => setConvId(null)}><MessageSquarePlus className="h-4 w-4" /> New conversation</button>
          <div className="text-xs font-medium text-muted uppercase tracking-wide mb-1">Datasets in scope</div>
          <div className="space-y-1 mb-3 max-h-40 overflow-y-auto">
            {ready.map((d) => (
              <label key={d.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={selected.includes(d.id)} onChange={(e) => setSelected(e.target.checked ? [...selected, d.id] : selected.filter((x) => x !== d.id))} />
                <span className="truncate">{d.name}</span>
              </label>
            ))}
            <p className="text-[11px] text-muted">{selected.length ? `${selected.length} selected` : 'None selected: all workspace datasets'}</p>
          </div>
          <div className="text-xs font-medium text-muted uppercase tracking-wide mb-1">History</div>
          <div className="flex-1 overflow-y-auto space-y-0.5">
            {convs.data?.map((c) => (
              <div key={c.id} className={`group flex items-center gap-1 rounded-md px-2 py-1.5 text-sm cursor-pointer ${c.id === convId ? 'bg-accent-500/10 text-accent-700 dark:text-accent-300' : 'hover:bg-surface2'}`}
                onClick={() => setConvId(c.id)}>
                <span className="flex-1 truncate">{c.title}</span>
                <button className="opacity-0 group-hover:opacity-100 text-muted hover:text-red-600" aria-label="Delete conversation" onClick={(e) => { e.stopPropagation(); del.mutate(c.id) }}><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
            ))}
            {!convs.data?.length && <p className="text-xs text-muted px-2">No conversations yet.</p>}
          </div>
        </aside>
        <section className="card flex flex-col min-h-0">
          <div className="flex-1 overflow-y-auto p-4 space-y-5" aria-live="polite">
            {!ready.length ? <EmptyState title="No datasets" text="Upload data first; the analyst only answers from your datasets." />
              : messages.length === 0 && !pending ? (
                <div className="max-w-2xl mx-auto py-6">
                  <EmptyState icon={<Sparkles className="h-6 w-6" />} title="What would you like to know?" text="Try one of these, or ask your own. If the data can't answer a question, the analyst will say so instead of guessing." />
                  <div className="grid sm:grid-cols-2 gap-2">
                    {examples.map((q) => <button key={q} className="text-left text-sm rounded-lg border border-line px-3 py-2 hover:border-accent-400 hover:bg-accent-500/5" onClick={() => submit(q)}>{q}</button>)}
                  </div>
                </div>
              ) : (
                <>
                  {conv.isLoading && <Spinner />}
                  {messages.map((m) => (
                    <div key={m.id} className="flex gap-3">
                      <div className={`h-7 w-7 shrink-0 rounded-[3px] flex items-center justify-center ${m.role === 'user' ? 'bg-surface2' : 'bg-accent-600 text-white'}`}>
                        {m.role === 'user' ? <UserIcon className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="text-xs text-muted mb-1">{m.role === 'user' ? 'You' : 'InsightIQ analyst'} · {fmtDate(m.created_at, true)}</div>
                        {m.role === 'user' || !m.payload ? <p className="text-sm whitespace-pre-wrap">{m.content}</p> : <Answer p={m.payload} />}
                      </div>
                    </div>
                  ))}
                  {pending && (
                    <>
                      <div className="flex gap-3"><div className="h-7 w-7 rounded-[3px] bg-surface2 flex items-center justify-center"><UserIcon className="h-4 w-4" /></div><p className="text-sm pt-1">{pending}</p></div>
                      <div className="flex gap-3"><div className="h-7 w-7 rounded-[3px] bg-accent-600 text-white flex items-center justify-center"><Bot className="h-4 w-4" /></div><Spinner label="Analysing your data…" className="py-1 justify-start" /></div>
                    </>
                  )}
                </>
              )}
            <div ref={endRef} />
          </div>
          <div className="border-t border-line p-3">
            {lastFollowups.length > 0 && !pending && (
              <div className="flex flex-wrap gap-1.5 mb-2">
                {lastFollowups.slice(0, 4).map((f) => <button key={f} className="chip bg-surface2 hover:bg-accent-500/10 text-xs" onClick={() => submit(f)}>{f}</button>)}
              </div>
            )}
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); submit(input) }}>
              <input className="input" value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask a question about your data…" maxLength={1000} disabled={!ready.length} aria-label="Question" />
              <button className="btn-primary" type="submit" disabled={ask.isPending || input.trim().length < 2} aria-label="Send"><Send className="h-4 w-4" /></button>
            </form>
          </div>
        </section>
      </div>
    </div>
  )
}
