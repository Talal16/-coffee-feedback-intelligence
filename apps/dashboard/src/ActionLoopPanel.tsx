import { useEffect, useState } from "react";
import { CheckCircle2, ClipboardList, Clock3, GitBranch, Inbox } from "lucide-react";
import { tr, type Lang } from "./i18n";

type EvidenceLink = { competitor: string; url: string | null; item_id: string };
export type ImprovementIssue = {
  id: string; title: string; status: string; approval_status?: string; priority: string;
  owner: string | null; description?: string; evidence_ids?: string[]; evidence_links?: EvidenceLink[] | null;
  metric_name?: string | null; baseline_value?: number | null; outcome_value?: number | null;
  outcome_note?: string; outcome_recorded_at?: string | null;
};
type Branch = { id: string; name: string; active: boolean };
type Task = { id: string; issue_id: string; branch_id: string; assigned_role: string; title: string; status: string; note: string };
type Props = {
  api: string; lang: Lang; request: (url: string, init?: RequestInit) => Promise<Response>;
  role: string; branches: Branch[]; issues: ImprovementIssue[]; revision?: string;
  reloadWorkspace: () => Promise<void>;
  openEvidence: (id: string) => void;
  focusIssue?: string;
  completedFirst?: boolean;
};

const lanes = [
  ["proposed", "Owner approval", Inbox],
  ["dispatch", "Ready to assign", GitBranch],
  ["todo", "To do", ClipboardList],
  ["done", "Awaiting verification", Clock3],
  ["verified", "Verified", CheckCircle2],
] as const;
type Stage = (typeof lanes)[number][0];
const stageInstructions: Record<Stage, string> = {
  proposed: "Review the evidence and decide whether to approve the proposed change.",
  dispatch: "Choose the branch and team responsible for carrying out the change.",
  todo: "Carry out the planned change and record what was done.",
  done: "Review the work before confirming that it was completed.",
  verified: "Check later customer feedback to see whether quality changed.",
};
const executionRoles = { branch_manager: "Branch manager", staff: "Staff" };
type ExecutionRole = keyof typeof executionRoles;

