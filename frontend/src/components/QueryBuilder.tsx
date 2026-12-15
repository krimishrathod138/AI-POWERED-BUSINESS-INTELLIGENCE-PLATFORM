import { Plus, X } from 'lucide-react'
import type { ChartType, Column, QuerySpec } from '../types'

export const CHARTS: { value: ChartType; label: string }[] = [
  { value: 'bar', label: 'Bar' }, { value: 'hbar', label: 'Horizontal bar' }, { value: 'line', label: 'Line' }, { value: 'area', label: 'Area' },
  { value: 'pie', label: 'Pie' }, { value: 'donut', label: 'Donut' }, { value: 'scatter', label: 'Scatter' }, { value: 'heatmap', label: 'Heatmap' },
  { value: 'table', label: 'Table' }, { value: 'kpi', label: 'KPI card' },
]
const AGGS = ['sum', 'avg', 'median', 'min', 'max', 'count', 'count_distinct', 'std', 'var']
const OPS = [['eq', '='], ['neq', '≠'], ['gt', '>'], ['gte', '≥'], ['lt', '<'], ['lte', '≤'], ['contains', 'contains'], ['in', 'in (comma list)'], ['is_null', 'is empty'], ['not_null', 'not empty']]

export const measureAlias = (m: { column: string; agg: string; alias?: string }) => m.alias || (m.column === '*' ? 'count' : `${m.agg}_${m.column}`)

