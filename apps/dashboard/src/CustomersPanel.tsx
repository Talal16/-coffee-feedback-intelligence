import { useEffect, useState } from "react";
import { tr, type Lang } from "./i18n";
import { RafiqMark } from "./brand";

// Customer feedback cases from the QR portal. Customer text is shown as plain text only (React escapes it)
// and is never treated as an instruction. Contact details are not shown here: only whether they exist.
type Status = "received" | "in_progress" | "resolved";
type Message = { id: string; author: "customer" | "staff" | "rafiq"; body: string; created_at: string; whatsapp?: string | null };
type Case = {
  id: string; status: Status; created_at: string; rating: number | null; text: string;
  photo_ids: string[]; branch_id: string | null; issue_id: string | null; messages: Message[];
  customer: { name: string; has_phone: boolean; has_email: boolean; consent_contact: boolean } | null;
};

type Props = {
  api: string;
  lang: Lang;
  request: (url: string, init?: RequestInit) => Promise<Response>;
  role: string;
};

const STATUSES: Status[] = ["received", "in_progress", "resolved"];
const STATUS_LABEL: Record<Status, string> = { received: "Received", in_progress: "Working on it", resolved: "Resolved" };
const AUTHOR_LABEL = { customer: "Customer", staff: "Team", rafiq: "Rafiq" } as const;
// Why a message did or did not go to WhatsApp. Sending always needs approval in the WhatsApp tab.
const WHATSAPP_NOTE: Record<string, string> = {
  pending_approval: "WhatsApp: waiting for approval in the WhatsApp tab",
  "not_sent:anonymous": "WhatsApp: not sent (anonymous customer)",
  "not_sent:no_whatsapp_consent": "WhatsApp: not sent (no consent to be contacted)",
  "not_sent:window_closed_use_template": "WhatsApp: not sent (outside the 24-hour window, no approved template set)",
  "not_sent:contact_not_opted_in": "WhatsApp: not sent (customer opted out)",
};

