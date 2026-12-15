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
      <header className="bg-rail text-white">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <span className="flex items-center gap-4">
            <Logo />
            <span className="hidden md:inline text-xs text-white/90 border-l border-white/20 pl-4">AI Business Intelligence & Predictive Analytics</span>
          </span>
          <nav className="flex items-center gap-2">
            {user ? (
              <Link to="/app" className="btn bg-[#F4F5F1] text-rail hover:bg-white">Open app</Link>
            ) : (
              <>
                <Link to="/login" className="btn text-white/85 hover:text-white hover:bg-white/10">Sign in</Link>
                <Link to="/register" className="btn bg-[#F4F5F1] text-rail hover:bg-white">Get started</Link>
              </>
            )}
          </nav>
        </div>
        <div className="max-w-6xl mx-auto px-4 sm:px-6 pt-16 pb-20 grid lg:grid-cols-[1.05fr_1fr] gap-12 items-center">
          <div>
            <h1 className="text-[40px] sm:text-[56px] font-semibold tracking-[-0.03em] leading-[1.02] text-balance">Turn spreadsheets into decisions.</h1>
            <p className="mt-6 text-lg text-white max-w-xl leading-relaxed">
              InsightIQ reads your sales, expense, customer and product files, cleans them, calculates the KPIs that matter,
              detects anomalies, forecasts performance – and answers your questions using your actual numbers.
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Link to={user ? '/app' : '/register'} className="btn bg-[#F4F5F1] text-rail hover:bg-white px-5 py-2.5">Start analysing <ArrowRight className="h-4 w-4" /></Link>
              <Link to="/login" className="btn border border-white/40 text-white hover:bg-white/10 px-5 py-2.5">Try the demo account</Link>
            </div>
            <p className="mt-5 text-xs text-white/90 flex items-center gap-1.5"><Lock className="h-3 w-3" aria-hidden /> Runs on free, open-source technology. Local AI via Ollama – no paid API keys.</p>
          </div>

          {/* A report page in miniature: a figure, its working, and the notes that explain it. */}
          <figure className="bg-[#F4F5F1] text-[#18211C] p-6 sm:p-7 shadow-[0_24px_60px_-28px_rgba(0,0,0,.6)]">
            <div className="flex items-baseline justify-between border-b border-[#18211C] pb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#535C56]">
              <span>Revenue · last complete month</span><span>Illustration</span>
            </div>
            <div className="mt-4 text-[64px] font-semibold leading-none tracking-[-0.04em]">+18.2%<sup className="ml-1 text-[15px] font-bold text-[#B4441C] align-super">1</sup></div>
            <div className="mt-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#535C56]">Sample figures, not your data</div>
            <div className="mt-5 grid grid-cols-2 border-t border-[#D3D8CF]">
              {[['Gross margin', '32.4%'], ['Net profit', '-4.1%']].map(([k, v], i) => (
                <div key={k} className={i ? 'pl-4 pt-3' : 'pr-4 pt-3 border-r border-[#D3D8CF]'}>
                  <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#535C56]">{k}</div>
                  <div className="text-2xl font-semibold mt-1">{v}{i === 1 && <sup className="ml-0.5 text-[11px] font-bold text-[#B4441C] align-super">2</sup>}</div>
                </div>
              ))}
            </div>
            <div className="mt-5 border-t border-[#18211C] pt-3 text-[12.5px] leading-relaxed space-y-2">
              <p className="grid grid-cols-[18px_1fr] text-[#535C56]"><span className="font-bold text-[#B4441C]">1</span><span>Illustration only – figures in the app are always computed from your uploaded data.</span></p>
              <p className="flex items-start gap-2"><Bot className="h-4 w-4 mt-0.5 shrink-0 text-[#1F6149]" aria-hidden /><span><b className="font-semibold">Why did my profit decrease?</b></span></p>
              <p className="grid grid-cols-[18px_1fr] text-[#535C56]"><span className="font-bold text-[#B4441C]">2</span><span>Illustrative: "Expenses grew faster than revenue – Marketing / Advertising rose the most. Average discount also increased." Every real answer shows its SQL and source rows.</span></p>
            </div>
          </figure>
        </div>
      </header>

      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-20">
        <div className="grid lg:grid-cols-[1fr_2fr] gap-10">
          <h2 className="text-[28px] font-semibold tracking-[-0.02em] leading-tight text-balance">Everything from raw file to executive report</h2>
          <ul className="border-t border-fg">
            {FEATURES.map((f) => (
              <li key={f.title} className="grid sm:grid-cols-[220px_1fr] gap-x-8 gap-y-1 py-5 border-b border-line">
                <h3 className="flex items-center gap-2.5 font-semibold"><f.icon className="h-4 w-4 text-accent-600 dark:text-accent-300" strokeWidth={1.75} aria-hidden />{f.title}</h3>
                <p className="text-sm text-muted leading-relaxed">{f.text}</p>
              </li>
            ))}
          </ul>
        </div>
        <div className="mt-16 border-y-2 border-fg py-7 flex flex-col md:flex-row items-start md:items-center gap-5 justify-between">
          <div className="flex items-start gap-3">
            <ScanSearch className="h-6 w-6 text-accent-600 dark:text-accent-300 shrink-0" strokeWidth={1.75} aria-hidden />
            <div>
              <h3 className="font-semibold text-lg">Grounded, auditable and secure</h3>
              <p className="text-sm text-muted mt-1">Workspace isolation, role-based access, Argon2 passwords, SELECT-only SQL validation and a sandboxed query engine.</p>
            </div>
          </div>
          <Link to={user ? '/app' : '/register'} className="btn-primary shrink-0">Create your workspace</Link>
        </div>
      </section>
      <footer className="border-t border-line py-6 text-center text-xs text-muted">InsightIQ · Portfolio project · Sample data is synthetic</footer>
    </div>
  )
}
