import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, CheckCircle2, ChevronRight, ClipboardList, Lightbulb, MessageSquare, Search, TrendingUp } from "lucide-react";
import { tr, type Lang } from "./i18n";
import type { ImprovementIssue } from "./ActionLoopPanel";

export type Feedback = {
  id: string; source: string; rating: number | null; text: string | null;
  branch_id: string | null; occurred_at: string; quality_status: string;
};
type Branch = { id: string; name: string };
export type DashboardSummary = {
  window_days: number; generated_at: string;
  metrics: {
    feedback_total: number; validated_total: number; pending_total: number; quarantined_total: number;
    average_rating: number | null; rated_count: number; window_feedback: number;
    open_issues: number; overdue_issues: number;
  };
  trend: { date: string; count: number; average_rating: number | null }[];
  branches: { branch_id: string | null; branch_name: string; feedback_count: number; average_rating: number | null }[];
  recurring_terms: { term: string; count: number }[];
  recent_feedback: Feedback[];
  tasks_by_status?: Record<string, number>;
};
type Navigate = (page: string) => void;
const number = (lang: Lang, value: number) => new Intl.NumberFormat(lang, { maximumFractionDigits: 1 }).format(value);
const day = (lang: Lang, value: string) => new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value));
const branchName = (branches: Branch[], id: string | null, lang: Lang) =>
  branches.find(branch => branch.id === id)?.name ?? tr(lang, "Branch not specified");

const chapters = [
  ["feedback", "Feedback", "Hear the customer", MessageSquare],
  ["intelligence", "Intelligence", "Find the problem", Lightbulb],
  ["action", "Action", "Make the change", ClipboardList],
  ["improvement", "Improvement", "Measure the result", TrendingUp],
] as const;

