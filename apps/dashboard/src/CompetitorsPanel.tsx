import { useEffect, useState } from "react";
import type { Lang } from "./i18n";

// Competitors: the owner confirms who Rafiq found, adds public opinions, then reads a simple comparison and sends
// suggested actions to the normal approval gate. Collected text is shown as plain text only.
type Source = { id: string; url: string; host: string; last_result: string | null };
type Competitor = {
  id: string; name: string; area: string; reason: string; evidence_links: string[];
  status: "suggested" | "confirmed" | "rejected"; items: number; sources: Source[];
};
type Opinion = { status: string; positive?: number; mentions?: number };
type Evidence = { item_id: string; url: string | null; source: string };
type Point = { topic: string; label_ar: string; label_en: string; positive: number; mentions: number; evidence: Evidence[] };
type Compared = {
  id: string; name: string; opinions: number; status: string; minimum_opinions: number;
  strengths: Point[]; weaknesses: Point[]; features: (Evidence & { text: string })[];
};
type Topic = {
  topic: string; label_ar: string; label_en: string; owner: Opinion;
  competitors: { id: string; name: string; verdict: string; opinion: Opinion }[];
};
type Comparison = {
  status: string; label: { ar: string; en: string }; owner: { opinions: number; status: string };
  minimums: { opinions_per_business: number }; competitors: Compared[]; topics: Topic[];
  owner_better: { topic: string; competitor: string }[]; competitor_better: { topic: string; competitor: string }[];
  gaps: { topic: string }[];
};
type Action = { key: string; title: string; description: string; state: string; evidence_links: Evidence[] };
type Stored = { stored: number; duplicates?: number; result?: string };
type Imported = { competitors: Record<string, Stored>; not_confirmed: Record<string, number> };

