const configuredBase = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const apiUrl = (path: string) => configuredBase ? configuredBase + path : "/api" + path;

let csrfToken: string | null = null;

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(apiUrl(path), {
    ...init,
    credentials: "include",
    headers: new Headers(init.headers),
  });
}

export async function restoreAdminSession(): Promise<boolean> {
  csrfToken = null;
  const tokenResponse = await request("/admin/auth/csrf", { method: "POST" });
  if (!tokenResponse.ok) return false;
  const payload = await tokenResponse.json() as { csrf_token?: string };
  if (!payload.csrf_token) return false;
  csrfToken = payload.csrf_token;
  const response = await request("/admin/auth/me", { headers: { "X-Admin-CSRF": csrfToken } });
  if (!response.ok) {
    csrfToken = null;
    return false;
  }
  return true;
}

export async function loginAdmin(password: string): Promise<void> {
  const response = await request("/admin/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({})) as { detail?: string };
    throw new Error(payload.detail || "管理员登录失败，请检查密码或稍后重试。");
  }
  const payload = await response.json() as { csrf_token?: string };
  if (!payload.csrf_token) throw new Error("登录响应缺少安全凭证，请重试。");
  csrfToken = payload.csrf_token;
}

export async function logoutAdmin(): Promise<void> {
  if (!csrfToken) throw new Error("管理员会话已失效，请重新登录。");
  const response = await request("/admin/auth/logout", {
    method: "POST",
    headers: { "X-Admin-CSRF": csrfToken },
  });
  csrfToken = null;
  if (!response.ok) throw new Error("退出登录失败，请刷新页面后重试。");
}


export interface DashboardMetric {
  period_days: number;
  total_requests: number;
  success_rate: number;
  error_rate: number;
  no_answer_rate: number;
  avg_total_ms: number | null;
  avg_retrieval_ms: number | null;
  avg_model_ms: number | null;
  status_breakdown: Array<{ status: string; count: number }>;
  daily_trend: Array<{
    day: string;
    total: number;
    success: number;
    errors: number;
    no_answer: number;
    avg_total_ms: number | null;
  }>;
  feedback_breakdown: Array<{ rating: string; count: number }>;
}

export async function getAdminDashboard(days: number): Promise<DashboardMetric> {
  if (!csrfToken) throw new Error("管理员会话已失效，请重新登录。");
  const response = await request(`/admin/observability/dashboard?days=${days}`, {
    headers: { "X-Admin-CSRF": csrfToken },
  });
  if (response.status === 401) {
    csrfToken = null;
    throw new Error("管理员会话已过期，请重新登录。");
  }
  if (!response.ok) throw new Error("监控数据加载失败，请稍后重试。");
  return response.json() as Promise<DashboardMetric>;
}


export type TraceStatus = "success" | "no_answer" | "error" | "cancelled";

export interface AdminTrace {
  trace_id: string;
  session_id: string;
  conversation_id: string | null;
  endpoint: string;
  status: TraceStatus;
  question: string | null;
  effective_mode: string | null;
  result_count: number;
  model_name: string | null;
  retrieval_duration_ms: number | null;
  model_duration_ms: number | null;
  first_token_ms: number | null;
  total_duration_ms: number;
  error_type: string | null;
  created_at: string;
  feedback_rating: string | null;
}

