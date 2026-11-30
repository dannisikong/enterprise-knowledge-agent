import { useEffect, useState, type ReactNode } from "react";
import { AlertCircle, ArrowLeft, CheckCircle2, Clock3, FileText, RefreshCw, ShieldAlert, ThumbsDown, ThumbsUp } from "lucide-react";
import { getAdminTrace } from "./adminApi";
import type { AdminTraceDetail, TraceChunk, TraceModelEvent } from "./adminApi";

const statusLabels: Record<string, string> = { success: "成功", no_answer: "无答案", error: "错误", cancelled: "已取消" };
const feedbackLabels: Record<string, string> = { correct: "有帮助", incorrect: "答案错误", retrieval_issue: "检索问题", citation_issue: "引用问题" };
const eventLabels: Record<string, string> = { retry: "模型重试", fallback_started: "开始切换备用模型", fallback_succeeded: "备用模型调用成功", fallback_failed: "备用模型调用失败" };
const duration = (value: number | null | undefined) => value == null ? "—" : value >= 1000 ? (value / 1000).toFixed(2) + " s" : Math.round(value) + " ms";
const dateTime = (value: string) => { const date = new Date(value); return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN"); };
const display = (value: unknown) => value === null || value === undefined || value === "" ? "—" : String(value);

function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return <section className="admin-detail-panel"><div className="admin-detail-section-heading"><div><h3>{title}</h3>{description && <p>{description}</p>}</div></div>{children}</section>;
}

function ChunkCard({ chunk, index }: { chunk: TraceChunk; index: number }) {
  return <article className="admin-detail-chunk">
    <div className="admin-detail-chunk-heading"><strong>{chunk.filename || "检索片段 " + (index + 1)}</strong><span>{chunk.chunk_index == null ? "" : "片段 #" + chunk.chunk_index}</span></div>
    <div className="admin-detail-chunk-meta"><span>检索分数：{chunk.score == null ? "—" : Number(chunk.score).toFixed(4)}</span>{chunk.rerank_score != null && <span>重排分数：{Number(chunk.rerank_score).toFixed(4)}</span>}{chunk.chunk_id && <span>Chunk：{chunk.chunk_id}</span>}</div>
    {chunk.content ? <p className="admin-detail-chunk-content">{chunk.content}</p> : <p className="admin-detail-muted">未采集片段正文。若需要查看正文，需在后端显式启用 TRACE_CAPTURE_CHUNK_TEXT；历史记录不会自动补采。</p>}
  </article>;
}

function EventCard({ event, index }: { event: TraceModelEvent; index: number }) {
  const failed = event.event === "fallback_failed";
  const succeeded = event.event === "fallback_succeeded";
  return <div className="admin-detail-event"><span className={"admin-detail-event-icon " + (failed ? "failed" : succeeded ? "success" : "")}>{failed ? <AlertCircle size={15}/> : succeeded ? <CheckCircle2 size={15}/> : <RefreshCw size={15}/>}</span><div className="admin-detail-event-body"><strong>{eventLabels[event.event] || event.event || "模型事件 " + (index + 1)}</strong><p>{[event.category, event.model, event.attempt == null ? null : "第 " + event.attempt + " 次尝试"].filter(Boolean).join(" · ") || "未提供额外事件信息"}</p></div></div>;
}

