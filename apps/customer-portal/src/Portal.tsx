import { useEffect, useState } from "react";

const API = import.meta.env.VITE_CFI_API_URL || "http://localhost:8000/api/v1";

type Lang = "en" | "ar";
type View = "rate" | "thanks" | "history" | "register";
type Status = "received" | "in_progress" | "resolved";
type Message = { id: string; author: "customer" | "staff" | "rafiq"; body: string; created_at: string };
type Case = { id: string; status: Status; created_at: string; rating: number | null; text: string; photos: number; messages: Message[] };
type Branding = { business_name: string; has_logo: boolean; business_key: string };
type Saved = { token: string; name: string };

const EMOJI = ["", "😞", "🙁", "😐", "🙂", "😍"];
const MAX_PHOTO = 5 * 1024 * 1024;

// Every visible string is here in both languages. Keep the attribution line in both.
const TEXT = {
  en: {
    eyebrow: "YOUR VOICE MATTERS",
    title: "How was your experience?",
    intro: "A quick rating helps the team know what is working and what needs attention. Please do not include passwords or payment details.",
    tabRate: "Rate", tabHistory: "My feedback",
    ratingPrompt: "Tap a face",
    ratings: ["", "Not good", "Could be better", "It was okay", "Good", "Excellent"],
    commentLabel: "Anything you'd like us to know?", optional: "Optional",
    commentPlaceholder: "Tell us about your experience...",
    photo: "Add a photo", photoChange: "Change photo", photoRemove: "Remove", photoTooBig: "The photo must be 5 MB or smaller.",
    send: "Send feedback", sending: "Sending...",
    chooseRating: "Please choose a rating.", submitFailed: "We couldn't send your feedback. Please try again.",
    photoFailed: "Your feedback was sent, but the photo could not be uploaded.",
    thanksTitle: "Thank you.", thanksBody: "Rafiq passed your feedback to the team. You can follow what happens next.",
    follow: "Follow my feedback", another: "Send another",
    registerPitch: "Want to follow up on every visit? Register (optional).", registerCta: "Register",
    regTitle: "Register (optional)", regIntro: "Anonymous feedback always works. Registering lets you see all your feedback and its status on every visit.",
    name: "Your name", phone: "Mobile number", email: "Email", phoneOrEmail: "Add a mobile number or an email.",
    consentStore: (b: string) => `I agree that ${b} stores my name and contact details to follow up on my feedback.`,
    consentContact: (b: string) => `${b} may contact me about my feedback (WhatsApp or email).`,
    consentNeeded: "Please agree to storing your details, or continue without registering.",
    regSave: "Save", regSkip: "Not now", regFailed: "We couldn't register you. Check the details and try again.",
    hello: (n: string) => `Hi ${n}`,
    historyEmpty: "No feedback on this device yet.", historyTitle: "Your feedback",
    photos: (n: number) => (n === 1 ? "1 photo" : `${n} photos`),
    statuses: { received: "Received", in_progress: "Working on it", resolved: "Resolved" } as Record<Status, string>,
    you: "You", rafiq: "Rafiq", reply: "Reply", replyPlaceholder: "Write to the team...", replySend: "Send",
    replyFailed: "We couldn't send your message. Please try again.",
    forget: "Delete my details", forgetConfirm: "Delete your name and contact details? Your feedback stays, without your name.",
    forgotten: "Your details were deleted.",
    unavailable: "This feedback code is not active. Please scan the code at the counter.",
    noCode: "Scan the QR code at the business to share your feedback.",
    generic: "Something went wrong.",
    footer: "Powered by Coffee Feedback Intelligence", switchTo: "العربية",
  },
  ar: {
    eyebrow: "رأيك يهمّنا",
    title: "كانت تجربتك إزاي؟",
    intro: "تقييم سريع بيساعد الفريق يعرف إيه اللي ماشي كويس وإيه اللي محتاج اهتمام. من فضلك ما تكتبش كلمات سر أو بيانات دفع.",
    tabRate: "قيّم", tabHistory: "ملاحظاتي",
    ratingPrompt: "اختار الوش اللي يعبّر عنك",
    ratings: ["", "مش كويس", "ممكن أحسن", "عادي", "كويس", "ممتاز"],
    commentLabel: "عايز تقولّنا حاجة؟", optional: "اختياري",
    commentPlaceholder: "احكيلنا عن تجربتك...",
    photo: "أضف صورة", photoChange: "غيّر الصورة", photoRemove: "شيل", photoTooBig: "الصورة لازم تكون 5 ميجا أو أقل.",
    send: "ابعت رأيك", sending: "جارٍ الإرسال...",
    chooseRating: "من فضلك اختار تقييم.", submitFailed: "معرفناش نبعت رأيك. جرّب تاني.",
    photoFailed: "رأيك وصل، بس الصورة ما اترفعتش.",
    thanksTitle: "شكراً ليك.", thanksBody: "رفيق وصّل رأيك للفريق. تقدر تتابع اللي هيحصل.",
    follow: "تابع ملاحظاتي", another: "ابعت رأي تاني",
    registerPitch: "عايز تتابع في كل زيارة؟ سجّل (اختياري).", registerCta: "سجّل",
    regTitle: "التسجيل (اختياري)", regIntro: "تقدر دايماً تبعت رأيك من غير اسم. التسجيل بيخليك تشوف كل ملاحظاتك وحالتها في كل زيارة.",
    name: "اسمك", phone: "رقم الموبايل", email: "البريد الإلكتروني", phoneOrEmail: "أضف رقم موبايل أو بريد إلكتروني.",
    consentStore: (b: string) => `أوافق إن ${b} يحفظ اسمي وبيانات التواصل علشان يتابع ملاحظاتي.`,
    consentContact: (b: string) => `أوافق إن ${b} يتواصل معايا بخصوص ملاحظاتي (واتساب أو بريد).`,
    consentNeeded: "من فضلك وافق على حفظ بياناتك، أو كمّل من غير تسجيل.",
    regSave: "حفظ", regSkip: "مش دلوقتي", regFailed: "معرفناش نسجّلك. راجع البيانات وجرّب تاني.",
    hello: (n: string) => `أهلاً ${n}`,
    historyEmpty: "مفيش ملاحظات على الجهاز ده لسه.", historyTitle: "ملاحظاتك",
    photos: (n: number) => (n === 1 ? "صورة واحدة" : `${n} صور`),
    statuses: { received: "وصلتنا", in_progress: "بنشتغل عليها", resolved: "اتحلّت" } as Record<Status, string>,
    you: "إنت", rafiq: "رفيق", reply: "رد", replyPlaceholder: "اكتب للفريق...", replySend: "ابعت",
    replyFailed: "معرفناش نبعت رسالتك. جرّب تاني.",
    forget: "امسح بياناتي", forgetConfirm: "نمسح اسمك وبيانات التواصل؟ ملاحظاتك هتفضل من غير اسمك.",
    forgotten: "بياناتك اتمسحت.",
    unavailable: "الكود ده مش شغّال. من فضلك امسح الكود اللي عند الكاشير.",
    noCode: "امسح كود QR اللي في المكان علشان تبعت رأيك.",
    generic: "حصلت مشكلة.",
    footer: "مدعوم من Coffee Feedback Intelligence", switchTo: "English",
  },
} as const;

