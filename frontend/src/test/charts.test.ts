import { describe, expect, it } from 'vitest'
import { buildOption, forecastOption } from '../charts/options'
import { colorFor, OTHER, SERIES_LIGHT } from '../charts/palette'
import { defaultSpec, measureAlias } from '../components/QueryBuilder'
import type { Column } from '../types'

const rows = [
  { Region: 'North', sum_Sales: 50 }, { Region: 'East', sum_Sales: 30 }, { Region: 'West', sum_Sales: 10 },
]

describe('buildOption', () => {
  it('builds a single-axis bar chart from an aggregate result', () => {
    const o: any = buildOption('bar', ['Region', 'sum_Sales'], rows, ['sum_Sales'], false)
    expect(o.xAxis.data).toEqual(['North', 'East', 'West'])
    expect(Array.isArray(o.yAxis)).toBe(false) // never dual-axis
    expect(o.series).toHaveLength(1)
    expect(o.series[0].data).toEqual([50, 30, 10])
    expect(o.legend.show).toBe(false) // single series: no legend
  })

  it('folds pie slices beyond 7 into "Other"', () => {
    const many = Array.from({ length: 10 }, (_, i) => ({ k: `c${i}`, v: 10 - i }))
    const o: any = buildOption('pie', ['k', 'v'], many, ['v'], false)
    const data = o.series[0].data
    expect(data).toHaveLength(8)
    expect(data[7]).toMatchObject({ name: 'Other', value: 3 + 2 + 1 })
  })

  it('splits by a second dimension and caps series at 7 + Other', () => {
    const r = [] as any[]
    for (let s = 0; s < 10; s++) for (const m of ['2026-01', '2026-02']) r.push({ period: m, Region: `R${s}`, sum_Sales: 100 - s })
    const o: any = buildOption('line', ['period', 'Region', 'sum_Sales'], r, ['sum_Sales'], false)
    expect(o.series).toHaveLength(8)
    expect(o.series[7].name).toBe('Other')
  })

  it('shows an explicit empty state instead of a fake chart', () => {
    const o: any = buildOption('bar', ['Region', 'sum_Sales'], [], ['sum_Sales'], false)
    expect(o.title.text).toMatch(/No data/)
    expect(o.series).toBeUndefined()
  })
})

describe('palette', () => {
  it('assigns categorical colours in fixed order and greys out "Other"', () => {
    const c = colorFor(['A', 'B', 'Other'], false)
    expect(c.A).toBe(SERIES_LIGHT[0])
    expect(c.B).toBe(SERIES_LIGHT[1])
    expect(c.Other).toBe(OTHER)
  })
})

describe('forecastOption', () => {
  it('draws the forecast as a distinct dashed "estimate" series', () => {
    const o: any = forecastOption(
      [{ period: '2026-01-01', actual: 10 }, { period: '2026-02-01', actual: 12 }],
      [{ period: '2026-03-01', value: 13, lower: 11, upper: 15 }], undefined, undefined, false)
    const fc = o.series.find((s: any) => s.name === 'Forecast (estimate)')
    expect(fc.lineStyle.type).toBe('dashed')
    expect(fc.data).toEqual([null, 12, 13])
  })
})

describe('query builder helpers', () => {
  it('derives measure aliases like the backend', () => {
    expect(measureAlias({ column: 'Sales', agg: 'sum' })).toBe('sum_Sales')
    expect(measureAlias({ column: '*', agg: 'count' })).toBe('count')
    expect(measureAlias({ column: 'Sales', agg: 'sum', alias: 'Revenue' })).toBe('Revenue')
  })
  it('defaults to a monthly trend when a date and revenue column exist', () => {
    const cols = [
      { name: 'Order_Date', semantic_type: 'date' }, { name: 'Sales', semantic_type: 'numeric' }, { name: 'Region', semantic_type: 'categorical' },
    ] as Column[]
    const d = defaultSpec(cols, { revenue: 'Sales', date: 'Order_Date' })
    expect(d.chart).toBe('line')
    expect(d.spec.date_dimension).toEqual({ column: 'Order_Date', grain: 'month' })
    expect(d.spec.measures).toEqual([{ column: 'Sales', agg: 'sum' }])
  })
})