export function WorkspaceOverview({ lang, summary, issues, branches, navigate, openEvidence, openIssue, canReviewResearch, setPeriod, loading }: {
  lang: Lang; summary: DashboardSummary; issues: ImprovementIssue[]; branches: Branch[];
  navigate: Navigate; openEvidence: (id: string) => void; openIssue: (id: string) => void;
  canReviewResearch: boolean; setPeriod: (days: number) => void; loading: boolean;
}) {
  const [chapter, setChapter] = useState<(typeof chapters)[number][0]>("intelligence");
  const { metrics, trend } = summary;
  const active = issues.filter(issue => !["resolved", "closed"].includes(issue.status) && issue.approval_status !== "rejected");
  const approvals = active.filter(issue => issue.approval_status === "proposed");
  const focusIssue = approvals[0] ?? active[0];
  const measured = issues.filter(issue => issue.outcome_value != null && issue.outcome_recorded_at);
  const peak = Math.max(1, ...trend.map(point => point.count));
  const stages = summary.tasks_by_status ?? {};
  const stepNumber = new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en");

  return <div className="quality-story" data-chapter={chapter}>
    <div className="journey-intro">
      <div><p>{tr(lang, "Feedback Intelligence for Every Business.")}</p>
        <h2>{tr(lang, "Make the business better, one problem at a time.")}</h2></div>
      {canReviewResearch && <button className="workspace-link" onClick={() => navigate("research")}>{tr(lang, "Business and competitor research")} <ArrowUpRight size={16}/></button>}
    </div>
    <nav aria-label={tr(lang, "Quality journey")}>
      <ol className="journey-steps">
        {chapters.map(([id, label, prompt, Icon], index) => <li className="journey-step" data-phase={id} key={id}>
          <button type="button" aria-label={tr(lang, label)} aria-describedby={id + "-journey-prompt"}
            aria-pressed={chapter === id} onClick={() => setChapter(id)}>
            <span className="journey-visual" aria-hidden="true">
              <Icon size={25} strokeWidth={1.8}/>
              <span className="journey-step-number">{stepNumber.format(index + 1)}</span>
            </span>
            <span className="journey-step-title">{tr(lang, label)}</span>
            <span className="journey-step-prompt" id={id + "-journey-prompt"}>{tr(lang, prompt)}</span>
          </button>
          {index < chapters.length - 1 && <ChevronRight className="journey-connector" size={15} aria-hidden="true" />}
        </li>)}
      </ol>
    </nav>
    {chapter === "intelligence" && <section className="surface journey-chapter">
      <h2>{tr(lang, "What needs fixing?")}</h2>
      {focusIssue ? <div className="journey-case">
        <div className="journey-problem">
          <span className="story-label">{tr(lang, "Problem to address")}</span>
          <h3 dir="auto">{focusIssue.title}</h3>
          <p>{tr(lang, focusIssue.approval_status === "proposed" ? "Waiting for owner approval" : "Approved")}</p>
        </div>
        <div className="journey-reason">
          <h3>{tr(lang, "Proposed change")}</h3>
          <p dir="auto">{focusIssue.description || tr(lang, "The fix is still to be documented.")}</p>
          <div className="story-evidence">
            {focusIssue.evidence_ids?.length ? <button className="workspace-link" onClick={() => openEvidence(focusIssue.evidence_ids![0])}>{tr(lang, "Read the evidence")} <ArrowUpRight size={15}/></button> : <small>{tr(lang, "No feedback linked yet")}</small>}
          </div>
          <button className="refresh" onClick={() => openIssue(focusIssue.id)}>{tr(lang, focusIssue.approval_status === "proposed" ? "Review the proposal" : "See the next task")} <ArrowUpRight size={16}/></button>
        </div>
      </div> : <div className="journey-blank"><p>{tr(lang, "No problems have been recorded yet.")}</p>
        <button className="refresh" onClick={() => navigate("feedback")}>{tr(lang, "Read customer feedback")}</button>
      </div>}
      {active.length > 1 && <details className="journey-more"><summary>{tr(lang, "Other open problems")} · {number(lang, active.length - 1)}</summary>
        <ul>{active.filter(issue => issue.id !== focusIssue?.id).map(issue => <li key={issue.id}>
          <button className="workspace-link" onClick={() => openIssue(issue.id)}><bdi>{issue.title}</bdi><ArrowUpRight size={15}/></button>
        </li>)}</ul>
      </details>}
    </section>}

    {chapter === "feedback" && <section className="surface journey-chapter">
      <h2>{tr(lang, "What are customers saying?")}</h2>
      <p className="journey-context">{number(lang, metrics.validated_total)} {tr(lang, "validated feedback")} · {number(lang, metrics.pending_total)} {tr(lang, "pending quality review")}</p>
      {summary.recent_feedback.length ? <div className="voice-list journey-voices">{summary.recent_feedback.slice(0, 3).map(row =>
        <button key={row.id} onClick={() => openEvidence(row.id)}>
          <span className="voice-score">{row.rating ?? "—"}</span><span><strong dir="auto">{row.text || tr(lang, "Rating submitted without a comment")}</strong>
          <small>{branchName(branches, row.branch_id, lang)} · {row.source}</small></span><ArrowUpRight size={15}/>
        </button>)}</div> : <p className="work-empty">{tr(lang, "No feedback imported yet")}</p>}
      <button className="refresh" onClick={() => navigate("feedback")}>{tr(lang, "Open customer inbox")} <ArrowUpRight size={16}/></button>
      <details className="journey-more"><summary>{tr(lang, "See trends and branches")}</summary>
        <div className="surface-heading"><div><h3>{tr(lang, "Feedback trend")}</h3><p>{number(lang, metrics.window_feedback)} {tr(lang, "validated records in period")}</p></div>
          <label className="sr-only" htmlFor="report-period">{tr(lang, "Reporting period")}</label>
          <select id="report-period" value={summary.window_days} disabled={loading} onChange={event => setPeriod(Number(event.target.value))}>
            {[7, 30, 90].map(days => <option key={days} value={days}>{number(lang, days)} {tr(lang, "days")}</option>)}
          </select>
        </div>
        {metrics.window_feedback > 0 ? <>
          <div className="voice-plot" role="img" aria-label={trend.map(point => point.date + ": " + point.count).join(", ")}>
            {trend.map(point => <div key={point.date} title={day(lang, point.date) + ": " + number(lang, point.count)}>
              <i style={{ blockSize: (100 * point.count / peak) + "%" }} />
            </div>)}
          </div>
          <div className="plot-labels"><span>{day(lang, trend[0].date)}</span><span>{day(lang, trend[trend.length - 1].date)}</span></div>
        </> : <p className="work-empty">{tr(lang, "No validated feedback in this period")}</p>}
        <h3>{tr(lang, "Branch comparison")}</h3>
        <ul className="queue-list">{summary.branches.map(branch => <li key={branch.branch_id ?? ""}>
          <div><bdi>{branch.branch_id === null ? tr(lang, "Branch not specified") : branch.branch_name}</bdi>
          <small>{number(lang, branch.feedback_count)} {tr(lang, "validated feedback")}</small></div>
          <span className="voice-score">{branch.average_rating === null ? "—" : number(lang, branch.average_rating)}</span>
        </li>)}</ul>
      </details>
    </section>}

    {chapter === "action" && <section className="surface journey-chapter">
      <h2>{tr(lang, "Where is the work now?")}</h2>
      <dl className="journey-progress">
        {[[approvals.length, "Owner approval"], [stages.todo ?? 0, "To do"], [stages.done ?? 0, "Awaiting verification"]].map(([count, label]) =>
          <div key={label}><dt>{tr(lang, String(label))}</dt><dd>{number(lang, Number(count))}</dd></div>)}
      </dl>
      <button className="refresh" onClick={() => navigate("actions")}>{tr(lang, "Open improvement tracker")} <ArrowUpRight size={16}/></button>
    </section>}

    {chapter === "improvement" && <section className="surface journey-chapter">
      <h2>{tr(lang, "Did quality improve?")}</h2>
      <p className="journey-context">{number(lang, stages.verified ?? 0)} {tr(lang, "tasks verified")}</p>
      {measured.length ? <ul className="journey-outcomes">{measured.map(issue => <li key={issue.id}>
        <h3 dir="auto">{issue.title}</h3>
        <p><bdi>{issue.metric_name || tr(lang, "Recorded outcome")}</bdi> · {number(lang, issue.outcome_value!)}
          {issue.baseline_value != null && <> · {tr(lang, "Baseline")} {number(lang, issue.baseline_value)}</>}
        </p>
        {issue.outcome_note && <p dir="auto">{issue.outcome_note}</p>}
      </li>)}</ul> : <p>{tr(lang, "No improvement result has been recorded yet. Check the before and after feedback on completed work.")}</p>}
      <button className="refresh" onClick={() => navigate("completed")}>{tr(lang, "Review completed work")} <ArrowUpRight size={16}/></button>
    </section>}
  </div>;
}

