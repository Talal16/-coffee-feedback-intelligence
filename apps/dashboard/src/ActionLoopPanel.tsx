import { useEffect, useState } from "react";
import { tr, type Lang } from "./i18n";

// The action loop: approve an improvement action (owner), split it into branch and role tasks (admin),
// staff mark tasks done, an admin verifies, and the before and after feedback per branch is shown.
// Feedback text is never rendered here; only counts and averages.
type EvidenceLink = { competitor: string; url: string | null; item_id: string };
type Issue = { id: string; title: string; status: string; approval_status?: string; evidence_links?: EvidenceLink[] | null };
type Branch = { id: string; name: string; active: boolean };
type Task = { id: string; issue_id: string; branch_id: string; assigned_role: string; status: string; note: string };
type Measure = {
  status: string; delta_avg_rating?: number;
  before?: { count: number; avg_rating: number | null } | null;
  after?: { count: number; avg_rating: number | null } | null;
};

type Props = {
  api: string;
  lang: Lang;
  request: (url: string, init?: RequestInit) => Promise<Response>;
  role: string;
  branches: Branch[];
};

const ROLE_LABEL: Record<string, string> = { branch_manager: "Branch manager", staff: "Staff" };
const MEASURE_LABEL: Record<string, string> = {
  improved: "Improved", worse: "Got worse", no_change: "No change",
  insufficient_data: "Not enough feedback yet", not_started: "Not started",
};

