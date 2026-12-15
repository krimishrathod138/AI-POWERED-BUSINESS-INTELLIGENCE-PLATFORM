import { useQuery } from '@tanstack/react-query'
import { CheckSquare, Cpu, FileText, ListChecks, RefreshCw, ShieldAlert, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge, Card, EmptyState, ErrorState, KpiCard, PageHeader, Skeleton } from '../components/ui'
import { useWorkspace } from '../context/WorkspaceContext'
import { api, errorMessage } from '../services/api'
import type { Insight } from '../types'
import { fmtCompact, fmtPct, miniMarkdown } from '../utils/format'
import { InsightCard } from './Insights'

interface Summary { facts: string[]; ai_narrative: string | null; summary?: string; engine: 'llm' | 'deterministic'; risks?: string[]; actions?: string[] }

export default function ExecutiveSummary() {
  const { wsId, current } = useWorkspace()
  const q = useQuery({
    queryKey: ['exec-summary', wsId], enabled: !!wsId,
    queryFn: async () => (await api.get<{ summary: Summary; insights: Insight[]; overview: any }>(`/workspaces/${wsId}/ai/executive-summary`)).data,
  })
  const s = q.data?.summary
  const ov = q.data?.overview ?? {}
  const sales = ov.sales?.totals ?? {}
  const np = ov.net_profit ?? {}
  const g = ov.sales?.growth?.revenue ?? {}

  return (
    <div>
      <PageHeader icon={<FileText className="h-5 w-5" />} title="Executive summary" subtitle={`Board-level overview of ${current?.name ?? 'this workspace'}`}
        actions={<>
          <button className="btn-secondary" onClick={() => q.refetch()} disabled={q.isFetching}><RefreshCw className={`h-4 w-4 ${q.isFetching ? 'animate-spin' : ''}`} /> Regenerate</button>
          <Link className="btn-primary" to="/app/reports">Export as report</Link>
        </>} />
      {q.isLoading ? <div className="space-y-4"><Skeleton className="h-24" /><Skeleton className="h-48" /></div>
        : q.isError ? <Card><ErrorState message={errorMessage(q.error)} retry={() => q.refetch()} /></Card>
        : !s?.facts.length ? <Card><EmptyState title="Not enough data" text="Upload a sales or expense/purchase dataset to generate an executive summary." /></Card>
        : (
          <div className="space-y-4">
            {sales.revenue == null && ov.expenses?.available ? (
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <KpiCard label="Total spend" value={fmtCompact(ov.expenses.totals.expenses)} delta={ov.expenses.growth?.expenses?.mom} inverse
                  deltaLabel={ov.expenses.growth?.expenses?.period ? `MoM (${ov.expenses.growth.expenses.period})` : 'MoM'} />
                <KpiCard label="Transactions" value={fmtCompact(ov.expenses.totals.records)} hint={`Average ${fmtCompact(ov.expenses.totals.average)}`} />
                <KpiCard label="Vendors" value={ov.expenses.vendor_concentration ? fmtCompact(ov.expenses.vendor_concentration.vendors) : 'n/a'}
                  hint={ov.expenses.vendor_concentration ? `Top 5: ${fmtPct(ov.expenses.vendor_concentration.top5_share_pct)} of spend` : 'no vendor column'} />
                <KpiCard label="Largest category" value={ov.expenses.categories ? fmtPct(ov.expenses.categories[0].share_pct) : 'n/a'}
                  hint={ov.expenses.categories?.[0]?.name ?? (ov.expenses.departments?.[0]?.name)} />
              </div>
            ) : (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <KpiCard label="Revenue" value={fmtCompact(sales.revenue)} delta={g.mom} deltaLabel={g.period ? `MoM (${g.period})` : 'MoM'} />
              <KpiCard label="Gross profit" value={fmtCompact(sales.gross_profit)} hint={sales.gross_margin_pct != null ? `${fmtPct(sales.gross_margin_pct)} margin` : undefined} />
              <KpiCard label="Net operating profit" value={np.available ? fmtCompact(np.net_profit) : 'n/a'} hint={np.available ? `${fmtPct(np.net_margin_pct)} margin` : 'needs an expense dataset'} />
              <KpiCard label="Orders" value={fmtCompact(sales.orders)} hint={sales.aov != null ? `AOV ${fmtCompact(sales.aov)}` : undefined} />
            </div>
            )}
            <div className="grid lg:grid-cols-2 gap-4">
              <Card title={<span className="flex items-center gap-2">Narrative {s.engine === 'llm' ? <Badge tone="accent"><Sparkles className="h-3 w-3" /> AI-generated</Badge> : <Badge tone="cyan"><Cpu className="h-3 w-3" /> Template (no LLM)</Badge>}</span>}
                subtitle={s.engine === 'llm' ? 'Written by the local LLM from the verified facts only; numbers were checked against the facts.' : 'Assembled from verified facts; no language model was used.'}>
                <div className="text-sm leading-relaxed" dangerouslySetInnerHTML={{ __html: miniMarkdown(s.ai_narrative ?? s.summary ?? '') }} />
              </Card>
              <Card title={<span className="flex items-center gap-2">Verified facts <Badge tone="green">computed</Badge></span>} subtitle="Calculated directly from your data">
                <ul className="text-sm space-y-1.5">{s.facts.map((f, i) => <li key={i} className="flex gap-2"><CheckSquare className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />{f}</li>)}</ul>
              </Card>
            </div>
            <div className="grid lg:grid-cols-2 gap-4">
              <Card title={<span className="flex items-center gap-2"><ShieldAlert className="h-4 w-4 text-red-600" /> Key risks</span>}>
                {s.risks?.length ? <ul className="text-sm list-disc pl-5 space-y-1">{s.risks.map((r, i) => <li key={i}>{r}</li>)}</ul> : <p className="text-sm text-muted">No critical risks detected.</p>}
              </Card>
              <Card title={<span className="flex items-center gap-2"><ListChecks className="h-4 w-4 text-accent-600" /> Recommended investigations</span>}>
                {s.actions?.length ? <ul className="text-sm list-disc pl-5 space-y-1">{s.actions.map((r, i) => <li key={i}>{r}</li>)}</ul> : <p className="text-sm text-muted">Nothing urgent to investigate.</p>}
              </Card>
            </div>
            {q.data!.insights.length > 0 && (
              <div>
                <h2 className="text-sm font-semibold mb-3">Top insights</h2>
                <div className="grid lg:grid-cols-2 gap-4">{q.data!.insights.slice(0, 6).map((i) => <InsightCard key={i.id} i={i} />)}</div>
              </div>
            )}
          </div>
        )}
    </div>
  )
}
