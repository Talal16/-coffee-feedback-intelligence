import { useEffect, useState } from "react";

// Staff task list for one business. Tasks come from approved improvement actions, split per branch and role.
// The API key is kept in sessionStorage only (cleared when the tab closes) and is never logged or rendered.
// Task titles and notes come from the business and staff; they are shown as plain text.
const API = import.meta.env.VITE_CFI_API_URL || "http://localhost:8000/api/v1";
const KEY_STORAGE = "cfi-staff-key";

type Lang = "ar" | "en";
type Task = { id: string; branch_id: string; assigned_role: string; title: string; status: string; note: string };
type Branch = { id: string; name: string; active: boolean };

const T: Record<string, Record<Lang, string>> = {
  appName: { ar: "رفيق · مهام الفريق", en: "Rafiq · Team tasks" },
  poweredBy: { ar: "رفيق بيسمعك · Powered by Coffee Feedback Intelligence", en: "Rafiq listens · Powered by Coffee Feedback Intelligence" },
  keyLabel: { ar: "مفتاح الوصول من صاحب البزنس", en: "Access key from the business owner" },
  signIn: { ar: "دخول", en: "Sign in" },
  signOut: { ar: "خروج", en: "Sign out" },
  allBranches: { ar: "كل الفروع", en: "All branches" },
  open: { ar: "مفتوحة", en: "Open" },
  done: { ar: "اتنفذت", en: "Done" },
  verified: { ar: "اتأكدت", en: "Verified" },
  noTasks: { ar: "مفيش مهام دلوقتي", en: "No tasks right now" },
  note: { ar: "اكتب إيه اللي اتعمل (اختياري)", en: "What was done (optional)" },
  markDone: { ar: "خلّصتها", en: "Mark done" },
  error: { ar: "حصلت مشكلة، جرّب تاني", en: "Something went wrong, try again" },
  forbidden: { ar: "دورك مايسمحش بالإجراء ده", en: "Your role cannot do this" },
  badKey: { ar: "المفتاح مش صحيح", en: "That key is not valid" },
  role_branch_manager: { ar: "مدير الفرع", en: "Branch manager" },
  role_staff: { ar: "موظف", en: "Staff" },
  toggle: { ar: "English", en: "عربي" },
};

export function App() {
  const [lang, setLang] = useState<Lang>("ar");
  const [key, setKey] = useState<string>(() => sessionStorage.getItem(KEY_STORAGE) || "");
  const [draftKey, setDraftKey] = useState("");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branchFilter, setBranchFilter] = useState("");
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");

  const tr = (k: string) => T[k]?.[lang] ?? k;

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  async function call(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers);
    headers.set("Authorization", `Bearer ${key}`);
    return fetch(`${API}${path}`, { ...init, headers });
  }

  async function load() {
    const [taskRes, branchRes] = await Promise.all([call("/action-tasks"), call("/catalog/branches")]);
    if (taskRes.status === 401) { signOut(); return; }
    if (taskRes.ok) setTasks(await taskRes.json());
    if (branchRes.ok) setBranches(await branchRes.json());
    if (!taskRes.ok) setMessage(tr("error"));
  }

  useEffect(() => { if (key) load().catch(() => setMessage(tr("error"))); }, [key, lang]);

  async function signIn() {
    const candidate = draftKey.trim();
    if (!candidate) return;
    sessionStorage.setItem(KEY_STORAGE, candidate);
    setKey(candidate);
    setDraftKey("");
    setMessage("");
  }

  function signOut() {
    sessionStorage.removeItem(KEY_STORAGE);
    setKey("");
    setTasks([]);
    setBranches([]);
    setMessage(tr("badKey"));
  }

  async function markDone(task: Task) {
    const res = await call(`/action-tasks/${encodeURIComponent(task.id)}/done`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ note: notes[task.id] || "" }),
    });
    if (res.status === 403) setMessage(tr("forbidden"));
    else if (!res.ok) setMessage(tr("error"));
    else { setMessage(""); setNotes(n => ({ ...n, [task.id]: "" })); }
    await load();
  }

  if (!key) {
    return (
      <main className="shell">
        <header><h1>{tr("appName")}</h1><button className="ghost" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>{tr("toggle")}</button></header>
        <section className="card">
          <label>{tr("keyLabel")}
            <input type="password" autoComplete="off" value={draftKey} onChange={e => setDraftKey(e.target.value)} />
          </label>
          <button onClick={signIn} disabled={!draftKey.trim()}>{tr("signIn")}</button>
          {message && <p className="warn">{message}</p>}
        </section>
        <footer>{tr("poweredBy")}</footer>
      </main>
    );
  }

  const visible = tasks.filter(t => !branchFilter || t.branch_id === branchFilter);
  const branchName = (id: string) => branches.find(b => b.id === id)?.name || id;

  return (
    <main className="shell">
      <header>
        <h1>{tr("appName")}</h1>
        <div>
          <button className="ghost" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>{tr("toggle")}</button>{" "}
          <button className="ghost" onClick={signOut}>{tr("signOut")}</button>
        </div>
      </header>
      <label>
        <select value={branchFilter} onChange={e => setBranchFilter(e.target.value)}>
          <option value="">{tr("allBranches")}</option>
          {branches.filter(b => b.active).map(b => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
      </label>
      {message && <p className="warn">{message}</p>}
      {visible.length === 0 && <p className="empty">{tr("noTasks")}</p>}
      {visible.map(task => (
        <article className="card" key={task.id}>
          <div className="row">
            <strong>{task.title}</strong>
            <span className="pill">{tr(task.status === "todo" ? "open" : task.status === "done" ? "done" : "verified")}</span>
          </div>
          <small>{branchName(task.branch_id)} · {tr(`role_${task.assigned_role}`) ?? task.assigned_role}</small>
          {task.status === "todo" && (
            <div className="stack">
              <input value={notes[task.id] || ""} placeholder={tr("note")} onChange={e => setNotes(n => ({ ...n, [task.id]: e.target.value }))} />
              <button onClick={() => markDone(task)}>{tr("markDone")}</button>
            </div>
          )}
        </article>
      ))}
      <footer>{tr("poweredBy")}</footer>
    </main>
  );
}
