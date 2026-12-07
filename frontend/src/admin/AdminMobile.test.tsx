import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import AdminApp from "./AdminApp";
import Dashboard from "./Dashboard";
import TraceList from "./TraceList";
import BackupPanel from "./BackupPanel";
import { createAdminBackup, downloadAdminBackup, getAdminDashboard, getAdminTraces, logoutAdmin, restoreAdminSession } from "./adminApi";

vi.mock("./adminApi", () => ({
  createAdminBackup: vi.fn(),
  downloadAdminBackup: vi.fn(),
  getAdminDashboard: vi.fn(),
  getAdminTraces: vi.fn(),
  getAdminTrace: vi.fn(),
  loginAdmin: vi.fn(),
  logoutAdmin: vi.fn(),
  restoreAdminSession: vi.fn(),
}));

const dashboardFixture = {
  period_days: 7,
  total_requests: 12,
  success_rate: 0.75,
  error_rate: 0.1,
  no_answer_rate: 0.15,
  avg_total_ms: 850,
  avg_retrieval_ms: 120,
  avg_model_ms: 700,
  status_breakdown: [{ status: "success", count: 9 }, { status: "error", count: 1 }, { status: "no_answer", count: 2 }],
  daily_trend: [{ day: "2026-11-30", total: 12, success: 9, errors: 1, no_answer: 2, avg_total_ms: 850 }],
  feedback_breakdown: [{ rating: "correct", count: 3 }, { rating: "incorrect", count: 1 }],
};

const traceFixture = {
  trace_id: "trace-mobile-001",
  session_id: "session-001",
  conversation_id: null,
  endpoint: "/chat",
  status: "success" as const,
  question: "手机端导航是否正常？",
  effective_mode: "hybrid",
  result_count: 3,
  model_name: "qwen-max",
  retrieval_duration_ms: 100,
  model_duration_ms: 500,
  first_token_ms: 200,
  total_duration_ms: 650,
  error_type: null,
  created_at: "2026-11-30T10:00:00Z",
  feedback_rating: null,
};

describe("admin mobile experience", () => {
  beforeEach(() => {
    vi.mocked(restoreAdminSession).mockResolvedValue(true);
    vi.mocked(createAdminBackup).mockResolvedValue({ status: "ready", backup_id: "backup-001", expires_in_seconds: 600, archive_size: 2048, database_size: 1024, objects_count: 2, objects_size: 512 });
    vi.mocked(logoutAdmin).mockResolvedValue();
    vi.mocked(getAdminDashboard).mockResolvedValue(dashboardFixture);
    vi.mocked(getAdminTraces).mockResolvedValue({ items: [traceFixture], total: 1, limit: 20, offset: 0 });
  });

  afterEach(() => cleanup());

  it("keeps dashboard, trace navigation and logout available in the admin shell", async () => {
    render(<AdminApp />);
    expect(await screen.findByRole("navigation", { name: "管理中心" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /运行监控/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Trace 记录/ }));
    expect(await screen.findByText("手机端导航是否正常？")).toBeTruthy();
    expect(screen.getByRole("button", { name: "退出登录" })).toBeTruthy();
  });

  it("renders dashboard metrics and supports changing the reporting period", async () => {
    render(<Dashboard />);
    const totalRequestsLabel = (await screen.findAllByText("请求总量")).find((element) => element.tagName === "P");
    expect(totalRequestsLabel).toBeTruthy();
    const totalRequestsCard = totalRequestsLabel?.closest("article");
    expect(totalRequestsCard).not.toBeNull();
    expect(within(totalRequestsCard as HTMLElement).getByText("12", { selector: "strong" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "30 天" }));
    await waitFor(() => expect(getAdminDashboard).toHaveBeenLastCalledWith(30));
  });

  it("creates and starts downloading an encrypted backup from the admin console", async () => {
    render(<AdminApp />);
    fireEvent.click(await screen.findByRole("button", { name: /加密备份/ }));
    expect(await screen.findByText("备份安全说明")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /生成并下载加密备份/ }));
    await waitFor(() => {
      expect(createAdminBackup).toHaveBeenCalledTimes(1);
      expect(downloadAdminBackup).toHaveBeenCalledWith();
    });
    expect(await screen.findByText(/backup-001/)).toBeTruthy();
  });

  it("explains the backup storage and key safety boundaries", () => {
    render(<BackupPanel />);
    expect(screen.getByText(/Render Free 本地磁盘是临时存储/)).toBeTruthy();
    expect(screen.getByText(/BACKUP_ENCRYPTION_KEY/)).toBeTruthy();
  });

  it("renders trace cards and opens the selected diagnostic record", async () => {
    const onSelectTrace = vi.fn();
    render(<TraceList onSelectTrace={onSelectTrace} />);
    expect(await screen.findByText("手机端导航是否正常？")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "查看诊断详情" }));
    expect(onSelectTrace).toHaveBeenCalledWith("trace-mobile-001");
  });
});
