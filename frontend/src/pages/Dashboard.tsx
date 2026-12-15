import { useQuery } from '@tanstack/react-query'
import { Banknote, Gauge, Lightbulb, Percent, Receipt, ShoppingCart, Upload, Users, Wallet } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ChartView } from '../components/ChartView'
import { DataTable } from '../components/DataTable'
import { Badge, Card, EmptyState, ErrorState, KpiCard, PageHeader, Skeleton, severityTone } from '../components/ui'
import { useWorkspace } from '../context/WorkspaceContext'
import { useOverview } from '../hooks/useData'
import { api, errorMessage } from '../services/api'
import type { Insight } from '../types'
import { fmtCompact, fmtNumber, fmtPct } from '../utils/format'

export default function Dashboard() {
  const { wsId, current, workspaces, loading } = useWorkspace()
  const ov = useOverview()
  const ins = useQuery({ queryKey: ['insights', wsId], enabled: !!wsId && !!(ov.data?.sales || ov.data?.expenses?.available),
    queryFn: async () => (await api.get<{ insights: Insight[] }>(`/workspaces/${wsId}/insights`)).data })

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
  return (
    <div>
      <PageHeader icon={<Gauge className="h-5 w-5" />} title={current ? `${current.name} overview` : 'Overview'}
        subtitle={d?.sales_dataset ? <>Business performance from <b>{d.sales_dataset.name}</b> (v{d.sales_dataset.version})
          {d.expense_dataset && <> and <b>{d.expense_dataset.name}</b></>}{s?.date_range && <> · {s.date_range.start?.slice(0, 10)} → {s.date_range.end?.slice(0, 10)}</>}</>
          : d?.expense_dataset ? <>Spend analysis from <b>{d.expense_dataset.name}</b> (v{d.expense_dataset.version})
            {e?.monthly?.length > 0 && <> · {e.monthly[0].period} → {e.monthly[e.monthly.length - 1].period}</>}</>
          : 'Upload a sales or expense/purchase dataset to see KPIs.'}
        actions={<><Link to="/app/upload" className="btn-secondary"><Upload className="h-4 w-4" /> Upload</Link><Link to="/app/reports" className="btn-primary">Generate report</Link></>} />
      {ov.isLoading && <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">{[...Array(8)].map((_, i) => <Skeleton key={i} className="h-28" />)}</div>}
      {ov.isError && <ErrorState message={errorMessage(ov.error)} retry={() => ov.refetch()} />}
      {d && !s && !e && (
        <Card><EmptyState title="No business data yet" text="Upload Sales_Report.xlsx and Expenses.xlsx from data/sample to explore the platform. Columns such as revenue, cost, date, product and region are detected automatically."
          action={<Link className="btn-primary" to="/app/upload"><Upload className="h-4 w-4" /> Upload data</Link>} /></Card>
      )}
      {d && (s || e) && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {t && <KpiCard label="Total revenue" value={fmtCompact(t.revenue)} delta={g?.mom} deltaLabel={g?.period ? `MoM (${g.period})` : 'MoM'} icon={<Banknote className="h-4 w-4" />} hint={g?.yoy != null ? `YoY ${fmtPct(g.yoy, 1, true)}` : undefined} />}
            {t?.gross_profit != null && <KpiCard label="Gross profit" value={fmtCompact(t.gross_profit)} delta={s.growth?.profit?.mom} deltaLabel="MoM" icon={<Wallet className="h-4 w-4" />} hint="Revenue − cost of sales" />}
            {t?.gross_margin_pct != null && <KpiCard label="Gross margin" value={fmtPct(t.gross_margin_pct)} icon={<Percent className="h-4 w-4" />}
              hint={s.growth?.margin_pct?.current != null ? `Latest month ${fmtPct(s.growth.margin_pct.current)} vs ${fmtPct(s.growth.margin_pct.previous)}` : undefined} />}
            {np?.available ? <KpiCard label="Net operating profit" value={fmtCompact(np.net_profit)} delta={np.net_profit_growth?.mom} deltaLabel="MoM" icon={<Receipt className="h-4 w-4" />} hint={`${fmtPct(np.net_margin_pct)} net margin`} />
              : e?.available ? <KpiCard label={s ? 'Operating expenses' : 'Total spend'} value={fmtCompact(e.totals.expenses)} delta={e.growth?.expenses?.mom}
                  deltaLabel={e.growth?.expenses?.period ? `MoM (${e.growth.expenses.period})` : 'MoM'} inverse icon={<Receipt className="h-4 w-4" />}
                  hint={e.growth?.expenses?.mom == null ? (e.monthly?.length > 1 ? 'Not enough complete months for MoM' : 'Single month of data') : undefined} />
              : <KpiCard label="Net profit" value="—" hint="Upload an expense dataset" icon={<Receipt className="h-4 w-4" />} />}
            {!s && e?.available && <>
              <KpiCard label="Transactions" value={fmtNumber(e.totals.records)} icon={<ShoppingCart className="h-4 w-4" />} hint={`Average ${fmtCompact(e.totals.average)}`} />
              {e.vendor_concentration && <KpiCard label="Vendors" value={fmtNumber(e.vendor_concentration.vendors)} icon={<Users className="h-4 w-4" />}
                hint={`Top 5 receive ${fmtPct(e.vendor_concentration.top5_share_pct)}`} />}
              {e.categories && <KpiCard label="Largest category" value={fmtPct(e.categories[0].share_pct)} icon={<Percent className="h-4 w-4" />} hint={e.categories[0].name} />}
            </>}
            {t && <KpiCard label="Orders" value={fmtNumber(t.orders)} icon={<ShoppingCart className="h-4 w-4" />} hint={`AOV ${fmtNumber(t.aov, 2)}`} />}
            {cust?.available && <KpiCard label="Customers" value={fmtNumber(cust.total_customers)} icon={<Users className="h-4 w-4" />} hint={cust.repeat_customer_rate_pct != null ? `${fmtPct(cust.repeat_customer_rate_pct)} repeat` : undefined} />}
            {e?.available && np?.available && <KpiCard label="Operating expenses" value={fmtCompact(e.totals.expenses)} delta={e.growth?.expenses?.mom} deltaLabel="MoM" inverse icon={<Receipt className="h-4 w-4" />} />}
            {cust?.clv && <KpiCard label="Avg. customer value" value={fmtCompact(cust.clv.average)} hint="Historical CLV" icon={<Users className="h-4 w-4" />} />}
          </div>
          {s?.partial_month_excluded && <p className="text-xs text-muted -mt-3">The final month is incomplete and is excluded from growth calculations.</p>}

          <div className="grid lg:grid-cols-3 gap-4">
            {s?.monthly?.length > 0 && (
              <Card className="lg:col-span-2" title="Revenue, cost & gross profit by month" subtitle="Same currency unit, single axis">
                <ChartView type="line" columns={['period', 'revenue', ...(s.monthly[0].cost !== undefined ? ['cost', 'profit'] : [])]} rows={s.monthly}
                  measures={['revenue', ...(s.monthly[0].cost !== undefined ? ['cost', 'profit'] : [])]} height={300} title="monthly_performance" />
              </Card>
            )}
            {s?.regions && (
              <Card title="Revenue by region"><ChartView type="hbar" columns={['name', 'revenue']} rows={s.regions} measures={['revenue']} height={300} title="revenue_by_region" /></Card>
            )}
            {s?.top_products && (
              <Card title="Top products by revenue" className="lg:col-span-2">
                <ChartView type="bar" columns={['name', 'revenue']} rows={s.top_products} measures={['revenue']} height={280} title="top_products" />
              </Card>
            )}
            {e?.monthly?.length > 1 && (
              <Card className="lg:col-span-2" title={s ? 'Operating expenses by month' : 'Spend by month'} subtitle={e.partial_month_excluded ? 'The final month is incomplete' : undefined}>
                <ChartView type="line" columns={['period', 'expenses']} rows={e.monthly} measures={['expenses']} height={280} title="expenses_by_month" />
              </Card>
            )}
            {e?.categories && (
              <Card title="Spend by category" subtitle={e.categories.length > 10 ? `Top 10 of ${e.categories.length}` : undefined}>
                <ChartView type="hbar" columns={['name', 'amount']} rows={e.categories.slice(0, 10)} measures={['amount']} height={280} title="spend_by_category" />
              </Card>
            )}
            {e?.vendors && (
              <Card title="Top vendors by spend" className="lg:col-span-2" subtitle={`${fmtNumber(e.vendor_concentration?.vendors)} vendors in total`}>
                <ChartView type="hbar" columns={['name', 'amount']} rows={e.vendors.slice(0, 10)} measures={['amount']} height={300} title="top_vendors" />
              </Card>
            )}
            {e?.largest_transactions?.length > 0 && !s && (
              <Card title="Largest transactions" className={e?.vendors ? '' : 'lg:col-span-3'}>
                <DataTable columns={Object.keys(e.largest_transactions[0])} rows={e.largest_transactions} maxHeight={300} dense />
              </Card>
            )}
            {e?.departments && (
              <Card title="Expenses by department"><ChartView type="donut" columns={['name', 'amount']} rows={e.departments} measures={['amount']} height={280} title="expenses_by_department" /></Card>
            )}
            {cust?.monthly_new_vs_returning && (
              <Card title="New vs returning customers" subtitle="Customers active per month" className="lg:col-span-2">
                <ChartView type="bar" columns={['period', 'new', 'returning']} rows={cust.monthly_new_vs_returning.slice(-18)} measures={['new', 'returning']} height={260} title="new_vs_returning" />
              </Card>
            )}
            {s?.categories && (
              <Card title="Revenue by category"><ChartView type="pie" columns={['name', 'revenue']} rows={s.categories} measures={['revenue']} height={260} title="revenue_by_category" /></Card>
            )}
          </div>

          {ins.data && ins.data.insights.length > 0 && (
            <Card title="Latest insights" subtitle="Statistical findings from your data" actions={<Link to="/app/insights" className="btn-ghost text-xs">View all</Link>}>
              <div className="grid md:grid-cols-2 gap-3">
                {ins.data.insights.slice(0, 4).map((i) => (
                  <div key={i.id} className="rounded-lg border border-line p-3 flex gap-3">
                    <Lightbulb className="h-4 w-4 mt-0.5 text-indigo-500 shrink-0" />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium">{i.title}</span><Badge tone={severityTone(i.severity)}>{i.severity}</Badge></div>
                      <p className="text-xs text-muted mt-1">{i.explanation}</p>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  )
}
