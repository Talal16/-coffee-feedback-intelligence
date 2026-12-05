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

// English text used as the key; Arabic equivalents for JSX text nodes.
export const AR_TEXT: Record<string, string> = {
  "Deploy on Railway": "النشر على Railway",
  "Eligible new accounts may get $20 credits": "قد تحصل الحسابات الجديدة المؤهلة على رصيد 20 دولاراً",
  "FEEDBACK INTELLIGENCE / WORKSPACE": "ذكاء الملاحظات / مساحة العمل",
  "Feedback records": "سجلات الملاحظات",
  "Imported and available": "مستوردة ومتاحة",
  "Average rating": "متوسط التقييم",
  "Based on rated feedback": "بناءً على الملاحظات المقيّمة",
  "Validated records": "سجلات معتمدة",
  "Passed quality checks": "اجتازت فحوص الجودة",
  "Open issues": "مشكلات مفتوحة",
  "Awaiting resolution": "بانتظار الحل",
  "CUSTOMER VOICE": "صوت العميل",
  "View feedback": "عرض الملاحظات",
  "View feedback ": "عرض الملاحظات",
  "No feedback imported yet": "لم يتم استيراد أي ملاحظات بعد",
  "Connect an authorized source or submit feedback through the API. Real records will appear here; no demo data is generated.": "اربط مصدراً معتمداً أو أرسل ملاحظات عبر API. ستظهر السجلات الحقيقية هنا، ولا تُنشأ بيانات تجريبية.",
  "IMPROVEMENT TRACKER": "متابعة التحسين",
  "Issues and assigned actions": "المشكلات والإجراءات المسندة",
  "Create an improvement action": "إنشاء إجراء تحسين",
  "Low priority": "أولوية منخفضة",
  "Medium priority": "أولوية متوسطة",
  "High priority": "أولوية عالية",
  "Critical priority": "أولوية حرجة",
  "Create action": "إنشاء إجراء",
  "No actions recorded": "لا توجد إجراءات مسجلة",
  "When an issue is identified, create an action above and assign an owner to track improvement.": "عند تحديد مشكلة، أنشئ إجراءً أعلاه وأسند له مالكاً لمتابعة التحسين.",
  "AUTHORIZED DATA IMPORT": "استيراد بيانات معتمد",
  "Import customer feedback": "استيراد ملاحظات العملاء",
  "Upload a CSV or XLSX file with rating and text columns. Optional columns: external_id, branch_id, product_id, occurred_at. XLSX formulas are rejected. Maximum size: 5 MB.": "ارفع ملف CSV أو XLSX يحتوي على عمودي rating وtext. الأعمدة الاختيارية: external_id وbranch_id وproduct_id وoccurred_at. تُرفض صيغ XLSX. الحجم الأقصى: 5 ميغابايت.",
  "Import CSV": "استيراد CSV",
  "CUSTOMER FEEDBACK PORTAL": "بوابة ملاحظات العملاء",
  "Create a branch QR code": "إنشاء رمز QR لفرع",
  "Create a dynamic QR code that opens the anonymous customer feedback form. Print and place it at the branch.": "أنشئ رمز QR ديناميكياً يفتح نموذج ملاحظات مجهول للعملاء. اطبعه وضعه في الفرع.",
  "Create a dynamic QR code that opens the anonymous customer feedback form. Print and place it at the relevant branch.": "أنشئ رمز QR ديناميكياً يفتح نموذج ملاحظات مجهول للعملاء. اطبعه وضعه في الفرع المعني.",
  "No branch selected": "لم يتم اختيار فرع",
  "Create QR": "إنشاء QR",
  "Download QR PNG": "تنزيل QR بصيغة PNG",
  "BUSINESS CATALOG": "كتالوج الأعمال",
  "Branches and products": "الفروع والمنتجات",
  "Add a branch": "إضافة فرع",
  "Add branch": "إضافة فرع",
  "Add a product": "إضافة منتج",
  "Add product": "إضافة منتج",
  "DATA CONTROL": "التحكم بالبيانات",
  "Export workspace data": "تصدير بيانات مساحة العمل",
  "Export workspace data ": "تصدير بيانات مساحة العمل",
  "Download tenant feedback and raw source payloads, analysis, actions, QR targets, branches and products as JSON.": "تنزيل ملاحظات العميل والحمولات الأصلية والتحليل والإجراءات وأهداف QR والفروع والمنتجات بصيغة JSON.",
  "CONNECTORS": "الموصلات",
  "Other data sources": "مصادر بيانات أخرى",
  "Official connector catalog": "كتالوج الموصلات الرسمية",
  "POS, social, messaging, app-store, CRM and Drive connectors require official provider access. Not connected in this workspace.": "موصلات نقاط البيع ووسائل التواصل والرسائل والمتاجر وCRM وDrive تتطلب وصولاً رسمياً من المزوّد. غير متصلة في مساحة العمل هذه.",
  "POS, social, messaging, app-store, CRM and Drive connectors require official provider access. No unauthorized scraping or access is performed. See docs/integrations/CONNECTOR_CATALOG.md.": "موصلات نقاط البيع ووسائل التواصل والرسائل والمتاجر وCRM وDrive تتطلب وصولاً رسمياً من المزوّد. لا يتم أي كشط أو وصول غير مصرّح به. راجع docs/integrations/CONNECTOR_CATALOG.md.",
  "READ-ONLY BUSINESS ASSISTANT": "مساعد أعمال للقراءة فقط",
  "Ask questions about your feedback": "اطرح أسئلة عن ملاحظاتك",
  "Questions are answered using a limited, tenant-scoped set of recent feedback, issues and the latest analysis.": "تُجاب الأسئلة باستخدام مجموعة محدودة ومعزولة للعميل من الملاحظات الحديثة والمشكلات وأحدث تحليل.",
  "Questions are answered using a limited, tenant-scoped set of recent feedback, issues and the latest analysis. The assistant cannot change records.": "تُجاب الأسئلة باستخدام مجموعة محدودة ومعزولة للعميل من الملاحظات الحديثة والمشكلات وأحدث تحليل. لا يمكن للمساعد تغيير السجلات.",
  "Answer": "الإجابة",
};

export function tr(lang: Lang, text: string): string {
  return lang === "ar" ? (AR_TEXT[text] ?? text) : text;
}
