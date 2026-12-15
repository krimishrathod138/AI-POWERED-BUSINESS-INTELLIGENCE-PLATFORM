import { describe, expect, it } from 'vitest'
import { fmtBytes, fmtCompact, fmtDate, fmtNumber, fmtPct, miniMarkdown, titleCase, toCSV } from '../utils/format'

describe('number formatting', () => {
  it('formats numbers and handles missing values', () => {
    expect(fmtNumber(1234567)).toBe((1234567).toLocaleString())
    expect(fmtNumber(null)).toBe('—')
    expect(fmtNumber('abc')).toBe('—')
  })
  it('compacts large numbers', () => {
    expect(fmtCompact(148_400_000)).toBe('148.4M')
    expect(fmtCompact(2500)).toBe('2.5K')
    expect(fmtCompact(undefined)).toBe('—')
  })
  it('formats signed percentages', () => {
    expect(fmtPct(17.93, 1, true)).toBe('+17.9%')
    expect(fmtPct(-3.2, 1, true)).toBe('-3.2%')
  })
  it('formats bytes', () => {
    expect(fmtBytes(0)).toMatch(/0/)
    expect(fmtBytes(1536)).toMatch(/1\.5 KB/)
  })
})

describe('dates', () => {
  it('treats naive API timestamps as UTC', () => {
    const naive = fmtDate('2026-12-14T09:04:48', true)
    const utc = fmtDate('2026-12-14T09:04:48Z', true)
    expect(naive).toBe(utc)
  })
  it('returns a dash for empty input', () => expect(fmtDate(null)).toBe('—'))
})

describe('text helpers', () => {
  it('title-cases snake case', () => expect(titleCase('net_profit_margin')).toBe('Net Profit Margin'))
  it('escapes HTML in mini markdown (no XSS from model output)', () => {
    const html = miniMarkdown('**Bold** <img src=x onerror=alert(1)>')
    expect(html).toContain('<strong>Bold</strong>')
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img')
  })
  it('builds CSV with quoting', () => {
    const csv = toCSV(['a', 'b'], [{ a: 'x,y', b: 'he said "hi"' }, { a: 1, b: null }])
    expect(csv.split('\n')[0]).toBe('a,b')
    expect(csv).toContain('"x,y"')
    expect(csv).toContain('"he said ""hi"""')
  })
})