export function ActionLoopPanel({ api, lang, request, role, branches }: Props) {
  const [issues, setIssues] = useState<Issue[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [measures, setMeasures] = useState<Record<string, Measure>>({});
  const [picked, setPicked] = useState<Record<string, string[]>>({});
  const [roles, setRoles] = useState<Record<string, string[]>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const isOwner = role === "owner";
  const isAdmin = role === "owner" || role === "admin";
  const canWork = role !== "viewer";

  async function load() {
    const [issueRes, taskRes] = await Promise.all([request(`${api}/issues`), request(`${api}/action-tasks`)]);
    if (issueRes.ok) setIssues(await issueRes.json());
    if (taskRes.ok) setTasks(await taskRes.json());
  }

  useEffect(() => { load().catch(() => setMessage(tr(lang, "Could not load actions"))); }, [api]);

  useEffect(() => {
    // One measurement per approved issue and branch that has a task.
    const pairs = new Set(tasks.filter(t => t.status !== "todo").map(t => `${t.issue_id}|${t.branch_id}`));
    pairs.forEach(async key => {
      const [issueId, branchId] = key.split("|");
      const res = await request(`${api}/issues/${encodeURIComponent(issueId)}/measurement?branch_id=${encodeURIComponent(branchId)}&window_days=14`);
      if (res.ok) {
        const data: Measure = await res.json();
        setMeasures(prev => ({ ...prev, [key]: data }));
      }
    });
  }, [tasks]);

  async function decide(issue: Issue, approve: boolean) {
    const res = await request(`${api}/issues/${encodeURIComponent(issue.id)}/approval`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approve }),
    });
    setMessage(res.ok ? tr(lang, approve ? "Action approved." : "Action rejected.") : tr(lang, "Only the owner can approve."));
    await load();
  }

  async function split(issue: Issue) {
    const branchIds = picked[issue.id] || [];
    const roleList = roles[issue.id] || [];
    if (!branchIds.length || !roleList.length) { setMessage(tr(lang, "Choose at least one branch and one role.")); return; }
    const res = await request(`${api}/issues/${encodeURIComponent(issue.id)}/tasks`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ branch_ids: branchIds, roles: roleList }),
    });
    setMessage(res.ok ? tr(lang, "Tasks created.") : tr(lang, "Could not create tasks."));
    await load();
  }

  async function markDone(task: Task) {
    const res = await request(`${api}/action-tasks/${encodeURIComponent(task.id)}/done`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ note: notes[task.id] || "" }),
    });
    setMessage(res.ok ? tr(lang, "Marked done.") : tr(lang, "Could not mark done."));
    await load();
  }

  async function verify(task: Task) {
    const res = await request(`${api}/action-tasks/${encodeURIComponent(task.id)}/verify`, { method: "POST" });
    setMessage(res.ok ? tr(lang, "Verified.") : tr(lang, "Could not verify."));
    await load();
  }

  const branchName = (id: string) => branches.find(b => b.id === id)?.name || id;

  return (
    <section className="panel" aria-label={tr(lang, "Action loop")}>
      <div className="panel-head"><div><span className="eyebrow">{tr(lang, "ACTION LOOP")}</span><h2>{tr(lang, "From feedback to a verified change")}</h2></div></div>
      {message && <small className="disclaimer">{message}</small>}
      {issues.length === 0 && <div className="empty"><b>{tr(lang, "No actions yet")}</b></div>}
      {issues.map(issue => {
        const approved = (issue.approval_status ?? "approved") === "approved";
        const issueTasks = tasks.filter(t => t.issue_id === issue.id);
        return (
          <div className="feedback-row" key={issue.id} style={{ flexDirection: "column", alignItems: "stretch" }}>
            <div className="feedback-body">
              <b>{issue.title}</b>
              <small>{tr(lang, issue.approval_status === "proposed" ? "Waiting for owner approval" : approved ? "Approved" : "Rejected")}</small>
              {!!issue.evidence_links?.length && (
                <small>{tr(lang, "Public opinion about competitors")}: {issue.evidence_links.filter(l => l.url).slice(0, 5).map(l => (
                  <a key={l.item_id} href={l.url!} target="_blank" rel="noopener noreferrer" style={{ marginInlineEnd: 8 }}>{l.competitor}</a>
                ))}</small>
              )}
            </div>
            {issue.approval_status === "proposed" && isOwner && (
              <div>
                <button onClick={() => decide(issue, true)}>{tr(lang, "Approve")}</button>{" "}
                <button className="text-button" onClick={() => decide(issue, false)}>{tr(lang, "Reject")}</button>
              </div>
            )}
            {approved && isAdmin && (
              <div className="issue-create">
                <b>{tr(lang, "Split into branch tasks")}</b>
                <div>
                  {branches.filter(b => b.active).map(b => (
                    <label key={b.id} style={{ marginRight: 12 }}>
                      <input type="checkbox" checked={(picked[issue.id] || []).includes(b.id)}
                        onChange={e => setPicked(p => ({ ...p, [issue.id]: e.target.checked ? [...(p[issue.id] || []), b.id] : (p[issue.id] || []).filter(x => x !== b.id) }))} /> {b.name}
                    </label>
                  ))}
                </div>
                <div>
                  {Object.keys(ROLE_LABEL).map(r => (
                    <label key={r} style={{ marginRight: 12 }}>
                      <input type="checkbox" checked={(roles[issue.id] || []).includes(r)}
                        onChange={e => setRoles(p => ({ ...p, [issue.id]: e.target.checked ? [...(p[issue.id] || []), r] : (p[issue.id] || []).filter(x => x !== r) }))} /> {tr(lang, ROLE_LABEL[r])}
                    </label>
                  ))}
                </div>
                <button onClick={() => split(issue)}>{tr(lang, "Create tasks")}</button>
              </div>
            )}
            {issueTasks.map(task => {
              const key = `${task.issue_id}|${task.branch_id}`;
              const m = measures[key];
              return (
                <div key={task.id} className="feedback-row" style={{ marginTop: 6 }}>
                  <div className="feedback-body">
                    <b>{branchName(task.branch_id)}</b>
                    <small>{tr(lang, ROLE_LABEL[task.assigned_role] || task.assigned_role)} · {tr(lang, task.status)}</small>
                  </div>
                  {task.status === "todo" && canWork && (
                    <div>
                      <input value={notes[task.id] || ""} placeholder={tr(lang, "What was done (optional)")}
                        onChange={e => setNotes(n => ({ ...n, [task.id]: e.target.value }))} />{" "}
                      <button onClick={() => markDone(task)}>{tr(lang, "Mark done")}</button>
                    </div>
                  )}
                  {task.status === "done" && isAdmin && <button onClick={() => verify(task)}>{tr(lang, "Verify")}</button>}
                  {m && (
                    <small className="disclaimer">
                      {tr(lang, MEASURE_LABEL[m.status] || m.status)}
                      {m.before && m.after && ` · ${tr(lang, "before")} ${m.before.count} (${m.before.avg_rating ?? "–"}) → ${tr(lang, "after")} ${m.after.count} (${m.after.avg_rating ?? "–"})`}
                      {" · "}{tr(lang, "Correlation, not proven cause.")}
                    </small>
                  )}
                </div>
              );
            })}
          </div>
        );
      })}
    </section>
  );
}