export function CustomersPanel({ api, lang, request, role }: Props) {
  const [cases, setCases] = useState<Case[]>([]);
  const [filter, setFilter] = useState<"" | Status>("");
  const [photos, setPhotos] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [open, setOpen] = useState<string>("");
  const [draft, setDraft] = useState("");
  const [viaWhatsApp, setViaWhatsApp] = useState(true);
  const canAdmin = role === "admin" || role === "owner";

  async function call(path: string, init?: RequestInit) {
    const response = await request(`${api}/customer-care${path}`, init);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : tr(lang, "Request failed."));
    return data;
  }

  async function refresh() {
    if (!canAdmin) return;
    try {
      setCases((await call(`/cases${filter ? `?status=${filter}` : ""}`)).items ?? []);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Request failed."));
    }
  }

  useEffect(() => { void refresh(); }, [role, filter]);

  async function setStatus(c: Case, status: Status) {
    setMessage("");
    try {
      await call(`/cases/${c.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status }) });
      setMessage(tr(lang, "Status updated. The customer sees it in the app."));
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Request failed."));
    }
  }

  async function reply(c: Case) {
    setMessage("");
    try {
      const sent = await call(`/cases/${c.id}/messages`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ body: draft.trim(), send_whatsapp: viaWhatsApp }) });
      setDraft("");
      setMessage(`${tr(lang, "Reply sent to the customer app.")} ${sent.whatsapp ? tr(lang, WHATSAPP_NOTE[sent.whatsapp] ?? sent.whatsapp) : ""}`);
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Request failed."));
    }
  }

  async function improvement(c: Case) {
    setMessage("");
    try {
      await call(`/cases/${c.id}/improvement`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title: (c.text || tr(lang, "Customer complaint")).slice(0, 200).padEnd(3, ".") }) });
      setMessage(tr(lang, "Improvement proposed. Approve it in Actions; when it is resolved, Rafiq tells the customer it was fixed."));
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Request failed."));
    }
  }

  async function showPhoto(caseId: string, photoId: string) {
    const res = await request(`${api}/customer-care/cases/${caseId}/photos/${photoId}`);
    if (!res.ok) return;
    const url = URL.createObjectURL(await res.blob());
    setPhotos((p) => ({ ...p, [photoId]: url }));
  }

  return (
    <section className="panel customers-panel">
      <div className="panel-head">
        <div>
          <span className="eyebrow">{tr(lang, "CUSTOMER LOOP")}</span>
          <h2>{tr(lang, "Feedback from the customer app")}</h2>
        </div>
        <RafiqMark size={32} expression={cases.some(c => c.status === "received") ? "alert" : "happy"} />
      </div>
      <p className="assistant-note">{tr(lang, "Each feedback has a status the customer can follow: received, working on it, resolved. Registered customers chose to share their details; anonymous feedback has none.")}</p>
      <div className="whatsapp-actions filters">
        {(["", ...STATUSES] as const).map(s => <button key={s || "all"} className={`text-button ${filter === s ? "on" : ""}`} onClick={() => setFilter(s)}>{s ? tr(lang, STATUS_LABEL[s]) : tr(lang, "All")}</button>)}
      </div>
      {cases.length === 0 ? <p className="disclaimer">{tr(lang, "No customer feedback yet.")}</p> : <div className="feedback-list">
        {cases.map(c => <div className="feedback-row case-row" key={c.id} data-testid="case-row">
          <div className="rating">{c.rating ?? "—"}</div>
          <div className="feedback-body">
            <b>{c.text || tr(lang, "Rating submitted without a comment")}</b>
            <small>{c.customer ? `${c.customer.name}${c.customer.consent_contact ? ` · ${tr(lang, "agreed to be contacted")}` : ""}` : tr(lang, "Anonymous")} · {new Date(c.created_at).toLocaleString()}</small>
            {c.photo_ids.length > 0 && <div className="case-photos">{c.photo_ids.map(pid => photos[pid]
              ? <img key={pid} src={photos[pid]} alt={tr(lang, "Customer photo")} />
              : <button key={pid} className="text-button" onClick={() => showPhoto(c.id, pid)}>{tr(lang, "Show photo")}</button>)}</div>}
            <div className="case-actions">
              <button className="text-button" onClick={() => { setOpen(open === c.id ? "" : c.id); setDraft(""); }}>{tr(lang, "Conversation")} ({c.messages.length})</button>
              {c.issue_id ? <span className="pill">{tr(lang, "Linked to an improvement")}</span>
                : <button className="text-button" onClick={() => improvement(c)}>{tr(lang, "Create improvement")}</button>}
            </div>
            {open === c.id && <div className="thread" data-testid="thread">
              {c.messages.length === 0 && <p className="disclaimer">{tr(lang, "No messages yet.")}</p>}
              {c.messages.map(m => <div key={m.id} className={`bubble ${m.author}`}>
                <small>{tr(lang, AUTHOR_LABEL[m.author])} · {new Date(m.created_at).toLocaleString()}</small>
                <p>{m.body}</p>
                {m.whatsapp && <small className="wa-note">{tr(lang, WHATSAPP_NOTE[m.whatsapp] ?? m.whatsapp)}</small>}
              </div>)}
              <textarea value={draft} maxLength={2000} onChange={e => setDraft(e.target.value)} placeholder={tr(lang, "Write a reply to the customer...")} aria-label={tr(lang, "Reply")} />
              <label className="consent"><input type="checkbox" checked={viaWhatsApp} onChange={e => setViaWhatsApp(e.target.checked)} /> {tr(lang, "Also send on WhatsApp if the customer agreed (needs approval)")}</label>
              <button className="refresh" disabled={!draft.trim()} onClick={() => reply(c)}>{tr(lang, "Reply")}</button>
            </div>}
          </div>
          <label className="status-select">{tr(lang, "Status")}
            <select value={c.status} onChange={e => setStatus(c, e.target.value as Status)} aria-label={tr(lang, "Status")}>
              {STATUSES.map(s => <option key={s} value={s}>{tr(lang, STATUS_LABEL[s])}</option>)}
            </select>
          </label>
        </div>)}
      </div>}
      {message && <small className="disclaimer" role="status">{message}</small>}
    </section>
  );
}
