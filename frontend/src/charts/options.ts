import type { ChartType, Row } from '../types'
import { fmtCompact, fmtNumber } from '../utils/format'
import { chrome, colorFor, OTHER, SEQ_GREEN, series } from './palette'

/** Shared axis/tooltip styling: recessive grid, secondary ink, crosshair on line/area. */
export function base(dark: boolean) {
  const c = chrome(dark)
  return {
    textStyle: { fontFamily: '"Libre Franklin", system-ui, sans-serif', color: c.text },
    grid: { left: 8, right: 16, top: 32, bottom: 8, containLabel: true },
    tooltip: {
      backgroundColor: c.surface, borderColor: dark ? '#3C4A43' : '#18211C',
      textStyle: { color: c.text, fontSize: 12 }, extraCssText: 'box-shadow:0 6px 18px rgba(14,30,24,.14);border-radius:3px;font-variant-numeric:tabular-nums;',
      valueFormatter: (v: unknown) => (typeof v === 'number' ? fmtNumber(v, Math.abs(v) < 100 ? 2 : 0) : String(v ?? '—')),
    },
    legend: { top: 0, left: 0, textStyle: { color: c.muted, fontSize: 11 }, icon: 'rect', itemWidth: 10, itemHeight: 10 },
  }
}

const axis = (dark: boolean, type: 'category' | 'value', data?: unknown[]) => {
  const c = chrome(dark)
  return {
    type, data,
    axisLine: { show: type === 'category', lineStyle: { color: c.axis } },
    axisTick: { show: false },
    axisLabel: { color: c.muted, fontSize: 11, hideOverlap: true, formatter: type === 'value' ? (v: number) => fmtCompact(v) : undefined },
    splitLine: { show: type === 'value', lineStyle: { color: c.grid } },
  }
}

const label = (v: unknown) => {
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(v)) return v.slice(0, 10).replace(/-01$/, '')
  return v === null || v === undefined ? '(blank)' : String(v)
}

/**
 * Build an ECharts option from an aggregate result.
 * x = first non-measure column (period or dimension); y = measure columns.
 * A second dimension becomes the series split (folded to "Other" after 8).
 */
export function buildOption(type: ChartType, columns: string[], rows: Row[], measures: string[], dark: boolean) {
  const b = base(dark)
  const pal = series(dark)
  const dims = columns.filter((c) => !measures.includes(c))
  const x = dims[0]
  const split = dims[1]
  if (!rows.length) return { ...b, title: { text: 'No data for the current selection', left: 'center', top: 'middle', textStyle: { color: chrome(dark).muted, fontSize: 13, fontWeight: 400 } } }

  if (type === 'pie' || type === 'donut') {
    const m = measures[0]
    const sorted = [...rows].sort((a, b2) => Number(b2[m]) - Number(a[m]))
    const head = sorted.slice(0, 7)
    const rest = sorted.slice(7).reduce((s, r) => s + Number(r[m] || 0), 0)
    const data = head.map((r, i) => ({ name: label(r[x]), value: r[m], itemStyle: { color: pal[i] } }))
    if (rest) data.push({ name: 'Other', value: rest, itemStyle: { color: OTHER } })
    return {
      ...b, tooltip: { ...b.tooltip, trigger: 'item' }, legend: { ...b.legend, type: 'scroll' },
      series: [{ type: 'pie', radius: type === 'donut' ? ['52%', '78%'] : ['0%', '78%'], center: ['50%', '56%'], data,
        itemStyle: { borderColor: chrome(dark).surface, borderWidth: 2, borderRadius: 4 },
        label: { color: chrome(dark).muted, fontSize: 11, formatter: '{b}: {d}%' } }],
    }
  }

  if (type === 'scatter') {
    const [mx, my] = measures.length >= 2 ? measures : [x, measures[0]]
    return {
      ...b, tooltip: { ...b.tooltip, trigger: 'item' },
      xAxis: { ...axis(dark, 'value'), name: mx, nameLocation: 'middle', nameGap: 28, nameTextStyle: { color: chrome(dark).muted } },
      yAxis: { ...axis(dark, 'value'), name: my, nameTextStyle: { color: chrome(dark).muted } },
      series: [{ type: 'scatter', symbolSize: 9, data: rows.map((r) => [r[mx], r[my], label(r[x])]),
        itemStyle: { color: pal[0], opacity: 0.8, borderColor: chrome(dark).surface, borderWidth: 1 } }],
    }
  }

  if (type === 'heatmap' && split) {
    const m = measures[0]
    const xs = [...new Set(rows.map((r) => label(r[x])))]
    const ys = [...new Set(rows.map((r) => label(r[split])))]
    const vals = rows.map((r) => Number(r[m]) || 0)
    return {
      ...b, tooltip: { ...b.tooltip, trigger: 'item' }, grid: { ...b.grid, bottom: 48 },
      xAxis: axis(dark, 'category', xs), yAxis: axis(dark, 'category', ys),
      visualMap: { min: Math.min(...vals), max: Math.max(...vals), calculable: true, orient: 'horizontal', left: 'center', bottom: 0,
        inRange: { color: dark ? [...SEQ_GREEN].reverse() : SEQ_GREEN }, textStyle: { color: chrome(dark).muted } },
      series: [{ type: 'heatmap', data: rows.map((r) => [xs.indexOf(label(r[x])), ys.indexOf(label(r[split])), r[m]]),
        itemStyle: { borderColor: chrome(dark).surface, borderWidth: 2, borderRadius: 3 } }],
    }
  }

  const horizontal = type === 'hbar'
  const isLine = type === 'line' || type === 'area'
  const cats = [...new Set(rows.map((r) => label(r[x])))]
  let seriesDefs: { name: string; data: (number | null)[] }[]
  if (split && measures.length === 1) {
    const m = measures[0]
    const totals = new Map<string, number>()
    rows.forEach((r) => totals.set(label(r[split]), (totals.get(label(r[split])) || 0) + Number(r[m] || 0)))
    const names = [...totals.entries()].sort((a, b2) => b2[1] - a[1]).map(([n]) => n)
    const keep = names.slice(0, 7)
    seriesDefs = keep.map((n) => ({ name: n, data: cats.map((c) => { const r = rows.find((rr) => label(rr[x]) === c && label(rr[split]) === n); return r ? Number(r[m]) : null }) }))
    if (names.length > 7) {
      seriesDefs.push({ name: 'Other', data: cats.map((c) => rows.filter((rr) => label(rr[x]) === c && !keep.includes(label(rr[split]))).reduce((s, rr) => s + Number(rr[m] || 0), 0)) })
    }
  } else {
    seriesDefs = measures.map((m) => ({ name: m, data: cats.map((c) => { const r = rows.find((rr) => label(rr[x]) === c); return r ? Number(r[m]) : null }) }))
  }
  const colors = colorFor(seriesDefs.map((s) => s.name), dark)
  const many = seriesDefs.length > 1
  return {
    ...b,
    legend: many ? { ...b.legend, type: 'scroll' } : { show: false },
    grid: { ...b.grid, top: many ? 32 : 12 },
    tooltip: { ...b.tooltip, trigger: 'axis', axisPointer: { type: isLine ? 'line' : 'shadow' } },
    xAxis: horizontal ? axis(dark, 'value') : axis(dark, 'category', cats),
    yAxis: horizontal ? { ...axis(dark, 'category', [...cats].reverse()), axisLabel: { ...axis(dark, 'category').axisLabel, width: 140, overflow: 'truncate' } } : axis(dark, 'value'),
    series: seriesDefs.map((s) => ({
      name: s.name,
      type: isLine ? 'line' : 'bar',
      data: horizontal ? [...s.data].reverse() : s.data,
      smooth: false, showSymbol: cats.length <= 16, symbolSize: 8,
      lineStyle: { width: 2 },
      areaStyle: type === 'area' ? { opacity: 0.18 } : undefined,
      stack: type === 'area' && many ? 'total' : undefined,
      barMaxWidth: 36, barGap: '8%',
      itemStyle: { color: colors[s.name] ?? OTHER, borderRadius: horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0] },
      emphasis: { focus: 'series' },
    })),
  }
}