export default function TraceDetail({ traceId, onBack }: { traceId: string; onBack: () => void }) {
  const [trace, setTrace] = useState<AdminTraceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = () => { setLoading(true); setError(""); getAdminTrace(traceId).then(setTrace).catch(cause => { setError(cause instanceof Error ? cause.message : "Trace 详情加载失败。"); setTrace(null); }).finally(() => setLoading(false)); };
  useEffect(() => { load(); }, [traceId]);
  if (loading) return <div className="admin-trace-state"><RefreshCw size={18} className="admin-spin"/>正在加载诊断详情…</div>;

  return <section className="admin-trace-detail">
    <button className="admin-detail-back" onClick={onBack}><ArrowLeft size={15}/>返回 Trace 列表</button>
    {error && <div className="admin-alert"><AlertCircle size={15}/>{error}<button onClick={load}>重试</button></div>}
    {trace && <>
      <div className="admin-detail-header"><div><p className="admin-eyebrow">TRACE DIAGNOSTICS</p><h2>问答请求详情</h2><p>{trace.trace_id}</p></div><span className={"admin-trace-status " + trace.status}>{statusLabels[trace.status] || trace.status}</span></div>
      <div className="admin-detail-metrics">
        <div><span><Clock3 size={13}/>总耗时</span><strong>{duration(trace.total_duration_ms)}</strong></div>
        <div><span>检索耗时</span><strong>{duration(trace.retrieval_duration_ms)}</strong></div>
        <div><span>模型耗时</span><strong>{duration(trace.model_duration_ms)}</strong></div>
        <div><span>首 Token</span><strong>{duration(trace.first_token_ms)}</strong></div>
      </div>
      <Section title="请求信息" description="本次问答的基本上下文与执行配置">
        <dl className="admin-detail-kv">
          <div><dt>发生时间</dt><dd>{dateTime(trace.created_at)}</dd></div><div><dt>请求入口</dt><dd>{display(trace.endpoint)}</dd></div>
          <div><dt>会话 ID</dt><dd>{display(trace.session_id)}</dd></div><div><dt>会话对话 ID</dt><dd>{display(trace.conversation_id)}</dd></div>
          <div><dt>请求检索模式</dt><dd>{display(trace.requested_mode)}</dd></div><div><dt>实际检索模式</dt><dd>{display(trace.effective_mode)}</dd></div>
          <div><dt>模型</dt><dd>{display(trace.model_name)}</dd></div><div><dt>实际备用模型</dt><dd>{display(trace.diagnostics?.effective_model)}</dd></div>
          <div><dt>重排器状态</dt><dd>{display(trace.reranker_status)}</dd></div><div><dt>检索结果数量</dt><dd>{trace.result_count}</dd></div>
          <div><dt>输入 / 输出字符</dt><dd>{trace.input_chars} / {trace.output_chars}</dd></div><div><dt>Prompt / Completion Tokens</dt><dd>{display(trace.prompt_tokens)} / {display(trace.completion_tokens)}</dd></div>
        </dl>
      </Section>
      <Section title="用户问题与回答">
        <div className="admin-detail-message"><h4>用户问题</h4><p>{trace.question || "未记录用户问题。"}</p></div>
        <div className="admin-detail-message answer"><h4>模型回答</h4><p>{trace.answer || "未记录回答内容。"}</p></div>
      </Section>
      <Section title="故障与恢复诊断" description="由请求执行过程记录的错误分类、重试与降级结果">
        <div className="admin-detail-kv">
          <div><dt>失败阶段</dt><dd>{display(trace.diagnostics?.failure_stage || trace.error_type)}</dd></div><div><dt>Provider 错误分类</dt><dd>{display(trace.diagnostics?.provider_category)}</dd></div>
          <div><dt>重试次数</dt><dd>{trace.diagnostics?.retry_count ?? 0}</dd></div><div><dt>是否使用备用模型</dt><dd>{trace.diagnostics?.fallback_used ? "是" : "否"}</dd></div>
          <div><dt>恢复动作</dt><dd>{display(trace.diagnostics?.recovery_action)}</dd></div><div><dt>恢复是否成功</dt><dd>{trace.diagnostics?.recovery_succeeded == null ? "未记录" : trace.diagnostics.recovery_succeeded ? "是" : "否"}</dd></div>
          <div><dt>备用模型原因</dt><dd>{display(trace.fallback_reason)}</dd></div>
        </div>
        {trace.error_type && <div className="admin-detail-error"><ShieldAlert size={15}/>错误类型：{trace.error_type}</div>}
        {trace.diagnostics?.model_events?.length ? <div className="admin-detail-events">{trace.diagnostics.model_events.map((event, index) => <EventCard key={event.event + "-" + index} event={event} index={index}/>)}</div> : <p className="admin-detail-muted">没有记录模型重试或备用模型事件。</p>}
      </Section>
      <Section title="检索证据" description="显示已保存的检索片段元数据；正文仅在采集开关启用时存在">
        <div className="admin-detail-subheading"><FileText size={15}/>检索到的片段（{trace.retrieved_chunks?.length || 0}）</div>
        {trace.retrieved_chunks?.length ? <div className="admin-detail-chunks">{trace.retrieved_chunks.map((chunk, index) => <ChunkCard key={chunk.chunk_id || index} chunk={chunk} index={index}/>)}</div> : <p className="admin-detail-muted">没有保存检索片段。</p>}
        <div className="admin-detail-subheading"><FileText size={15}/>诊断片段正文（{trace.diagnostic_chunks?.length || 0}）</div>
        {trace.diagnostic_chunks?.length ? <div className="admin-detail-chunks">{trace.diagnostic_chunks.map((chunk, index) => <ChunkCard key={chunk.chunk_id || index} chunk={chunk} index={index}/>)}</div> : <p className="admin-detail-muted">没有采集诊断片段正文。</p>}
        <div className="admin-detail-subheading">回答引用来源（{trace.sources?.length || 0}）</div>
        {trace.sources?.length ? <div className="admin-detail-sources">{trace.sources.map((source, index) => <div key={source.chunk_id || source.id || index}><strong>{source.filename || "来源 " + (index + 1)}</strong><span>{source.chunk_id || "无 Chunk ID"}{source.chunk_index == null ? "" : " · 片段 #" + source.chunk_index}</span></div>)}</div> : <p className="admin-detail-muted">没有保存回答引用来源。</p>}
      </Section>
      <Section title="用户反馈" description="用户对本次回答提交的反馈">
        {trace.feedback?.length ? trace.feedback.map((item, index) => <div className="admin-detail-feedback" key={item.created_at + "-" + index}><span className={item.rating === "correct" ? "feedback-positive" : "feedback-negative"}>{item.rating === "correct" ? <ThumbsUp size={14}/> : <ThumbsDown size={14}/>} {feedbackLabels[item.rating] || item.rating}</span><time>{dateTime(item.created_at)}</time>{item.comment && <p>{item.comment}</p>}</div>) : <p className="admin-detail-muted">这条 Trace 暂无用户反馈。</p>}
      </Section>
    </>}
  </section>;
}
