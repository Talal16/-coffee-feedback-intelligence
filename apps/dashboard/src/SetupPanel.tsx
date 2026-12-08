import { useEffect, useState } from "react";
import type { Lang } from "./i18n";

type Step = { key: string; done: boolean };
type SetupStatus = {
  steps: Step[];
  connected_connectors: string[];
  ready_connectors: string[];
  owner_actions: string[];
};

// Plain labels for each setup step key returned by GET /api/v1/setup/status.
const LABELS: Record<string, { en: string; ar: string; hint: { en: string; ar: string } }> = {
  language: {
    en: "Choose your language",
    ar: "اختر لغتك",
    hint: { en: "Arabic or English. The dashboard opens in this language.", ar: "عربي أو English. تفتح لوحة التحكم بهذه اللغة." },
  },
  branches: {
    en: "Add your branches",
    ar: "أضف فروع نشاطك",
    hint: { en: "Tell CFI where customers give feedback.", ar: "حدّد الأماكن التي يقدّم منها العملاء ملاحظاتهم." },
  },
  products: {
    en: "Add your products or services",
    ar: "أضف منتجاتك أو خدماتك",
    hint: { en: "What customers can give feedback about.", ar: "ما الذي يمكن للعملاء تقييمه." },
  },
  feedback_imported: {
    en: "Import first feedback",
    ar: "استورد أول ملاحظات",
    hint: { en: "Upload a CSV or XLSX file, or use a QR feedback form.", ar: "ارفع ملف CSV أو XLSX، أو استخدم نموذج QR." },
  },
  connector_ready: {
    en: "Choose a connected source",
    ar: "اختر مصدرًا متصلًا",
    hint: { en: "Pick a source that has its setup complete.", ar: "اختر مصدرًا اكتمل إعداده." },
  },
  connector_connected: {
    en: "Connect a source",
    ar: "اربط مصدرًا",
    hint: { en: "You sign in to the source yourself. CFI never sees your password.", ar: "تسجّل الدخول إلى المصدر بنفسك. لا يرى CFI كلمة المرور أبدًا." },
  },
  ai_consent: {
    en: "Decide on AI analysis",
    ar: "قرّر بشأن تحليل الذكاء الاصطناعي",
    hint: { en: "Off by default. Turn it on only if you agree to AI processing of your data.", ar: "مغلق افتراضياً. فعّله فقط إذا وافقت على معالجة بياناتك بالذكاء الاصطناعي." },
  },
  first_experiment: {
    en: "Start your first improvement experiment",
    ar: "ابدأ أول تجربة تحسين",
    hint: { en: "Create one issue with a baseline and a target.", ar: "أنشئ مشكلة واحدة مع خط أساس وهدف." },
  },
  sync_enabled: {
    en: "Turn on automatic sync",
    ar: "فعّل المزامنة التلقائية",
    hint: { en: "Optional. You can turn it off at any time.", ar: "اختياري. يمكنك إيقافه في أي وقت." },
  },
};

const UI = {
  en: {
    title: "Owner setup",
    intro: "Finish these steps to start. Each one is a decision you control.",
    done: "Done",
    todo: "To do",
    remaining: (n: number) => `${n} step(s) left`,
    allDone: "Setup complete.",
    loading: "Loading setup...",
    failed: "Could not load setup.",
  },
  ar: {
    title: "إعداد النشاط",
    intro: "أكمل هذه الخطوات للبدء. كل خطوة قرار تتحكم فيه بنفسك.",
    done: "تم",
    todo: "متبقي",
    remaining: (n: number) => `متبقي ${n} خطوة`,
    allDone: "اكتمل الإعداد.",
    loading: "جارٍ تحميل الإعداد...",
    failed: "تعذر تحميل الإعداد.",
  },
} as const;

export function SetupPanel({ api, apiKey, lang, request }: { api: string; apiKey: string; lang: Lang; request?: (url: string, init?: RequestInit) => Promise<Response> }) {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [error, setError] = useState("");
  const L = lang === "ar" ? UI.ar : UI.en;
  const isAr = lang === "ar";

  useEffect(() => {
    let cancelled = false;
    (request ?? ((url: string, init?: RequestInit) => fetch(url, { ...init, headers: { ...(init?.headers as Record<string, string>), Authorization: `Bearer ${apiKey}` } })))(`${api}/setup/status`)
      .then(async (response) => {
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || "failed");
        if (!cancelled) setStatus(result);
      })
      .catch(() => { if (!cancelled) setError(L.failed); });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, apiKey]);

  if (error) return <section className="panel"><p>{error}</p></section>;
  if (!status) return <section className="panel"><p>{L.loading}</p></section>;

  const remaining = status.owner_actions.length;
  // Guided flow: the first step not yet done is the one to do next.
  const nextKey = status.steps.find((step) => !step.done)?.key;
  return (
    <section className="panel" aria-labelledby="setup-title">
      <div className="panel-head">
        <div>
          <span className="eyebrow">{isAr ? "الخطوات" : "STEPS"}</span>
          <h2 id="setup-title">{L.title}</h2>
        </div>
        <span className="muted">{remaining === 0 ? L.allDone : L.remaining(remaining)}</span>
      </div>
      <p>{L.intro}</p>
      <ol className="setup-steps" style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {status.steps.map((step) => {
          const label = LABELS[step.key];
          if (!label) return null;
          const isNext = step.key === nextKey;
          return (
            <li key={step.key} aria-current={isNext ? "step" : undefined} style={{ padding: "12px 0", borderBottom: "1px solid #e5e0d8", opacity: step.done ? 0.7 : 1 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                <strong>{isNext ? (isAr ? "التالي: " : "Next: ") : ""}{isAr ? label.ar : label.en}</strong>
                <span className={step.done ? "pill good" : "pill"}>{step.done ? L.done : L.todo}</span>
              </div>
              <small className="muted">{isAr ? label.hint.ar : label.hint.en}</small>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
