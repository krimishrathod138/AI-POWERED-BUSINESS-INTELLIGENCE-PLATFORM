import { Loader2 } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { api, errorMessage } from '../services/api'

function Shell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="min-h-full grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between bg-rail text-white p-10">
        <Link to="/"><Logo /></Link>
        <div>
          <h2 className="text-[34px] font-semibold tracking-[-0.025em] leading-tight max-w-md text-balance">Business intelligence grounded in your own data.</h2>
          <p className="mt-4 text-white max-w-md leading-relaxed">Upload files, clean data, build dashboards, forecast and ask questions – every number traceable to its calculation.</p>
        </div>
        <p className="text-xs text-white/90">© InsightIQ</p>
      </div>
      <div className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-sm">
          <div className="lg:hidden mb-8 bg-rail rounded-[3px] p-3 inline-flex text-white"><Logo /></div>
          <h1 className="text-[28px] font-semibold tracking-[-0.02em] border-b border-fg pb-3">{title}</h1>
          <p className="text-sm text-muted mt-3 mb-7">{subtitle}</p>
          {children}
          {footer && <div className="mt-6 text-sm text-muted">{footer}</div>}
        </div>
      </div>
    </div>
  )
}

function Err({ msg }: { msg: string | null }) {
  return msg ? <div className="rounded-[3px] border border-red-300 bg-red-50 dark:border-red-500/40 dark:bg-red-500/10 text-red-700 dark:text-red-300 text-sm px-3 py-2" role="alert">{msg}</div> : null
}

export function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const loc = useLocation() as { state?: { from?: string } }
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try { await login(email, password); nav(loc.state?.from ?? '/app', { replace: true }) } catch (x) { setErr(errorMessage(x, 'Login failed')) } finally { setBusy(false) }
  }
  return (
    <Shell title="Sign in" subtitle="Welcome back to InsightIQ."
      footer={<>No account? <Link className="text-accent-600 dark:text-accent-300 font-medium" to="/register">Create one</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <Err msg={err} />
        <label className="block"><span className="label">Email</span><input className="input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label className="block">
          <span className="label flex justify-between">Password <Link to="/forgot-password" className="text-accent-600 dark:text-accent-300">Forgot?</Link></span>
          <input className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <button className="btn-primary w-full" disabled={busy}>{busy && <Loader2 className="h-4 w-4 animate-spin" />} Sign in</button>
        <p className="text-xs text-muted">Development demo account: run <code>python scripts/seed_demo.py</code>, then sign in with <code>demo@insightiq.dev</code> / <code>DemoPass123!</code>.</p>
      </form>
    </Shell>
  )
}

export function Register() {
  const { login } = useAuth()
  const toast = useToast()
  const nav = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', password: '' })
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try {
      await api.post('/auth/register', form)
      await login(form.email, form.password)
      toast('success', 'Account created – welcome to InsightIQ!')
      nav('/app/workspaces', { replace: true })
    } catch (x) { setErr(errorMessage(x, 'Registration failed')) } finally { setBusy(false) }
  }
  return (
    <Shell title="Create your account" subtitle="Start turning raw data into business intelligence."
      footer={<>Already registered? <Link className="text-accent-600 dark:text-accent-300 font-medium" to="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <Err msg={err} />
        <label className="block"><span className="label">Full name</span><input className="input" required minLength={2} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label>
        <label className="block"><span className="label">Work email</span><input className="input" type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
        <label className="block"><span className="label">Password</span><input className="input" type="password" required minLength={8} autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <span className="text-xs text-muted">At least 8 characters with upper- and lower-case letters and a digit.</span></label>
        <button className="btn-primary w-full" disabled={busy}>{busy && <Loader2 className="h-4 w-4 animate-spin" />} Create account</button>
      </form>
    </Shell>
  )
}

export function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [res, setRes] = useState<{ message: string; dev_reset_token?: string | null } | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setErr(null)
    try { setRes((await api.post('/auth/forgot-password', { email })).data) } catch (x) { setErr(errorMessage(x)) }
  }
  return (
    <Shell title="Reset your password" subtitle="We'll send a reset link to your email." footer={<Link className="text-accent-600 dark:text-accent-300" to="/login">Back to sign in</Link>}>
      {res ? (
        <div className="space-y-3">
          <div className="rounded-[3px] bg-emerald-50 dark:bg-emerald-500/10 text-emerald-800 dark:text-emerald-300 text-sm px-3 py-2">{res.message}</div>
          {res.dev_reset_token && (
            <div className="text-xs text-muted border border-dashed border-line rounded-[3px] p-3">
              Development mode (no mail server): <Link className="text-accent-600 dark:text-accent-300 font-medium" to={`/reset-password?token=${encodeURIComponent(res.dev_reset_token)}`}>open the reset link</Link>.
            </div>
          )}
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Err msg={err} />
          <label className="block"><span className="label">Email</span><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <button className="btn-primary w-full">Send reset link</button>
        </form>
      )}
    </Shell>
  )
}

export function ResetPassword() {
  const [params] = useSearchParams()
  const nav = useNavigate()
  const toast = useToast()
  const [pw, setPw] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setErr(null)
    try {
      await api.post('/auth/reset-password', { token: params.get('token') ?? '', new_password: pw })
      toast('success', 'Password updated. Please sign in.')
      nav('/login')
    } catch (x) { setErr(errorMessage(x)) }
  }
  return (
    <Shell title="Choose a new password" subtitle="Reset links expire after 30 minutes and can be used once.">
      <form onSubmit={submit} className="space-y-4">
        <Err msg={err} />
        <label className="block"><span className="label">New password</span><input className="input" type="password" minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} /></label>
        <button className="btn-primary w-full">Update password</button>
      </form>
    </Shell>
  )
}