const UI = {
  en: {
    eyebrow: "COMPETITORS", title: "Your business next to your competitors",
    intro: "Rafiq suggests competitors from public research. Nothing is collected about one until you confirm it, and none of this mixes with your own feedback.",
    none: "No competitors yet", noneHelp: "Ask Rafiq to find your competitors, or add one yourself.",
    waiting: "Rafiq suggests these. Are they your competitors?", yes: "Yes, a competitor", no: "Not a competitor",
    evidence: "Evidence", add: "Add a competitor", name: "Competitor name", area: "Area", addButton: "Add",
    confirmed: "Confirmed competitors", opinions: "opinions", remove: "Remove",
    removeAsk: (n: string) => `Remove ${n} and delete everything collected about it?`,
    addOpinions: "Add opinions", notes: "Paste opinions, one per line", rating: "Rating", noRating: "No rating",
    kind: "Type", opinion: "Opinion", feature: "Offer or feature", saveNotes: "Save opinions",
    page: "Public page link (https)", attest: "I checked that this site's terms allow reading this page.",
    approve: "Approve page", collect: "Read now", file: "Upload CSV or XLSX",
    fileHelp: "Columns: competitor, text. Optional: rating, kind, source, url, occurred_at. Rows from Google are refused.",
    fileOk: "I am allowed to use this file.", upload: "Upload",
    compare: "Comparison", you: "You", better: "You are better", worse: "They are better", gaps: "Nobody does this well",
    nothing: "Nothing yet", notEnough: "Not enough data",
    need: (n: number, min: number) => `${n} of ${min} opinions needed`,
    of: (p: number, n: number) => `${p} of ${n} positive`, strengths: "People praise", weaknesses: "People complain about",
    offers: "Offers and features", source: "source",
    actions: "Rafiq suggests", send: "Send for approval", noActions: "Suggestions appear when there are enough opinions.",
    state: { proposed: "Waiting for your approval", approved: "Approved", rejected: "Rejected" } as Record<string, string>,
    open: "Open Actions",
    stored: (n: number, d: number) => `${n} saved, ${d} already there.`, failed: "That did not work. Try again.", done: "Done.",
    notConfirmed: "Not saved, not confirmed yet:",
    codes: {
      google_property_blocked: "Google pages are not read.", app_store_official_connector_only: "App-store pages are not read.",
      owner_must_attest_terms: "Confirm the site's terms first.", https_page_required: "Use an https link.",
      rate_limited_wait: "Wait 10 seconds before reading this site again.",
      disallowed_by_robots: "The site does not allow reading this page.",
      robots_unreadable: "The site's rules could not be read, so nothing was read.",
      captcha_or_bot_check_stop: "The site asked for a human check, so Rafiq stopped.",
      no_structured_reviews_on_page: "No readable reviews on this page. Paste them instead.",
      access_refused: "The site refused access.", file_unreadable: "The file could not be read.",
      text_column_required: "The file needs a text column.", use_csv_or_xlsx: "Use a CSV or XLSX file.",
      invalid_link: "That link is not valid.", too_many_confirmed_competitors: "Ten competitors is the limit.",
    } as Record<string, string>,
  },
  ar: {
    eyebrow: "المنافسين", title: "مكانك وسط منافسينك",
    intro: "رفيق بيقترح المنافسين من بحث عام. مفيش حاجة بتتجمع عن حد قبل ما توافق عليه، وكل ده منفصل تماماً عن آراء عملائك.",
    none: "لسه مفيش منافسين", noneHelp: "اطلب من رفيق يشوف منافسينك، أو ضيف واحد بنفسك.",
    waiting: "رفيق بيقترح دول. هم فعلاً منافسينك؟", yes: "أيوه، منافس", no: "لأ، مش منافس",
    evidence: "الدليل", add: "ضيف منافس", name: "اسم المنافس", area: "المنطقة", addButton: "ضيف",
    confirmed: "منافسين وافقت عليهم", opinions: "رأي", remove: "شيله",
    removeAsk: (n: string) => `تشيل ${n} وتمسح كل اللي اتجمع عنه؟`,
    addOpinions: "ضيف آراء", notes: "الصق الآراء، كل رأي في سطر", rating: "التقييم", noRating: "من غير تقييم",
    kind: "النوع", opinion: "رأي", feature: "عرض أو ميزة", saveNotes: "احفظ الآراء",
    page: "لينك صفحة عامة (https)", attest: "اتأكدت إن شروط الموقع بتسمح بقراءة الصفحة دي.",
    approve: "وافق على الصفحة", collect: "اقراها دلوقتي", file: "ارفع CSV أو XLSX",
    fileHelp: "الأعمدة: competitor و text. اختياري: rating, kind, source, url, occurred_at. صفوف جوجل مش بتتقبل.",
    fileOk: "مسموح لي أستخدم الملف ده.", upload: "ارفع",
    compare: "المقارنة", you: "إنت", better: "إنت أحسن", worse: "هم أحسن", gaps: "محدش بيعملها كويس",
    nothing: "لسه مفيش", notEnough: "البيانات مش كفاية",
    need: (n: number, min: number) => `${n} من ${min} رأي مطلوبين`,
    of: (p: number, n: number) => `${p} من ${n} إيجابي`, strengths: "الناس بتمدح", weaknesses: "الناس بتشتكي من",
    offers: "عروض ومميزات", source: "المصدر",
    actions: "رفيق بيقترح", send: "ابعته للموافقة", noActions: "الاقتراحات بتظهر لما الآراء تبقى كفاية.",
    state: { proposed: "مستني موافقتك", approved: "اتوافق عليه", rejected: "اترفض" } as Record<string, string>,
    open: "افتح الإجراءات",
    stored: (n: number, d: number) => `اتحفظ ${n}، و${d} موجودين قبل كده.`, failed: "مانفعش. جرّب تاني.", done: "تمام.",
    notConfirmed: "ماتحفظش، لسه ماوافقتش عليهم:",
    codes: {
      google_property_blocked: "صفحات جوجل مش بنقراها.", app_store_official_connector_only: "صفحات متاجر التطبيقات مش بنقراها.",
      owner_must_attest_terms: "أكد شروط الموقع الأول.", https_page_required: "استخدم لينك https.",
      rate_limited_wait: "استنى 10 ثواني قبل ما تقرا الموقع ده تاني.",
      disallowed_by_robots: "الموقع مش بيسمح بقراءة الصفحة دي.",
      robots_unreadable: "ماقدرناش نقرا قواعد الموقع، فماقريناش حاجة.",
      captcha_or_bot_check_stop: "الموقع طلب تأكيد إنك إنسان، فرفيق وقف.",
      no_structured_reviews_on_page: "مفيش آراء تتقري في الصفحة دي. الصقها بدل كده.",
      access_refused: "الموقع رفض الدخول.", file_unreadable: "ماقدرناش نقرا الملف.",
      text_column_required: "الملف محتاج عمود text.", use_csv_or_xlsx: "استخدم ملف CSV أو XLSX.",
      invalid_link: "اللينك مش صحيح.", too_many_confirmed_competitors: "الحد الأقصى عشر منافسين.",
    } as Record<string, string>,
  },
};
type Strings = typeof UI.en;
type Run = <T>(path: string, body?: unknown, say?: (result: T) => string) => Promise<boolean>;
type Props = {
  api: string; lang: Lang; role: string; onOpenActions: () => void;
  request: (url: string, init?: RequestInit) => Promise<Response>;
};

