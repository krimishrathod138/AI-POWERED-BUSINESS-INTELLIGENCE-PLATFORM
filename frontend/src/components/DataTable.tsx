import clsx from 'clsx'
import { ArrowDown, ArrowUp } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Row } from '../types'
import { fmtCell } from '../utils/format'

interface Props {
  columns: string[]
  rows: Row[]
  sort?: { by: string; desc: boolean } | null
  onSort?: (col: string) => void
  maxHeight?: number | string
  highlight?: (row: Row, idx: number) => boolean
  render?: Partial<Record<string, (v: any, row: Row) => ReactNode>>
  dense?: boolean
  empty?: string
  label?: string
}

export function DataTable({ columns, rows, sort, onSort, maxHeight = 480, highlight, render, dense, empty = 'No rows', label = 'Data table' }: Props) {
  return (
    // Focusable + labelled so keyboard users can scroll it (WCAG 2.1.1, axe "scrollable-region-focusable").
    <div className="overflow-auto rounded-lg border border-line focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/50"
      style={{ maxHeight }} tabIndex={0} role="region" aria-label={label}>
      <table className="min-w-full text-left">
        <thead className="sticky top-0 z-10 bg-surface2">
          <tr>
            {columns.map((c) => {
              const icon = sort?.by === c && (sort.desc ? <ArrowDown className="h-3 w-3" aria-hidden /> : <ArrowUp className="h-3 w-3" aria-hidden />)
              return (
                <th key={c} scope="col" className="px-3 py-2 text-xs font-semibold text-muted whitespace-nowrap border-b border-line"
                  aria-sort={sort?.by === c ? (sort.desc ? 'descending' : 'ascending') : undefined}>
                  {onSort ? (
                    <button type="button" className="inline-flex items-center gap-1 hover:text-fg focus:outline-none focus-visible:underline"
                      onClick={() => onSort(c)}>{c}{icon}</button>
                  ) : (
                    <span className="inline-flex items-center gap-1">{c}{icon}</span>
                  )}
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.length === 0 && (
            <tr><td colSpan={columns.length} className="px-3 py-8 text-center text-sm text-muted">{empty}</td></tr>
          )}
          {rows.map((r, i) => (
            <tr key={i} className={clsx('hover:bg-surface2/70', highlight?.(r, i) && 'bg-amber-50 dark:bg-amber-500/10')}>
              {columns.map((c) => {
                const v = r[c]
                return (
                  <td key={c} className={clsx(dense ? 'px-3 py-1.5 text-xs' : 'table-cell', typeof v === 'number' && 'text-right num', v === null && 'text-muted italic')}>
                    {render?.[c] ? render[c]!(v, r) : v === null || v === undefined ? 'null' : fmtCell(v)}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
