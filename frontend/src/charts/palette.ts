/**
 * Chart palette – validated reference categorical palette (CVD-safe in fixed order, never cycled).
 * Light and dark are separately selected steps of the same eight hues.
 */
export const SERIES_LIGHT = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']
export const SERIES_DARK = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263']
export const OTHER = '#94a3b8'

export const SEQ_BLUE = ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e']

export const STATUS = { good: '#0aac23', warning: '#fbb315', serious: '#f18a59', critical: '#dc3c3d' }

export const chrome = (dark: boolean) => ({
  surface: dark ? '#151c2c' : '#ffffff',
  text: dark ? '#e6ebf5' : '#191919',
  muted: dark ? '#9ca3b4' : '#666666',
  grid: dark ? '#2c364c' : '#e7e7e7',
  axis: dark ? '#475066' : '#c2c2c2',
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
