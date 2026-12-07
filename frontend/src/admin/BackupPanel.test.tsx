import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import BackupPanel from "./BackupPanel";
import { createAdminBackup, downloadAdminBackup } from "./adminApi";
import type { AdminBackupResult } from "./adminApi";

vi.mock("./adminApi", () => ({
  createAdminBackup: vi.fn(),
  downloadAdminBackup: vi.fn(),
}));

const backupFixture: AdminBackupResult = {
  status: "ready",
  backup_id: "backup-a6a",
  expires_in_seconds: 600,
  archive_size: 2048,
  database_size: 1024,
  objects_count: 2,
  objects_size: 512,
};

describe("BackupPanel failure and loading states", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => cleanup());

  it("shows a safe backup error and does not start a download", async () => {
    vi.mocked(createAdminBackup).mockRejectedValueOnce(
      new Error("备份配置不完整，请检查加密密钥。"),
    );

    render(<BackupPanel />);
    fireEvent.click(screen.getByRole("button", { name: /生成并下载加密备份/ }));

    expect(await screen.findByText("备份配置不完整，请检查加密密钥。")).toBeTruthy();
    expect(downloadAdminBackup).not.toHaveBeenCalled();
    expect((screen.getByRole("button", { name: /生成并下载加密备份/ }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("prevents duplicate backup requests while generation is pending", async () => {
    let resolveBackup!: (value: AdminBackupResult) => void;
    vi.mocked(createAdminBackup).mockReturnValueOnce(
      new Promise<AdminBackupResult>((resolve) => {
        resolveBackup = resolve;
      }),
    );

    render(<BackupPanel />);
    const button = screen.getByRole("button", { name: /生成并下载加密备份/ });
    fireEvent.click(button);

    expect((button as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("备份期间其他请求可能暂时收到服务繁忙提示，请不要关闭此页面。")).toBeTruthy();
    fireEvent.click(button);
    expect(createAdminBackup).toHaveBeenCalledTimes(1);

    resolveBackup(backupFixture);
    await waitFor(() => expect(downloadAdminBackup).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/backup-a6a/)).toBeTruthy();
  });
});
