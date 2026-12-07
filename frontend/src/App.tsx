import { ChangeEvent, FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import {
  Bot, FileText, ShieldCheck, Sparkles, Upload, CheckCircle2, Loader2,
  AlertCircle, Search, Send, BookOpen, Settings, Plus, Trash2, Square,
  MessageSquare, PanelLeftClose, PanelLeftOpen, Menu, RefreshCw,
} from "lucide-react";
import { readSSEStream } from "./services/stream";
import ChatMessage from "./components/chat/ChatMessage";
import ModelSettings, { type ModelSettingsValue } from "./components/settings/ModelSettings";
import { apiFetch, ensureSession } from "./services/api";

type KnowledgeDocument = {
  id: string; filename: string; size: number; status: string;
  character_count: number; chunk_count: number; embedded_chunk_count: number;
  embedding_status: "pending" | "indexing" | "indexed" | "failed";
  embedding_error?: string | null;
};
type ChatSource = {
  id: number; chunk_id: string; document_id: string; filename: string;
  chunk_index: number; content: string; score?: number; rerank_score?: number;
};
type Conversation = {
  id: string; title: string; created_at: string; updated_at: string; message_count: number;
};
type ChatItem = {
  id: string; role: "user" | "assistant"; content: string;
  sources: ChatSource[]; created_at: string; streaming?: boolean;
};
type SearchResult = {
  chunk_id: string; document_id: string; filename: string;
  chunk_index: number; content: string; score: number;
  keyword_rank?: number; vector_rank?: number; rerank_score?: number;
};
type ComparisonResult = { mode: string; results: SearchResult[]; error?: string; fallback?: string; reranker?: string; rerankerError?: string };
type DemoStatus = {
  profile: "demo";
  session: "valid";
  checks: { database: string; object_storage: string; demo_corpus: string; embedding: string };
  demo_corpus: { expected_count: number; initialized_count: number; missing_source_objects: number };
  documents: { total: number; indexed: number; pending: number; indexing: number; failed: number };
  storage_warning: string;
  recovery_guidance: { demo_corpus: string; user_uploads: string; session_data: string; embedding: string };
};
const statusLabel = (value: string) => {
  const labels: Record<string, string> = {
    ok: "正常", unavailable: "不可用", initialized: "已初始化", not_initialized: "未初始化",
    partial: "部分缺失", needs_recovery: "需要恢复", storage_unavailable: "存储不可用",
    unknown: "未知", indexed: "已索引", pending: "待索引", indexing: "索引中",
    failed: "索引失败", not_applicable: "暂无文档",
  };
  return labels[value] || value;
};
const statusTone = (value: string) => ["ok", "initialized", "indexed"].includes(value) ? "ok"
  : ["unavailable", "needs_recovery", "storage_unavailable", "failed", "unknown"].includes(value) ? "error" : "warning";

const formatSize = (size: number) => size < 1024 * 1024 ? (size / 1024).toFixed(1) + " KB" : (size / 1024 / 1024).toFixed(1) + " MB";

export default function App() {
  const [health, setHealth] = useState<"checking" | "ok" | "error">("checking");
  const [activeSection, setActiveSection] = useState<"chat" | "documents">("chat");
  const [showModelSettings, setShowModelSettings] = useState(false);
  const [modelSettings, setModelSettings] = useState<ModelSettingsValue>({ api_key: "", base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1", model: "qwen-max" });
  const [modelTesting, setModelTesting] = useState(false);
  const [modelStatus, setModelStatus] = useState("");
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [uploading, setUploading] = useState(false);
  const [reindexing, setReindexing] = useState(false);
  const [reindexingDocumentId, setReindexingDocumentId] = useState<string | null>(null);
  const [deletingDocumentId, setDeletingDocumentId] = useState<string | null>(null);
  const [initializingDemoCorpus, setInitializingDemoCorpus] = useState(false);
  const [demoStatus, setDemoStatus] = useState<DemoStatus | null>(null);
  const [demoStatusLoading, setDemoStatusLoading] = useState(false);
  const [demoStatusError, setDemoStatusError] = useState("");

  const [rerankEnabled, setRerankEnabled] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [comparison, setComparison] = useState<ComparisonResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [chatItems, setChatItems] = useState<ChatItem[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatStatus, setChatStatus] = useState<"idle" | "connecting" | "streaming" | "completed" | "error">("idle");
  const [chatError, setChatError] = useState("");
  const [pageMessage, setPageMessage] = useState("");
  const [pageError, setPageError] = useState("");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [expandedSources, setExpandedSources] = useState<string[]>([]);
  const [highlightedSource, setHighlightedSource] = useState<string | null>(null);
  const uploadRef = useRef<HTMLInputElement>(null);
  const chatInputRef = useRef<HTMLTextAreaElement>(null);
  const chatAbortRef = useRef<AbortController | null>(null);
  const activeConversationRef = useRef<string | null>(null);

  const loadDemoStatus = async () => {
    setDemoStatusLoading(true);
    setDemoStatusError("");
    try {
      const response = await apiFetch("/demo/status");
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "无法获取 Demo 存储状态");
      setDemoStatus(result as DemoStatus);
    } catch (error) {
      setDemoStatusError(error instanceof Error ? error.message : "无法获取 Demo 存储状态");
    } finally {
      setDemoStatusLoading(false);
    }
  };

  const loadDocuments = async () => {
    const response = await apiFetch("/documents");
    if (!response.ok) throw new Error("无法加载文档列表");
    setDocuments(await response.json() as KnowledgeDocument[]);
  };

  const initializeDemoCorpus = async () => {
    if (initializingDemoCorpus) return;
    setInitializingDemoCorpus(true); setPageMessage(""); setPageError("");
    try {
      const response = await apiFetch("/demo/corpus/initialize", { method: "POST" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "演示样例初始化失败");
      await Promise.all([loadDocuments(), loadDemoStatus()]);
      setPageMessage("演示知识库已检查：新增 " + result.initialized_count + " 份，恢复 " + result.restored_count + " 份，已存在 " + result.unchanged_count + " 份。未调用 Embedding API，文档可先使用关键词检索。");
    } catch (error) {
      setPageError(error instanceof Error ? error.message : "演示样例初始化失败");
    } finally { setInitializingDemoCorpus(false); }
  };

  const loadConversations = async () => {
    const response = await apiFetch("/conversations");
    if (!response.ok) throw new Error("无法加载历史对话");
    const rows = await response.json() as Conversation[];
    setConversations(rows);
    return rows;
  };

  const loadMessages = async (conversationId: string) => {
    const response = await apiFetch("/conversations/" + encodeURIComponent(conversationId) + "/messages");
    if (!response.ok) throw new Error("无法加载对话消息");
    const payload = await response.json() as { messages: Array<{ id: string; role: "user" | "assistant"; content: string; sources?: ChatSource[]; created_at: string }> };
    setChatItems(payload.messages.map(item => ({ ...item, sources: item.sources || [] })));
  };

  useEffect(() => {
    let alive = true;
    ensureSession().then(async () => {
      const response = await apiFetch("/health");
      if (!response.ok) throw new Error("API unavailable");
      await Promise.all([loadDocuments(), loadConversations(), loadDemoStatus()]);
      if (alive) setHealth("ok");
    }).catch(() => { if (alive) { setHealth("error"); setPageError("服务连接失败，请刷新页面重试。"); } });
    return () => { alive = false; chatAbortRef.current?.abort(); };
  }, []);

  useEffect(() => { activeConversationRef.current = activeConversationId; }, [activeConversationId]);

  const createConversation = async () => {
    if (chatLoading) return;
    setChatError("");
    const response = await apiFetch("/conversations", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}),
    });
    if (!response.ok) throw new Error("创建新对话失败");
    const created = await response.json() as Conversation;
    setActiveConversationId(created.id);
    setChatItems([]);
    await loadConversations();
    setActiveSection("chat");
    setMobileMenuOpen(false);
    chatInputRef.current?.focus();
  };

  const selectConversation = async (id: string) => {
    if (chatLoading || id === activeConversationId) return;
    chatAbortRef.current?.abort();
    setChatLoading(false);
    setChatError("");
    setChatStatus("idle");
    setActiveConversationId(id);
    setChatItems([]);
    try { await loadMessages(id); }
    catch (error) { setChatError(error instanceof Error ? error.message : "加载对话失败"); }
    setActiveSection("chat");
    setMobileMenuOpen(false);
  };

  const removeConversation = async (id: string) => {
    if (!window.confirm("确定删除这段对话及其消息记录吗？")) return;
    const response = await apiFetch("/conversations/" + encodeURIComponent(id), { method: "DELETE" });
    if (!response.ok) { setChatError("删除对话失败，请重试。"); return; }
    if (activeConversationId === id) {
      chatAbortRef.current?.abort();
      setActiveConversationId(null);
      setChatItems([]);
      setChatLoading(false);
    }
    await loadConversations();
  };

  const handleSend = async (event?: FormEvent<HTMLFormElement>) => {
    event?.preventDefault();
    const question = chatInput.trim();
    if (!question || chatLoading) return;
    let conversationId = activeConversationId;
    try {
      if (!conversationId) {
        const response = await apiFetch("/conversations", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        if (!response.ok) throw new Error("创建对话失败");
        const created = await response.json() as Conversation;
        conversationId = created.id;
        setActiveConversationId(created.id);
      }
      const targetId = conversationId;
      setChatInput("");
      setChatError("");
      setChatStatus("connecting");
      setChatLoading(true);
      const userItem: ChatItem = { id: "local-user-" + Date.now(), role: "user", content: question, sources: [], created_at: new Date().toISOString() };
      const assistantId = "local-assistant-" + Date.now();
      const assistantItem: ChatItem = { id: assistantId, role: "assistant", content: "", sources: [], created_at: new Date().toISOString(), streaming: true };
      setChatItems(current => [...current, userItem, assistantItem]);

      const controller = new AbortController();
      chatAbortRef.current = controller;
      const response = await apiFetch("/conversations/" + encodeURIComponent(targetId) + "/messages/stream", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: question, limit: 5, rerank: rerankEnabled, model_settings: modelSettings.api_key.trim() ? modelSettings : undefined }),
        signal: controller.signal,
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || "问答请求失败");
      }
      if (!response.body) throw new Error("浏览器不支持流式响应");
      let receivedDone = false;
      for await (const frame of readSSEStream(response.body)) {
        if (frame.event === "sources") {
          const payload = JSON.parse(frame.data) as { sources?: ChatSource[] };
          setChatItems(current => current.map(item => item.id === assistantId ? { ...item, sources: payload.sources || [] } : item));
          setChatStatus("streaming");
        } else if (frame.event === "token") {
          const payload = JSON.parse(frame.data) as { content?: string };
          setChatItems(current => current.map(item => item.id === assistantId ? { ...item, content: item.content + (payload.content || "") } : item));
          setChatStatus("streaming");
        } else if (frame.event === "error") {
          const payload = JSON.parse(frame.data) as { message?: string };
          throw new Error(payload.message || "生成失败");
        } else if (frame.event === "done") {
          receivedDone = true;
          setChatItems(current => current.map(item => item.id === assistantId ? { ...item, streaming: false } : item));
          setChatStatus("completed");
        }
      }
      if (!receivedDone) throw new Error("流式响应意外结束，请重新打开对话确认保存状态。");
      await loadConversations();
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        setChatItems(current => current.map(item => item.streaming ? { ...item, streaming: false } : item));
        setChatStatus("idle");
      } else {
        setChatError(error instanceof Error ? error.message : "问答失败，请重试。");
        setChatStatus("error");
        setChatItems(current => current.map(item => item.streaming ? { ...item, streaming: false } : item));
      }
    } finally {
      chatAbortRef.current = null;
      setChatLoading(false);
      loadConversations().catch(() => undefined);
    }
  };

  const stopGeneration = () => chatAbortRef.current?.abort();

  const handleUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true); setPageMessage(""); setPageError("");
    const body = new FormData(); body.append("file", file);
    try {
      const isZip = file.name.toLowerCase().endsWith(".zip");
      const response = await apiFetch(isZip ? "/documents/archive" : "/documents", { method: "POST", body });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "上传失败");
      if (isZip) {
        const details = [
          "ZIP 批量导入完成：成功 " + result.uploaded_count + " 份",
          "失败 " + result.failed_count + " 份",
          "跳过 " + result.skipped_count + " 份",
        ];
        const issues = [...(result.failed || []).map((item: { filename: string; error: string }) => item.filename + "：" + item.error),
          ...(result.skipped || []).map((item: { filename: string; reason: string }) => item.filename + "：" + item.reason)];
        setPageMessage(details.join("，") + (issues.length ? "。\n" + issues.join("\n") : ""));
      } else {
        setPageMessage("已完成解析与分块：" + result.filename + "，共 " + result.chunk_count + " 个文本块；向量状态：" + (result.embedding_status === "indexed" ? "已建立" : result.embedding_status === "failed" ? "建立失败，文档已保存，可使用关键词检索，之后可重新建立索引" : "待配置 Embedding API"));
      }
      await loadDocuments();
    } catch (error) {
      setPageError(error instanceof Error ? error.message : "上传失败，请重试。");
    } finally { setUploading(false); event.target.value = ""; }
  };

  const handleReindex = async () => {
    setReindexing(true); setPageMessage(""); setPageError("");
    try {
      const response = await apiFetch("/documents/reindex", { method: "POST" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "重新生成向量失败");
      await loadDocuments();
      setPageMessage("向量索引完成：" + result.indexed_documents + "/" + result.total_documents + " 份文档成功");
    } catch (error) { setPageError(error instanceof Error ? error.message : "重新生成向量失败"); }
    finally { setReindexing(false); }
  };

  const handleDocumentReindex = async (document: KnowledgeDocument) => {
    setReindexingDocumentId(document.id); setPageMessage(""); setPageError("");
    try {
      const response = await apiFetch("/documents/" + encodeURIComponent(document.id) + "/reindex", { method: "POST" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "单份文档重新索引失败");
      await loadDocuments();
      if (result.status === "failed") setPageError("文档索引失败：" + document.filename + "。原因：" + (result.error || "未知错误") + "；原有向量已保留。");
      else setPageMessage("已完成重新索引：" + document.filename + "，共 " + result.embedded_chunk_count + " 个向量。");
    } catch (error) {
      setPageError(error instanceof Error ? error.message : "单份文档重新索引失败");
    } finally { setReindexingDocumentId(null); }
  };

  const handleDeleteDocument = async (document: KnowledgeDocument) => {
    if (!window.confirm("确定删除文档「" + document.filename + "」及其全部文本片段和向量吗？此操作不可撤销。")) return;
    setDeletingDocumentId(document.id); setPageMessage(""); setPageError("");
    try {
      const response = await apiFetch("/documents/" + encodeURIComponent(document.id), { method: "DELETE" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "删除文档失败");
      await loadDocuments();
      setPageMessage("已删除文档：" + document.filename);
    } catch (error) {
      setPageError(error instanceof Error ? error.message : "删除文档失败");
    } finally { setDeletingDocumentId(null); }
  };

  const handleSearch = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true); setComparison([]);
    const modes = ["keyword", "vector", "hybrid"];
    const outcomes = await Promise.all(modes.map(async mode => {
      try {
        const response = await apiFetch("/search", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: searchQuery.trim(), limit: 5, mode, rerank: mode === "hybrid" && rerankEnabled }),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || "检索失败");
        return { mode, results: result.results as SearchResult[], fallback: result.mode === "keyword_fallback" ? result.fallback_reason : undefined, reranker: result.reranker, rerankerError: result.reranker_error };
      } catch (error) { return { mode, results: [] as SearchResult[], error: error instanceof Error ? error.message : "检索失败" }; }
    }));
    setComparison(outcomes);
    setSearching(false);
  };

  const handleTestModel = async (config: ModelSettingsValue) => {
    setModelTesting(true); setModelStatus("");
    try {
      const response = await apiFetch("/model/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(config) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "模型连接失败");
      setModelStatus(result.message || "模型连接成功");
    } catch (error) { setModelStatus(error instanceof Error ? error.message : "模型连接失败"); }
    finally { setModelTesting(false); }
  };

  const handleCitationClick = (conversationItem: ChatItem, sourceId: number) => {
    const key = conversationItem.id + ":" + sourceId;
    setExpandedSources(current => current.includes(key) ? current : [...current, key]);
    setHighlightedSource(key);
    document.getElementById("source-" + key)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const renderComparison = (item: ComparisonResult) => <div className="comparison-column" key={item.mode}>
    <div className="comparison-heading"><strong>{item.mode === "keyword" ? "关键词检索" : item.mode === "vector" ? "向量语义检索" : "混合检索"}</strong><span>{item.error ? "不可用" : item.results.length + " 条结果"}</span></div>
    {item.error ? <div className="comparison-error"><AlertCircle size={15} />{item.error}</div> : <>
      {item.fallback && <div className="comparison-fallback">{item.fallback}</div>}
      {item.mode === "hybrid" && item.reranker === "applied" && <div className="comparison-success">已启用重排序</div>}
      <div className="result-list">{item.results.map((result, index) => <article className="result-card" key={result.chunk_id}>
        <div className="result-top"><strong>#{index + 1} · {result.filename}</strong><span>片段 #{result.chunk_index + 1} · {result.score.toFixed(4)}</span></div>
        <p>{result.content}</p>
      </article>)}</div>
    </>}
  </div>;

  const activeTitle = conversations.find(item => item.id === activeConversationId)?.title || "新对话";

  return <main className={"shell app-shell" + (sidebarCollapsed ? " sidebar-collapsed" : "")}>
    {mobileMenuOpen && <button className="mobile-drawer-backdrop" aria-label="关闭导航菜单" onClick={() => setMobileMenuOpen(false)} />}
    <aside className={"sidebar" + (mobileMenuOpen ? " mobile-sidebar-open" : "")} aria-label="主导航">
      <div className="brand"><span className="brand-mark"><Bot size={21} /></span>{!sidebarCollapsed && <span>KnowFlow</span>}</div>
      <button className="new-chat-button" onClick={() => createConversation().catch(error => setChatError(error instanceof Error ? error.message : "创建对话失败"))}><Plus size={16} />{!sidebarCollapsed && "新建对话"}</button>
      {!sidebarCollapsed && <>
        <div className="workspace-label">最近对话</div>
        <div className="conversation-list">
          {conversations.length === 0 && <p className="conversation-empty">还没有历史对话</p>}
          {conversations.map(item => <div className={"conversation-entry" + (item.id === activeConversationId ? " active" : "")} key={item.id}>
            <button className="conversation-select" onClick={() => selectConversation(item.id)} title={item.title}>
              <MessageSquare size={15} /><span>{item.title}</span>
            </button>
            <button className="conversation-delete" aria-label="删除对话" title="删除对话" onClick={() => removeConversation(item.id)}><Trash2 size={14} /></button>
          </div>)}
        </div>
        <div className="workspace-label workspace-secondary">工作空间</div>
        <button className={"nav-item" + (activeSection === "chat" ? " active" : "")} onClick={() => { setActiveSection("chat"); setMobileMenuOpen(false); }}><Sparkles size={17} /> 智能问答</button>
        <button className={"nav-item" + (activeSection === "documents" ? " active" : "")} onClick={() => { setActiveSection("documents"); setMobileMenuOpen(false); void loadDemoStatus(); }}><FileText size={17} /> 知识库管理</button>
      </>}
      <div className="sidebar-bottom"><div className={"status-dot " + (health === "ok" ? "online" : "")} />{!sidebarCollapsed && <span>API {health === "ok" ? "运行正常" : health === "error" ? "连接失败" : "检查中"}</span>}</div>
      <button className="sidebar-collapse" onClick={() => setSidebarCollapsed(value => !value)} title={sidebarCollapsed ? "展开侧栏" : "收起侧栏"}>{sidebarCollapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}</button>
    </aside>

    <section className="main-panel">
      <header className="topbar">
        <button type="button" className="mobile-menu-trigger" aria-label="打开导航菜单" aria-expanded={mobileMenuOpen} onClick={() => setMobileMenuOpen(true)}><Menu size={20} /></button>
        <div><span className="eyebrow">ENTERPRISE KNOWLEDGE</span><h1>{activeSection === "chat" ? "企业知识助手" : "知识库管理"}</h1></div>
        <div className="topbar-actions">
          <button className="settings-trigger" onClick={() => setShowModelSettings(value => !value)}><Settings size={15} /> 模型设置</button>
          <div className="secure"><ShieldCheck size={16} /> Session 隔离</div>
        </div>
      </header>
      {showModelSettings && <ModelSettings value={modelSettings} onSave={value => { setModelSettings(value); setModelStatus("配置保存在当前页面内存中，刷新后需要重新输入 API Key。"); }} onClear={() => { setModelSettings({ api_key: "", base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1", model: "qwen-max" }); setModelStatus("模型配置已清除。"); }} onTest={handleTestModel} testing={modelTesting} status={modelStatus} />}

      {activeSection === "chat" ? <section className="conversation-workspace">
        <div className="conversation-heading">
          <div><span className="eyebrow">KNOWLEDGE CHAT</span><h2>{activeTitle}</h2><p>基于企业知识库的连续对话，每轮回答均重新检索并保留来源。</p></div>
          <button className="secondary-action" onClick={() => createConversation().catch(error => setChatError(error instanceof Error ? error.message : "创建对话失败"))}><Plus size={15} /> 新对话</button>
        </div>
        <div className="chat-transcript" aria-live="polite">
          {chatItems.length === 0 && <div className="chat-welcome">
            <div className="welcome-icon"><Sparkles size={22} /></div>
            <h2>有什么企业知识需要了解？</h2>
            <p>你可以连续追问，例如先询问试用期，再追问转正后的年假政策。</p>
            <div className="suggestion-chips">
              <button onClick={() => setChatInput("员工试用期有多长？")}>员工试用期有多长？</button>
              <button onClick={() => setChatInput("出差报销需要在多久内提交？")}>出差报销期限</button>
              <button onClick={() => setChatInput("公司有哪些安全制度？")}>公司安全制度</button>
            </div>
          </div>}
          {chatItems.map(item => <article className={"chat-message " + item.role} key={item.id}>
            <div className="message-avatar">{item.role === "assistant" ? <Bot size={17} /> : <span>你</span>}</div>
            <div className="message-main">
              <div className="message-author">{item.role === "assistant" ? "KnowFlow 助手" : "你"}</div>
              {item.role === "assistant" ? (
                item.content ? <ChatMessage content={item.content} sourceIds={item.sources.map(source => source.id)} onCitationClick={id => handleCitationClick(item, id)} /> :
                  <div className="message-placeholder">{item.streaming ? <><Loader2 className="spin" size={15} /> 正在组织回答…</> : "本轮未生成完整回答。"}</div>
              ) : <div className="user-message-content">{item.content}</div>}
              {item.role === "assistant" && item.sources.length > 0 && <div className="message-sources">
                <div className="sources-heading"><BookOpen size={14} /> 本轮参考来源 · {item.sources.length}</div>
                {item.sources.map(source => {
                  const key = item.id + ":" + source.id;
                  const expanded = expandedSources.includes(key);
                  return <article id={"source-" + key} className={"message-source" + (highlightedSource === key ? " highlighted" : "")} key={key}>
                    <button onClick={() => setExpandedSources(current => expanded ? current.filter(value => value !== key) : [...current, key])}>
                      <span>[{source.id}] {source.filename} · 片段 #{source.chunk_index + 1}</span><span>{expanded ? "收起" : "查看依据"}</span>
                    </button>
                    {expanded && <p>{source.content}</p>}
                  </article>;
                })}
              </div>}
              {item.role === "assistant" && item.streaming && <span className="stream-cursor" />}
            </div>
          </article>)}
          {chatLoading && chatStatus === "connecting" && <div className="chat-connecting"><Loader2 className="spin" size={15} /> 正在连接知识库与模型服务…</div>}
        </div>
        {chatError && <div className="chat-error"><AlertCircle size={15} />{chatError}</div>}
        <form className="chat-composer" onSubmit={handleSend}>
          <textarea ref={chatInputRef} value={chatInput} onChange={event => setChatInput(event.target.value)} onKeyDown={(event: KeyboardEvent<HTMLTextAreaElement>) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void handleSend(); } }} placeholder="向企业知识库提问…（Enter 发送，Shift + Enter 换行）" rows={2} disabled={chatLoading} />
          {chatLoading ? <button type="button" className="stop-button" onClick={stopGeneration}><Square size={14} /> 停止</button> : <button type="submit" disabled={!chatInput.trim()}><Send size={15} /> 发送</button>}
        </form>
        <div className="composer-hint">AI 回答仅以当前检索到的企业文档为依据；历史消息用于理解上下文，不作为事实来源。</div>
      </section> : <section className="documents-workspace">
        <section className="demo-health-panel" aria-label="Demo 存储状态">
          <div className="demo-health-heading">
            <div><h3>Demo 存储状态</h3><p>只读检查当前 Session 的数据与索引状态</p></div>
            <button type="button" className="demo-health-refresh" onClick={() => void loadDemoStatus()} disabled={demoStatusLoading}>
              {demoStatusLoading ? <Loader2 className="spin" size={14} /> : <RefreshCw size={14} />} 刷新状态
            </button>
          </div>
          {demoStatusError && <div className="demo-health-error"><AlertCircle size={15} />{demoStatusError}</div>}
          {demoStatus && <>
            <div className="demo-health-grid">
              {([
                ["SQLite 数据库", demoStatus.checks.database],
                ["本地文件存储", demoStatus.checks.object_storage],
                ["演示样例", demoStatus.checks.demo_corpus],
                ["Embedding 索引", demoStatus.checks.embedding],
              ] as Array<[string, string]>).map(([label, value]) => <div className="demo-health-item" key={label}>
                <span>{label}</span><strong className={"demo-health-badge " + statusTone(value)}>{statusLabel(value)}</strong>
              </div>)}
            </div>
            <p className="demo-health-detail">演示样例：{demoStatus.demo_corpus.initialized_count}/{demoStatus.demo_corpus.expected_count} 份；缺失源文件 {demoStatus.demo_corpus.missing_source_objects} 份。文档 {demoStatus.documents.total} 份：已索引 {demoStatus.documents.indexed}，待索引 {demoStatus.documents.pending}，索引失败 {demoStatus.documents.failed}。</p>
            <div className="demo-health-guidance">
              <p><strong>样例恢复：</strong>{demoStatus.recovery_guidance.demo_corpus}</p>
              <p><strong>用户上传：</strong>{demoStatus.recovery_guidance.user_uploads}</p>
              <p><strong>会话数据：</strong>{demoStatus.recovery_guidance.session_data}</p>
              <p><strong>向量索引：</strong>{demoStatus.recovery_guidance.embedding}</p>
            </div>
          </>}
          <div className="demo-health-warning"><AlertCircle size={15} />{demoStatus?.storage_warning || "Render Free 本地文件系统为临时存储，重启、重新部署或实例替换后数据可能丢失。"}</div>
        </section>
        <div className="section-heading"><div><h2>知识库文档</h2><p>上传企业资料，构建可检索的知识库。</p></div><button type="button" className="secondary-action" onClick={initializeDemoCorpus} disabled={initializingDemoCorpus || uploading || deletingDocumentId !== null}>{initializingDemoCorpus ? "正在恢复样例…" : "初始化 / 恢复演示样例（6 份）"}</button></div><div className="notice warning">Render Free 使用临时文件存储，重启或重新部署后，用户上传文件和会话数据可能丢失。此操作只能从仓库恢复 6 份演示样例。</div>
        <input ref={uploadRef} className="hidden-input" type="file" accept=".pdf,.docx,.txt,.md,.zip" onChange={handleUpload} />
        <button className="upload-box" onClick={() => uploadRef.current?.click()} disabled={uploading}>
          {uploading ? <Loader2 className="spin" size={20} /> : <Upload size={20} />}
          <span>{uploading ? "正在上传、解析与分块…" : "选择文件，上传到知识库"}</span>
          <small>支持 PDF、DOCX、TXT、Markdown；ZIP 可批量导入（最大 10 MB，最多 50 份文档）</small>
        </button>
        {pageMessage && <div className="notice success"><CheckCircle2 size={16} />{pageMessage}</div>}
        {pageError && <div className="notice error"><AlertCircle size={16} />{pageError}</div>}
        <section className="knowledge-stats" aria-label="知识库统计">
          <article className="knowledge-stat"><span>文档总数</span><strong>{documents.length}</strong></article>
          <article className="knowledge-stat"><span>文本片段</span><strong>{documents.reduce((total, item) => total + item.chunk_count, 0)}</strong></article>
          <article className="knowledge-stat"><span>已建立向量</span><strong>{documents.reduce((total, item) => total + item.embedded_chunk_count, 0)}</strong></article>
          <article className="knowledge-stat"><span>待完善索引</span><strong>{documents.filter(item => item.chunk_count === 0 || item.embedded_chunk_count < item.chunk_count).length}</strong></article>
        </section>
        <div className="section-heading document-heading"><div><h3>已上传文档</h3><p>{documents.length} 个文件</p></div><button type="button" onClick={handleReindex} disabled={reindexing || reindexingDocumentId !== null || deletingDocumentId !== null || documents.length === 0}>{reindexing ? "正在生成向量…" : "全部重新索引"}</button></div>
        {documents.length === 0 ? <div className="empty-state"><FileText size={23} /><span>还没有文档，上传一份资料开始构建知识库</span></div> :
          <div className="document-list">{documents.map(document => {
            const indexLabel = document.embedding_status === "indexed" ? "向量已索引"
              : document.embedding_status === "indexing" ? "正在建立向量"
              : document.embedding_status === "failed" ? "索引失败，可重试"
              : "待建立向量";
            const statusIcon = document.embedding_status === "indexed" ? <CheckCircle2 size={13} />
              : document.embedding_status === "failed" ? <AlertCircle size={13} />
              : document.embedding_status === "indexing" ? <Loader2 className="spin" size={13} />
              : <RefreshCw size={13} />;
            return <article className="document-row" key={document.id}>
              <div className="file-icon"><FileText size={19} /></div>
              <div className="file-info">
                <strong>{document.filename}</strong>
                <span>{formatSize(document.size)} · {document.character_count.toLocaleString()} 字符 · {document.chunk_count} 个片段 · {document.embedded_chunk_count} 个向量</span>
                <span className={"document-status index-" + document.embedding_status}>{statusIcon}解析完成 · {indexLabel}</span>
                {document.embedding_error && <span className="document-index-error">{document.embedding_error}</span>}
              </div>
              <div className="document-actions">
                <button type="button" title="重新索引此文档" aria-label={"重新索引 " + document.filename} disabled={reindexing || reindexingDocumentId !== null || deletingDocumentId !== null} onClick={() => handleDocumentReindex(document)}>
                  {reindexingDocumentId === document.id ? <Loader2 className="spin" size={15} /> : <RefreshCw size={15} />}<span>重新索引</span>
                </button>
                <button type="button" className="document-delete" title="删除文档" aria-label={"删除 " + document.filename} disabled={reindexing || reindexingDocumentId !== null || deletingDocumentId !== null} onClick={() => handleDeleteDocument(document)}>
                  {deletingDocumentId === document.id ? <Loader2 className="spin" size={15} /> : <Trash2 size={15} />}<span>删除</span>
                </button>
              </div>
            </article>;
          })}</div>}
        <section className="search-section">
          <div className="section-heading"><div><h3>三种检索策略对比</h3><p>对比关键词、向量语义和混合检索结果。</p></div></div>
          <form className="search-form" onSubmit={handleSearch}><Search size={18} /><input value={searchQuery} onChange={event => setSearchQuery(event.target.value)} placeholder="输入用于检索对比的问题…" /><button type="submit" disabled={searching || !searchQuery.trim()}>{searching ? "对比中…" : "同时检索"}</button></form>
          <label className="rerank-toggle"><input type="checkbox" checked={rerankEnabled} onChange={event => setRerankEnabled(event.target.checked)} /> 对混合检索启用 Reranker</label>
          {comparison.length > 0 && <div className="comparison-grid">{comparison.map(renderComparison)}</div>}
        </section>
      </section>}
      <footer className="page-footer"><ShieldCheck size={14} /> 每段对话独立管理；引用来源按消息分别保存。</footer>
    </section>
  </main>;
}