export interface AdminTracePage {
  items: AdminTrace[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminTraceFilters {
  limit: number;
  offset: number;
  status?: TraceStatus;
  query?: string;
  start_date?: string;
  end_date?: string;
}

export async function getAdminTraces(filters: AdminTraceFilters): Promise<AdminTracePage> {
  if (!csrfToken) throw new Error("管理员会话已失效，请重新登录。");
  const params = new URLSearchParams({
    limit: String(filters.limit),
    offset: String(filters.offset),
  });
  if (filters.status) params.set("status", filters.status);
  if (filters.query) params.set("query", filters.query);
  if (filters.start_date) params.set("start_date", filters.start_date);
  if (filters.end_date) params.set("end_date", filters.end_date);
  const response = await request(`/admin/observability/traces?${params.toString()}`, {
    headers: { "X-Admin-CSRF": csrfToken },
  });
  if (response.status === 401) {
    csrfToken = null;
    throw new Error("管理员会话已过期，请重新登录。");
  }
  if (!response.ok) throw new Error("Trace 列表加载失败，请稍后重试。");
  return response.json() as Promise<AdminTracePage>;
}


export interface TraceModelEvent {
  event: string;
  category: string | null;
  attempt: number | null;
  model: string | null;
}

export interface TraceDiagnostics {
  failure_stage?: string | null;
  provider_category?: string | null;
  retry_count?: number;
  fallback_used?: boolean;
  recovery_action?: string | null;
  recovery_succeeded?: boolean | null;
  effective_model?: string | null;
  model_events?: TraceModelEvent[];
}

export interface TraceChunk {
  chunk_id?: string;
  document_id?: string;
  filename?: string;
  chunk_index?: number | null;
  score?: number | null;
  rerank_score?: number | null;
  content?: string;
}

export interface TraceSource extends TraceChunk {
  id?: number | string | null;
}

export interface TraceFeedback {
  rating: string;
  comment: string | null;
  created_at: string;
}

export interface AdminTraceDetail extends AdminTrace {
  requested_mode: string | null;
  fallback_reason: string | null;
  reranker_status: string | null;
  input_chars: number;
  output_chars: number;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  answer: string | null;
  diagnostics: TraceDiagnostics;
  retrieved_chunks: TraceChunk[];
  diagnostic_chunks: TraceChunk[];
  sources: TraceSource[];
  feedback: TraceFeedback[];
}

export async function getAdminTrace(traceId: string): Promise<AdminTraceDetail> {
  if (!csrfToken) throw new Error("管理员会话已失效，请重新登录。");
  const response = await request(`/admin/observability/traces/${encodeURIComponent(traceId)}`, {
    headers: { "X-Admin-CSRF": csrfToken },
  });
  if (response.status === 401) {
    csrfToken = null;
    throw new Error("管理员会话已过期，请重新登录。");
  }
  if (response.status === 404) throw new Error("这条 Trace 不存在，可能已过期或被清理。");
  if (!response.ok) throw new Error("Trace 诊断详情加载失败，请稍后重试。");
  return response.json() as Promise<AdminTraceDetail>;
}


export interface AdminBackupResult {
  status: "ready";
  backup_id: string;
  expires_in_seconds: number;
  archive_size: number;
  database_size: number;
  objects_count: number;
  objects_size: number;
}

export async function createAdminBackup(): Promise<AdminBackupResult> {
  if (!csrfToken) throw new Error("管理员会话已失效，请重新登录。");
  const response = await request("/admin/backups", {
    method: "POST",
    headers: { "X-Admin-CSRF": csrfToken },
  });
  if (response.status === 401) {
    csrfToken = null;
    throw new Error("管理员会话已过期，请重新登录。");
  }
  const payload = await response.json().catch(() => ({})) as { detail?: string } & Partial<AdminBackupResult>;
  if (!response.ok) throw new Error(payload.detail || "备份生成失败，请稍后重试。");
  if (!payload.backup_id) throw new Error("备份响应不完整，请重新生成。");
  return payload as AdminBackupResult;
}

export function downloadAdminBackup(): void {
  window.location.assign(apiUrl("/admin/backups/download"));
}


export interface EvaluationQuestion {
  id: string;
  category: string;
  query: string;
  answerable: boolean;
  required_evidence: Array<{ document: string; evidence_phrase: string }>;
  expected_source_documents: string[];
  notes: string;
}

export interface EvaluationDataset {
  dataset_name: string;
  version: string;
  language: string;
  dataset_size: number;
  categories: Record<string, number>;
  documents: string[];
  questions: EvaluationQuestion[];
}

export interface EvaluationRun {
  run_id: string;
  created_at: string;
  dataset_name: string;
  dataset_version: string;
  mode: "keyword";
  k: number;
  metrics: Record<string, number>;
  category_metrics: Record<string, Record<string, number>>;
  details: Array<{
    id: string;
    category: string;
    query: string;
    answerable: boolean;
    metrics: Record<string, number>;
    retrieved: Array<{ filename: string; chunk_index: number; score: number; content: string }>;
    missing_evidence: string[];
  }>;
  execution: { external_api_calls: number; model_calls: number; embedding_calls: number; reranker_calls: number };
}

async function adminEvaluationRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!csrfToken) throw new Error("管理员会话已失效，请重新登录。");
  const response = await request(path, {
    ...init,
    headers: { ...(init.headers || {}), "X-Admin-CSRF": csrfToken },
  });
  if (response.status === 401) {
    csrfToken = null;
    throw new Error("管理员会话已过期，请重新登录。");
  }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error((payload as { detail?: string }).detail || "评测请求失败，请稍后重试。");
  return payload as T;
}

export function getAdminEvaluationDataset(): Promise<EvaluationDataset> {
  return adminEvaluationRequest<EvaluationDataset>("/admin/evaluation/dataset");
}

export function getAdminEvaluationReports(): Promise<Array<{
  run_id: string; created_at: string; dataset_name: string; dataset_version: string;
  mode: string; query_count: number; metrics: Record<string, number>;
}>> {
  return adminEvaluationRequest("/admin/evaluation/reports");
}

export function getAdminEvaluationReport(runId: string): Promise<EvaluationRun> {
  return adminEvaluationRequest<EvaluationRun>("/admin/evaluation/reports/" + encodeURIComponent(runId));
}

export function runAdminKeywordEvaluation(input: { category?: string; k: number }): Promise<EvaluationRun> {
  return adminEvaluationRequest<EvaluationRun>("/admin/evaluation/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}
