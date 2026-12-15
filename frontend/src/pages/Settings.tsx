import { useMutation, useQuery } from '@tanstack/react-query'
import { Bot, Monitor, Moon, Settings as SettingsIcon, Sun } from 'lucide-react'
import { Badge, Card, PageHeader, Spinner } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useTheme, type ThemePref } from '../context/ThemeContext'
import { useWorkspace } from '../context/WorkspaceContext'
import { api } from '../services/api'
import type { User } from '../types'

export default function Settings() {
  const { pref, setPref } = useTheme()
  const { setUser } = useAuth()
  const { wsId } = useWorkspace()
  const ai = useQuery({ queryKey: ['ai-status', wsId], enabled: !!wsId, queryFn: async () => (await api.get(`/workspaces/${wsId}/ai/status`)).data })
  const persist = useMutation({ mutationFn: async (t: ThemePref) => (await api.patch<User>('/users/me', { theme: t })).data, onSuccess: setUser })
  const choose = (t: ThemePref) => { setPref(t); persist.mutate(t) }
  const opts: { v: ThemePref; label: string; icon: typeof Sun }[] = [{ v: 'light', label: 'Light', icon: Sun }, { v: 'dark', label: 'Dark', icon: Moon }, { v: 'system', label: 'System', icon: Monitor }]

  return (
    <div className="max-w-3xl">
      <PageHeader icon={<SettingsIcon className="h-5 w-5" />} title="Settings" />
      <div className="space-y-4">
        <Card title="Appearance">
          <div className="grid grid-cols-3 gap-2 max-w-md">
            {opts.map((o) => (
              <button key={o.v} onClick={() => choose(o.v)} aria-pressed={pref === o.v}
                className={`rounded-lg border p-3 flex flex-col items-center gap-1 text-sm ${pref === o.v ? 'border-indigo-500 ring-1 ring-indigo-500 bg-indigo-500/5' : 'border-line hover:border-indigo-300'}`}>
                <o.icon className="h-5 w-5" />{o.label}
              </button>
            ))}
          </div>
        </Card>
        <Card title={<span className="flex items-center gap-2"><Bot className="h-4 w-4" /> AI provider</span>} subtitle="Configured on the server via environment variables (AI_PROVIDER, OLLAMA_URL, OLLAMA_MODEL).">
          {ai.isLoading ? <Spinner /> : ai.data && (
            <dl className="grid sm:grid-cols-2 gap-3 text-sm">
              <div><dt className="text-muted text-xs">Provider</dt><dd>{ai.data.provider}</dd></div>
              <div><dt className="text-muted text-xs">Status</dt><dd>{ai.data.available ? <Badge tone="green">Online</Badge> : <Badge tone="amber">Offline</Badge>}</dd></div>
              <div><dt className="text-muted text-xs">Model</dt><dd>{ai.data.model ?? '—'}</dd></div>
              <div><dt className="text-muted text-xs">Fallback</dt><dd>{ai.data.fallback}</dd></div>
              {ai.data.reason && <div className="sm:col-span-2 text-xs text-muted">{ai.data.reason}</div>}
              {!ai.data.available && (
                <div className="sm:col-span-2 text-xs rounded-md bg-surface2 p-3">
                  To enable natural-language answers from a local model, install <a className="text-indigo-600 dark:text-indigo-300 underline" href="https://ollama.com" target="_blank" rel="noreferrer">Ollama</a> and run
                  <code className="mx-1 px-1 rounded bg-surface">ollama pull {ai.data.model || 'llama3.1:8b'}</code>. Until then the deterministic engine answers the supported question types:
                  <ul className="list-disc pl-5 mt-1">{(ai.data.supported_questions ?? []).map((q: string) => <li key={q}>{q}</li>)}</ul>
                </div>
              )}
            </dl>
          )}
        </Card>
        <Card title="Data & privacy">
          <ul className="text-sm space-y-1.5 text-muted list-disc pl-5">
            <li>Uploaded files are stored on this server; the original file is never modified.</li>
            <li>The AI model only receives column names, types and small aggregated results, never credentials or environment configuration.</li>
            <li>AI-generated SQL is validated (read-only, allow-listed tables, row limit, timeout) before execution.</li>
          </ul>
        </Card>
      </div>
    </div>
  )
}
