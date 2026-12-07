import { useState } from "react";
import { AlertCircle, Archive, Download, HardDrive, LoaderCircle, ShieldCheck } from "lucide-react";
import { createAdminBackup, downloadAdminBackup } from "./adminApi";
import type { AdminBackupResult } from "./adminApi";

const bytes = (value: number) => {
  if (!Number.isFinite(value) || value < 0) return "—";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 * 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
};

export default function BackupPanel() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<AdminBackupResult | null>(null);

  const createBackup = async () => {
    if (loading) return;
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const backup = await createAdminBackup();
      setResult(backup);
      downloadAdminBackup();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "备份生成失败，请稍后重试。");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="admin-dashboard admin-backup-page">
      <div className="admin-dashboard-toolbar">
        <div>
          <h2>加密备份</h2>
          <p>手动导出当前 Demo 的 SQLite 数据和全部本地上传文件</p>
        </div>
      </div>

      <article className="admin-panel admin-backup-panel">
        <div className="admin-panel-heading">
          <div><h3><HardDrive size={18} />适用存储配置</h3><p>仅允许免费 Demo profile</p></div>
          <span className="admin-panel-icon"><Archive size={17} /></span>
        </div>
        <div className="admin-backup-facts">
          <div><span>数据库要求</span><strong>SQLite</strong></div>
          <div><span>文件存储要求</span><strong>LocalObjectStorage</strong></div>
          <div><span>加密算法</span><strong>AES-256-GCM</strong></div>
          <div><span>备份方式</span><strong>手动生成 · 一次性下载</strong></div>
        </div>
      </article>

      <article className="admin-panel admin-backup-panel">
        <div className="admin-panel-heading">
          <div><h3><ShieldCheck size={18} />备份安全说明</h3><p>备份文件包含敏感业务数据，请妥善保管</p></div>
        </div>
        <ul className="admin-backup-notes">
          <li>生成备份前，系统会短暂暂停新请求，并等待正在执行的请求结束，确保数据库与文件快照一致。</li>
          <li>备份中的数据库和上传文件均使用 AES-256-GCM 加密；Manifest 保留完整性校验信息。</li>
          <li>加密密钥由服务端环境变量 BACKUP_ENCRYPTION_KEY 提供。密钥不会显示在后台，也不会随备份下载。</li>
          <li>密钥必须独立保存；如果密钥丢失，备份将无法恢复。</li>
          <li>Render Free 本地磁盘是临时存储。备份下载完成后，请另行保存到可靠位置，不要将服务器临时目录当作唯一副本。</li>
          <li>此功能只生成备份，不提供在线恢复或自动备份。</li>
        </ul>
        <button className="admin-primary-button admin-backup-action" type="button" onClick={() => void createBackup()} disabled={loading}>
          {loading ? <><LoaderCircle className="admin-spin" size={17} />正在生成加密备份…</> : <><Download size={17} />生成并下载加密备份</>}
        </button>
        {loading && <p className="admin-backup-inline-note">备份期间其他请求可能暂时收到服务繁忙提示，请不要关闭此页面。</p>}
        {error && <div className="admin-alert"><AlertCircle size={16} />{error}</div>}
        {result && <div className="admin-backup-result" role="status">
          <strong>备份已生成，下载请求已发起</strong>
          <span>备份编号：{result.backup_id}</span>
          <span>压缩包：{bytes(result.archive_size)}</span>
          <span>数据库密文：{bytes(result.database_size)}</span>
          <span>上传文件：{result.objects_count} 个 · {bytes(result.objects_size)}</span>
          <small>下载凭证由 HttpOnly Cookie 保护，有效期约 {Math.round(result.expires_in_seconds / 60)} 分钟，且只能使用一次。</small>
        </div>}
      </article>
    </section>
  );
}