const PAGE_SIZE = 20;
export function FeedbackInbox({ api, lang, branches, request, selectedId, setSelectedId, draft, revision }: {
  api: string; lang: Lang; branches: Branch[];
  request: (url: string, init?: RequestInit) => Promise<Response>;
  selectedId: string; setSelectedId: (id: string) => void; draft?: (feedback: Feedback) => void;
  revision: string;
}) {
  const [search, setSearch] = useState("");
  const [branch, setBranch] = useState("");
  const [quality, setQuality] = useState("");
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState<Feedback[] | null>(null);
  const [selected, setSelected] = useState<Feedback | null>(null);
  const [failed, setFailed] = useState(false);
  const [detailFailed, setDetailFailed] = useState(false);
  const detail = useRef<HTMLElement | null>(null);
  const focusDetail = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams({ limit: String(PAGE_SIZE + 1), offset: String(offset) });
    if (search.trim()) query.set("q", search.trim());
    if (branch) query.set("branch_id", branch);
    if (quality) query.set("quality_status", quality);
    const timer = window.setTimeout(async () => {
      try {
        const response = await request(api + "/feedback?" + query, { signal: controller.signal });
        if (!response.ok) throw new Error();
        const rows: Feedback[] = await response.json();
        if (!controller.signal.aborted) setResult(rows);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }, 200);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [api, search, branch, quality, offset, revision]);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    async function load() {
      try {
        const response = await request(api + "/feedback/" + encodeURIComponent(selectedId), { signal: controller.signal });
        if (!response.ok) throw new Error();
        const row: Feedback = await response.json();
        if (!controller.signal.aborted) setSelected(row);
      } catch {
        if (!controller.signal.aborted) setDetailFailed(true);
      }
    }
    void load();
    return () => controller.abort();
  }, [api, selectedId, revision]);

  useEffect(() => {
    if (focusDetail.current && selected?.id === selectedId) {
      detail.current?.focus();
      focusDetail.current = false;
    }
  }, [selected, selectedId]);

  function changeFilter(setter: (value: string) => void, value: string) {
    setResult(null); setFailed(false); setOffset(0); setter(value);
  }

  function goToPage(next: number) {
    setResult(null); setFailed(false); setOffset(next);
  }

  const record = selected?.id === selectedId ? selected : null;
  return <section className={"surface inbox" + (selectedId ? " inbox-show-detail" : "")}>
    <div className="inbox-tools">
      <label className="inbox-search"><Search size={17}/><input maxLength={100} value={search} aria-label={tr(lang, "Search feedback")} placeholder={tr(lang, "Search feedback")} onChange={event => changeFilter(setSearch, event.target.value)}/></label>
      <select aria-label={tr(lang, "Branch")} value={branch} onChange={event => changeFilter(setBranch, event.target.value)}>
        <option value="">{tr(lang, "All branches")}</option>
        {branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
      <select aria-label={tr(lang, "Quality status")} value={quality} onChange={event => changeFilter(setQuality, event.target.value)}>
        <option value="">{tr(lang, "All statuses")}</option>
        {["validated", "pending", "quarantined"].map(status => <option key={status} value={status}>{tr(lang, status)}</option>)}
      </select>
    </div>
    <div className="inbox-grid">
      <div className="inbox-results">
        {failed ? <p role="alert">{tr(lang, "Unable to load tenant data.")}</p> : result === null ? <p role="status">{tr(lang, "Loading feedback…")}</p> :
          result.length ? <div className="voice-list">{result.slice(0, PAGE_SIZE).map(row =>
            <button key={row.id} aria-pressed={selectedId === row.id} onClick={() => {
              setDetailFailed(false); focusDetail.current = true; setSelectedId(row.id);
              if (selectedId === row.id) detail.current?.focus();
            }}>
              <span className="voice-score">{row.rating ?? "—"}</span>
              <span><strong dir="auto">{row.text || tr(lang, "Rating submitted without a comment")}</strong><small>{branchName(branches, row.branch_id, lang)} · {row.source}</small></span>
              <span className={"pill " + row.quality_status}>{tr(lang, row.quality_status)}</span>
            </button>)}</div> : <p className="work-empty">{tr(lang, "No matching feedback")}</p>}
        <div className="inbox-pagination">
          <button className="workspace-link" disabled={!offset || result === null} onClick={() => goToPage(offset - PAGE_SIZE)}>{tr(lang, "Previous")}</button>
          <button className="workspace-link" disabled={!result || result.length <= PAGE_SIZE} onClick={() => goToPage(offset + PAGE_SIZE)}>{tr(lang, "Next")}</button>
        </div>
      </div>
      <article className="inbox-detail" tabIndex={-1} ref={detail}>
        {selectedId && <button className="workspace-link inbox-back" onClick={() => {setSelectedId("");setDetailFailed(false);}}>{tr(lang, "Back to feedback")}</button>}
        <h2>{tr(lang, "Feedback detail")}</h2>
        {detailFailed ? <p role="alert">{tr(lang, "Could not load the feedback record")}</p> : record ? <>
          <p dir="auto">{record.text || tr(lang, "Rating submitted without a comment")}</p>
          <dl><dt>{tr(lang, "Branch")}</dt><dd>{branchName(branches, record.branch_id, lang)}</dd>
            <dt>{tr(lang, "Source")}</dt><dd>{record.source}</dd>
            <dt>{tr(lang, "Date")}</dt><dd>{day(lang, record.occurred_at)}</dd>
            <dt>{tr(lang, "Quality status")}</dt><dd>{tr(lang, record.quality_status)}</dd>
            <dt>{tr(lang, "Evidence ID")}</dt><dd><code>{record.id}</code></dd>
          </dl>
          {draft && record.quality_status === "validated" && <button className="refresh" onClick={() => draft(record)}>{tr(lang, "Draft action")}</button>}
        </> : <p>{tr(lang, selectedId ? "Loading feedback…" : "Select feedback to read the full record.")}</p>}
      </article>
    </div>
  </section>;
}
