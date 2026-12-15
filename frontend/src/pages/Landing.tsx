import { Activity, ArrowRight, Bot, Brush, LayoutDashboard, Lock, ScanSearch, TrendingUp, Upload } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { useAuth } from '../context/AuthContext'

const FEATURES = [
  { icon: Upload, title: 'Upload & profile', text: 'Drop CSV or Excel files. Types, missing values, duplicates and business columns are detected automatically.' },
  { icon: Brush, title: 'Clean with confidence', text: 'Preview every transformation, keep versioned copies and revert at any time. Originals are never overwritten.' },
  { icon: LayoutDashboard, title: 'Build dashboards', text: 'Drag measures and dimensions into line, bar, pie, heatmap and KPI widgets – all computed live by DuckDB.' },
  { icon: Bot, title: 'AI business analyst', text: 'Ask questions in plain English. Answers come from validated, read-only SQL on your data – with the calculation shown.' },
  { icon: Activity, title: 'Anomaly detection', text: 'Isolation Forest and robust statistics surface unusual transactions and cost spikes for review.' },
  { icon: TrendingUp, title: 'Forecasting', text: 'Holt-Winters, ARIMA and regression compared on a chronological holdout, with MAE, RMSE and MAPE.' },
]

export default function Landing() {
  const { user } = useAuth()
  return (
    <div className="min-h-full bg-page">
      <header className="bg-navy-900 text-white">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <Logo />
          <nav className="flex items-center gap-2">
            {user ? (
              <Link to="/app" className="btn bg-white text-navy-900 hover:bg-white/90">Open app</Link>
            ) : (
              <>
                <Link to="/login" className="btn text-white/80 hover:text-white">Sign in</Link>
                <Link to="/register" className="btn bg-cyan-400 text-navy-950 hover:bg-cyan-300">Get started</Link>
              </>
            )}
          </nav>
        </div>
        <div className="max-w-6xl mx-auto px-4 sm:px-6 pt-14 pb-20 grid lg:grid-cols-2 gap-10 items-center">
          <div>
            <span className="chip bg-white/10 text-cyan-300 mb-4">AI Business Intelligence & Predictive Analytics</span>
            <h1 className="text-4xl sm:text-5xl font-semibold tracking-tight leading-tight">Turn spreadsheets into decisions.</h1>
            <p className="mt-5 text-lg text-white/70 max-w-xl">
              InsightIQ reads your sales, expense, customer and product files, cleans them, calculates the KPIs that matter,
              detects anomalies, forecasts performance – and answers your questions using your actual numbers.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to={user ? '/app' : '/register'} className="btn bg-cyan-400 text-navy-950 hover:bg-cyan-300 px-5 py-2.5">Start analysing <ArrowRight className="h-4 w-4" /></Link>
              <Link to="/login" className="btn border border-white/20 text-white hover:bg-white/10 px-5 py-2.5">Try the demo account</Link>
            </div>
            <p className="mt-4 text-xs text-white/50 flex items-center gap-1"><Lock className="h-3 w-3" /> Runs on free, open-source technology. Local AI via Ollama – no paid API keys.</p>
          </div>
          <div className="rounded-2xl bg-white/5 border border-white/10 p-5 shadow-pop">
            <div className="grid grid-cols-3 gap-3">
              {[['Revenue', '+18.2%'], ['Gross margin', '32.4%'], ['Net profit', '-4.1%']].map(([k, v]) => (
                <div key={k} className="rounded-xl bg-white/5 p-3">
                  <div className="text-[11px] uppercase tracking-wide text-white/50">{k}</div>
                  <div className="text-xl font-semibold mt-1">{v}</div>
                </div>
              ))}
            </div>
            <div className="mt-4 rounded-xl bg-white/5 p-4">
              <div className="flex items-center gap-2 text-sm text-white/80"><Bot className="h-4 w-4 text-cyan-300" /> Why did my profit decrease?</div>
              <p className="mt-2 text-sm text-white/60">Illustrative: "Expenses grew faster than revenue – Marketing / Advertising rose the most. Average discount also increased." Every real answer shows its SQL and source rows.</p>
            </div>
            <p className="mt-3 text-[11px] text-white/60">Illustration only – figures in the app are always computed from your uploaded data.</p>
          </div>
        </div>
      </header>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-16">
        <h2 className="text-2xl font-semibold tracking-tight text-center">Everything from raw file to executive report</h2>
        <div className="mt-10 grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {FEATURES.map((f) => (
            <div key={f.title} className="card p-5">
              <f.icon className="h-5 w-5 text-indigo-600 dark:text-indigo-300" />
              <h3 className="mt-3 font-semibold">{f.title}</h3>
              <p className="mt-1 text-sm text-muted">{f.text}</p>
            </div>
          ))}
        </div>
        <div className="mt-12 card p-6 flex flex-col md:flex-row items-start md:items-center gap-4 justify-between">
          <div className="flex items-start gap-3">
            <ScanSearch className="h-6 w-6 text-cyan-600 shrink-0" />
            <div>
              <h3 className="font-semibold">Grounded, auditable and secure</h3>
              <p className="text-sm text-muted">Workspace isolation, role-based access, Argon2 passwords, SELECT-only SQL validation and a sandboxed query engine.</p>
            </div>
          </div>
          <Link to={user ? '/app' : '/register'} className="btn-primary">Create your workspace</Link>
        </div>
      </section>
      <footer className="border-t border-line py-6 text-center text-xs text-muted">InsightIQ · Portfolio project · Sample data is synthetic</footer>
    </div>
  )
}
