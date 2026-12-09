import { useEffect, useMemo, useState } from "react";
import { Activity, AlertCircle, CheckCircle2, ChevronDown, ChevronUp, Clock3, Download, FileText, LoaderCircle, Play, RefreshCw, ShieldCheck } from "lucide-react";
import {
  EvaluationDataset, EvaluationRun, getAdminEvaluationDataset,
  getAdminEvaluationReports, getAdminEvaluationReport, runAdminKeywordEvaluation,
} from "./adminApi";

const categoryLabels: Record<string, string> = {
  single_document: "单文档问题",
  semantic_paraphrase: "语义改写",
  distractor: "干扰问题",
  multi_document: "多文档问题",
  no_answer: "无答案问题",
  complex_scenario: "复杂场景",
};
const metricLabels: Record<string, string> = {
  "recall@1": "Recall@1", "recall@3": "Recall@3", "recall@5": "Recall@5",
  "evidence_recall@1": "Evidence Recall@1", "evidence_recall@3": "Evidence Recall@3", "evidence_recall@5": "Evidence Recall@5",
  "evidence_complete@1": "Evidence Complete@1", "evidence_complete@3": "Evidence Complete@3", "evidence_complete@5": "Evidence Complete@5",
  mrr: "MRR",
};
const percent = (value?: number) => value === undefined ? "—" : (value * 100).toFixed(1) + "%";
const timestamp = (value: string) => new Date(value).toLocaleString();

function MetricCard({ label, value }: { label: string; value?: number }) {
  return <article className="eval-metric-card"><span>{label}</span><strong>{percent(value)}</strong></article>;
}

