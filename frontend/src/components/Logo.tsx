export function Logo({ compact = false, dark = false }: { compact?: boolean; dark?: boolean }) {
  return (
    <span className="flex items-center gap-2">
      <svg viewBox="0 0 32 32" className="h-8 w-8 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="8" fill={dark ? '#0e1f4b' : '#ffffff1a'} />
        <rect x="7" y="17" width="4" height="8" rx="1.5" fill="#22d3ee" />
        <rect x="14" y="11" width="4" height="14" rx="1.5" fill="#818cf8" />
        <rect x="21" y="6" width="4" height="19" rx="1.5" fill="#ffffff" />
      </svg>
      {!compact && <span className="font-semibold tracking-tight text-lg">Insight<span className="text-cyan-400">IQ</span></span>}
    </span>
  )
}
