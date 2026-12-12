import { useEffect, useState } from "react";

const API = import.meta.env.VITE_CFI_API_URL || "http://localhost:8000/api/v1";

type Lang = "en" | "ar";

// Every visible string is here in both languages. Keep the attribution line in both.
const TEXT = {
  en: {
    eyebrow: "YOUR VOICE MATTERS",
    title: "How was your experience?",
    intro:
      "A quick rating helps the team understand what is working and what needs attention. Please do not include passwords, payment details, or sensitive personal information.",
    ratingPrompt: "Tap to rate",
    ratings: ["", "Not good", "Could be better", "It was okay", "Good", "Excellent"],
    commentLabel: "Anything you'd like us to know?",
    optional: "Optional",
    commentPlaceholder: "Tell us about your experience...",
    send: "Send feedback",
    sending: "Sending...",
    chooseRating: "Please choose a rating.",
    submitFailed: "We couldn't submit your feedback. Please try again.",
    generic: "Something went wrong.",
    thanksTitle: "Thank you.",
    thanksBody: "Your feedback helps this business improve.",
    outOf: (n: number) => `${n} out of 5`,
    footer: "Powered by Coffee Feedback Intelligence",
    switchTo: "العربية",
  },
  ar: {
    eyebrow: "رأيك يهمّنا",
    title: "كيف كانت تجربتك؟",
    intro:
      "تقييم سريع يساعد الفريق على معرفة ما يعمل جيداً وما يحتاج إلى اهتمام. يُرجى عدم إدخال كلمات مرور أو بيانات دفع أو معلومات شخصية حساسة.",
    ratingPrompt: "اضغط للتقييم",
    ratings: ["", "غير جيد", "يمكن أن يكون أفضل", "كان مقبولاً", "جيد", "ممتاز"],
    commentLabel: "هل هناك ما تود أن نعرفه؟",
    optional: "اختياري",
    commentPlaceholder: "حدّثنا عن تجربتك...",
    send: "إرسال الملاحظات",
    sending: "جارٍ الإرسال...",
    chooseRating: "يُرجى اختيار تقييم.",
    submitFailed: "تعذّر إرسال ملاحظاتك. يُرجى المحاولة مرة أخرى.",
    generic: "حدث خطأ ما.",
    thanksTitle: "شكراً لك.",
    thanksBody: "ملاحظاتك تساعد هذا النشاط على التحسّن.",
    outOf: (n: number) => `${n} من 5`,
    footer: "مدعوم من Coffee Feedback Intelligence",
    switchTo: "English",
  },
} as const;

// Language comes from ?lang=ar or ?lang=en, else from the browser language.
function initialLang(): Lang {
  const param = new URLSearchParams(window.location.search).get("lang");
  if (param === "ar" || param === "en") return param;
  return navigator.language?.toLowerCase().startsWith("ar") ? "ar" : "en";
}

export default function Portal() {
  const token = window.location.pathname.split("/").filter(Boolean).pop() || "";
  const [lang, setLang] = useState<Lang>(initialLang);
  const [rating, setRating] = useState(0);
  const [text, setText] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const T = TEXT[lang];

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  async function submit() {
    if (!rating) {
      setError(T.chooseRating);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${API}/public/qr/${encodeURIComponent(token)}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rating, text }),
      });
      if (!response.ok) throw new Error(T.submitFailed);
      setSent(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : T.generic);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="portal" dir={lang === "ar" ? "rtl" : "ltr"}>
      <img className="mark" src="/brand/2a-ra-eyes.svg" alt="Rafiq" width={42} height={42} />
      <button
        type="button"
        className="lang-switch"
        onClick={() => setLang(lang === "en" ? "ar" : "en")}
        style={{ position: "absolute", top: 12, insetInlineEnd: 12 }}
      >
        {T.switchTo}
      </button>
      {sent ? (
        <section className="thanks">
          <div className="check">✓</div>
          <h1>{T.thanksTitle}</h1>
          <p>{T.thanksBody}</p>
        </section>
      ) : (
        <>
          <span className="eyebrow">{T.eyebrow}</span>
          <h1>{T.title}</h1>
          <p className="intro">{T.intro}</p>
          <div className="stars" role="group" aria-label={lang === "ar" ? "التقييم" : "Rating"}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                aria-label={T.outOf(n)}
                className={rating >= n ? "chosen" : ""}
                onClick={() => setRating(n)}
              >
                ★
              </button>
            ))}
          </div>
          <div className="rating-label">{rating ? T.ratings[rating] : T.ratingPrompt}</div>
          <label htmlFor="comment">
            {T.commentLabel} <span>{T.optional}</span>
          </label>
          <textarea
            id="comment"
            value={text}
            maxLength={4000}
            onChange={(e) => setText(e.target.value)}
            placeholder={T.commentPlaceholder}
          />
          <button className="submit" disabled={busy || !rating} onClick={submit}>
            {busy ? T.sending : T.send}
          </button>
          {error && <p className="error">{error}</p>}
        </>
      )}
      <footer>
        <a href="https://github.com/Talal16/-coffee-feedback-intelligence" target="_blank" rel="noopener noreferrer">{T.footer}</a>
      </footer>
    </main>
  );
}
