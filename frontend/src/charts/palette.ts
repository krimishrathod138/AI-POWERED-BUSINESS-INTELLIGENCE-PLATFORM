/**
 * Chart palette: eight categorical hues in a fixed order, never cycled.
 * Validated with the dataviz six-checks script against the chart surfaces
 * (light #FBFBF8, dark #131D19): lightness band, chroma floor, adjacent CVD ΔE ≥ 8,
 * normal-vision floor, contrast ≥ 3:1. Light and dark are separately chosen steps of the same hues.
 * Vermilion (note keys) and amber (data-quality caveats) are reserved and not used for series.
 */
export const SERIES_LIGHT = ['#1F8A63', '#2F75D6', '#DA6624', '#7A55D8', '#0E98B0', '#B0702A', '#D9579A', '#6D9C1F']
export const SERIES_DARK = ['#2BA676', '#4A8AE8', '#E5733A', '#9478EA', '#22AFC6', '#C9863C', '#E46AA6', '#7CA52C']
export const OTHER = '#9AA39C'

/** Single-hue sequential ramp (light → dark) for magnitude. */
export const SEQ_GREEN = ['#DCEFE5', '#B5DCC8', '#86C3A6', '#55A783', '#2E8A64', '#1C6C4D', '#0E4E37']

export const STATUS = { good: '#1F8A63', warning: '#C98A12', serious: '#DA6624', critical: '#C2362F' }

export const chrome = (dark: boolean) => ({
  surface: dark ? '#131D19' : '#FBFBF8',
  text: dark ? '#E4EAE5' : '#18211C',
  muted: dark ? '#9AA8A0' : '#535C56',
  grid: dark ? '#24312B' : '#E3E6DF',
  axis: dark ? '#3C4A43' : '#B9BFB5',
})

export const series = (dark: boolean) => (dark ? SERIES_DARK : SERIES_LIGHT)

/** Stable colour per entity name – colour follows the entity, not its rank. */
export function colorFor(names: string[], dark: boolean): Record<string, string> {
  const pal = series(dark)
  const out: Record<string, string> = {}
  let k = 0
  // "Other" is a fold bucket, not an entity: always neutral grey, and it does not consume a hue slot.
  names.forEach((n) => { out[n] = n === 'Other' ? OTHER : k < pal.length ? pal[k++] : OTHER })
  return out
}