export function CompetitorsPanel({ api, lang, role, request, onOpenActions }: Props) {
  const L = UI[lang];
  const base = `${api}/competitors`;
  const isOwner = role === "owner";
  const isAdmin = isOwner || role === "admin";
  const [list, setList] = useState<Competitor[]>([]);
  const [data, setData] = useState<Comparison | null>(null);
  const [actions, setActions] = useState<Action[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [newName, setNewName] = useState("");
  const [newArea, setNewArea] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [fileOk, setFileOk] = useState(false);

  async function load() {
    const [a, b, c] = await Promise.all([request(base), request(`${base}/comparison`), request(`${base}/actions`)]);
    if (!a.ok || !b.ok || !c.ok) throw new Error("load");
    setList(await a.json());
    setData(await b.json());
    setActions((await c.json()).actions);
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load().catch(() => setMessage(L.failed)); }, [api]);

  // Runs one write, reloads, and shows the result. Returns whether it worked.
  const run: Run = async (path, body, say) => {
    setBusy(true);
    setMessage("");
    try {
      const init: RequestInit = { method: "POST" };
      if (body instanceof FormData) init.body = body;
      else if (body !== undefined) {
        init.body = JSON.stringify(body);
        init.headers = { "Content-Type": "application/json" };
      }
      const res = await request(`${base}${path}`, init);
      const result = await res.json().catch(() => null);
      if (!res.ok) { setMessage(L.codes[result?.detail] ?? L.failed); return false; }
      await load();
      setMessage(say ? say(result) : L.done);
      return true;
    } catch {
      setMessage(L.failed);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const label = (x: { label_ar: string; label_en: string }) => (lang === "ar" ? x.label_ar : x.label_en);
  const topicName = (key: string) => { const t = data?.topics.find((x) => x.topic === key); return t ? label(t) : key; };
  const suggested = list.filter((c) => c.status === "suggested");
  const confirmed = list.filter((c) => c.status === "confirmed");

  async function addCompetitor() {
    if (await run("", { name: newName.trim(), area: newArea.trim() })) { setNewName(""); setNewArea(""); }
  }
  async function upload() {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    await run<Imported>("/import?permissions_verified=true", form, (r) => {
      const rows = Object.values(r.competitors);
      const skipped = Object.keys(r.not_confirmed);
      return L.stored(rows.reduce((n, x) => n + x.stored, 0), rows.reduce((n, x) => n + (x.duplicates ?? 0), 0))
        + (skipped.length ? ` ${L.notConfirmed} ${skipped.join(", ")}` : "");
    });
  }

  return (
    <div className="competitors-panel" data-testid="competitors">
      <section className="panel">
        <div className="panel-head"><div><span className="eyebrow">{L.eyebrow}</span><h2>{L.title}</h2></div></div>
        <p className="assistant-note">{L.intro}</p>
        {message && <p role="status" className="comp-message">{message}</p>}
        {suggested.length + confirmed.length === 0 && <div className="empty compact"><b>{L.none}</b><p>{L.noneHelp}</p></div>}

        {suggested.length > 0 && <h3>{L.waiting}</h3>}
        {suggested.map((c) => (
          <article className="comp-card" key={c.id} data-testid="competitor-suggested">
            <div><b><bdi>{c.name}</bdi></b>{c.area && <small> · <bdi>{c.area}</bdi></small>}</div>
            <p dir="auto">{c.reason}</p>
            <Links title={L.evidence} urls={c.evidence_links} />
            {isOwner && <div className="comp-actions">
              <button className="refresh" disabled={busy} onClick={() => run(`/${c.id}/decision`, { confirm: true })}>{L.yes}</button>
              <button className="text-button" disabled={busy} onClick={() => run(`/${c.id}/decision`, { confirm: false })}>{L.no}</button>
            </div>}
          </article>
        ))}

        {confirmed.length > 0 && <h3>{L.confirmed}</h3>}
        {confirmed.map((c) => (
          <article className="comp-card" key={c.id} data-testid="competitor-confirmed">
            <div className="comp-row">
              <span><b><bdi>{c.name}</bdi></b>{c.area && <small> · <bdi>{c.area}</bdi></small>} <span className="pill">{c.items} {L.opinions}</span></span>
              {isOwner && <button className="text-button" disabled={busy}
                onClick={() => { if (window.confirm(L.removeAsk(c.name))) void run(`/${c.id}/decision`, { confirm: false }); }}>{L.remove}</button>}
            </div>
            {isAdmin && <AddOpinions competitor={c} L={L} busy={busy} isOwner={isOwner} run={run} />}
          </article>
        ))}

        {isOwner && <div className="comp-form">
          <b>{L.add}</b>
          <input aria-label={L.name} placeholder={L.name} value={newName} maxLength={160} onChange={(e) => setNewName(e.target.value)} />
          <input aria-label={L.area} placeholder={L.area} value={newArea} maxLength={160} onChange={(e) => setNewArea(e.target.value)} />
          <button className="refresh" disabled={busy || newName.trim().length < 2} onClick={addCompetitor}>{L.addButton}</button>
        </div>}
        {isAdmin && confirmed.length > 0 && <details className="comp-details">
          <summary>{L.file}</summary>
          <p><small>{L.fileHelp}</small></p>
          <input type="file" aria-label={L.file} accept=".csv,.xlsx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <label className="consent"><input type="checkbox" checked={fileOk} onChange={(e) => setFileOk(e.target.checked)} /> {L.fileOk}</label>
          <button className="refresh" disabled={busy || !file || !fileOk} onClick={upload}>{L.upload}</button>
        </details>}
      </section>

      {data && confirmed.length > 0 && <section className="panel" data-testid="comparison">
        <div className="panel-head"><h2>{L.compare}</h2><span className="pill">{data.label[lang]}</span></div>
        {data.owner.status !== "ok" && <p className="comp-message">{L.you}: {L.notEnough} ({L.need(data.owner.opinions, data.minimums.opinions_per_business)})</p>}
        <div className="comp-summary">
          <Box kind="better" title={L.better} empty={L.nothing} rows={data.owner_better.map((x) => `${topicName(x.topic)} · ${x.competitor}`)} />
          <Box kind="worse" title={L.worse} empty={L.nothing} rows={data.competitor_better.map((x) => `${topicName(x.topic)} · ${x.competitor}`)} />
          <Box kind="gaps" title={L.gaps} empty={L.nothing} rows={data.gaps.map((x) => topicName(x.topic))} />
        </div>
        {data.topics.length > 0 && <div className="comp-table"><table>
          <thead><tr><td></td><th scope="col">{L.you}</th>{data.competitors.map((c) => <th scope="col" key={c.id} dir="auto">{c.name}</th>)}</tr></thead>
          <tbody>{data.topics.map((row) => (
            <tr key={row.topic}><th scope="row">{label(row)}</th>
              {[row.owner, ...row.competitors.map((c) => c.opinion)].map((o, i) => (
                <td key={i}>{o.status === "ok" ? L.of(o.positive ?? 0, o.mentions ?? 0) : <small>{L.notEnough}</small>}</td>))}
            </tr>))}</tbody>
        </table></div>}
        {data.competitors.map((c) => (
          <article className="comp-card" key={c.id}>
            <b><bdi>{c.name}</bdi></b>
            {c.status !== "ok" && <p>{L.notEnough} ({L.need(c.opinions, c.minimum_opinions)})</p>}
            <Points title={L.strengths} points={c.strengths} L={L} label={label} />
            <Points title={L.weaknesses} points={c.weaknesses} L={L} label={label} />
            {c.features.length > 0 && <div><small>{L.offers}</small>
              <ul>{c.features.map((f) => <li key={f.item_id}><span dir="auto">{f.text}</span> {f.url && <a href={f.url} target="_blank" rel="noopener noreferrer">{L.source}</a>}</li>)}</ul></div>}
          </article>
        ))}
      </section>}

      {confirmed.length > 0 && <section className="panel" data-testid="competitor-actions">
        <div className="panel-head"><h2>{L.actions}</h2><button className="text-button" onClick={onOpenActions}>{L.open}</button></div>
        {actions.length === 0 && <p className="assistant-note">{L.noActions}</p>}
        {actions.map((a) => {
          const [bodyAr, bodyEn] = a.description.split("\n");
          const [titleAr, titleEn] = a.title.split(" · ");
          return (
            <article className="comp-card" key={a.key} data-testid="competitor-action">
              <b dir="auto">{lang === "ar" ? titleAr : titleEn ?? titleAr}</b>
              <p dir="auto">{lang === "ar" ? bodyAr : bodyEn ?? bodyAr}</p>
              <Links title={L.evidence} urls={a.evidence_links.map((e) => e.url)} />
              {a.state !== "suggested" && <div className="comp-actions"><span className="pill good">{L.state[a.state] ?? a.state}</span></div>}
              {a.state === "suggested" && role !== "viewer" && <div className="comp-actions">
                <button className="refresh" disabled={busy} onClick={() => run("/actions", { keys: [a.key] })}>{L.send}</button></div>}
            </article>);
        })}
      </section>}
    </div>
  );
}

function Box({ kind, title, rows, empty }: { kind: string; title: string; rows: string[]; empty: string }) {
  return (
    <div className={`comp-box ${kind}`} data-testid={`box-${kind}`}>
      <b>{title}</b>
      {rows.length ? <ul>{rows.map((r) => <li key={r}>{r}</li>)}</ul> : <p><small>{empty}</small></p>}
    </div>
  );
}

function Points({ title, points, L, label }: { title: string; points: Point[]; L: Strings; label: (p: Point) => string }) {
  if (!points.length) return null;
  return (
    <div><small>{title}</small>
      {points.map((p) => <p key={p.topic}>{label(p)} <span className="pill">{L.of(p.positive, p.mentions)}</span>{" "}
        <Links title={L.evidence} urls={p.evidence.map((e) => e.url)} /></p>)}
    </div>
  );
}

// Numbered links: collected names and text never become link text.
function Links({ title, urls }: { title: string; urls: (string | null)[] }) {
  const unique = [...new Set(urls.filter((u): u is string => !!u && /^https?:\/\//.test(u)))];
  if (!unique.length) return null;
  return <small className="comp-links">{title}:{unique.map((u, i) => <a key={u} href={u} title={u} target="_blank" rel="noopener noreferrer">{i + 1}</a>)}</small>;
}

function AddOpinions({ competitor, L, busy, isOwner, run }: { competitor: Competitor; L: Strings; busy: boolean; isOwner: boolean; run: Run }) {
  const [notes, setNotes] = useState("");
  const [rating, setRating] = useState("");
  const [kind, setKind] = useState("opinion");
  const [url, setUrl] = useState("");
  const [attest, setAttest] = useState(false);
  const say = (r: Stored) => (r.result && r.result !== "ok" ? L.codes[r.result] ?? L.failed : L.stored(r.stored, r.duplicates ?? 0));

  async function save() {
    const lines = notes.split("\n").map((x) => x.trim()).filter(Boolean).slice(0, 200);
    if (await run<Stored>(`/${competitor.id}/notes`, { notes: lines, kind, rating: rating ? Number(rating) : null }, say)) setNotes("");
  }
  async function approve() {
    if (await run(`/${competitor.id}/sources`, { url: url.trim(), terms_permit: attest })) { setUrl(""); setAttest(false); }
  }
  return (
    <details className="comp-details">
      <summary>{L.addOpinions}</summary>
      <textarea aria-label={L.notes} placeholder={L.notes} value={notes} onChange={(e) => setNotes(e.target.value)} />
      <div className="comp-actions">
        <select aria-label={L.kind} value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="opinion">{L.opinion}</option><option value="feature">{L.feature}</option>
        </select>
        <select aria-label={L.rating} value={rating} onChange={(e) => setRating(e.target.value)}>
          <option value="">{L.noRating}</option>{[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
        <button className="refresh" disabled={busy || !notes.trim()} onClick={save}>{L.saveNotes}</button>
      </div>
      {isOwner && <div className="comp-form">
        <input aria-label={L.page} placeholder={L.page} value={url} onChange={(e) => setUrl(e.target.value)} />
        <button className="refresh" disabled={busy || !url.trim() || !attest} onClick={approve}>{L.approve}</button>
        <label className="consent"><input type="checkbox" checked={attest} onChange={(e) => setAttest(e.target.checked)} /> {L.attest}</label>
      </div>}
      {competitor.sources.map((s) => <div className="comp-row" key={s.id}>
        <small dir="ltr">{s.url}</small>
        <button className="text-button" disabled={busy} onClick={() => run<Stored>(`/${competitor.id}/sources/${s.id}/collect`, undefined, say)}>{L.collect}</button>
      </div>)}
    </details>
  );
}
