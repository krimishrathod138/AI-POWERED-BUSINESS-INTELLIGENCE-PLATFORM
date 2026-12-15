import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, Upload } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ChartView } from '../components/ChartView'
import { DataTable } from '../components/DataTable'
import { NoteKey, NotesList, NotesProvider, type NoteItem } from '../components/Notes'
import { Badge, Card, Delta, EmptyState, ErrorState, KpiCard, PageHeader, Skeleton, severityTone } from '../components/ui'
import { useWorkspace } from '../context/WorkspaceContext'
import { useDatasets, useOverview } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import type { Insight } from '../types'
import { fmtCompact, fmtNumber, fmtPct } from '../utils/format'

const monthLabel = (p?: string) => {
  if (!p) return ''
  const [y, m] = p.slice(0, 7).split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })
}

/** The headline figure's recent history: the actual monthly values, first and latest labelled. */
function TrendLine({ points, label }: { points: { period: string; value: number }[]; label: string }) {
  if (points.length < 2) return null
  const vals = points.map((p) => p.value)
  const min = Math.min(...vals, 0)
  const max = Math.max(...vals)
  const span = max - min || 1
  const x = (i: number) => (i / (points.length - 1)) * 600
  const y = (v: number) => 112 - ((v - min) / span) * 104
  const last = points[points.length - 1]
  return (
    <figure className="min-w-0" aria-label={`${label} by month, ${monthLabel(points[0].period)} to ${monthLabel(last.period)}; latest ${fmtCompact(last.value)}`} role="img">
      <div className="relative h-[116px]">
        <svg viewBox="0 0 600 116" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible" aria-hidden>
          <line x1="0" x2="600" y1="115.5" y2="115.5" stroke="rgb(var(--line))" vectorEffect="non-scaling-stroke" />
          <polyline fill="none" stroke="#1F8A63" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke"
            className="dark:[stroke:#2BA676]" points={points.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')} />
        </svg>
        <span className="absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#1F8A63] ring-2 ring-page dark:bg-[#2BA676]"
          style={{ left: '100%', top: `${(y(last.value) / 116) * 100}%` }} aria-hidden />
      </div>
      <figcaption className="mt-2 flex justify-between gap-3 text-xs text-muted">
        <span>{monthLabel(points[0].period)}</span>
        <span><span className="text-fg font-semibold num">{fmtCompact(last.value)}</span> in {monthLabel(last.period)}</span>
      </figcaption>
    </figure>
  )
}

/** Ranked share table: top 8 rows with a share bar, the rest folded into a neutral "Other". */
function RankedShare({ rows, valueKey, caption }: { rows: { name: string; [k: string]: any }[]; valueKey: string; caption: string }) {
  const sorted = [...rows].sort((a, b) => Number(b[valueKey]) - Number(a[valueKey]))
  const total = sorted.reduce((s, r) => s + (Number(r[valueKey]) || 0), 0) || 1
  const head = sorted.slice(0, 8).map((r) => ({ name: String(r.name ?? '(blank)'), value: Number(r[valueKey]) || 0, other: false }))
  const restValue = sorted.slice(8).reduce((s, r) => s + (Number(r[valueKey]) || 0), 0)
  const list = restValue ? [...head, { name: `Other (${sorted.length - 8})`, value: restValue, other: true }] : head
  const max = Math.max(...list.map((r) => r.value), 1)
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">{caption}</caption>
      <thead><tr className="caption text-left"><th className="pb-2 font-semibold">Name</th><th className="pb-2 text-right font-semibold">Amount</th><th className="pb-2 text-right font-semibold w-16">Share</th></tr></thead>
      <tbody>
        {list.map((r) => (
          <tr key={r.name} className="border-t border-line">
            <td className="py-2 pr-3"><span className="flex items-center gap-2.5 min-w-0">
              <span className="w-[72px] shrink-0" aria-hidden><span className={r.other ? 'block h-1.5 bg-ink-400' : 'block h-1.5 bg-[#1F8A63] dark:bg-[#2BA676]'} style={{ width: `${Math.max(3, (r.value / max) * 100)}%` }} /></span>
              <span className={r.other ? 'truncate text-muted' : 'truncate'}>{r.name}</span></span></td>
            <td className="py-2 text-right num">{fmtNumber(r.value)}</td>
            <td className="py-2 text-right num text-muted">{fmtPct((100 * r.value) / total)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function Dashboard() {
  const { wsId, current, workspaces, loading } = useWorkspace()
  const ov = useOverview()
  const datasets = useDatasets()
  const ins = useQuery({ queryKey: ['insights', wsId], enabled: !!wsId && !!(ov.data?.sales || ov.data?.expenses?.available),
    queryFn: async () => (await api.get<{ insights: Insight[] }>(`/workspaces/${wsId}/insights`)).data })
  const primaryDs = ov.data?.sales_dataset ?? ov.data?.expense_dataset
  const dsMeta = datasets.data?.find((x) => x.id === primaryDs?.id)
  const prof = useQuery({ queryKey: ['profile', wsId, primaryDs?.id, dsMeta?.current_version_id], enabled: !!wsId && !!primaryDs?.id,
    queryFn: async () => (await api.get(`/workspaces/${wsId}/datasets/${primaryDs!.id}/profile`)).data })

  if (!loading && !workspaces.length) {
    return <EmptyState title="Create your first workspace" text="Workspaces keep datasets, dashboards and reports separate for each team or company."
      action={<Link className="btn-primary" to="/app/workspaces">Create workspace</Link>} />
  }
  const d = ov.data
  const s = d?.sales
  const t = s?.totals
  const g = s?.growth?.revenue
  const np = d?.net_profit
  const e = d?.expenses
  const cust = d?.customers
  const eg = e?.growth?.expenses
  const p = prof.data
  const quality: number | null = p?.quality_score ?? dsMeta?.quality_score ?? null
  const warnings: { type: string; column?: string; message: string }[] = p?.warnings ?? []
  const qualityIssue = (quality != null && quality < 100) || warnings.length > 0
  const source = (ds?: { name: string; version: number; rows?: number }) => ds ? <>Source: {ds.name} v{ds.version}{ds.rows != null && <> · {fmtNumber(ds.rows)} rows</>}</> : undefined
  const salesSrc = source(d?.sales_dataset)
  const expSrc = source(d?.expense_dataset)

  // Headline: revenue when there is sales data, otherwise total spend.
  const headline = t
    ? { label: 'Total revenue', value: t.revenue, growth: g?.mom, period: g?.period, inverse: false,
        points: (s.monthly ?? []).map((m: any) => ({ period: m.period, value: Number(m.revenue) || 0 })) }
    : e?.available
      ? { label: 'Total spend', value: e.totals.expenses, growth: eg?.mom, period: eg?.period, inverse: true,
          points: (e.monthly ?? []).map((m: any) => ({ period: m.period, value: Number(m.expenses) || 0 })) }
      : null

  const notes: NoteItem[] = []
  if (primaryDs && headline) {
    const column = t ? s.roles?.revenue : e?.amount_column
    notes.push({ n: 1, title: 'Basis of figures', body: <>Sum of <b className="font-semibold text-fg">{column ?? 'the amount column'}</b> across {fmtNumber(t ? t.records : e.totals.records)} rows of {primaryDs.name} (v{primaryDs.version}).{d?.sales_dataset && d?.expense_dataset && <> Expenses from {d.expense_dataset.name} (v{d.expense_dataset.version}).</>}</> })
    notes.push({ n: 2, title: 'Month-on-month change', body: <>Last complete month{headline.period ? ` (${monthLabel(headline.period)})` : ''} against the month before.{(s?.partial_month_excluded || e?.partial_month_excluded) && ' The final month is incomplete, so it is left out of growth figures.'}{headline.growth == null && ' Not enough complete months to compare yet.'}</> })
    notes.push({ n: 3, title: qualityIssue ? `Data quality: ${warnings.length || 'some'} issue${warnings.length === 1 ? '' : 's'} to review` : 'Data quality', tone: qualityIssue ? 'quality' : undefined,
      body: quality == null ? 'Quality score not computed yet. Open Data Profiling to compute it.' : <>
        {p ? <>{fmtNumber(p.missing_cells)} missing cells ({p.missing_pct}%), {fmtNumber(p.duplicate_rows)} duplicate rows, {warnings.length} warning{warnings.length === 1 ? '' : 's'}. </> : null}
        {warnings.slice(0, 2).map((w, i) => <span key={i} className="block text-amber-800 dark:text-amber-300">{w.column ? `${w.column}: ` : ''}{w.message}</span>)}
        Score {quality}%, weighted 60% completeness, 25% uniqueness, 15% validity.{' '}
        <Link className="text-accent-700 dark:text-accent-300 underline" to={`/app/profiling?ds=${primaryDs.id}`}>See the profile</Link></> })
    if (headline.points.length > 0) {
      notes.push({ n: 4, title: 'Coverage', body: <>{monthLabel(headline.points[0].period)} to {monthLabel(headline.points[headline.points.length - 1].period)}, {headline.points.length} month{headline.points.length === 1 ? '' : 's'} with data.</> })
    }
  }

  return (
    <NotesProvider>
      <PageHeader title={current ? `${current.name} overview` : 'Overview'}
        subtitle={d?.sales_dataset ? <>Business performance from <b className="font-semibold text-fg">{d.sales_dataset.name}</b> (v{d.sales_dataset.version})
          {d.expense_dataset && <> and <b className="font-semibold text-fg">{d.expense_dataset.name}</b></>}{s?.date_range && <> · {s.date_range.start?.slice(0, 10)} → {s.date_range.end?.slice(0, 10)}</>}</>
          : d?.expense_dataset ? <>Spend analysis from <b className="font-semibold text-fg">{d.expense_dataset.name}</b> (v{d.expense_dataset.version})
            {e?.monthly?.length > 0 && <> · {e.monthly[0].period} → {e.monthly[e.monthly.length - 1].period}</>}</>
          : 'Upload a sales or expense/purchase dataset to see KPIs.'}
        actions={<><Link to="/app/upload" className="btn-secondary"><Upload className="h-4 w-4" strokeWidth={1.75} /> Upload</Link><Link to="/app/reports" className="btn-primary">Generate report</Link></>} />
      {ov.isLoading && <div className="space-y-6"><Skeleton className="h-36" /><div className="grid grid-cols-2 lg:grid-cols-4 gap-6">{[...Array(4)].map((_, i) => <Skeleton key={i} className="h-24" />)}</div></div>}
      {ov.isError && <ErrorState message={errorMessage(ov.error)} retry={() => ov.refetch()} />}
      {d && !s && !e && (
        <Card><EmptyState title="No business data yet" text="Upload Sales_Report.xlsx and Expenses.xlsx from data/sample to explore the platform. Columns such as revenue, cost, date, product and region are detected automatically."
          action={<Link className="btn-primary" to="/app/upload"><Upload className="h-4 w-4" /> Upload data</Link>} /></Card>
      )}
      {d && (s || e) && (
        <div className="grid gap-x-10 gap-y-10 xl:grid-cols-[minmax(0,1fr)_288px]">
          {/* Figures: the headline and its strip. */}
          <div className="min-w-0 space-y-9 xl:col-start-1 xl:row-start-1">
            {headline && (
              <section aria-label={headline.label} className="grid gap-x-12 gap-y-6 border-b border-fg pb-6 md:grid-cols-[auto_minmax(0,1fr)] md:items-end" data-testid="headline-figure">
                <div>
                  <div className="caption">{headline.label}</div>
                  <div className="mt-2 text-[56px] sm:text-[72px] xl:text-[84px] font-semibold leading-[0.9] tracking-[-0.04em] num">
                    {fmtCompact(headline.value)}<NoteKey n={1} large />
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-x-2 text-sm text-muted">
                    <Delta value={headline.growth} inverse={headline.inverse} label={headline.period ? `vs previous month (${monthLabel(headline.period)})` : 'month on month'} /><NoteKey n={2} />
                  </div>
                </div>
                <TrendLine points={headline.points} label={headline.label} />
              </section>
            )}

            <div className="grid grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-6">
              {t?.gross_profit != null && <KpiCard label="Gross profit" value={fmtCompact(t.gross_profit)} delta={s.growth?.profit?.mom} deltaLabel="MoM" hint="Revenue − cost of sales" />}
              {t?.gross_margin_pct != null && <KpiCard label="Gross margin" value={fmtPct(t.gross_margin_pct)}
                hint={s.growth?.margin_pct?.current != null ? `Latest month ${fmtPct(s.growth.margin_pct.current)} vs ${fmtPct(s.growth.margin_pct.previous)}` : undefined} />}
              {t && (np?.available ? <KpiCard label="Net operating profit" value={fmtCompact(np.net_profit)} delta={np.net_profit_growth?.mom} deltaLabel="MoM" hint={`${fmtPct(np.net_margin_pct)} net margin`} />
                : e?.available ? <KpiCard label="Operating expenses" value={fmtCompact(e.totals.expenses)} delta={eg?.mom}
                    deltaLabel={eg?.period ? `MoM (${eg.period})` : 'MoM'} inverse
                    hint={eg?.mom == null ? (e.monthly?.length > 1 ? 'Not enough complete months for MoM' : 'Single month of data') : undefined} />
                : <KpiCard label="Net profit" value="—" hint="Upload an expense dataset" />)}
              {!s && e?.available && <>
                <KpiCard label="Transactions" value={fmtNumber(e.totals.records)} hint={`Average ${fmtCompact(e.totals.average)}`} />
                {e.vendor_concentration && <KpiCard label="Vendors" value={fmtNumber(e.vendor_concentration.vendors)} hint={`Top 5 receive ${fmtPct(e.vendor_concentration.top5_share_pct)}`} />}
                {e.categories && <KpiCard label="Largest category" value={fmtPct(e.categories[0].share_pct)} hint={e.categories[0].name} />}
              </>}
              {t && <KpiCard label="Orders" value={fmtNumber(t.orders)} hint={`AOV ${fmtNumber(t.aov, 2)}`} />}
              {cust?.available && <KpiCard label="Customers" value={fmtNumber(cust.total_customers)} hint={cust.repeat_customer_rate_pct != null ? `${fmtPct(cust.repeat_customer_rate_pct)} repeat` : undefined} />}
              {e?.available && np?.available && <KpiCard label="Operating expenses" value={fmtCompact(e.totals.expenses)} delta={eg?.mom} deltaLabel="MoM" inverse />}
              {cust?.clv && <KpiCard label="Avg. customer value" value={fmtCompact(cust.clv.average)} hint="Historical CLV" />}
              <KpiCard label="Data quality" value={quality != null ? `${quality}%` : '—'}
                note={<>{qualityIssue && <AlertTriangle className="inline h-4 w-4 ml-1.5 -mt-1 text-warn" aria-label="Data quality caveat" />}<NoteKey n={3} /></>}
                hint={p ? `${warnings.length} warning${warnings.length === 1 ? '' : 's'} · ${fmtNumber(p.row_count)} rows profiled` : dsMeta?.row_count != null ? `${fmtNumber(dsMeta.row_count)} rows profiled` : undefined} />
            </div>
          </div>

          {/* Notes: right margin on wide screens, directly under the figures otherwise. */}
          {notes.length > 0 && (
            <aside className="self-start bg-surface border border-line px-5 pt-4 pb-2 xl:col-start-2 xl:row-start-1 xl:row-span-2 xl:sticky xl:top-2">
              <NotesList notes={notes} />
            </aside>
          )}

          {/* The working: unboxed report sections. */}
          <div className="min-w-0 space-y-12 xl:col-start-1 xl:row-start-2">
            {(e?.categories || e?.unusual_increases?.length > 0) && (
              <div className="grid lg:grid-cols-2 gap-x-10 gap-y-12">
                {e?.categories && (
                  <Card section title="Spend by category" subtitle={e.categories.length > 8 ? `Top 8 of ${e.categories.length}, the rest as Other` : `${e.categories.length} categories`} source={expSrc}>
                    <RankedShare rows={e.categories} valueKey="amount" caption="Spend by category" />
                  </Card>
                )}
                {e?.unusual_increases?.length > 0 && (
                  <Card section title="Needs attention" subtitle={`Latest month against its average · ${e.unusual_increases.length} item${e.unusual_increases.length === 1 ? '' : 's'}`}
                    actions={<Link to="/app/insights" className="btn-ghost text-xs">All insights</Link>} source={expSrc}>
                    <table className="w-full text-sm">
                      <caption className="sr-only">Unusual increases</caption>
                      <thead><tr className="caption text-left"><th className="pb-2 font-semibold">Item</th><th className="pb-2 text-right font-semibold">This month</th><th className="pb-2 text-right font-semibold">Change</th></tr></thead>
                      <tbody>
                        {e.unusual_increases.slice(0, 8).map((u: any) => (
                          <tr key={`${u.dimension}-${u.value}`} className="border-t border-line">
                            <td className="py-2 pr-3"><div className="truncate">{u.value}</div><div className="text-xs text-muted">{monthLabel(u.period)} vs average {fmtCompact(u.baseline_avg)}</div></td>
                            <td className="py-2 text-right num">{fmtCompact(u.current)}</td>
                            <td className="py-2 text-right num font-semibold">{u.change_pct != null ? fmtPct(u.change_pct, 0, true) : '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </Card>
                )}
              </div>
            )}

            {s?.monthly?.length > 0 && (
              <Card section title="Revenue, cost & gross profit by month" subtitle="Same currency unit, single axis" source={salesSrc}>
                <ChartView type="line" columns={['period', 'revenue', ...(s.monthly[0].cost !== undefined ? ['cost', 'profit'] : [])]} rows={s.monthly}
                  measures={['revenue', ...(s.monthly[0].cost !== undefined ? ['cost', 'profit'] : [])]} height={300} title="monthly_performance" />
              </Card>
            )}

            <div className="grid lg:grid-cols-2 gap-x-10 gap-y-12">
              {s?.regions && (
                <Card section title="Revenue by region" source={salesSrc}><ChartView type="hbar" columns={['name', 'revenue']} rows={s.regions} measures={['revenue']} height={300} title="revenue_by_region" /></Card>
              )}
              {s?.categories && (
                <Card section title="Revenue by category" subtitle={s.categories.length > 8 ? `Top 8 of ${s.categories.length}, the rest as Other` : undefined} source={salesSrc}>
                  <RankedShare rows={s.categories} valueKey="revenue" caption="Revenue by category" />
                </Card>
              )}
              {s?.top_products && (
                <Card section title="Top products by revenue" className="lg:col-span-2" source={salesSrc}>
                  <ChartView type="bar" columns={['name', 'revenue']} rows={s.top_products} measures={['revenue']} height={280} title="top_products" />
                </Card>
              )}
              {e?.monthly?.length > 1 && (
                <Card section className={s ? '' : 'lg:col-span-2'} title={s ? 'Operating expenses by month' : 'Spend by month'} subtitle={e.partial_month_excluded ? 'The final month is incomplete' : undefined} source={expSrc}>
                  <ChartView type="line" columns={['period', 'expenses']} rows={e.monthly} measures={['expenses']} height={280} title="expenses_by_month" />
                </Card>
              )}
              {e?.departments && (
                <Card section title="Expenses by department" subtitle={e.departments.length > 8 ? `Top 8 of ${e.departments.length}, the rest as Other` : undefined} source={expSrc}>
                  <RankedShare rows={e.departments} valueKey="amount" caption="Expenses by department" />
                </Card>
              )}
              {e?.vendors && (
                <Card section title="Top vendors by spend" subtitle={`${fmtNumber(e.vendor_concentration?.vendors)} vendors in total`} source={expSrc}>
                  <ChartView type="hbar" columns={['name', 'amount']} rows={e.vendors.slice(0, 10)} measures={['amount']} height={300} title="top_vendors" />
                </Card>
              )}
              {cust?.monthly_new_vs_returning && (
                <Card section title="New vs returning customers" subtitle="Customers active per month" className="lg:col-span-2" source={salesSrc}>
                  <ChartView type="bar" columns={['period', 'new', 'returning']} rows={cust.monthly_new_vs_returning.slice(-18)} measures={['new', 'returning']} height={260} title="new_vs_returning" />
                </Card>
              )}
              {e?.largest_transactions?.length > 0 && !s && (
                <Card section title="Largest transactions" className="lg:col-span-2" source={expSrc}>
                  <DataTable columns={Object.keys(e.largest_transactions[0])} rows={e.largest_transactions} maxHeight={320} dense label="Largest transactions" />
                </Card>
              )}
            </div>

            {ins.data && ins.data.insights.length > 0 && (
              <Card section title="Latest insights" subtitle="Statistical findings from your data" actions={<Link to="/app/insights" className="btn-ghost text-xs">View all</Link>}>
                <ul className="grid md:grid-cols-2 gap-x-10">
                  {ins.data.insights.slice(0, 4).map((i) => (
                    <li key={i.id} className="py-3 border-b border-line min-w-0">
                      <div className="flex flex-wrap items-center gap-2"><span className="text-sm font-semibold">{i.title}</span><Badge tone={severityTone(i.severity)}>{i.severity}</Badge></div>
                      <p className="text-xs text-muted mt-1 leading-relaxed">{i.explanation}</p>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        </div>
      )}
    </NotesProvider>
  )
}
