export const fmtNumber = (v: unknown, dp = 0): string => {
  if (v === null || v === undefined || v === '' || Number.isNaN(Number(v))) return '—'
  return Number(v).toLocaleString(undefined, { minimumFractionDigits: dp, maximumFractionDigits: dp })
}

export const fmtCompact = (v: unknown): string => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  if (Math.abs(n) < 1000) return n.toLocaleString(undefined, { maximumFractionDigits: 2 })
  return new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 }).format(n)
}

export const fmtPct = (v: unknown, dp = 1, signed = false): string => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return `${signed && n > 0 ? '+' : ''}${n.toFixed(dp)}%`
}

export const fmtBytes = (b: number): string => {
  if (!b) return '0 B'
  const u = ['B', 'KB', 'MB', 'GB']
  const i = Math.min(u.length - 1, Math.floor(Math.log(b) / Math.log(1024)))
  return `${(b / 1024 ** i).toFixed(i ? 1 : 0)} ${u[i]}`
}

export const fmtDate = (s?: string | null, withTime = false): string => {
  if (!s) return '—'
  // The API stores UTC; SQLite returns naive timestamps, which browsers would otherwise read as local time.
  const iso = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(s) ? `${s}Z` : s
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return String(s)
  return withTime ? d.toLocaleString() : d.toLocaleDateString()
}

export const fmtCell = (v: unknown): string => {
  if (v === null || v === undefined) return ''
  if (typeof v === 'number') return Number.isInteger(v) ? v.toLocaleString() : v.toLocaleString(undefined, { maximumFractionDigits: 4 })
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}T00:00:00/.test(v)) return v.slice(0, 10)
  if (typeof v === 'boolean') return v ? 'true' : 'false'
  return String(v)
}

export const titleCase = (s: string) => s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())

/** Very small, safe markdown subset: **bold** and line breaks. Escapes HTML first. */
export const miniMarkdown = (s: string): string =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .split(/\n{2,}/).map((p) => `<p>${p.replace(/\n/g, '<br/>')}</p>`).join('')

export const toCSV = (columns: string[], rows: Record<string, unknown>[]): string => {
  const esc = (v: unknown) => {
    const s = v === null || v === undefined ? '' : String(v)
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  return [columns.map(esc).join(','), ...rows.map((r) => columns.map((c) => esc(r[c])).join(','))].join('\n')
}

export const saveText = (text: string, filename: string, type = 'text/csv') => {
  const href = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = href
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(href), 1000)
}