export default function EvaluationCenter() {
  const [dataset, setDataset] = useState<EvaluationDataset | null>(null);
  const [reports, setReports] = useState<Array<{ run_id: string; created_at: string; mode: string; query_count: number; metrics: Record<string, number> }>>([]);
  const [category, setCategory] = useState("all");
  const [k, setK] = useState(5);
  const [run, setRun] = useState<EvaluationRun | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [data, history] = await Promise.all([getAdminEvaluationDataset(), getAdminEvaluationReports()]);
      setDataset(data);
      setReports(history);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "评测中心加载失败。");
    } finally { setLoading(false); }
  };

  useEffect(() => { void load(); }, []);

  const visibleQuestions = useMemo(() => dataset?.questions.filter(item => category === "all" || item.category === category) || [], [dataset, category]);

  const execute = async () => {
    if (running) return;
    setRunning(true); setError(""); setNotice(""); setExpandedId(null);
    try {
      const result = await runAdminKeywordEvaluation({ category: category === "all" ? undefined : category, k });
      setRun(result);
      setNotice("评测完成。该任务仅使用本地 Keyword 检索逻辑，没有调用模型、Embedding 或 Reranker API。");
      const history = await getAdminEvaluationReports();
      setReports(history);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "评测执行失败。");
    } finally { setRunning(false); }
  };

  const openReport = async (id: string) => {
    setError("");
    try { setRun(await getAdminEvaluationReport(id)); setExpandedId(null); setNotice("已加载历史评测报告。"); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "报告加载失败。"); }
  };

  const downloadReport = () => {
    if (!run) return;
    const blob = new Blob([JSON.stringify(run, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url; anchor.download = "rag-evaluation-" + run.run_id + ".json"; anchor.click();
    URL.revokeObjectURL(url);
  };

  if (loading) return <div className="eval-loading"><LoaderCircle className="admin-spin" />正在加载评测集…</div>;

  return (
    <section className="eval-center">
      <div className="eval-intro">
        <div><p className="admin-eyebrow">RAG QUALITY ASSURANCE</p><h2>评测中心</h2><p>使用固定测试集验证检索质量，定位哪些问题没有召回预期证据。</p></div>
        <button type="button" className="admin-secondary-button" onClick={() => void load()}><RefreshCw size={15} />刷新</button>
      </div>
      {error && <div className="admin-alert"><AlertCircle size={16} />{error}</div>}
      {notice && <div className="eval-notice"><CheckCircle2 size={16} />{notice}</div>}

      <div className="eval-summary-grid">
        <article><span>当前评测集</span><strong>{dataset?.dataset_name || "—"}</strong><small>版本 {dataset?.version || "—"}</small></article>
        <article><span>测试问题</span><strong>{dataset?.dataset_size ?? 0}</strong><small>{Object.keys(dataset?.categories || {}).length} 个问题分类</small></article>
        <article><span>评测文档</span><strong>{dataset?.documents.length ?? 0}</strong><small>项目内置基准语料</small></article>
        <article><span>历史运行</span><strong>{reports.length}</strong><small>当前实例可读取的报告</small></article>
      </div>

      <div className="eval-run-panel">
        <div className="eval-panel-heading"><div><Activity size={18} /><h3>执行检索评测</h3></div><span className="eval-free-label"><ShieldCheck size={14} />完全离线 · 零 API 调用</span></div>
        <div className="eval-controls">
          <label>评测范围<select value={category} onChange={event => setCategory(event.target.value)}><option value="all">全部问题（{dataset?.dataset_size ?? 0}）</option>{Object.entries(dataset?.categories || {}).map(([key, count]) => <option value={key} key={key}>{categoryLabels[key] || key}（{count}）</option>)}</select></label>
          <label>召回数量 K<select value={k} onChange={event => setK(Number(event.target.value))}><option value={1}>Top 1</option><option value={3}>Top 3</option><option value={5}>Top 5</option><option value={10}>Top 10</option></select></label>
          <button type="button" className="admin-primary-button eval-run-button" onClick={execute} disabled={running || !dataset}><Play size={16} />{running ? "正在评测…" : "开始 Keyword 评测"}</button>
        </div>
        <p className="eval-run-footnote">本阶段仅运行项目现有 Keyword 算法与生产同款分块逻辑。Vector / Hybrid、真实答案生成和 LLM Judge 尚未启用。</p>
      </div>

      {run && <div className="eval-results">
        <div className="eval-results-heading"><div><p className="admin-eyebrow">EVALUATION REPORT</p><h3>评测结果</h3><small>{timestamp(run.created_at)} · {run.details.length} 道题 · Top {run.k}</small></div><button type="button" className="admin-secondary-button" onClick={downloadReport}><Download size={15} />导出 JSON</button></div>
        <div className="eval-metrics-grid">
          {["recall@1", "recall@3", "recall@5", "mrr", "evidence_recall@5", "evidence_complete@5"].map(key => <MetricCard key={key} label={metricLabels[key]} value={run.metrics[key]} />)}
        </div>
        <div className="eval-category-table-wrap"><h4>分类表现</h4><table className="eval-table"><thead><tr><th>问题分类</th><th>数量</th><th>Recall@5</th><th>Evidence Complete@5</th><th>MRR</th></tr></thead><tbody>{Object.entries(run.category_metrics).map(([name, metrics]) => <tr key={name}><td>{categoryLabels[name] || name}</td><td>{metrics.query_count}</td><td>{percent(metrics["recall@5"])}</td><td>{percent(metrics["evidence_complete@5"])}</td><td>{percent(metrics.mrr)}</td></tr>)}</tbody></table></div>
        <div className="eval-question-results"><h4>逐题诊断</h4>{run.details.map(item => <article className="eval-question-card" key={item.id}>
          <button type="button" className="eval-question-toggle" onClick={() => setExpandedId(expandedId === item.id ? null : item.id)}>
            <span><strong>{item.id}</strong><small>{categoryLabels[item.category] || item.category} · {item.query}</small></span>
            <span className={item.answerable && item.missing_evidence.length ? "eval-result-fail" : "eval-result-pass"}>{item.answerable ? (item.missing_evidence.length ? "证据缺失" : "证据已召回") : "无答案题"}{expandedId === item.id ? <ChevronUp size={15}/> : <ChevronDown size={15}/>}</span>
          </button>
          {expandedId === item.id && <div className="eval-question-detail">
            <p><strong>预期证据未召回：</strong>{item.missing_evidence.length ? item.missing_evidence.join("；") : "无"}</p>
            {item.retrieved.length ? item.retrieved.map((source, index) => <div className="eval-source" key={source.filename + source.chunk_index}><div><strong>#{index + 1} {source.filename} · Chunk {source.chunk_index}</strong><span>得分 {source.score.toFixed(3)}</span></div><p>{source.content}</p></div>) : <p>没有召回任何候选片段。</p>}
          </div>}
        </article>)}</div>
      </div>}

      <div className="eval-dataset-panel">
        <div className="eval-panel-heading"><div><FileText size={18}/><h3>评测集浏览</h3></div><span>{visibleQuestions.length} / {dataset?.dataset_size ?? 0} 道题</span></div>
        <label className="eval-filter-label">按分类筛选<select value={category} onChange={event => setCategory(event.target.value)}><option value="all">全部分类</option>{Object.entries(dataset?.categories || {}).map(([key, count]) => <option value={key} key={key}>{categoryLabels[key] || key}（{count}）</option>)}</select></label>
        <div className="eval-question-list">{visibleQuestions.map(item => <article key={item.id}><div><strong>{item.id}</strong><span>{categoryLabels[item.category] || item.category}</span><em className={item.answerable ? "answerable" : "unanswerable"}>{item.answerable ? "可回答" : "无答案"}</em></div><p>{item.query}</p><small>预期证据 {item.required_evidence.length} 项 · 来源文档 {item.expected_source_documents.length} 份</small></article>)}</div>
      </div>

      <div className="eval-history-panel"><div className="eval-panel-heading"><div><Clock3 size={18}/><h3>历史评测</h3></div><span>{reports.length} 条</span></div>
        {reports.length ? reports.map(item => <button type="button" className="eval-history-row" key={item.run_id} onClick={() => void openReport(item.run_id)}><span><strong>{timestamp(item.created_at)}</strong><small>{item.mode.toUpperCase()} · {item.query_count} 道题 · {item.run_id.slice(0, 8)}</small></span><span>Recall@5 {percent(item.metrics["recall@5"])} <ChevronDown size={14}/></span></button>) : <p className="eval-empty">尚无评测记录，执行一次评测后将在这里展示。</p>}
      </div>
      <p className="eval-storage-note">注意：Render Free 的本地文件系统是临时存储，历史报告可能在实例重启或重新部署后丢失。重要报告请使用“导出 JSON”保存到本地。</p>
    </section>
  );
}
