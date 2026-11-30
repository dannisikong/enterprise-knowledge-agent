import { FormEvent, useEffect, useState } from "react";
import { AlertCircle, CalendarDays, ChevronLeft, ChevronRight, Clock3, RefreshCw, Search, SlidersHorizontal, ThumbsDown, ThumbsUp } from "lucide-react";
import { getAdminTraces } from "./adminApi";
import type { AdminTrace, AdminTraceFilters, AdminTracePage, TraceStatus } from "./adminApi";

const PAGE_SIZE = 20;
const statusLabels: Record<TraceStatus, string> = {
  success: "成功",
  no_answer: "无答案",
  error: "错误",
  cancelled: "已取消",
};
const feedbackLabels: Record<string, string> = {
  correct: "有帮助",
  incorrect: "答案错误",
  retrieval_issue: "检索问题",
  citation_issue: "引用问题",
};
const duration = (value: number | null) => value == null ? "—" : value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${Math.round(value)} ms`;
const dateTime = (value: string) => {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
};

function TraceStatusBadge({ status }: { status: TraceStatus }) {
  return <span className={`admin-trace-status ${status}`}>{statusLabels[status] || status}</span>;
}

function TraceCard({ trace, onSelect }: { trace: AdminTrace; onSelect: (traceId: string) => void }) {
  return <article className="admin-trace-card">
    <div className="admin-trace-card-top">
      <TraceStatusBadge status={trace.status}/>
      <time>{dateTime(trace.created_at)}</time>
    </div>
    <p className="admin-trace-question">{trace.question?.trim() || "（未记录问题内容）"}</p>
    <div className="admin-trace-meta">
      <span><Clock3 size={13}/>{duration(trace.total_duration_ms)}</span>
      <span>检索 {trace.result_count} 条</span>
      {trace.effective_mode && <span>{trace.effective_mode}</span>}
      {trace.model_name && <span>{trace.model_name}</span>}
      {trace.feedback_rating && <span className={["correct"].includes(trace.feedback_rating) ? "feedback-positive" : "feedback-negative"}>
        {trace.feedback_rating === "correct" ? <ThumbsUp size={13}/> : <ThumbsDown size={13}/>}
        {feedbackLabels[trace.feedback_rating] || "已反馈"}
      </span>}
    </div>
    {trace.error_type && <p className="admin-trace-error">错误类型：{trace.error_type}</p>}
    <div className="admin-trace-card-footer"><div className="admin-trace-id">Trace ID：{trace.trace_id}</div><button type="button" onClick={() => onSelect(trace.trace_id)}>查看诊断详情</button></div>
  </article>;
}

export default function TraceList({ onSelectTrace }: { onSelectTrace: (traceId: string) => void }) {
  const [draftQuery, setDraftQuery] = useState("");
  const [draftStatus, setDraftStatus] = useState("");
  const [draftStart, setDraftStart] = useState("");
  const [draftEnd, setDraftEnd] = useState("");
  const [filters, setFilters] = useState<AdminTraceFilters>({ limit: PAGE_SIZE, offset: 0 });
  const [page, setPage] = useState<AdminTracePage | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [filterError, setFilterError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    getAdminTraces(filters).then(result => {
      if (active) setPage(result);
    }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : "Trace 列表加载失败。");
    }).finally(() => {
      if (active) {
        setLoading(false);
        setRefreshing(false);
      }
    });
    return () => { active = false; };
  }, [filters]);

  const applyFilters = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (draftStart && draftEnd && draftStart > draftEnd) {
      setFilterError("结束日期不能早于开始日期。");
      return;
    }
    setFilterError("");
    const next: AdminTraceFilters = { limit: PAGE_SIZE, offset: 0 };
    if (draftQuery.trim()) next.query = draftQuery.trim();
    if (draftStatus) next.status = draftStatus as TraceStatus;
    if (draftStart) next.start_date = `${draftStart}T00:00:00+00:00`;
    if (draftEnd) next.end_date = `${draftEnd}T23:59:59.999999+00:00`;
    setFilters(next);
  };

  const clearFilters = () => {
    setDraftQuery("");
    setDraftStatus("");
    setDraftStart("");
    setDraftEnd("");
    setFilterError("");
    setFilters({ limit: PAGE_SIZE, offset: 0 });
  };

  const refresh = () => {
    setRefreshing(true);
    setFilters(current => ({ ...current }));
  };

  const pageNumber = Math.floor(filters.offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil((page?.total ?? 0) / PAGE_SIZE));
  const canPrevious = filters.offset > 0;
  const canNext = filters.offset + PAGE_SIZE < (page?.total ?? 0);

  const goToPage = (offset: number) => setFilters(current => ({ ...current, offset }));

  return <section className="admin-trace-list">
    <div className="admin-trace-toolbar">
      <div><h2>Trace 记录</h2><p>检索和筛选历史问答请求，定位异常请求与用户反馈</p></div>
      <button className="admin-refresh-button" onClick={refresh} disabled={loading || refreshing}><RefreshCw size={15} className={refreshing ? "admin-spin" : ""}/>刷新</button>
    </div>

    <form className="admin-trace-filters" onSubmit={applyFilters}>
      <label className="admin-trace-search"><span>问题关键词</span><div><Search size={15}/><input value={draftQuery} onChange={event => setDraftQuery(event.target.value)} placeholder="搜索用户提问…" maxLength={100}/></div></label>
      <label><span>请求状态</span><select value={draftStatus} onChange={event => setDraftStatus(event.target.value)}><option value="">全部状态</option><option value="success">成功</option><option value="no_answer">无答案</option><option value="error">错误</option><option value="cancelled">已取消</option></select></label>
      <label><span>开始日期</span><div className="admin-date-input"><CalendarDays size={14}/><input type="date" value={draftStart} onChange={event => setDraftStart(event.target.value)}/></div></label>
      <label><span>结束日期</span><div className="admin-date-input"><CalendarDays size={14}/><input type="date" value={draftEnd} onChange={event => setDraftEnd(event.target.value)}/></div></label>
      <div className="admin-filter-actions"><button className="admin-filter-submit" type="submit"><SlidersHorizontal size={14}/>应用筛选</button><button className="admin-filter-clear" type="button" onClick={clearFilters}>清空</button></div>
    </form>

    {filterError && <div className="admin-alert"><AlertCircle size={15}/>{filterError}</div>}
    {error && <div className="admin-alert"><AlertCircle size={15}/>{error}<button type="button" onClick={refresh}>重试</button></div>}

    <div className="admin-trace-results-heading">
      <strong>{page ? `共 ${page.total.toLocaleString("zh-CN")} 条记录` : "Trace 记录"}</strong>
      <span>每页 {PAGE_SIZE} 条</span>
    </div>

    {loading ? <div className="admin-trace-state"><RefreshCw size={18} className="admin-spin"/>正在加载 Trace…</div>
      : page && page.items.length > 0 ? <>
        <div className="admin-trace-cards">{page.items.map(trace => <TraceCard key={trace.trace_id} trace={trace} onSelect={onSelectTrace}/>)}</div>
        <div className="admin-pagination">
          <span>第 {pageNumber} / {totalPages} 页</span>
          <div><button onClick={() => goToPage(Math.max(0, filters.offset - PAGE_SIZE))} disabled={!canPrevious}><ChevronLeft size={16}/>上一页</button><button onClick={() => goToPage(filters.offset + PAGE_SIZE)} disabled={!canNext}>下一页<ChevronRight size={16}/></button></div>
        </div>
      </> : <div className="admin-trace-empty"><Search size={22}/><strong>没有找到 Trace 记录</strong><span>尝试调整关键词、状态或日期范围</span></div>}
  </section>;
}
