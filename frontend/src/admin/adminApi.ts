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
