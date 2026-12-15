import { Database } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useDatasets } from '../hooks/useData'

export function DatasetPicker({ value, onChange, label = 'Dataset', filter }: {
  value: string | null; onChange: (id: string) => void; label?: string; filter?: (kind?: string | null) => boolean
}) {
  const { data, isLoading } = useDatasets()
  const ready = (data ?? []).filter((d) => d.status === 'ready' && (!filter || filter(d.kind)))
  if (!isLoading && ready.length === 0) {
    return (
      <div className="text-sm text-muted flex items-center gap-2">
        <Database className="h-4 w-4" /> No ready datasets. <Link className="text-accent-600 dark:text-accent-300 font-medium" to="/app/upload">Upload data</Link>
      </div>
    )
  }
  return (
    <label className="flex items-center gap-2 min-w-0">
      <span className="text-xs font-medium text-muted whitespace-nowrap">{label}</span>
      <select className="input py-1.5 max-w-xs" value={value ?? ''} onChange={(e) => onChange(e.target.value)} aria-label={label}>
        {!value && <option value="">Select…</option>}
        {ready.map((d) => (
          <option key={d.id} value={d.id}>{d.name} · v{d.version} · {d.row_count?.toLocaleString()} rows</option>
        ))}
      </select>
    </label>
  )
}
