import { useEffect, useMemo, useState } from "react";
import { Activity, AlertCircle, ArrowDownRight, ArrowUpRight, CheckCircle2, Clock3, RefreshCw, Server, ThumbsDown, ThumbsUp, Zap } from "lucide-react";
import { getAdminDashboard } from "./adminApi";
import type { DashboardMetric } from "./adminApi";

type Period = 7 | 30 | 90;

const number = (value: number) => new Intl.NumberFormat("zh-CN").format(value);
const percent = (value: number) => `${(value * 100).toFixed(1)}%`;
const duration = (value: number | null) => value == null ? "—" : value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${Math.round(value)} ms`;

function MetricCard({ label, value, detail, icon: Icon, tone = "violet" }: {
  label: string; value: string; detail: string; icon: typeof Server; tone?: string;
}) {
  return <article className="admin-metric-card">
    <div className={`admin-metric-icon ${tone}`}><Icon size={18} /></div>
    <p>{label}</p><strong>{value}</strong><span>{detail}</span>
  </article>;
}

function TrendChart({ rows }: { rows: DashboardMetric["daily_trend"] }) {
  const width = 720, height = 220, left = 38, right = 14, top = 16, bottom = 34;
  const max = Math.max(1, ...rows.map(row => row.total));
  const points = rows.map((row, index) => {
    const x = rows.length <= 1 ? width / 2 : left + index * (width - left - right) / (rows.length - 1);
    const y = top + (height - top - bottom) * (1 - row.total / max);
    return { x, y, row };
  });
  const line = points.map(point => `${point.x},${point.y}`).join(" ");
  const area = points.length ? `${left},${height-bottom} ${line} ${points[points.length-1].x},${height-bottom}` : "";
  const labelIndexes = new Set([0, Math.floor((rows.length - 1) / 2), rows.length - 1]);
  return <div className="admin-chart-wrap">
    {rows.length === 0 ? <div className="admin-chart-empty">所选时间范围内暂无请求数据</div> : <svg className="admin-trend-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="每日请求量趋势图">
      {[0, .5, 1].map(ratio => {
        const y = top + (height - top - bottom) * ratio;
        return <g key={ratio}><line x1={left} x2={width-right} y1={y} y2={y} className="admin-chart-grid" /><text x={left-9} y={y+4} textAnchor="end" className="admin-chart-axis">{Math.round(max * (1-ratio))}</text></g>;
      })}
      <polygon points={area} className="admin-chart-area" />
      <polyline points={line} className="admin-chart-line" />
      {points.map((point, index) => <g key={point.row.day}>
        <circle cx={point.x} cy={point.y} r="3.5" className="admin-chart-dot"><title>{point.row.day}: {point.row.total} 次请求</title></circle>
        {labelIndexes.has(index) && <text x={point.x} y={height-10} textAnchor="middle" className="admin-chart-axis">{point.row.day.slice(5)}</text>}
      </g>)}
    </svg>}
    <div className="admin-chart-legend"><span><i />请求总量</span><span className="admin-chart-note">按服务端记录日期统计</span></div>
  </div>;
}

function StatusBreakdown({ data }: { data: DashboardMetric["status_breakdown"] }) {
  const labels: Record<string, string> = { success: "成功", error: "错误", no_answer: "无答案", cancelled: "已取消" };
  const colors: Record<string, string> = { success: "success", error: "error", no_answer: "no-answer", cancelled: "cancelled" };
  const total = data.reduce((sum, item) => sum + item.count, 0);
  return <div className="admin-breakdown">
    <div className="admin-stack-bar">{data.map(item => <span key={item.status} className={colors[item.status] || "other"} style={{ width: `${total ? item.count / total * 100 : 0}%` }} />)}</div>
    {data.length === 0 ? <p className="admin-empty-inline">暂无状态数据</p> : data.map(item => <div className="admin-breakdown-row" key={item.status}>
      <span><i className={colors[item.status] || "other"} />{labels[item.status] || item.status}</span><strong>{number(item.count)}</strong><small>{percent(total ? item.count / total : 0)}</small>
    </div>)}
  </div>;
}

function FeedbackBreakdown({ data }: { data: DashboardMetric["feedback_breakdown"] }) {
  const positive = data.filter(item => ["positive", "good", "helpful", "correct", "thumbs_up"].includes(item.rating)).reduce((sum, item) => sum + item.count, 0);
  const negative = data.filter(item => ["negative", "bad", "unhelpful", "incorrect", "retrieval_issue", "citation_issue", "thumbs_down"].includes(item.rating)).reduce((sum, item) => sum + item.count, 0);
  const other = data.reduce((sum, item) => sum + item.count, 0) - positive - negative;
  return <div className="admin-feedback-grid">
    <div className="admin-feedback-item positive"><ThumbsUp size={18}/><span>正面反馈</span><strong>{number(positive)}</strong></div>
    <div className="admin-feedback-item negative"><ThumbsDown size={18}/><span>负面反馈</span><strong>{number(negative)}</strong></div>
    <p>反馈总数 {number(positive + negative + other)}{other ? ` · 其他 ${number(other)}` : ""}</p>
  </div>;
}

export default function Dashboard() {
  const [period, setPeriod] = useState<Period>(7);
  const [data, setData] = useState<DashboardMetric | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const load = async (days: Period, manual = false) => {
    if (manual) setRefreshing(true); else { setLoading(true); setData(null); }
    setError("");
    try {
      const result = await getAdminDashboard(days);
      setData(result);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "监控数据加载失败。");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => { void load(period); }, [period]);

  const feedbackCount = useMemo(() => data?.feedback_breakdown.reduce((sum, item) => sum + item.count, 0) ?? 0, [data]);
  const periodLabel = `近 ${period} 天`;

  return <section className="admin-dashboard">
    <div className="admin-dashboard-toolbar">
      <div><h2>运行概览</h2><p>查看知识库问答服务的请求、性能与用户反馈</p></div>
      <div className="admin-dashboard-actions">
        <div className="admin-period-switch" role="group" aria-label="统计时间范围">
          {([7, 30, 90] as Period[]).map(days => <button key={days} className={period === days ? "selected" : ""} onClick={() => setPeriod(days)}>{days} 天</button>)}
        </div>
        <button className="admin-refresh-button" onClick={() => void load(period, true)} disabled={loading || refreshing} aria-label="刷新监控数据"><RefreshCw size={15} className={refreshing ? "admin-spin" : ""}/><span>刷新</span></button>
      </div>
    </div>

    {error && <div className="admin-alert"><AlertCircle size={16}/>{error}<button onClick={() => void load(period, true)}>重试</button></div>}
    {loading ? <div className="admin-dashboard-loading"><span className="admin-spin"><RefreshCw size={19}/></span>正在加载监控数据…</div> : data && <>
      <div className="admin-metric-grid">
        <MetricCard label="请求总量" value={number(data.total_requests)} detail={periodLabel} icon={Server} tone="violet"/>
        <MetricCard label="成功率" value={percent(data.success_rate)} detail={`成功请求 ${number(data.status_breakdown.find(item => item.status === "success")?.count ?? 0)} 次`} icon={CheckCircle2} tone="green"/>
        <MetricCard label="错误率" value={percent(data.error_rate)} detail={`错误请求 ${number(data.status_breakdown.find(item => item.status === "error")?.count ?? 0)} 次`} icon={ArrowUpRight} tone="red"/>
        <MetricCard label="无答案率" value={percent(data.no_answer_rate)} detail={`无答案 ${number(data.status_breakdown.find(item => item.status === "no_answer")?.count ?? 0)} 次`} icon={ArrowDownRight} tone="amber"/>
      </div>

      <div className="admin-dashboard-grid">
        <article className="admin-panel admin-trend-panel">
          <div className="admin-panel-heading"><div><h3>请求趋势</h3><p>{periodLabel} · 每日请求量</p></div><span className="admin-panel-icon"><Zap size={17}/></span></div>
          <TrendChart rows={data.daily_trend}/>
        </article>
        <article className="admin-panel">
          <div className="admin-panel-heading"><div><h3>请求状态分布</h3><p>各类请求占比</p></div><span className="admin-panel-icon"><Activity size={17}/></span></div>
          <StatusBreakdown data={data.status_breakdown}/>
        </article>
      </div>

      <div className="admin-dashboard-grid admin-dashboard-grid-bottom">
        <article className="admin-panel">
          <div className="admin-panel-heading"><div><h3>平均响应耗时</h3><p>按请求链路阶段统计</p></div><span className="admin-panel-icon"><Clock3 size={17}/></span></div>
          <div className="admin-latency-list">
            <div><span>总耗时</span><strong>{duration(data.avg_total_ms)}</strong></div>
            <div><span>检索耗时</span><strong>{duration(data.avg_retrieval_ms)}</strong></div>
            <div><span>模型耗时</span><strong>{duration(data.avg_model_ms)}</strong></div>
          </div>
        </article>
        <article className="admin-panel">
          <div className="admin-panel-heading"><div><h3>用户反馈</h3><p>统计收到的答案反馈</p></div><span className="admin-panel-icon"><ThumbsUp size={17}/></span></div>
          <FeedbackBreakdown data={data.feedback_breakdown}/>
          {feedbackCount === 0 && <p className="admin-empty-inline">所选时间范围内暂无反馈</p>}
        </article>
      </div>
      <p className="admin-data-footnote">统计周期：{periodLabel}。数据来自已记录的问答 Trace；无数据时指标显示为 0 或 —。</p>
    </>}
  </section>;
}

function ActivityIcon() {
  return <ArrowUpRight size={17}/>;
}
