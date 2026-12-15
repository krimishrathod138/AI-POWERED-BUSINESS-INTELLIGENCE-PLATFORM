import { Download, Image as ImageIcon, Table2, BarChart3 } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { EChart, type EChartHandle } from '../charts/EChart'
import { buildOption } from '../charts/options'
import { useTheme } from '../context/ThemeContext'
import type { ChartType, Row } from '../types'
import { fmtCompact, fmtNumber, saveText, toCSV } from '../utils/format'
import { DataTable } from './DataTable'

interface Props {
  type: ChartType
  columns: string[]
  rows: Row[]
  measures: string[]
  height?: number
  title?: string
  onPointClick?: (name: string) => void
  toolbar?: boolean
}

/** Renders a query result as chart/KPI/table, with table toggle and CSV/PNG export. */
export function ChartView({ type, columns, rows, measures, height = 280, title = 'chart', onPointClick, toolbar = true }: Props) {
  const { dark } = useTheme()
  const [asTable, setAsTable] = useState(type === 'table')
  const ref = useRef<EChartHandle>(null)
  const option = useMemo(() => buildOption(type, columns, rows, measures, dark), [type, columns, rows, measures, dark])
  const slug = title.replace(/[^\w]+/g, '_').toLowerCase()

  if (type === 'kpi') {
    const m = measures[0]
    const v = rows[0]?.[m]
    return (
      <div className="flex flex-col justify-center py-4" style={{ minHeight: Math.min(height, 140) }}>
        <div className="text-3xl font-semibold tracking-tight" title={fmtNumber(v, 2)}>{fmtCompact(v)}</div>
        <div className="text-xs text-muted mt-1">{m}{rows.length > 1 ? ` · first of ${rows.length} rows` : ''}</div>
      </div>
    )
  }
  return (
    <div>
      {toolbar && (
        <div className="flex justify-end gap-1 -mt-1 mb-1">
          {type !== 'table' && (
            <button className="btn-ghost p-1.5" title={asTable ? 'Show chart' : 'Show table'} aria-label={asTable ? 'Show chart' : 'Show table'} onClick={() => setAsTable(!asTable)}>
              {asTable ? <BarChart3 className="h-4 w-4" /> : <Table2 className="h-4 w-4" />}
            </button>
          )}
          <button className="btn-ghost p-1.5" title="Download CSV" aria-label="Download CSV" onClick={() => saveText(toCSV(columns, rows), `${slug}.csv`)}>
            <Download className="h-4 w-4" />
          </button>
          {!asTable && (
            <button className="btn-ghost p-1.5" title="Download PNG" aria-label="Download PNG" onClick={() => {
              const url = ref.current?.toDataURL()
              if (url) { const a = document.createElement('a'); a.href = url; a.download = `${slug}.png`; a.click() }
            }}>
              <ImageIcon className="h-4 w-4" />
            </button>
          )}
        </div>
      )}
      {asTable ? <DataTable columns={columns} rows={rows} maxHeight={height} dense />
        : <EChart ref={ref} option={option} height={height} ariaLabel={title} onClick={onPointClick ? (p) => onPointClick(p.name) : undefined} />}
    </div>
  )
}
