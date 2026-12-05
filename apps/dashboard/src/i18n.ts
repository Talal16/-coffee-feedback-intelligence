// Shell and Intelligence-panel strings in English and Arabic.
// Strings not listed here remain English until they are translated; the language
// switch then changes only the translated parts of the interface.
export type Lang = "en" | "ar";

export const DICT = {
  en: {
    nav_overview: "Overview", nav_feedback: "Feedback", nav_insights: "Intelligence",
    nav_actions: "Actions", nav_sources: "Data sources", nav_assistant: "Ask CFI",
    tenant_scoped: "Tenant-scoped workspace", workspace: "Workspace",
    title_overview: "Good morning.", title_feedback: "Customer feedback",
    title_insights: "Business intelligence", title_actions: "Improvement actions",
    title_assistant: "Ask your business data", title_sources: "Connected sources",
    subtitle: "Turn customer signals into measurable improvements.",
    connect_title: "Connect your CFI workspace",
    connect_help: "Enter the tenant API key configured by your administrator. It stays in this browser session only.",
    connect_button: "Connect", api_key_placeholder: "Tenant API key",
    intel_eyebrow: "ANALYSIS", intel_title: "What the validated data says",
    intel_validate: "Validate pending feedback", intel_run: "Run baseline analysis",
    intel_queue: "Queue background analysis", intel_check_job: "Check job status",
    intel_loading: "Loading analysis…", intel_empty_title: "Analysis not available",
    intel_empty_body: "Run quality validation first, then start an analysis run. Dashboard refreshes do not repeatedly call an AI model.",
    intel_records: "validated records analyzed", intel_disclaimer: "Frequent terms are not semantic themes or causal explanations.",
    intel_evidence: "Evidence", lang_switch: "العربية",
    intel_consent: "I authorize sending validated feedback to the configured Gemini Flash service for this analysis.", intel_analyze_gemini: "Analyze with Gemini Flash",
  },
  ar: {
    nav_overview: "نظرة عامة", nav_feedback: "الملاحظات", nav_insights: "التحليل",
    nav_actions: "الإجراءات", nav_sources: "مصادر البيانات", nav_assistant: "اسأل CFI",
    tenant_scoped: "مساحة عمل معزولة للعميل", workspace: "مساحة العمل",
    title_overview: "صباح الخير.", title_feedback: "ملاحظات العملاء",
    title_insights: "ذكاء الأعمال", title_actions: "إجراءات التحسين",
    title_assistant: "اسأل عن بيانات عملك", title_sources: "المصادر المتصلة",
    subtitle: "حوّل إشارات العملاء إلى تحسينات قابلة للقياس.",
    connect_title: "اربط مساحة عمل CFI",
    connect_help: "أدخل مفتاح API الخاص بالعميل الذي يزوّدك به المسؤول. يبقى هذا المفتاح في جلسة المتصفح الحالية فقط.",
    connect_button: "اتصال", api_key_placeholder: "مفتاح API للعميل",
    intel_eyebrow: "التحليل", intel_title: "ما تقوله البيانات المعتمدة",
    intel_validate: "التحقق من الملاحظات المعلقة", intel_run: "تشغيل التحليل الأساسي",
    intel_queue: "جدولة التحليل في الخلفية", intel_check_job: "التحقق من حالة المهمة",
    intel_loading: "جارٍ تحميل التحليل…", intel_empty_title: "التحليل غير متاح",
    intel_empty_body: "شغّل التحقق من الجودة أولاً، ثم ابدأ التحليل. لا تستدعي تحديثات اللوحة نموذج الذكاء الاصطناعي مراراً.",
    intel_records: "سجلات معتمدة تم تحليلها", intel_disclaimer: "المصطلحات المتكررة ليست موضوعات دلالية ولا تفسيرات سببية.",
    intel_evidence: "الأدلة", lang_switch: "English",
    intel_consent: "أوافق على إرسال الملاحظات المعتمدة إلى خدمة Gemini Flash المهيأة لهذا التحليل.", intel_analyze_gemini: "تحليل باستخدام Gemini Flash",
  },
} as const;

export type Key = keyof typeof DICT.en;

export function t(lang: Lang, key: Key): string {
  return DICT[lang][key];
}

export function initialLang(): Lang {
  try {
    return window.localStorage.getItem("cfi-lang") === "ar" ? "ar" : "en";
  } catch {
    return "en";
  }
}