/** Line of actuals + forecast with a shaded interval band (forecasts are visually distinct: dashed). */
export function forecastOption(history: { period: string; actual: number }[], forecast: { period: string; value: number; lower: number; upper: number }[],
  test: Row[] | undefined, bestModel: string | undefined, dark: boolean) {
  const b = base(dark)
  const pal = series(dark)
  const periods = [...history.map((h) => h.period.slice(0, 7)), ...forecast.map((f) => f.period.slice(0, 7))]
  const n = history.length
  const pad = (arr: (number | null)[], before: number) => [...Array(before).fill(null), ...arr]
  const lastActual = history[n - 1]?.actual ?? null
  return {
    ...b,
    legend: { ...b.legend, data: ['Actual', 'Forecast (estimate)', 'Holdout prediction'] },
    tooltip: { ...b.tooltip, trigger: 'axis' },
    xAxis: axis(dark, 'category', periods),
    yAxis: axis(dark, 'value'),
    series: [
      { name: 'Actual', type: 'line', data: history.map((h) => h.actual), lineStyle: { width: 2 }, itemStyle: { color: pal[0] }, showSymbol: false },
      ...(test && bestModel ? [{ name: 'Holdout prediction', type: 'line', data: pad(test.map((t) => t[bestModel] ?? null), n - test.length),
        lineStyle: { width: 2, type: 'dotted' }, itemStyle: { color: pal[2] }, showSymbol: true, symbolSize: 6 }] : []),
      { name: 'Lower', type: 'line', data: pad([lastActual, ...forecast.map((f) => f.lower)], n - 1), lineStyle: { opacity: 0 }, stack: 'band', symbol: 'none', tooltip: { show: false } },
      { name: 'Interval', type: 'line', data: pad([0, ...forecast.map((f) => f.upper - f.lower)], n - 1), lineStyle: { opacity: 0 }, stack: 'band', symbol: 'none',
        areaStyle: { color: pal[1], opacity: 0.15 }, tooltip: { show: false } },
      { name: 'Forecast (estimate)', type: 'line', data: pad([lastActual, ...forecast.map((f) => f.value)], n - 1), lineStyle: { width: 2, type: 'dashed' },
        itemStyle: { color: pal[1] }, symbolSize: 7 },
    ],
  }
}
