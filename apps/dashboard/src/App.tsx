import { useEffect, useState } from "react";
import { Activity, AlertCircle, ArrowUpRight, CheckCircle2, Coffee, Database, MessageSquare, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";

type Feedback = { id: string; source: string; rating: number | null; text: string; branch_id: string | null; occurred_at: string; quality_status: string };
type Insight = { records_covered?: number; summary?: string; rating_distribution?: Record<string, number>; frequent_terms?: {term:string;count:number}[]; limitations?: string[] };
const API = import.meta.env.VITE_CFI_API_URL || "http://localhost:8000/api/v1";

export default function App() {
  const [apiKey, setApiKey] = useState("");
  const [feedback, setFeedback] = useState<Feedback[]>([]);
  const [insight, setInsight] = useState<Insight | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState("overview");
  const [assistantQuestion, setAssistantQuestion] = useState("");
  const [assistantAnswer, setAssistantAnswer] = useState("");
  const [assistantEvidence, setAssistantEvidence] = useState<string[]>([]);
  const [confirmExternal, setConfirmExternal] = useState(false);
  const [assistantLoading, setAssistantLoading] = useState(false);
  async function askAssistant() {
    if (!apiKey.trim() || !assistantQuestion.trim() || !confirmExternal) return;
    setAssistantLoading(true); setAssistantAnswer(""); setError("");
    try {
      const response = await fetch(`${API}/assistant/ask`, { method: "POST",
        headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
        body: JSON.stringify({ question: assistantQuestion, confirm_external_processing: true }) });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Assistant request failed.");
      setAssistantAnswer(payload.answer); setAssistantEvidence([...(payload.evidence_feedback_ids || []), ...(payload.evidence_issue_ids || [])]);
    } catch (e) { setError(e instanceof Error ? e.message : "Assistant request failed."); }
    finally { setAssistantLoading(false); }
  }
  async function load() {
    if (!apiKey.trim()) { setError("Add your tenant API key to connect this dashboard."); return; }
    setLoading(true); setError("");
    try {
      const headers = { Authorization: `Bearer ${apiKey}` };
      const [f, i] = await Promise.all([
        fetch(`${API}/feedback?limit=50`, {headers}),
        fetch(`${API}/insights/latest`, {headers})
      ]);
      if (!f.ok || !i.ok) throw new Error("API connection failed. Check the API URL and tenant key.");
      setFeedback(await f.json());
      const payload = await i.json(); setInsight(payload.analysis);
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to load tenant data."); }
    finally { setLoading(false); }
  }
  useEffect(() => { if (apiKey) void load(); }, []);
  const avg = feedback.filter(x => x.rating !== null);
  const mean = avg.length ? (avg.reduce((n,x)=>n+(x.rating || 0),0)/avg.length).toFixed(1) : "—";
  return <div className="shell">
    <aside className="sidebar"><div className="brand"><span className="brand-mark"><Coffee size={21}/></span><div><b>coffee intelligence</b><small>FEEDBACK PLATFORM</small></div></div>
      <div className="workspace"><span className="dot"/> Workspace <span className="muted">DEVELOPMENT</span></div>
      <nav>{[["overview","Overview",Activity],["feedback","Feedback",MessageSquare],["insights","Intelligence",Sparkles],["actions","Actions",CheckCircle2],["sources","Data sources",Database],["assistant","Ask CFI",Sparkles]].map(([id,label,Icon]:any)=><button key={id} className={tab===id?"active":""} onClick={()=>setTab(id)}><Icon size={17}/>{label}</button>)}</nav>
      <div className="sidebar-bottom"><ShieldCheck size={16}/> Tenant-scoped workspace</div>
    </aside>
    <main><header><div><span className="eyebrow">FEEDBACK INTELLIGENCE / WORKSPACE</span><h1>{tab==="overview"?"Good morning.":tab==="feedback"?"Customer feedback":tab==="insights"?"Business intelligence":tab==="actions"?"Improvement actions":tab==="assistant"?"Ask your business data":"Connected sources"}</h1><p>Turn customer signals into measurable improvements.</p></div><button className="refresh" onClick={load} disabled={loading}><RefreshCw size={16} className={loading?"spin":""}/> Refresh</button></header>
      <section className="connect"><div><b>Connect your CFI workspace</b><p>Enter the tenant API key configured by your administrator. It stays in this browser session only.</p></div><div className="key-form"><input type="password" value={apiKey} onChange={e=>setApiKey(e.target.value)} placeholder="Tenant API key"/><button onClick={load} disabled={loading}>Connect</button></div></section>
      {error && <div className="error"><AlertCircle size={17}/>{error}</div>}
      {tab !== "assistant" && <><section className="metrics"><article><span>Feedback records</span><strong>{feedback.length || "—"}</strong><small>Imported and available</small></article><article><span>Average rating</span><strong>{mean}{mean!=="—"&&<em>/5</em>}</strong><small>Based on rated feedback</small></article><article><span>Validated records</span><strong>{feedback.filter(x=>x.quality_status==="validated").length || "—"}</strong><small>Passed quality checks</small></article><article><span>Latest analysis</span><strong className="status">{insight?"Available":"Not run"}</strong><small>Analysis is a separate stage</small></article></section>
      <div className="content-grid"><section className="panel"><div className="panel-head"><div><span className="eyebrow">CUSTOMER VOICE</span><h2>Recent feedback</h2></div><button className="text-button" onClick={()=>setTab("feedback")}>View all <ArrowUpRight size={15}/></button></div>
        {feedback.length===0?<div className="empty"><MessageSquare size={25}/><b>No feedback imported yet</b><p>Connect an authorized source or submit feedback through the API. Real records will appear here; no demo data is generated.</p></div>:<div className="feedback-list">{feedback.slice(0,8).map(x=><div className="feedback-row" key={x.id}><div className="rating">{x.rating??"—"}</div><div className="feedback-body"><b>{x.text || "Rating submitted without a comment"}</b><small>{x.source} · {x.branch_id || "Branch not specified"} · {new Date(x.occurred_at).toLocaleString()}</small></div><span className={`pill ${x.quality_status}`}>{x.quality_status}</span></div>)}</div>}
      </section><section className="panel"><div className="panel-head"><div><span className="eyebrow">ANALYSIS</span><h2>What the data says</h2></div><Sparkles size={18}/></div>
        {!insight?<div className="empty compact"><Sparkles size={24}/><b>Analysis not available</b><p>Run quality validation first, then start an analysis job. Opening the dashboard will not repeatedly call an AI model.</p></div>:<><div className="insight-number">{insight.records_covered ?? 0}<small>validated records analyzed</small></div><p className="insight-summary">{insight.summary}</p>{insight.frequent_terms?.slice(0,6).map(t=><div className="term" key={t.term}><span>{t.term}</span><b>{t.count}</b></div>)}<small className="disclaimer">Frequent terms are not semantic themes or causal explanations.</small></>}
      </section></div>
      <footer>Powered by Coffee Feedback Intelligence <span>Initiated and led by Talal Ibrahim</span></footer>
    </main>
  </div>;
}