// Modular ECharts: only the chart types and components the app uses are bundled (1,128 kB → 620 kB, 379 → 211 kB gzip).
// Add the matching module here when a new chart type or component is introduced, or it will silently not render.
import * as echarts from 'echarts/core'
import { BarChart, HeatmapChart, LineChart, PieChart, ScatterChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TitleComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import { LabelLayout } from 'echarts/features'
import { CanvasRenderer } from 'echarts/renderers'
import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react'
import { useTheme } from '../context/ThemeContext'

echarts.use([
  BarChart, HeatmapChart, LineChart, PieChart, ScatterChart,
  GridComponent, LegendComponent, TitleComponent, TooltipComponent, VisualMapComponent,
  LabelLayout, CanvasRenderer,
])

export interface EChartHandle { toDataURL: () => string | undefined }

interface Props {
  option: echarts.EChartsCoreOption
  height?: number | string
  onClick?: (p: { name: string; seriesName?: string; value: unknown; data: unknown }) => void
  ariaLabel?: string
}

/** Thin ECharts wrapper: resizes with its container, re-themes on dark-mode change. */
export const EChart = forwardRef<EChartHandle, Props>(function EChart({ option, height = 300, onClick, ariaLabel }, ref) {
  const el = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const { dark } = useTheme()
  const clickRef = useRef(onClick)
  clickRef.current = onClick

  useEffect(() => {
    if (!el.current) return
    const c = echarts.init(el.current, undefined, { renderer: 'canvas' })
    chart.current = c
    c.on('click', (p: any) => clickRef.current?.({ name: p.name, seriesName: p.seriesName, value: p.value, data: p.data }))
    const ro = new ResizeObserver(() => c.resize())
    ro.observe(el.current)
    return () => { ro.disconnect(); c.dispose(); chart.current = null }
  }, [])

  useEffect(() => {
    chart.current?.setOption({ backgroundColor: 'transparent', animationDuration: 400, ...option } as any, true)
  }, [option, dark])

  useImperativeHandle(ref, () => ({
    toDataURL: () => chart.current?.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: dark ? '#151c2c' : '#ffffff' }),
  }), [dark])

  return <div ref={el} style={{ height, width: '100%' }} role="img" aria-label={ariaLabel ?? 'Chart'} />
})
