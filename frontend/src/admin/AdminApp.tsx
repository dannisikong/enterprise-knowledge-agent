import { FormEvent, useEffect, useState } from "react";
import { Activity, BookOpen, ListFilter, LogOut, ShieldCheck, LoaderCircle, AlertCircle, FlaskConical } from "lucide-react";
import { loginAdmin, logoutAdmin, restoreAdminSession } from "./adminApi";
import Dashboard from "./Dashboard";
import TraceList from "./TraceList";
import TraceDetail from "./TraceDetail";
import EvaluationCenter from "./EvaluationCenter";

function AdminLogin({ onLogin }: { onLogin: () => void }) {
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!password || loading) return;
    setLoading(true);
    setError("");
    try {
      await loginAdmin(password);
      setPassword("");
      onLogin();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "登录失败，请重试。");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="admin-login-page">
      <form className="admin-login-card" onSubmit={submit}>
        <div className="admin-login-mark"><ShieldCheck size={25} /></div>
        <p className="admin-eyebrow">ENTERPRISE KNOWLEDGE AGENT</p>
        <h1>管理员登录</h1>
        <p className="admin-muted">登录后查看知识库服务运行状态与问答诊断信息。</p>
        <label htmlFor="admin-password">管理员密码</label>
        <input id="admin-password" type="password" autoComplete="current-password"
          value={password} onChange={event => setPassword(event.target.value)}
          placeholder="输入管理员密码" required maxLength={256} />
        {error && <div className="admin-alert"><AlertCircle size={16} />{error}</div>}
        <button className="admin-primary-button" type="submit" disabled={loading || !password}>
          {loading ? <><LoaderCircle className="admin-spin" size={17} />正在验证</> : "登录管理后台"}
        </button>
        <p className="admin-login-footnote">管理员凭证仅通过安全连接提交，不会保存在浏览器本地存储中。</p>
      </form>
    </main>
  );
}

export default function AdminApp() {
  const [checking, setChecking] = useState(true);
  const [authenticated, setAuthenticated] = useState(false);
  const [error, setError] = useState("");
  const [loggingOut, setLoggingOut] = useState(false);
  const [activePage, setActivePage] = useState<"dashboard" | "traces" | "evaluation">("dashboard");
  const [activeTraceId, setActiveTraceId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    restoreAdminSession().then(ok => {
      if (active) setAuthenticated(ok);
    }).catch(() => {
      if (active) setError("无法连接管理员服务，请检查网络后刷新页面。");
    }).finally(() => {
      if (active) setChecking(false);
    });
    return () => { active = false; };
  }, []);

  const handleLogout = async () => {
    setLoggingOut(true);
    setError("");
    try {
      await logoutAdmin();
      setAuthenticated(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "退出登录失败。");
    } finally {
      setLoggingOut(false);
    }
  };

  if (checking) {
    return <main className="admin-loading"><LoaderCircle className="admin-spin" />正在检查管理员会话…</main>;
  }
  if (!authenticated) {
    return <AdminLogin onLogin={() => { setError(""); setAuthenticated(true); }} />;
  }

  return (
    <div className="admin-shell">
      <aside className="admin-sidebar">
        <a className="admin-brand" href="/"><span><BookOpen size={20} /></span><div><strong>Knowledge Agent</strong><small>ADMIN CONSOLE</small></div></a>
        <nav className="admin-nav-links" aria-label="管理中心">
          <button type="button" aria-current={activePage === "dashboard" ? "page" : undefined} className={`admin-nav-item ${activePage === "dashboard" ? "active" : ""}`} onClick={() => setActivePage("dashboard")}><Activity size={17} /><span>运行监控</span></button>
          <button type="button" aria-current={activePage === "traces" ? "page" : undefined} className={`admin-nav-item ${activePage === "traces" ? "active" : ""}`} onClick={() => { setActivePage("traces"); setActiveTraceId(null); }}><ListFilter size={17} /><span>Trace 记录</span></button>
          <button type="button" aria-current={activePage === "evaluation" ? "page" : undefined} className={`admin-nav-item ${activePage === "evaluation" ? "active" : ""}`} onClick={() => { setActivePage("evaluation"); setActiveTraceId(null); }}><FlaskConical size={17} /><span>RAG 评测中心</span></button>
        </nav>
        <div className="admin-sidebar-bottom">
          <div className="admin-secure-label"><ShieldCheck size={15} />安全管理员会话</div>
          <button className="admin-logout-button" onClick={handleLogout} disabled={loggingOut}>
            <LogOut size={16} />{loggingOut ? "正在退出…" : "退出登录"}
          </button>
        </div>
      </aside>
      <main className="admin-main">
        <header className="admin-topbar">
          <div><p className="admin-eyebrow">ADMINISTRATION</p><h1>{activePage === "dashboard" ? "运行监控" : activePage === "evaluation" ? "RAG 评测中心" : activeTraceId ? "Trace 诊断详情" : "Trace 记录"}</h1></div>
          <a className="admin-back-link" href="/">返回知识库</a>
        </header>
        {error && <div className="admin-alert"><AlertCircle size={16} />{error}</div>}
        {activePage === "dashboard" ? <Dashboard /> : activePage === "evaluation" ? <EvaluationCenter /> : activeTraceId ? <TraceDetail traceId={activeTraceId} onBack={() => setActiveTraceId(null)} /> : <TraceList onSelectTrace={setActiveTraceId} />}
      </main>
    </div>
  );
}