export function ActionLoopPanel({ api, lang, request, role, branches, issues, revision, reloadWorkspace, openEvidence, focusIssue, completedFirst }: Props) {
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [chosenStage, setChosenStage] = useState<Stage | null>(null);
  const [branchFilter, setBranchFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [loadFailed, setLoadFailed] = useState(false);
  const isAdmin = role === "owner" || role === "admin";
  const canWork = isAdmin || role === "analyst";

  useEffect(() => {
    const controller = new AbortController();
    async function fetchTasks() {
      try {
        const response = await request(api + "/action-tasks", { signal: controller.signal });
        if (!response.ok) throw new Error();
        const rows: Task[] = await response.json();
        if (!controller.signal.aborted) {
          setTasks(rows);
          setLoadFailed(false);
        }
      } catch {
        if (!controller.signal.aborted) setLoadFailed(true);
      }
    }
    void fetchTasks();
    return () => controller.abort();
  }, [api, revision]);

  async function move(path: string, body: object, onSuccess?: (result: unknown) => void) {
    setBusy(true);
    setMessage("");
    try {
      const response = await request(api + path, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      if (!response.ok) throw new Error();
      const result = await response.json();
      onSuccess?.(result);
      setMessage(tr(lang, "Board updated."));
      await reloadWorkspace();
    } catch {
      setMessage(tr(lang, "Could not update the board. Refresh and try again."));
    } finally {
      setBusy(false);
    }
  }

  const issueById = new Map(issues.map(issue => [issue.id, issue]));
  const issuedTasks = new Set(tasks?.map(task => task.issue_id));
  const archived = issues.filter(issue => issue.approval_status === "rejected" || ["resolved", "closed"].includes(issue.status));
  const archivedIds = new Set(archived.map(issue => issue.id));

  const focusedIssue = focusIssue ? issueById.get(focusIssue) : undefined;
  const focusedTask = tasks?.find(task => task.issue_id === focusIssue);
  const initialStage: Stage = completedFirst ? "verified" : focusedIssue
    ? focusedIssue.approval_status === "proposed" ? "proposed" : (focusedTask?.status as Stage ?? "dispatch")
    : issues.some(issue => issue.approval_status === "proposed" && !archivedIds.has(issue.id)) ? "proposed" : "todo";
  const stage = chosenStage ?? initialStage;

  function dispatchForm(issue: ImprovementIssue) {
    return <form className="work-controls" onSubmit={event => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          if (tasks?.some(task => task.issue_id === issue.id && task.branch_id === form.get("branch")
            && task.assigned_role === form.get("role"))) {
            setMessage(tr(lang, "This branch already has a task for that role."));
            return;
          }
          void move("/issues/" + encodeURIComponent(issue.id) + "/tasks",
            { branch_ids: [form.get("branch")], roles: [form.get("role")] },
            result => {
              setTasks(previous => [...(previous ?? []), ...(result as { tasks: Task[] }).tasks]);
              setChosenStage("todo");
            });
        }}>
          <select name="branch" required aria-label={tr(lang, "Branch")}>
            <option value="">{tr(lang, "Choose a branch")}</option>
            {branches.filter(branch => branch.active).map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
          </select>
          <select name="role" aria-label={tr(lang, "Execution role")}>
            {Object.entries(executionRoles).map(([key, label]) => <option key={key} value={key}>{tr(lang, label)}</option>)}
          </select>
          <button className="refresh" disabled={busy}>{tr(lang, "Create tasks")}</button>
        </form>;
  }

  function issueCard(issue: ImprovementIssue, proposed: boolean) {
    return <details className="work-card" key={issue.id} open={focusIssue === issue.id || undefined}>
      <summary>
        <strong dir="auto">{issue.title}</strong>
        <span>{tr(lang, proposed ? "Business owner" : "Workspace admin")} · {tr(lang, proposed ? "Review the proposal" : "Assign the work")}</span>
      </summary>
      <div className="work-card-body">
        {issue.owner && <small>{tr(lang, "Action owner")}: <bdi>{issue.owner}</bdi></small>}
        <div><b>{tr(lang, "Proposed change")}</b><p dir="auto">{issue.description || tr(lang, "The fix is still to be documented.")}</p></div>
        {!!issue.evidence_ids?.length && <details className="work-evidence"><summary>{tr(lang, "Evidence IDs")} · {issue.evidence_ids.length}</summary>
          <ul>{issue.evidence_ids.map(id => <li key={id}><button className="workspace-link" onClick={() => openEvidence(id)}><code>{id}</code></button></li>)}</ul>
        </details>}
        {!!issue.evidence_links?.length && <div><b>{tr(lang, "Public opinion about competitors")}</b>
          <ul>{issue.evidence_links.slice(0, 5).map(link => <li key={link.item_id}>
            {link.url && /^https?:\/\//i.test(link.url) ? <a href={link.url} target="_blank" rel="noopener noreferrer">{link.competitor}</a> : link.competitor}
          </li>)}</ul>
        </div>}
        {proposed && role === "owner" && <div className="work-controls">
          {[true, false].map(approve => <button className={approve ? "refresh" : "text-button"} key={String(approve)} disabled={busy}
            onClick={() => move("/issues/" + encodeURIComponent(issue.id) + "/approval", { approve }, () => setChosenStage(approve ? "dispatch" : "proposed"))}>
            {tr(lang, approve ? "Approve" : "Reject")}
          </button>)}
        </div>}
        {!proposed && isAdmin && dispatchForm(issue)}
      </div>
    </details>;
  }

  function taskCard(task: Task) {
    const issue = issueById.get(task.issue_id);
    const branchName = branches.find(branch => branch.id === task.branch_id)?.name ?? task.branch_id;
    const executionRole = tr(lang, executionRoles[task.assigned_role as ExecutionRole] ?? task.assigned_role);
    function transition(step: "done" | "verify", body: object) {
      void move("/action-tasks/" + encodeURIComponent(task.id) + "/" + step, body,
        result => {
          setTasks(previous => (previous ?? []).map(row => row.id === task.id ? result as Task : row));
          setChosenStage(step === "done" ? "done" : "verified");
        });
    }
    return <details key={task.id} className="work-card" open={focusIssue === task.issue_id || undefined}>
      <summary>
        <strong dir="auto">{task.title}</strong>
        <span><bdi>{branchName}</bdi> · {executionRole}</span>
        <small>{tr(lang, "Next")}: {tr(lang, task.status === "todo" ? "Carry out the change" : task.status === "done" ? "Workspace admin reviews the work" : "Check customer feedback after the change")}</small>
      </summary>
      <div className="work-card-body">
        {issue?.owner && <small>{tr(lang, "Action owner")}: <bdi>{issue.owner}</bdi></small>}
        {!!issue?.evidence_ids?.length && <details className="work-evidence"><summary>{tr(lang, "Evidence IDs")} · {issue.evidence_ids.length}</summary>
          <ul>{issue.evidence_ids.map(id => <li key={id}><button className="workspace-link" onClick={() => openEvidence(id)}><code>{id}</code></button></li>)}</ul>
        </details>}
        <div><b>{tr(lang, "Work to do")}</b><p dir="auto">{issue?.description || tr(lang, "The fix is still to be documented.")}</p></div>
        {task.note && <div><b>{tr(lang, "Work recorded")}</b><p dir="auto">{task.note}</p></div>}
        {task.status === "todo" && canWork && <form className="work-controls" onSubmit={event => {
          event.preventDefault();
          transition("done", { note: new FormData(event.currentTarget).get("note") });
        }}>
          <input name="note" maxLength={1000} aria-label={tr(lang, "What was done (optional)")} placeholder={tr(lang, "What was done (optional)")} />
          <button className="refresh" disabled={busy}>{tr(lang, "Mark done")}</button>
        </form>}
        {task.status === "done" && isAdmin && <button className="refresh" disabled={busy} onClick={() => transition("verify", {})}>{tr(lang, "Verify")}</button>}
        {task.status !== "todo" && <Measurement api={api} lang={lang} request={request} task={task} />}
      </div>
    </details>;
  }

  const cardsFor = (value: Stage) => value === "proposed" || value === "dispatch"
    ? issues.filter(issue => !branchFilter && !archivedIds.has(issue.id) &&
      (value === "proposed" ? issue.approval_status === "proposed" :
        (issue.approval_status ?? "approved") === "approved" && !issuedTasks.has(issue.id)))
      .map(issue => issueCard(issue, value === "proposed"))
    : (tasks ?? []).filter(task => task.status === value && (!branchFilter || branchFilter === task.branch_id)).map(taskCard);
  const sections = lanes.map(([value, label, Icon]) => ({ value, label, Icon, cards: cardsFor(value) }));
  const current = sections.find(section => section.value === stage) ?? sections[0];

  const scopedTasks=(tasks??[]).filter(task=>!branchFilter||task.branch_id===branchFilter)
  return <section className="work-board" aria-label={tr(lang, "Action board")}>
    <div className="work-toolbar">
      <div><h2>{tr(lang, "Follow the work")}</h2><p>{tr(lang, "Choose a stage to see what needs to happen there.")}</p></div>
      <label>{tr(lang, "Branch")} <select value={branchFilter} onChange={event => {
        setBranchFilter(event.target.value);
        if (event.target.value && ["proposed", "dispatch"].includes(current.value)) setChosenStage("todo");
      }}>
        <option value="">{tr(lang, "All branches")}</option>
        {branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
      </select></label>
    </div>
    {tasks&&!loadFailed&&<div className="team-progress">
      {(["todo","done","verified"] as const).map((status,index)=><button key={status}
        aria-pressed={current.value===status} onClick={()=>setChosenStage(status)}>
        <strong>{scopedTasks.filter(t=>t.status===status).length}</strong>
        <span>{(lang==="ar"?["بانتظار التنفيذ","بانتظار المراجعة","تم التحقق من التنفيذ"]:["To do","Awaiting review","Execution verified"])[index]}</span>
      </button>)}
    </div>}
    {message && <p role="status">{message}</p>}
    {loadFailed ? <p role="alert">{tr(lang, "Could not load actions")}</p> : tasks === null ? <p role="status">{tr(lang, "Loading board…")}</p> :
      <div className="stage-layout">
        <label className="stage-picker">{tr(lang, "Current stage")}
          <select aria-label={tr(lang, "Current stage")} value={current.value} onChange={event => {
            const value = event.target.value as Stage;
            if (value === "proposed" || value === "dispatch") setBranchFilter("");
            setChosenStage(value);
          }}>
            {sections.map(item => <option value={item.value} key={item.value}>{tr(lang, item.label)} ({item.cards.length})</option>)}
          </select>
        </label>
        <nav className="stage-steps" aria-label={tr(lang, "Current stage")}>
          {sections.map(({ value, label, Icon, cards }) => <button key={value} aria-pressed={current.value === value}
            onClick={() => {
              if (value === "proposed" || value === "dispatch") setBranchFilter("");
              setChosenStage(value);
            }}><Icon size={17}/><span>{tr(lang, label)}</span><b>{cards.length}</b></button>)}
        </nav>
        <section className="work-lane" data-stage={current.value} key={current.value}>
          <h3>{tr(lang, current.label)} <span>{current.cards.length}</span></h3>
          <p>{tr(lang, stageInstructions[current.value])}</p>
          {current.cards.length ? current.cards : <p>{tr(lang, "No work at this stage yet")}</p>}
        </section>
      </div>}
    {isAdmin && tasks !== null && issues.some(issue => issuedTasks.has(issue.id) && !archivedIds.has(issue.id)) &&
      <details className="work-archive"><summary>{tr(lang, "Assign another branch task")}</summary>
        {issues.filter(issue => issuedTasks.has(issue.id) && !archivedIds.has(issue.id) && issue.approval_status === "approved").map(issue =>
          <details key={issue.id}><summary>{issue.title}</summary>{dispatchForm(issue)}</details>)}
      </details>}
    {archived.length > 0 && <details className="work-archive"><summary>{tr(lang, "Closed and rejected actions")} · {archived.length}</summary>
      <ul>{archived.map(issue => <li key={issue.id}><bdi>{issue.title}</bdi> · {tr(lang, issue.approval_status === "rejected" ? "Rejected" : issue.status)}</li>)}</ul>
    </details>}
  </section>;
}

type MeasurementResult = {
  source_comparison?: { reason: string; fixed_mix_delta: number | null };
  status: string;
  before?: { count: number; rated_count?: number; avg_rating: number | null };
  after?: { count: number; rated_count?: number; avg_rating: number | null };
};

function Measurement({ api, lang, request, task }: Pick<Props, "api" | "lang" | "request"> & { task: Task }) {
  const [result, setResult] = useState<MeasurementResult | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "error">("idle");
  async function load() {
    setState("loading");
    try {
      const query = new URLSearchParams({ branch_id: task.branch_id, window_days: "14" });
      const response = await request(api + "/issues/" + encodeURIComponent(task.issue_id) + "/measurement?" + query);
      if (!response.ok) throw new Error();
      setResult(await response.json());
      setState("idle");
    } catch {
      setState("error");
    }
  }
  const labels: Record<string, string> = { improved: "Branch rating rose", worse: "Branch rating fell", no_change: "No clear rating change",
    review_source_mix: "Check rating sources before deciding",
    insufficient_data: "Need at least 10 ratings in each period", not_started: "Not started" };
  return <div>
    <button className="text-button" disabled={state === "loading"} onClick={load}>{tr(lang, "Check outcomes")}</button>
    {state === "error" && <small role="alert">{tr(lang, "Could not load outcomes")}</small>}
    {result && <small>{tr(lang, labels[result.status] || result.status)}
      {result.before && result.after && <>
        {" · "}{tr(lang, "Ratings / all validated branch feedback (average)")}
        {" · "}{tr(lang, "14 days before")} <bdi>{result.before.rated_count ?? "?"}/{result.before.count} ({result.before.avg_rating ?? "–"})</bdi>
        {" · "}{tr(lang, "14 days after")} <bdi>{result.after.rated_count ?? "?"}/{result.after.count} ({result.after.avg_rating ?? "–"})</bdi>
      </>}
      {result.source_comparison?.reason === "different_sources" &&
        <>{" · "}{tr(lang, "A rating source appeared or disappeared. Compare the same channels.")}</>}
      {result.source_comparison?.reason === "sparse_source" &&
        <>{" · "}{tr(lang, "Collect 10 ratings per source in each period.")}</>}
      {result.source_comparison?.fixed_mix_delta != null &&
        <>{" · "}{tr(lang, "Rating change at the original channel mix")} <bdi>{result.source_comparison.fixed_mix_delta}</bdi></>}
      {" · "}{tr(lang, "Correlation, not proven cause.")}</small>}
  </div>;
}