const ROW_NUMBER = /^(s\.?\s*no\.?|sr\.?\s*no\.?|sl\.?\s*no\.?|serial.*|#|row.*|index|id)$/i

/** Numeric columns that are real measures (no identifiers or row numbers). */
export const measureColumns = (cols: Column[]) => cols.filter((c) => c.semantic_type === 'numeric' && !c.is_identifier && !ROW_NUMBER.test(c.name.trim()))

/** The dataset's main measure: revenue, then expense/amount, cost, profit, quantity, else the first real numeric column. */
export function mainMeasure(cols: Column[], roles: Record<string, any> | null | undefined): Column | undefined {
  const nums = measureColumns(cols)
  for (const r of ['revenue', 'expense', 'cost', 'profit', 'quantity']) {
    const c = nums.find((x) => x.name === roles?.[r])
    if (c) return c
  }
  return nums[0]
}

export function defaultSpec(cols: Column[], roles: Record<string, any> | null | undefined): { spec: QuerySpec; chart: ChartType } {
  const num = mainMeasure(cols, roles)
  const date = cols.find((c) => c.name === roles?.date) ?? cols.find((c) => c.semantic_type === 'date')
  const cat = ['region', 'expense_category', 'category', 'department', 'vendor', 'product'].map((r) => cols.find((c) => c.name === roles?.[r])).find(Boolean)
    ?? cols.find((c) => c.semantic_type === 'categorical')
  if (date && num) return { spec: { date_dimension: { column: date.name, grain: 'month' }, measures: [{ column: num.name, agg: 'sum' }], limit: 500 }, chart: 'line' }
  if (cat && num) return { spec: { dimensions: [cat.name], measures: [{ column: num.name, agg: 'sum' }], limit: 50 }, chart: 'bar' }
  return { spec: { measures: [{ column: '*', agg: 'count' }] }, chart: 'kpi' }
}

interface Props {
  columns: Column[]
  spec: QuerySpec
  onChange: (s: QuerySpec) => void
  chart: ChartType
  onChart: (c: ChartType) => void
}

export function QueryBuilder({ columns, spec, onChange, chart, onChart }: Props) {
  const dims = columns.filter((c) => ['categorical', 'text', 'identifier', 'boolean'].includes(c.semantic_type))
  const real = measureColumns(columns)
  const nums = [...real, ...columns.filter((c) => c.semantic_type === 'numeric' && !real.includes(c))]  // measures first, ids last
  const dates = columns.filter((c) => c.semantic_type === 'date')
  const set = (patch: Partial<QuerySpec>) => onChange({ ...spec, ...patch })
  const measures = spec.measures ?? []
  const filters = spec.filters ?? []
  const outCols = [...(spec.date_dimension ? ['period'] : []), ...(spec.dimensions ?? []), ...measures.map(measureAlias)]

  return (
    <div className="space-y-4 text-sm">
      <div>
        <span className="label">Chart type</span>
        <div className="grid grid-cols-5 gap-1">
          {CHARTS.map((c) => (
            <button key={c.value} type="button" onClick={() => onChart(c.value)} aria-pressed={chart === c.value}
              className={`rounded-md border px-1.5 py-1 text-xs ${chart === c.value ? 'border-indigo-500 bg-indigo-500/10 text-indigo-700 dark:text-indigo-300' : 'border-line text-muted hover:text-fg'}`}>{c.label}</button>
          ))}
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <label className="block"><span className="label">Date dimension</span>
          <select className="input py-1.5" value={spec.date_dimension?.column ?? ''} onChange={(e) => set({ date_dimension: e.target.value ? { column: e.target.value, grain: spec.date_dimension?.grain ?? 'month' } : null })}>
            <option value="">None</option>{dates.map((c) => <option key={c.name}>{c.name}</option>)}
          </select></label>
        <label className="block"><span className="label">Granularity</span>
          <select className="input py-1.5" disabled={!spec.date_dimension} value={spec.date_dimension?.grain ?? 'month'} onChange={(e) => set({ date_dimension: { column: spec.date_dimension!.column, grain: e.target.value } })}>
            {['day', 'week', 'month', 'quarter', 'year'].map((g) => <option key={g}>{g}</option>)}
          </select></label>
      </div>
      <div>
        <span className="label">Dimensions (group by)</span>
        {[0, 1].map((i) => (
          <select key={i} className="input py-1.5 mb-1" value={spec.dimensions?.[i] ?? ''} aria-label={`Dimension ${i + 1}`}
            onChange={(e) => { const d = [...(spec.dimensions ?? [])]; if (e.target.value) d[i] = e.target.value; else d.splice(i, 1); set({ dimensions: d.filter(Boolean) }) }}>
            <option value="">{i === 0 ? 'None' : 'Split by (optional)'}</option>{dims.map((c) => <option key={c.name}>{c.name}</option>)}
          </select>
        ))}
      </div>
      <div>
        <span className="label flex justify-between">Measures <button type="button" className="text-indigo-600 dark:text-indigo-300" onClick={() => set({ measures: [...measures, { column: nums[0]?.name ?? '*', agg: nums[0] ? 'sum' : 'count' }] })}><Plus className="h-3.5 w-3.5 inline" /> add</button></span>
        {measures.map((m, i) => (
          <div key={i} className="flex gap-1 mb-1">
            <select className="input py-1.5 w-28" value={m.agg} aria-label="Aggregation" onChange={(e) => { const ms = [...measures]; ms[i] = { ...m, agg: e.target.value, column: e.target.value === 'count' && m.column === '*' ? '*' : m.column }; set({ measures: ms }) }}>
              {AGGS.map((a) => <option key={a}>{a}</option>)}
            </select>
            <select className="input py-1.5" value={m.column} aria-label="Measure column" onChange={(e) => { const ms = [...measures]; ms[i] = { ...m, column: e.target.value }; set({ measures: ms }) }}>
              {m.agg === 'count' && <option value="*">* (rows)</option>}
              {(m.agg === 'count' || m.agg === 'count_distinct' ? columns : nums).map((c) => <option key={c.name}>{c.name}</option>)}
            </select>
            <button type="button" className="btn-ghost p-1.5" aria-label="Remove measure" onClick={() => set({ measures: measures.filter((_, j) => j !== i) })}><X className="h-4 w-4" /></button>
          </div>
        ))}
      </div>
      <div>
        <span className="label flex justify-between">Filters <button type="button" className="text-indigo-600 dark:text-indigo-300" onClick={() => set({ filters: [...filters, { column: dims[0]?.name ?? columns[0].name, op: 'eq', value: '' }] })}><Plus className="h-3.5 w-3.5 inline" /> add</button></span>
        {filters.map((f, i) => (
          <div key={i} className="flex gap-1 mb-1">
            <select className="input py-1.5" value={f.column} aria-label="Filter column" onChange={(e) => { const fs = [...filters]; fs[i] = { ...f, column: e.target.value }; set({ filters: fs }) }}>
              {columns.map((c) => <option key={c.name}>{c.name}</option>)}
            </select>
            <select className="input py-1.5 w-24" value={f.op} aria-label="Operator" onChange={(e) => { const fs = [...filters]; fs[i] = { ...f, op: e.target.value }; set({ filters: fs }) }}>
              {OPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
            {!['is_null', 'not_null'].includes(f.op) && (
              <input className="input py-1.5" value={Array.isArray(f.value) ? f.value.join(',') : f.value ?? ''} aria-label="Filter value"
                onChange={(e) => { const fs = [...filters]; fs[i] = { ...f, value: f.op === 'in' ? e.target.value.split(',').map((s) => s.trim()) : e.target.value }; set({ filters: fs }) }} />
            )}
            <button type="button" className="btn-ghost p-1.5" aria-label="Remove filter" onClick={() => set({ filters: filters.filter((_, j) => j !== i) })}><X className="h-4 w-4" /></button>
          </div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-2">
        <label className="block"><span className="label">Date from</span><input type="date" className="input py-1.5" disabled={!dates.length} value={spec.date_range?.start ?? ''}
          onChange={(e) => set({ date_range: { ...spec.date_range, column: spec.date_range?.column ?? spec.date_dimension?.column ?? dates[0]?.name, start: e.target.value || undefined } })} /></label>
        <label className="block"><span className="label">Date to</span><input type="date" className="input py-1.5" disabled={!dates.length} value={spec.date_range?.end ?? ''}
          onChange={(e) => set({ date_range: { ...spec.date_range, column: spec.date_range?.column ?? spec.date_dimension?.column ?? dates[0]?.name, end: e.target.value || undefined } })} /></label>
      </div>
      <div className="grid grid-cols-3 gap-2">
        <label className="block col-span-2"><span className="label">Sort by</span>
          <select className="input py-1.5" value={spec.sort?.by ?? ''} onChange={(e) => set({ sort: e.target.value ? { by: e.target.value, desc: spec.sort?.desc ?? true } : null })}>
            <option value="">Default</option>{outCols.map((c) => <option key={c}>{c}</option>)}
          </select></label>
        <label className="block"><span className="label">Order</span>
          <select className="input py-1.5" value={spec.sort?.desc === false ? 'asc' : 'desc'} disabled={!spec.sort?.by} onChange={(e) => set({ sort: { by: spec.sort?.by, desc: e.target.value === 'desc' } })}>
            <option value="desc">Desc</option><option value="asc">Asc</option>
          </select></label>
      </div>
      <label className="block"><span className="label">Row limit</span><input type="number" min={1} max={5000} className="input py-1.5" value={spec.limit ?? 500} onChange={(e) => set({ limit: Number(e.target.value) || 500 })} /></label>
    </div>
  )
}
