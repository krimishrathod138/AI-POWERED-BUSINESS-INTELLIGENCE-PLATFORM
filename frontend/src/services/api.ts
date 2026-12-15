import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'

/** Access token lives in memory only; the refresh token is an httpOnly cookie set by the API. */
let accessToken: string | null = null
let onAuthLost: (() => void) | null = null

export const setAccessToken = (t: string | null) => { accessToken = t }
export const getAccessToken = () => accessToken
export const setOnAuthLost = (fn: () => void) => { onAuthLost = fn }

export const api = axios.create({ baseURL: '/api/v1', withCredentials: true, timeout: 120_000 })

api.interceptors.request.use((cfg) => {
  if (accessToken) cfg.headers.Authorization = `Bearer ${accessToken}`
  return cfg
})

let refreshing: Promise<string | null> | null = null

export async function refreshAccessToken(): Promise<string | null> {
  if (!refreshing) {
    refreshing = axios
      .post('/api/v1/auth/refresh', {}, { withCredentials: true })
      .then((r) => { setAccessToken(r.data.access_token); return r.data.access_token as string })
      .catch(() => { setAccessToken(null); return null })
      .finally(() => { setTimeout(() => { refreshing = null }, 0) })
  }
  return refreshing
}

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const cfg = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined
    const url = cfg?.url ?? ''
    if (error.response?.status === 401 && cfg && !cfg._retry && !url.includes('/auth/')) {
      cfg._retry = true
      const token = await refreshAccessToken()
      if (token) {
        cfg.headers.Authorization = `Bearer ${token}`
        return api(cfg)
      }
      onAuthLost?.()
    }
    return Promise.reject(error)
  },
)

export function errorMessage(e: unknown, fallback = 'Something went wrong'): string {
  const err = e as AxiosError<{ detail?: any }>
  const d = err?.response?.data?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d) && d.length) {
    return d.map((x: any) => `${(x.loc || []).slice(1).join('.')}: ${x.msg}`.replace(/^: /, '')).join('; ')
  }
  if (err?.response?.status === 429) return 'Too many requests – please wait a moment.'
  if (err?.message === 'Network Error') return 'Cannot reach the InsightIQ API. Is the backend running?'
  return fallback
}

export async function downloadFile(url: string, filename?: string) {
  const r = await api.get(url, { responseType: 'blob' })
  const cd = (r.headers['content-disposition'] as string | undefined) ?? ''
  const m = /filename="?([^";]+)"?/.exec(cd)
  const name = filename ?? m?.[1] ?? 'download'
  const href = URL.createObjectURL(r.data)
  const a = document.createElement('a')
  a.href = href
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(href), 1000)
}
