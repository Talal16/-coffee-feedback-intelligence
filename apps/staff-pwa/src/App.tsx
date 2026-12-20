import { useEffect, useState, useRef } from "react";

// Staff task list for one business. Tasks come from approved improvement actions, split per branch and role.
// Keep staff credentials in memory only. Invalidate outstanding requests on sign out.
// Task titles and notes come from the business and staff; they are shown as plain text.
const API =
  import.meta.env.VITE_CFI_API_URL ||
  (import.meta.env.DEV ? "http://localhost:8000/api/v1" : "/api/v1");

type Lang = "ar" | "en";
type Task = {
  id: string;
  branch_id: string;
  assigned_role: string;
  title: string;
  status: string;
  note: string;
};
type Branch = { id: string; name: string; active: boolean };

const T: Record<string, Record<Lang, string>> = {
  appName: { ar: "رفيق · مهام الفريق", en: "Rafiq · Team tasks" },
  poweredBy: {
    ar: "رفيق بيسمعك · Powered by Coffee Feedback Intelligence",
    en: "Rafiq listens · Powered by Coffee Feedback Intelligence",
  },
  keyLabel: {
    ar: "مفتاح الوصول من صاحب البزنس",
    en: "Access key from the business owner",
  },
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

type Prompt = Event & { prompt: () => Promise<void> };
function Install({ lang }: { lang: Lang }) {
  const [prompt, offer] = useState<Prompt | null>(null);
  const [installed, mark] = useState(
    () => matchMedia("(display-mode: standalone)").matches,
  );
  useEffect(() => {
    const ready = (e: Event) => {
      e.preventDefault();
      offer(e as Prompt);
    };
    const done = () => {
      offer(null);
      mark(true);
    };
    window.addEventListener("beforeinstallprompt", ready);
    window.addEventListener("appinstalled", done);
    return () => {
      window.removeEventListener("beforeinstallprompt", ready);
      window.removeEventListener("appinstalled", done);
    };
  }, []);
  if (installed) return null;
  return prompt ? (
    <button
      className="ghost"
      onClick={async () => {
        offer(null);
        try {
          await prompt.prompt();
        } catch {
          /* Show manual instructions. */
        }
      }}
    >
      {lang === "ar" ? "تثبيت رفيق الفريق" : "Install Rafiq Team"}
    </button>
  ) : (
    <details className="install">
      <summary>
        {lang === "ar" ? "إضافة التطبيق للشاشة الرئيسية" : "Add to home screen"}
      </summary>
      <p>
        {lang === "ar"
          ? "على آيفون، افتح Safari ثم مشاركة ثم إضافة للشاشة الرئيسية. على أندرويد، افتح قائمة Chrome واختر تثبيت التطبيق إن كان متاحًا."
          : "On iPhone use Safari → Share → Add to Home Screen. On Android use the Chrome menu → Install app when available."}
      </p>
    </details>
  );
}

export function App() {
  const [lang, setLang] = useState<Lang>("ar");
  const [key, setKey] = useState("");
  const [draftKey, setDraftKey] = useState("");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branchFilter, setBranchFilter] = useState("");
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");

  const session = useRef(0);
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState("");
  const [pending, setPending] = useState("");
  useEffect(() => {
    try {
      sessionStorage.removeItem("cfi-staff-key");
    } catch {}
  }, []);
  const tr = (k: string) => T[k]?.[lang] ?? k;

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  async function call(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers);
    headers.set("Authorization", `Bearer ${key}`);
    return fetch(`${API}${path}`, {
      ...init,
      headers,
      credentials: "omit",
      cache: "no-store",
      redirect: "error",
      referrerPolicy: "no-referrer",
    });
  }

  async function load() {
    const current = ++session.current;
    setLoading(true);
    try {
      const [tasks, branches] = await Promise.all([
        call("/action-tasks"),
        call("/catalog/branches"),
      ]);
      if (session.current !== current) return;
      if (tasks.status === 401 || branches.status === 401) {
        signOut(true);
        return;
      }
      if (!tasks.ok || !branches.ok) throw Error();
      const [list, places] = await Promise.all([tasks.json(), branches.json()]);
      if (current === session.current) {
        setTasks(list);
        setBranches(places);
        setMessage("");
      }
    } catch {
      if (session.current === current) setMessage(tr("error"));
    } finally {
      if (session.current === current) setLoading(false);
    }
  }
  useEffect(() => {
    if (key) void load();
    return () => {
      session.current++;
    };
  }, [key]);

  async function signIn() {
    const candidate = draftKey.trim();
    if (!candidate) return;

    setKey(candidate);
    setDraftKey("");
    setMessage("");
  }

  function signOut(expired = false) {
    session.current++;
    setNotes({});
    setBranchFilter("");
    setStage("");
    setPending("");
    setLoading(false);
    setKey("");
    setTasks([]);
    setBranches([]);
    setMessage(expired ? tr("badKey") : "");
  }

  async function markDone(task: Task) {
    if (pending || loading) return;
    const current = session.current;
    setPending(task.id);
    try {
      const res = await call(
        `/action-tasks/${encodeURIComponent(task.id)}/done`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ note: notes[task.id] || "" }),
        },
      );
      if (session.current !== current) return;
      if (res.status === 401) {
        signOut(true);
        return;
      }
      if (res.status === 403) setMessage(tr("forbidden"));
      else if (!res.ok) setMessage(tr("error"));
      else {
        setMessage("");
        setNotes((n) => ({ ...n, [task.id]: "" }));
      }
      if (res.ok) await load();
    } catch {
      if (current === session.current) setMessage(tr("error"));
    } finally {
      if (current === session.current || session.current === current + 1)
        setPending("");
    }
  }

  if (!key) {
    return (
      <main className="shell">
        <header>
          <h1>{tr("appName")}</h1>
          <button
            className="ghost"
            onClick={() => setLang(lang === "ar" ? "en" : "ar")}
          >
            {tr("toggle")}
          </button>
        </header>
        <section className="card">
          <label>
            {tr("keyLabel")}
            <input
              type="password"
              autoComplete="off"
              value={draftKey}
              onChange={(e) => setDraftKey(e.target.value)}
            />
          </label>
          <button onClick={signIn} disabled={!draftKey.trim()}>
            {tr("signIn")}
          </button>
          {message && <p className="warn">{message}</p>}
        </section>
        <Install lang={lang} />
        <footer>
          <a
            href="https://github.com/Talal16/-coffee-feedback-intelligence"
            rel="noreferrer"
          >
            {tr("poweredBy")}
          </a>
        </footer>
      </main>
    );
  }

  const scoped = tasks.filter(
    (t) => !branchFilter || t.branch_id === branchFilter,
  );
  const visible = scoped.filter((t) => !stage || t.status === stage);
  const label = (status: string) =>
    tr(status === "todo" ? "open" : status === "done" ? "done" : "verified");
  const branchName = (id: string) =>
    branches.find((b) => b.id === id)?.name || id;

  return (
    <main className="shell">
      <header>
        <h1>{tr("appName")}</h1>
        <div>
          <button
            className="ghost"
            onClick={() => setLang(lang === "ar" ? "en" : "ar")}
          >
            {tr("toggle")}
          </button>{" "}
          <button className="ghost" onClick={() => signOut()}>
            {tr("signOut")}
          </button>
        </div>
      </header>
      <section className="overview">
        <div className="row">
          <strong>{lang === "ar" ? "متابعة الفريق" : "Team progress"}</strong>
          <button
            className="ghost"
            disabled={loading || !!pending}
            onClick={() => void load()}
          >
            {lang === "ar" ? "تحديث" : "Refresh"}
          </button>
        </div>
        <div className="segments">
          {["todo", "done", "verified"].map((status) => (
            <button
              key={status}
              aria-pressed={stage === status}
              onClick={() => setStage(stage === status ? "" : status)}
            >
              <b>{scoped.filter((t) => t.status === status).length}</b>
              {label(status)}
            </button>
          ))}
        </div>
      </section>
      <label>
        {lang === "ar" ? "الفرع" : "Branch"}
        <select
          value={branchFilter}
          onChange={(e) => setBranchFilter(e.target.value)}
        >
          <option value="">{tr("allBranches")}</option>
          {branches
            .filter((b) => b.active)
            .map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
        </select>
      </label>
      {message && <p className="warn">{message}</p>}
      {loading && (
        <p role="status">
          {lang === "ar" ? "جاري تحديث المهام…" : "Refreshing tasks…"}
        </p>
      )}
      {!loading && !message && visible.length === 0 && (
        <p className="empty">{tr("noTasks")}</p>
      )}
      {visible.map((task) => (
        <article className="card" data-state={task.status} key={task.id}>
          <div className="row">
            <strong>{task.title}</strong>
            <span className="pill">
              {tr(
                task.status === "todo"
                  ? "open"
                  : task.status === "done"
                    ? "done"
                    : "verified",
              )}
            </span>
          </div>
          <small>
            {branchName(task.branch_id)} ·{" "}
            {tr(`role_${task.assigned_role}`) ?? task.assigned_role}
          </small>
          {task.status === "todo" && (
            <div className="stack">
              <input
                value={notes[task.id] || ""}
                placeholder={tr("note")}
                onChange={(e) =>
                  setNotes((n) => ({ ...n, [task.id]: e.target.value }))
                }
              />
              <button
                disabled={loading || !!pending}
                onClick={() => markDone(task)}
              >
                {tr("markDone")}
              </button>
            </div>
          )}
        </article>
      ))}
      <Install lang={lang} />
      <footer>
        <a
          href="https://github.com/Talal16/-coffee-feedback-intelligence"
          rel="noreferrer"
        >
          {tr("poweredBy")}
        </a>
      </footer>
    </main>
  );
}