// Language comes from ?lang=ar or ?lang=en, else from the browser language.
function initialLang(): Lang {
  const param = new URLSearchParams(window.location.search).get("lang");
  if (param === "ar" || param === "en") return param;
  return navigator.language?.toLowerCase().startsWith("ar") ? "ar" : "en";
}

// Device storage: the QR last used (so the installed app opens on it), and per business the customer token
// and the receipts of anonymous feedback. Secrets stay on this device and are sent only in request bodies.
const store = {
  get<T>(key: string, fallback: T): T {
    try { const v = window.localStorage.getItem(key); return v ? (JSON.parse(v) as T) : fallback; } catch { return fallback; }
  },
  set(key: string, value: unknown) {
    try { window.localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode: keep going */ }
  },
  remove(key: string) {
    try { window.localStorage.removeItem(key); } catch { /* ignore */ }
  },
};

function qrToken(): string {
  const fromPath = window.location.pathname.split("/").filter(Boolean).pop() || "";
  if (fromPath && fromPath !== "q") { store.set("rafiq:last-qr", fromPath); return fromPath; }
  return store.get<string>("rafiq:last-qr", "");
}

export default function Portal() {
  const [token] = useState(qrToken);
  const [lang, setLang] = useState<Lang>(initialLang);
  const [view, setView] = useState<View>("rate");
  const [branding, setBranding] = useState<Branding | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [rating, setRating] = useState(0);
  const [text, setText] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [cases, setCases] = useState<Case[]>([]);
  const [replyOpen, setReplyOpen] = useState("");
  const [replyText, setReplyText] = useState("");
  const [reg, setReg] = useState({ name: "", phone: "", email: "", store: false, contact: false });
  const T = TEXT[lang];
  const key = branding?.business_key ?? "";
  const business = branding?.business_name || (lang === "ar" ? "النشاط" : "the business");

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  // Branding also gives the business key that scopes this device's receipts and customer token.
  async function loadBranding(): Promise<Branding | null> {
    try {
      const r = await fetch(`${API}/public/qr/${encodeURIComponent(token)}/branding`);
      if (r.status === 404) { setUnavailable(true); return null; }
      if (!r.ok) return null;
      const data: Branding = await r.json();
      setBranding(data);
      setSaved(store.get<Saved | null>(`rafiq:${data.business_key}:customer`, null));
      // A follow link (#follow=<case_id>.<receipt>) adds that feedback to this device, then the hash is removed.
      // The fragment never reaches a server; the receipt stays on this device like one created here.
      const follow = /^#follow=([0-9a-f-]{36})\.([A-Za-z0-9_-]{16,200})$/.exec(window.location.hash);
      if (follow) {
        const storeKey = `rafiq:${data.business_key}:receipts`;
        const prior = store.get<{ case_id: string; receipt: string }[]>(storeKey, []);
        if (!prior.some((x) => x.case_id === follow[1])) {
          store.set(storeKey, [{ case_id: follow[1], receipt: follow[2] }, ...prior].slice(0, 100));
        }
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
        setView("history");
      }
      return data;
    } catch {
      return null;
    }
  }

  useEffect(() => { if (token) void loadBranding(); }, [token]);

  useEffect(() => {
    if (!photo) { setPreview(""); return; }
    const url = URL.createObjectURL(photo);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photo]);

  const receipts = () => store.get<{ case_id: string; receipt: string }[]>(`rafiq:${key}:receipts`, []);
  const post = (path: string, body: unknown) =>
    fetch(`${API}/public/qr/${encodeURIComponent(token)}${path}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });

  async function loadHistory() {
    try {
      const r = await post("/history", { customer_token: saved?.token, receipts: receipts().map((x) => x.receipt) });
      if (r.ok) setCases((await r.json()).items ?? []);
    } catch { /* offline: keep what we have */ }
  }

  useEffect(() => { if (view === "history" && key) void loadHistory(); }, [view, key, saved]);

  function pickPhoto(file: File | undefined) {
    setError("");
    if (!file) return;
    if (file.size > MAX_PHOTO) { setError(T.photoTooBig); return; }
    setPhoto(file);
  }

  async function submit() {
    if (!rating) { setError(T.chooseRating); return; }
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await post("/feedback", { rating, text, customer_token: saved?.token });
      if (!response.ok) throw new Error(T.submitFailed);
      const result = await response.json();
      // If the customer was faster than the branding request, resolve the business key now so the receipt is kept.
      const bizKey = key || (await loadBranding())?.business_key || "";
      if (bizKey && result.receipt) {
        const prior = store.get<{ case_id: string; receipt: string }[]>(`rafiq:${bizKey}:receipts`, []);
        store.set(`rafiq:${bizKey}:receipts`, [{ case_id: result.case_id, receipt: result.receipt }, ...prior].slice(0, 100));
      }
      if (photo && result.case_id) {
        const form = new FormData();
        form.append("file", photo);
        form.append("receipt", result.receipt);
        const up = await fetch(`${API}/public/qr/${encodeURIComponent(token)}/cases/${result.case_id}/photo`, { method: "POST", body: form }).catch(() => null);
        if (!up || !up.ok) setNotice(T.photoFailed);
      }
      setRating(0); setText(""); setPhoto(null);
      setView("thanks");
    } catch (e) {
      setError(e instanceof Error ? e.message : T.generic);
    } finally {
      setBusy(false);
    }
  }

  async function register() {
    setError("");
    if (!reg.store) { setError(T.consentNeeded); return; }
    if (!reg.phone.trim() && !reg.email.trim()) { setError(T.phoneOrEmail); return; }
    setBusy(true);
    try {
      const r = await post("/register", {
        name: reg.name.trim(), phone: reg.phone.trim() || null, email: reg.email.trim() || null,
        consent_store: reg.store, consent_contact: reg.contact,
      });
      if (!r.ok) throw new Error(T.regFailed);
      const data = await r.json();
      const next = { token: data.customer_token, name: data.name };
      store.set(`rafiq:${key}:customer`, next);
      setSaved(next);
      setView("history");
    } catch (e) {
      setError(e instanceof Error ? e.message : T.generic);
    } finally {
      setBusy(false);
    }
  }

  async function sendReply(c: Case) {
    setError("");
    const receipt = receipts().find((r) => r.case_id === c.id)?.receipt;
    const r = await post(`/cases/${c.id}/messages`, { body: replyText.trim(), receipt, customer_token: saved?.token }).catch(() => null);
    if (!r || !r.ok) { setError(T.replyFailed); return; }
    setReplyText(""); setReplyOpen("");
    void loadHistory();
  }

  async function forget() {
    if (!saved || !window.confirm(T.forgetConfirm)) return;
    const r = await post("/forget", { customer_token: saved.token }).catch(() => null);
    if (r && (r.ok || r.status === 404)) {
      store.remove(`rafiq:${key}:customer`);
      setSaved(null);
      setNotice(T.forgotten);
      void loadHistory();
    }
  }

  const date = (iso: string) => new Date(iso).toLocaleDateString(lang === "ar" ? "ar-EG" : "en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

  return (
    <main className="portal" dir={lang === "ar" ? "rtl" : "ltr"}>
      <header className="portal-head">
        <div className="business">
          {branding?.has_logo
            ? <img className="business-logo" src={`${API}/public/qr/${encodeURIComponent(token)}/logo`} alt={branding.business_name} />
            : <b>{branding?.business_name}</b>}
        </div>
        <button type="button" className="lang-switch" onClick={() => setLang(lang === "en" ? "ar" : "en")}>{T.switchTo}</button>
      </header>

      {!token || unavailable ? <section className="thanks"><img src="/brand/state-away.svg" alt="" width={56} height={56} /><p>{token ? T.unavailable : T.noCode}</p></section> : <>
        <nav className="tabs" role="tablist">
          <button role="tab" aria-selected={view !== "history"} className={view !== "history" ? "on" : ""} onClick={() => { setView("rate"); setError(""); }}>{T.tabRate}</button>
          <button role="tab" aria-selected={view === "history"} className={view === "history" ? "on" : ""} onClick={() => { setView("history"); setError(""); }}>{T.tabHistory}</button>
        </nav>

        {view === "rate" && <>
          <span className="eyebrow">{T.eyebrow}</span>
          <h1>{T.title}</h1>
          <p className="intro">{T.intro}</p>
          <div className="faces" role="group" aria-label={lang === "ar" ? "التقييم" : "Rating"}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} type="button" aria-label={`${n} — ${T.ratings[n]}`} aria-pressed={rating === n}
                className={rating === n ? "chosen" : ""} onClick={() => setRating(n)}>{EMOJI[n]}</button>
            ))}
          </div>
          <div className="rating-label">{rating ? T.ratings[rating] : T.ratingPrompt}</div>
          <label htmlFor="comment">{T.commentLabel} <span>{T.optional}</span></label>
          <textarea id="comment" value={text} maxLength={4000} onChange={(e) => setText(e.target.value)} placeholder={T.commentPlaceholder} />
          <div className="photo-row">
            <label className="photo-pick">
              📷 {photo ? T.photoChange : T.photo}
              <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" hidden data-testid="photo-input"
                onChange={(e) => { pickPhoto(e.target.files?.[0]); e.target.value = ""; }} />
            </label>
            {preview && <span className="photo-thumb"><img src={preview} alt="" /><button type="button" onClick={() => setPhoto(null)}>{T.photoRemove}</button></span>}
          </div>
          <button className="submit" disabled={busy || !rating} onClick={submit}>{busy ? T.sending : T.send}</button>
        </>}

        {view === "thanks" && <section className="thanks">
          <img src="/brand/state-happy.svg" alt="" width={64} height={64} />
          <h1>{T.thanksTitle}</h1>
          <p>{T.thanksBody}</p>
          <button className="submit" onClick={() => setView("history")}>{T.follow}</button>
          <button className="ghost" onClick={() => setView("rate")}>{T.another}</button>
          {!saved && <div className="pitch"><p>{T.registerPitch}</p><button className="ghost" onClick={() => setView("register")}>{T.registerCta}</button></div>}
        </section>}

        {view === "register" && <section className="register">
          <h1>{T.regTitle}</h1>
          <p className="intro">{T.regIntro}</p>
          <label htmlFor="reg-name">{T.name}</label>
          <input id="reg-name" value={reg.name} maxLength={120} autoComplete="name" onChange={(e) => setReg({ ...reg, name: e.target.value })} />
          <label htmlFor="reg-phone">{T.phone} <span>{T.optional}</span></label>
          <input id="reg-phone" value={reg.phone} inputMode="tel" autoComplete="tel" dir="ltr" placeholder="01xxxxxxxxx" onChange={(e) => setReg({ ...reg, phone: e.target.value })} />
          <label htmlFor="reg-email">{T.email} <span>{T.optional}</span></label>
          <input id="reg-email" value={reg.email} type="email" autoComplete="email" dir="ltr" onChange={(e) => setReg({ ...reg, email: e.target.value })} />
          <label className="consent"><input type="checkbox" checked={reg.store} onChange={(e) => setReg({ ...reg, store: e.target.checked })} /> {T.consentStore(business)}</label>
          <label className="consent"><input type="checkbox" checked={reg.contact} onChange={(e) => setReg({ ...reg, contact: e.target.checked })} /> {T.consentContact(business)}</label>
          <button className="submit" disabled={busy || !reg.name.trim()} onClick={register}>{T.regSave}</button>
          <button className="ghost" onClick={() => setView("history")}>{T.regSkip}</button>
        </section>}

        {view === "history" && <section className="history">
          <h2>{saved ? T.hello(saved.name) : T.historyTitle}</h2>
          {cases.length === 0 ? <p className="intro">{T.historyEmpty}</p> : <ul className="cases">
            {cases.map((c) => <li key={c.id} className="case" data-testid="case">
              <div className="case-top"><span className="case-face">{EMOJI[c.rating ?? 0] || "•"}</span><small>{date(c.created_at)}{c.photos ? ` · ${T.photos(c.photos)}` : ""}</small></div>
              {c.text && <p className="case-text">{c.text}</p>}
              <ol className={`steps s-${c.status}`} aria-label={T.statuses[c.status]}>
                {(["received", "in_progress", "resolved"] as Status[]).map((s) => <li key={s} className={["received", "in_progress", "resolved"].indexOf(s) <= ["received", "in_progress", "resolved"].indexOf(c.status) ? "done" : ""}>{T.statuses[s]}</li>)}
              </ol>
              {c.messages.length > 0 && <div className="thread">
                {c.messages.map((m) => <div key={m.id} className={`bubble ${m.author}`} data-testid="message">
                  <small>{m.author === "customer" ? T.you : m.author === "rafiq" ? T.rafiq : business} · {date(m.created_at)}</small>
                  <p>{m.author === "rafiq" && <img src="/brand/state-celebrate.svg" alt="" width={18} height={18} />} {m.body}</p>
                </div>)}
              </div>}
              {replyOpen === c.id ? <div className="reply-box">
                <textarea value={replyText} maxLength={2000} onChange={(e) => setReplyText(e.target.value)} placeholder={T.replyPlaceholder} aria-label={T.reply} />
                <button className="submit" disabled={!replyText.trim()} onClick={() => sendReply(c)}>{T.replySend}</button>
              </div> : <button className="link reply-link" onClick={() => { setReplyOpen(c.id); setReplyText(""); }}>{T.reply}</button>}
            </li>)}
          </ul>}
          {!saved && <div className="pitch"><p>{T.registerPitch}</p><button className="ghost" onClick={() => setView("register")}>{T.registerCta}</button></div>}
          {saved && <button className="link" onClick={forget}>{T.forget}</button>}
        </section>}

        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="notice" role="status">{notice}</p>}
      </>}

      <footer>
        <img src="/brand/mark.svg" alt="Rafiq" width={22} height={22} />
        <span>{lang === "ar" ? "رفيق بيسمعك" : "Rafiq is listening"}</span>
        <a href="https://github.com/Talal16/-coffee-feedback-intelligence" target="_blank" rel="noopener noreferrer">{T.footer}</a>
      </footer>
    </main>
  );
}
