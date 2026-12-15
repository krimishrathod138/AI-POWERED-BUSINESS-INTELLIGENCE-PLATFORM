export type Role = 'workspace_admin' | 'analyst' | 'viewer'

export interface User {
  id: string
  email: string
  full_name: string
  role: 'super_admin' | 'user'
  is_active: boolean
  job_title?: string | null
  theme: 'light' | 'dark' | 'system'
  created_at: string
  last_login_at?: string | null
}

export interface Workspace {
  id: string
  name: string
  description: string | null
  owner_id: string
  created_at: string
  updated_at: string
  my_role: Role
  dataset_count: number
  dashboard_count: number
  member_count: number
}

export interface Member { id: string; user_id: string; email: string; full_name: string; role: Role; created_at: string }

export interface Column {
  name: string
  position: number
  dtype: string
  semantic_type: 'numeric' | 'categorical' | 'date' | 'text' | 'identifier' | 'boolean'
  business_role: string | null
  null_count: number
  unique_count: number
  is_identifier: boolean
  stats?: Record<string, any> | null
}

export interface Dataset {
  id: string
  workspace_id: string
  name: string
  table_name: string
  description: string | null
  original_filename: string
  file_type: string
  sheet_name: string | null
  file_size: number
  status: 'processing' | 'ready' | 'failed'
  error: string | null
  current_version_id: string | null
  metric_config: Record<string, any> | null
  created_at: string
  updated_at: string
  row_count?: number | null
  column_count?: number | null
  quality_score?: number | null
  version?: number | null
  kind?: string | null
  columns?: Column[]
}

export interface Version { id: string; version: number; parent_version_id: string | null; row_count: number; column_count: number; note: string | null; created_at: string }

export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export type Row = Record<string, any>

export interface Measure { column: string; agg: string; alias?: string }
export interface Filter { column: string; op: string; value?: any }
export interface QuerySpec {
  dimensions?: string[]
  date_dimension?: { column: string; grain: string } | null
  measures?: Measure[]
  filters?: Filter[]
  date_range?: { column?: string; start?: string; end?: string } | null
  sort?: { by?: string; desc?: boolean } | null
  limit?: number
}
export interface QueryResult { columns: string[]; rows: Row[]; sql: string; row_count: number; error?: string }

export type ChartType = 'line' | 'bar' | 'hbar' | 'pie' | 'donut' | 'area' | 'scatter' | 'heatmap' | 'table' | 'kpi'

export interface Widget {
  id?: string
  dataset_id: string
  title: string
  chart_type: ChartType
  config: QuerySpec & { drill_hierarchy?: string[] }
  width: number
  position?: number
}

export interface Dashboard {
  id: string
  workspace_id: string
  name: string
  description: string | null
  filters: Record<string, any> | null
  created_at: string
  updated_at: string
  widget_count: number
  widgets: Widget[]
}

export interface Insight {
  id: string
  category: string
  title: string
  explanation: string
  severity: 'critical' | 'warning' | 'positive' | 'info'
  metrics: Record<string, any>
  evidence: any
  suggested_investigation: string
  source: 'statistical' | 'ai'
  dataset?: { id: string; name: string } | null
}

export interface AIPayload {
  engine: 'llm' | 'deterministic'
  model?: string
  answer: string
  plan: string[]
  calculation: string | null
  sql: string | null
  columns: string[]
  rows: Row[]
  chart: { type: string; x: string; y: string[] } | null
  followups: string[]
  datasets: { id: string; name: string; table: string }[]
  notice?: string
  warning?: string | null
  intent?: string
  unanswerable?: boolean
}

export interface AIMessage { id: string; role: 'user' | 'assistant'; content: string; payload: AIPayload | null; created_at: string }
