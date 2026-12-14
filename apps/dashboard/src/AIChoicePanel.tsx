import { useEffect, useState } from "react";
import type { Lang } from "./i18n";

// Owner setup: pick the AI provider. Free baseline needs nothing; the free tier needs the #76 consent;
// a paid provider also needs explicit approval of paid usage. Keys are never entered here.
type Option = {
  id: string; tier: "free" | "paid"; external: boolean; configured: boolean; env_key: string | null;
  label_en: string; label_ar: string; note_en: string; note_ar: string;
};
type ChoiceState = {
  choice: string | null; status: string; options: Option[];
  warning_en: string; warning_ar: string; paid_notice_en: string; paid_notice_ar: string;
};

const UI = {
  en: {
    eyebrow: "AI", title: "Choose your AI provider", free: "Free", paid: "Paid",
    consent: "I read the warning and agree to send my business data to this provider.",
    approvePaid: "I approve paid usage billed to my own account with this provider.",
    save: "Save choice", saved: "Saved.", ownerOnly: "Only the owner can change this.", failed: "Could not save.",
    current: "Current", noKey: (k: string) => `Waiting for the key: add ${k} to your deployment secrets (never in chat).`,
    status: {
      not_chosen: "Not chosen yet.", ready: "Ready.", needs_consent: "Needs your consent.",
      needs_paid_approval: "Needs your approval of paid usage.", waiting_for_key: "Chosen. Waiting for the provider key.",
      disabled_by_deployment: "Chosen, but external AI is turned off on this deployment.",
    } as Record<string, string>,
  },
  ar: {
    eyebrow: "الذكاء الاصطناعي", title: "اختار مزود الذكاء الاصطناعي", free: "مجاني", paid: "مدفوع",
    consent: "قريت التحذير وموافق إن بيانات نشاطي تتبعت للمزود ده.",
    approvePaid: "موافق على الاستخدام المدفوع على حسابي عند المزود ده.",
    save: "احفظ الاختيار", saved: "اتحفظ.", ownerOnly: "صاحب النشاط بس اللي يقدر يغيّر ده.", failed: "ماقدرناش نحفظ.",
    current: "الحالي", noKey: (k: string) => `مستنيين المفتاح: ضيف ${k} في أسرار السيرفر (مش في الشات).`,
    status: {
      not_chosen: "لسه ماختارتش.", ready: "جاهز.", needs_consent: "محتاج موافقتك.",
      needs_paid_approval: "محتاج موافقتك على الاستخدام المدفوع.", waiting_for_key: "اتختار. مستنيين مفتاح المزود.",
      disabled_by_deployment: "اتختار، بس الذكاء الاصطناعي الخارجي مقفول على السيرفر ده.",
    } as Record<string, string>,
  },
};

export function AIChoicePanel({ api, lang, request }: { api: string; lang: Lang; request: (url: string, init?: RequestInit) => Promise<Response> }) {
  const [state, setState] = useState<ChoiceState | null>(null);
  const [picked, setPicked] = useState("none");
  const [consent, setConsent] = useState(false);
  const [approvePaid, setApprovePaid] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const isAr = lang === "ar";
  const L = isAr ? UI.ar : UI.en;

  function apply(data: ChoiceState) {
    setState(data);
    setPicked(data.choice ?? "none");
    setConsent(false);
    setApprovePaid(false);
  }

  useEffect(() => {
    request(`${api}/ai/choice`).then(async (r) => { if (r.ok) apply(await r.json()); }).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api]);

  if (!state) return null;
  const option = state.options.find((o) => o.id === picked);
  const needsConsent = !!option?.external;
  const needsPaid = option?.tier === "paid";
  const canSave = !busy && (!needsConsent || consent) && (!needsPaid || approvePaid);

  async function save() {
    setBusy(true);
    setMessage("");
    try {
      const r = await request(`${api}/ai/choice`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: picked, consent, approve_paid: approvePaid }),
      });
      if (r.status === 403) { setMessage(L.ownerOnly); return; }
      if (!r.ok) { setMessage(L.failed); return; }
      apply(await r.json());
      setMessage(L.saved);
    } catch {
      setMessage(L.failed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="ai-choice-title" data-testid="ai-choice">
      <div className="panel-head">
        <div>
          <span className="eyebrow">{L.eyebrow}</span>
          <h2 id="ai-choice-title">{L.title}</h2>
        </div>
        <span className={state.status === "ready" ? "pill good" : "pill"} data-testid="ai-status">{L.status[state.status] ?? state.status}</span>
      </div>
      <div role="radiogroup" aria-labelledby="ai-choice-title" style={{ display: "grid", gap: 8 }}>
        {state.options.map((o) => (
          <label key={o.id} style={{ display: "flex", gap: 10, alignItems: "flex-start", padding: 10, border: "1px solid #e5e0d8", borderRadius: 10 }}>
            <input type="radio" name="ai-provider" value={o.id} checked={picked === o.id}
              onChange={() => { setPicked(o.id); setConsent(false); setApprovePaid(false); setMessage(""); }} />
            <span>
              <strong>{isAr ? o.label_ar : o.label_en}</strong>{" "}
              <span className={o.tier === "free" ? "pill good" : "pill"}>{o.tier === "free" ? L.free : L.paid}</span>
              {state.choice === o.id && <> <span className="pill">{L.current}</span></>}
              <br /><small className="muted">{isAr ? o.note_ar : o.note_en}</small>
              {o.external && !o.configured && o.env_key && <><br /><small className="muted">{L.noKey(o.env_key)}</small></>}
            </span>
          </label>
        ))}
      </div>
      {needsConsent && (
        <div role="note" style={{ marginTop: 12 }}>
          <p className="disclaimer" data-testid="ai-warning">{isAr ? state.warning_ar : state.warning_en}</p>
          <label className="consent"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> {L.consent}</label>
        </div>
      )}
      {needsPaid && (
        <div role="note" style={{ marginTop: 12 }}>
          <p className="disclaimer" data-testid="ai-paid-notice">{isAr ? state.paid_notice_ar : state.paid_notice_en}</p>
          <label className="consent"><input type="checkbox" checked={approvePaid} onChange={(e) => setApprovePaid(e.target.checked)} /> {L.approvePaid}</label>
        </div>
      )}
      <div style={{ marginTop: 12, display: "flex", gap: 12, alignItems: "center" }}>
        <button className="refresh" onClick={save} disabled={!canSave}>{L.save}</button>
        {message && <small role="status">{message}</small>}
      </div>
    </section>
  );
}
