import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Spinner } from './components/ui'
import { useAuth } from './context/AuthContext'
import { WorkspaceProvider } from './context/WorkspaceContext'
import { AppLayout } from './layouts/AppLayout'
import Landing from './pages/Landing'
import { ForgotPassword, Login, Register, ResetPassword } from './pages/Auth'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const Workspaces = lazy(() => import('./pages/Workspaces'))
const Datasets = lazy(() => import('./pages/Datasets'))
const DatasetPreview = lazy(() => import('./pages/DatasetPreview'))
const UploadData = lazy(() => import('./pages/UploadData'))
const Profiling = lazy(() => import('./pages/Profiling'))
const Cleaning = lazy(() => import('./pages/Cleaning'))
const Explorer = lazy(() => import('./pages/Explorer'))
const Dashboards = lazy(() => import('./pages/Dashboards'))
const DashboardEditor = lazy(() => import('./pages/DashboardEditor'))
const AIAnalyst = lazy(() => import('./pages/AIAnalyst'))
const Insights = lazy(() => import('./pages/Insights'))
const Anomalies = lazy(() => import('./pages/Anomalies'))
const Forecasting = lazy(() => import('./pages/Forecasting'))
const ExecutiveSummary = lazy(() => import('./pages/ExecutiveSummary'))
const Reports = lazy(() => import('./pages/Reports'))
const ExportHistory = lazy(() => import('./pages/ExportHistory'))
const Profile = lazy(() => import('./pages/Profile'))
const SettingsPage = lazy(() => import('./pages/Settings'))
const Admin = lazy(() => import('./pages/Admin'))

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <Spinner label="Loading InsightIQ…" className="h-full" />
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  return <WorkspaceProvider>{children}</WorkspaceProvider>
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <Spinner className="h-full" />
  return user ? <Navigate to="/app" replace /> : <>{children}</>
}

export default function App() {
  return (
    <Suspense fallback={<Spinner className="h-full" />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
        <Route path="/register" element={<PublicOnly><Register /></PublicOnly>} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/app" element={<Protected><AppLayout /></Protected>}>
          <Route index element={<Dashboard />} />
          <Route path="workspaces" element={<Workspaces />} />
          <Route path="datasets" element={<Datasets />} />
          <Route path="datasets/:id" element={<DatasetPreview />} />
          <Route path="upload" element={<UploadData />} />
          <Route path="profiling" element={<Profiling />} />
          <Route path="cleaning" element={<Cleaning />} />
          <Route path="explorer" element={<Explorer />} />
          <Route path="dashboards" element={<Dashboards />} />
          <Route path="dashboards/:id" element={<DashboardEditor />} />
          <Route path="ai" element={<AIAnalyst />} />
          <Route path="insights" element={<Insights />} />
          <Route path="anomalies" element={<Anomalies />} />
          <Route path="forecasting" element={<Forecasting />} />
          <Route path="executive-summary" element={<ExecutiveSummary />} />
          <Route path="reports" element={<Reports />} />
          <Route path="exports" element={<ExportHistory />} />
          <Route path="profile" element={<Profile />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="admin" element={<Admin />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  )
}
