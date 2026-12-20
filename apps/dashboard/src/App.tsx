import { StaffAccess } from "./StaffAccess";
import { useEffect, useRef, useState } from "react";
import { Activity, AlertCircle, ArrowUpRight, CheckCircle2, Coffee, Database, MessageSquare, QrCode, RefreshCw, ShieldCheck, Sparkles, Store, Users } from "lucide-react";


type Branch = { id: string; name: string; address: string | null; active: boolean };
type Product = { id: string; name: string; category: string | null; active: boolean };
type Insight = { records_covered?: number; summary?: string; frequent_terms?: {term:string;count:number}[]; limitations?: string[]; evidence_ids?: string[] };
import { t, tr, initialLang, savedLang, type Lang } from "./i18n";
import { IntegrationsPanel } from "./IntegrationsPanel";
import { SetupPanel } from "./SetupPanel";
import { AIChoicePanel } from "./AIChoicePanel";
import { AcceptInvite, InvitesPanel } from "./InvitesPanel";
import { WhatsAppPanel } from "./WhatsAppPanel";
import { BrandingPanel } from "./BrandingPanel";
import { CustomersPanel } from "./CustomersPanel";
import { ActionLoopPanel, type ImprovementIssue as Issue } from "./ActionLoopPanel";
import { FeedbackInbox, WorkspaceOverview, type DashboardSummary, type Feedback } from "./Workspace";
import { ResearchHandoff } from "./ResearchHandoff";
import { CompetitorsPanel } from "./CompetitorsPanel";
import { RafiqMark } from "./brand";
const API = import.meta.env.VITE_CFI_API_URL || "http://localhost:8000/api/v1";
const LOCAL_DEMO = import.meta.env.DEV && import.meta.env.VITE_RAFIQ_SYNTHETIC_DEMO === "true"
  && ["localhost", "127.0.0.1", "[::1]"].includes(window.location.hostname)
  && ["localhost", "127.0.0.1", "[::1]"].includes(new URL(API, window.location.origin).hostname);
const LOCAL_DEMO_KEY = "dev-tenant-key";

export default function App() {
  const [apiKey, setApiKey] = useState("");
  // Google sign-in session. csrf is returned in the JSON body (not a cookie) because the dashboard and API may be cross-site.
  const [session, setSession] = useState<null | { email: string; role: string; csrf: string }>(null);
  const [signInFailed] = useState(() => new URLSearchParams(window.location.search).get("auth") === "failed");
  const [inviteToken] = useState(() => new URLSearchParams(window.location.search).get("invite") || "");
  const [evidenceId, setEvidenceId] = useState("");
  const [dashboard, setDashboard] = useState<DashboardSummary|null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [branchName, setBranchName] = useState("");
  const [branchAddress, setBranchAddress] = useState("");
  const [productName, setProductName] = useState("");
  const [productCategory, setProductCategory] = useState("");
  const [insight, setInsight] = useState<Insight | null>(null);
  const [coordinated, setCoordinated] = useState<{ summary: string } | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [lang, setLang] = useState<Lang>(initialLang);
  const languageChosen = useRef(savedLang() !== null);
  const [tab, setTab] = useState("overview");
  const [boardIssue, setBoardIssue] = useState("");
  const [boardCompleted, setBoardCompleted] = useState(false);

  function navigate(page: string) {
    setBoardIssue("");
    setBoardCompleted(page === "completed");
    setTab(page === "completed" ? "actions" : page);
  }
  const [assistantQuestion, setAssistantQuestion] = useState("");
  const [assistantAnswer, setAssistantAnswer] = useState("");
  const [assistantEvidence, setAssistantEvidence] = useState<string[]>([]);
  const [confirmExternal, setConfirmExternal] = useState(false);
  const [assistantLoading, setAssistantLoading] = useState(false);
  const [analysisConsent, setAnalysisConsent] = useState(false);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisStatus, setAnalysisStatus] = useState("");
  const [analysisJobId, setAnalysisJobId] = useState("");
  const [analysisJobStatus, setAnalysisJobStatus] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [importAuthorized, setImportAuthorized] = useState(false);
  const [sourceMessage, setSourceMessage] = useState("");
  const [qrLabel, setQrLabel] = useState("");
  const [qrBranch, setQrBranch] = useState("");
  const [qrImageUrl, setQrImageUrl] = useState("");
  const [qrMessage, setQrMessage] = useState("");
  const [issueTitle, setIssueTitle] = useState("");
  const [issueDescription, setIssueDescription] = useState("");
  const [issuePriority, setIssuePriority] = useState("medium");
  const [issueOwner, setIssueOwner] = useState("");
  const [issueMessage, setIssueMessage] = useState("");
  const [issueEvidence, setIssueEvidence] = useState<Feedback | null>(null);
  const [showIssueForm, setShowIssueForm] = useState(false);
  const [privacyMessage, setPrivacyMessage] = useState("");
  const tenantSession = useRef(0);
  const apiKeyRef = useRef("");
  // Mirrors `session` for callbacks that run outside React render (fetch helpers, load()).
  const sessionRef = useRef<null | { email: string; role: string; csrf: string }>(null);
  // Resolves once the /auth/session check has finished, so no request can leave before the CSRF token is known.
  const sessionReady = useRef<Promise<void>>(Promise.resolve());

  function hasAccess() {
    return apiKeyRef.current.trim().length > 0 || sessionRef.current !== null;
  }

  // One place for every API call. API-key mode sends Bearer (unchanged). Session mode sends
  // cookies and, on writes, the CSRF token from the /auth/session body.
  async function authFetch(url: string, init: RequestInit = {}): Promise<Response> {
    await sessionReady.current;
    const key = apiKeyRef.current.trim();
    const headers = new Headers(init.headers);
    if (key) {
      headers.set("Authorization", `Bearer ${key}`);
      return fetch(url, { ...init, headers });
    }
    headers.delete("Authorization");
    const method = (init.method ?? "GET").toUpperCase();
    if (method !== "GET" && method !== "HEAD" && sessionRef.current) {
      headers.set("X-CSRF-Token", sessionRef.current.csrf);
    }
    return fetch(url, { ...init, headers, credentials: "include" });
  }
  const loadController = useRef<AbortController | null>(null);

  function resetTenantWorkspace() {
    setIssueEvidence(null);
    setShowIssueForm(false);
    setIssueTitle("");
    setIssueDescription("");
    setIssueOwner("");
    setIssuePriority("medium");
    setIssueMessage("");
    setDashboard(null);
    setEvidenceId("");
    setIssues([]);
    setBranches([]);
    setProducts([]);
    setInsight(null);
    setError("");
    setLoading(false);
    setAnalysisStatus("");
    setAnalysisJobId("");
    setAnalysisJobStatus("");
    setAssistantAnswer("");
    setAssistantEvidence([]);
    setConfirmExternal(false);
    setAnalysisConsent(false);
    setCsvFile(null);
    setImportAuthorized(false);
    setSourceMessage("");
    setQrLabel("");
    setQrBranch("");
    if (qrImageUrl) URL.revokeObjectURL(qrImageUrl);
    setQrImageUrl("");
    setQrMessage("");
    setIssueTitle("");
    setIssueDescription("");
    setIssuePriority("medium");
    setIssueOwner("");
    setIssueMessage("");
    setPrivacyMessage("");
    setAssistantLoading(false);
    setAnalysisLoading(false);
  }

  useEffect(() => {
    sessionReady.current = fetch(`${API}/auth/session`, { credentials: "include" })
      .then(r => (r.ok ? r.json() : null))
      .then(data => {
        if (!data) return;
        const next = { email: data.email, role: data.role, csrf: data.csrf_token };
        sessionRef.current = next;
        setSession(next);
      })
      .catch(() => undefined)
      .then(() => undefined);
    if (LOCAL_DEMO) {
      void sessionReady.current.then(() => {
        if (sessionRef.current || apiKeyRef.current || tenantSession.current !== 0) return;
        changeApiKey(LOCAL_DEMO_KEY);
        void load();
      });
    }
  }, []);

  // Session mode has no API key, so load workspace data as soon as the session is known.
  useEffect(() => {
    if (session && !apiKeyRef.current.trim()) void load();
  }, [session]);

  async function signOut() {
    if (!session) return;
    try {
      await fetch(`${API}/auth/logout`, { method: "POST", credentials: "include", headers: { "X-CSRF-Token": session.csrf } });
    } finally {
      sessionRef.current = null;
      setSession(null);
      resetTenantWorkspace();
    }
  }

  function changeApiKey(value: string) {
    tenantSession.current += 1;
    apiKeyRef.current = value;
    loadController.current?.abort();
    loadController.current = null;
    setApiKey(value);
    resetTenantWorkspace();
  }

  async function load(days = dashboard?.window_days ?? 30) {
    const session = tenantSession.current;
    if (!hasAccess()) { setError(tr(lang,"Add your tenant API key to connect this dashboard.")); return; }
    loadController.current?.abort();
    const controller = new AbortController();
    loadController.current = controller;
    setLoading(true); setError("");
    try {
      const requestOptions = { signal: controller.signal };
      const [i, a, b, p, d] = await Promise.all([
        authFetch(`${API}/insights/latest`, requestOptions),
        authFetch(`${API}/issues`, requestOptions),
        authFetch(`${API}/catalog/branches`, requestOptions),
        authFetch(`${API}/catalog/products`, requestOptions),
        authFetch(`${API}/dashboard/summary?days=${days}`, requestOptions)
      ]);
      if (session !== tenantSession.current) return;
      if (!i.ok || !a.ok || !b.ok || !p.ok || !d.ok) throw new Error(tr(lang,"API connection failed. Check the API URL and tenant key."));
      const [insightResponse, issueRows, branchRows, productRows, dashboardResponse] = await Promise.all([
        i.json(), a.json(), b.json(), p.json(), d.json()
      ]);
      if (session !== tenantSession.current) return;
      setDashboard(dashboardResponse);
      setInsight(insightResponse.analysis);
      if (insightResponse.analysis_status === "queued") setAnalysisStatus(`${tr(lang,"Baseline analysis queued")} · ${insightResponse.job_id || tr(lang,"waiting for worker")}`);
      else if (insightResponse.analysis_status === "fresh") setAnalysisStatus("");
      setIssues(issueRows);
      setBranches(branchRows);
      setProducts(productRows);
    } catch (e) {
      if (session !== tenantSession.current || (e instanceof DOMException && e.name === "AbortError")) return;
      setError(e instanceof Error ? e.message : tr(lang,"Unable to load tenant data."));
    } finally {
      if (session === tenantSession.current) setLoading(false);
      if (loadController.current === controller) loadController.current = null;
    }
  }

  async function runQuality() {
    if (!hasAccess()) return;
    setAnalysisLoading(true); setAnalysisStatus(""); setError("");
    try { const response = await authFetch(`${API}/quality/validate`, {method:"POST", headers:{Authorization:`Bearer ${apiKey}`}}); const result=await response.json(); if(!response.ok) throw new Error(result.detail||tr(lang,"Quality validation failed.")); if(result.analysis_job){setAnalysisJobId(result.analysis_job.job_id);setAnalysisJobStatus(result.analysis_job.status);} setAnalysisStatus(`${result.accepted_count} ${tr(lang,"accepted")} · ${result.quarantined_count} ${tr(lang,"quarantined")}${result.analysis_job?" · "+tr(lang,"baseline analysis queued"):""}`); await load(); }
    catch(e){setError(e instanceof Error?e.message:tr(lang,"Quality validation failed."));} finally{setAnalysisLoading(false);}
  }
  async function runAnalysis(useGemini:boolean) {
    if (!hasAccess() || (useGemini && !analysisConsent)) return;
    setAnalysisLoading(true); setAnalysisStatus(""); setError("");
    try { const response=await authFetch(`${API}/analysis/run`,{method:"POST",headers:{Authorization:`Bearer ${apiKey}`,"Content-Type":"application/json"},body:JSON.stringify({confirm_external_processing:useGemini})}); const result=await response.json(); if(!response.ok) throw new Error(result.detail||tr(lang,"Analysis failed.")); setAnalysisStatus(`${tr(lang,"Analysis completed using")} ${result.provider} · ${result.records_covered} ${tr(lang,"records")}`); await load(); }
    catch(e){setError(e instanceof Error?e.message:tr(lang,"Analysis failed."));} finally{setAnalysisLoading(false);}
  }

  async function queueBaselineAnalysis() {
    if (!hasAccess()) return;
    setAnalysisLoading(true); setAnalysisStatus(""); setError("");
    try {
      const response = await authFetch(`${API}/analysis/jobs`, {
        method: "POST",
        headers: { Authorization: `Bearer ${apiKey}` }
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || tr(lang,"Could not queue analysis."));
      setAnalysisJobId(result.job_id);
      setAnalysisJobStatus(result.status);
      setAnalysisStatus(`${tr(lang,"Background analysis job")} ${result.status} · ${result.job_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : tr(lang,"Could not queue analysis."));
    } finally {
      setAnalysisLoading(false);
    }
  }

  async function refreshAnalysisJob() {
    if (!hasAccess() || !analysisJobId) return;
    try {
      const response = await authFetch(`${API}/analysis/jobs/${encodeURIComponent(analysisJobId)}`, {
        headers: { Authorization: `Bearer ${apiKey}` }
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || tr(lang,"Could not read analysis job."));
      setAnalysisJobStatus(result.status);
      setAnalysisStatus(`${tr(lang,"Background analysis job")} ${result.status} · ${tr(lang,"attempt")} ${result.attempts}/${result.max_attempts}`);
      if (result.status === "completed") await load();
      if (result.status === "failed") setError(`${tr(lang,"Analysis job failed after")} ${result.attempts} ${tr(lang,"attempts")}. ${tr(lang,"Last error")}: ${result.last_error || tr(lang,"unknown")}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : tr(lang,"Could not read analysis job."));
    }
  }

  async function importCsv() {
    if (!hasAccess() || !csvFile || !importAuthorized) return;
    setSourceMessage(tr(lang,"Importing CSV…"));
    setError("");
    try {
      const form = new FormData();
      form.append("file", csvFile);
      const response = await authFetch(`${API}/imports/${csvFile.name.toLowerCase().endsWith(".xlsx") ? "xlsx" : "csv"}?permissions_verified=true`, {
        method: "POST",
        headers: { Authorization: `Bearer ${apiKey}` },
        body: form
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || tr(lang,"CSV import failed."));
      setSourceMessage(`${tr(lang,"Import complete")}: ${result.records_collected} ${tr(lang,"collected")} · ${result.records_failed} ${tr(lang,"failed")} · ${tr(lang,"analysis pending")}`);
      setCsvFile(null);
      await load();
    } catch (e) {
      setSourceMessage("");
      setError(e instanceof Error ? e.message : tr(lang,"CSV import failed."));
    }
  }

  async function createBranch() {
    if (!hasAccess() || branchName.trim().length < 2) return;
    try {
      const response = await authFetch(`${API}/catalog/branches`, {
        method: "POST",
        headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
        body: JSON.stringify({ name: branchName.trim(), address: branchAddress.trim() || null })
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || tr(lang,"Branch creation failed."));
      setBranchName(""); setBranchAddress("");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : tr(lang,"Branch creation failed.")); }
  }

  async function createProduct() {
    if (!hasAccess() || productName.trim().length < 2) return;
    try {
      const response = await authFetch(`${API}/catalog/products`, {
        method: "POST",
        headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
        body: JSON.stringify({ name: productName.trim(), category: productCategory.trim() || null })
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || tr(lang,"Product creation failed."));
      setProductName(""); setProductCategory("");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : tr(lang,"Product creation failed.")); }
  }

  async function createQrTarget() {
    const key = apiKeyRef.current.trim();
    const session = tenantSession.current;
    if (!hasAccess() || qrLabel.trim().length < 2) return;
    setQrMessage(tr(lang,"Creating feedback QR…"));
    setError("");
    try {
      const response = await authFetch(`${API}/qr/targets`, {
        method: "POST",
        headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
        body: JSON.stringify({ label: qrLabel.trim(), branch_id: qrBranch.trim() || null })
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || tr(lang,"QR creation failed."));
      const imageResponse = await authFetch(`${API}${result.qr_image_url}`, {
        headers: { Authorization: `Bearer ${key}` }
      });
      if (!imageResponse.ok) throw new Error(tr(lang,"QR was created, but its image could not be loaded."));
      const imageBlob = await imageResponse.blob();
      if (session !== tenantSession.current) return;
      if (qrImageUrl) URL.revokeObjectURL(qrImageUrl);
      setQrImageUrl(URL.createObjectURL(imageBlob));
      setQrMessage(`${tr(lang,"QR ready")} · ${result.feedback_url}`);
      setQrLabel("");
    } catch (e) {
      if (session !== tenantSession.current) return;
      setQrMessage("");
      setError(e instanceof Error ? e.message : tr(lang,"QR creation failed."));
    }
  }

  async function createIssue() {
    if (!hasAccess() || issueTitle.trim().length < 3 || !issueDescription.trim()) return;
    const workspace = tenantSession.current;
    setIssueMessage(tr(lang,"Saving action…"));
    setError("");
    try {
      const response = await authFetch(`${API}/issues`, {
        method: "POST",
        headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          title: issueTitle.trim(),
          description: issueDescription.trim(),
          priority: issuePriority,
          owner: issueOwner.trim() || null,
          evidence_ids: issueEvidence ? [issueEvidence.id] : []
        })
      });
      const result = await response.json();
      if (workspace !== tenantSession.current) return;
      if (!response.ok) throw new Error(result.detail || tr(lang,"Could not create improvement action."));
      setIssueTitle("");
      setIssueDescription("");
      setIssueOwner("");
      setIssueEvidence(null);
      setShowIssueForm(false);
      setIssueMessage(tr(lang,"Improvement action created."));
      await load();
    } catch (e) {
      if (workspace !== tenantSession.current) return;
      setIssueMessage("");
      setError(e instanceof Error ? e.message : tr(lang,"Could not create improvement action."));
    }
  }

  async function updateIssueStatus(issue: Issue) {
    if (!hasAccess()) return;
    const status = issue.status === "resolved" ? "open" : "resolved";
    try {
      const response = await authFetch(`${API}/issues/${encodeURIComponent(issue.id)}`, {
        method: "PATCH",
        headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
        body: JSON.stringify({ status })
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || tr(lang,"Could not update action."));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : tr(lang,"Could not update action."));
    }
  }

  async function exportTenantData() {
    const key = apiKeyRef.current.trim();
    const session = tenantSession.current;
    if (!hasAccess()) return;
    setPrivacyMessage(tr(lang,"Preparing tenant data export…"));
    try {
      const response = await authFetch(`${API}/privacy/export`, {
        headers: { Authorization: `Bearer ${key}` }
      });
      if (!response.ok) throw new Error(tr(lang,"Could not export tenant data."));
      const blob = await response.blob();
      if (session !== tenantSession.current) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "cfi-data-export.json";
      link.click();
      URL.revokeObjectURL(url);
      setPrivacyMessage(tr(lang,"Tenant data export prepared."));
    } catch (e) {
      if (session !== tenantSession.current) return;
      setPrivacyMessage(e instanceof Error ? e.message : tr(lang,"Export failed."));
    }
  }

  async function askAssistant() {
    const key = apiKeyRef.current.trim();
    const session = tenantSession.current;
    if (!hasAccess() || !assistantQuestion.trim() || !confirmExternal) return;
    setAssistantLoading(true); setAssistantAnswer(""); setError("");
    try {
      const response = await authFetch(`${API}/assistant/ask`, {
        method: "POST",
        headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
        body: JSON.stringify({question: assistantQuestion, confirm_external_processing: true})
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || tr(lang,"Assistant request failed."));
      if (session !== tenantSession.current) return;
      setAssistantAnswer(payload.answer);
      setAssistantEvidence([...(payload.evidence_feedback_ids || []), ...(payload.evidence_issue_ids || [])]);
    } catch (e) {
      if (session !== tenantSession.current) return;
      setError(e instanceof Error ? e.message : tr(lang,"Assistant request failed."));
    } finally {
      if (session === tenantSession.current) setAssistantLoading(false);
    }
  }

  // Admin-only areas, matching the API: connectors, API keys, settings and governance are admin-gated.
  const ROLE_RANK: Record<string, number> = { viewer: 0, analyst: 1, admin: 2, owner: 3 };
  const ADMIN_TABS = new Set(["sources", "setup", "integrations", "whatsapp", "branding", "customers", "research"]);
  const role = session ? session.role : "owner";
  const visibleTabs = (id: string) => !ADMIN_TABS.has(id) || (ROLE_RANK[role] ?? 0) >= ROLE_RANK.admin;
  const canWrite = hasAccess() && (ROLE_RANK[role] ?? 0) >= ROLE_RANK.analyst;
  const nav = [["overview","nav_overview",Activity],["feedback","nav_feedback",MessageSquare],["insights","nav_insights",Sparkles],["actions","nav_actions",CheckCircle2],["competitors","nav_competitors",Store],["research","nav_research",Database],["sources","nav_sources",Database],["setup","nav_setup",ShieldCheck],["integrations","nav_integrations",ShieldCheck],["whatsapp","nav_whatsapp",MessageSquare],["customers","nav_customers",Users],["branding","nav_branding",QrCode],["assistant","nav_assistant",Sparkles]] as const;
  const setLanguage = (next: Lang) => {
    languageChosen.current = true;
    setLang(next);
    try { window.localStorage.setItem("cfi-lang", next); } catch { /* The current view still changes. */ }
  };

  useEffect(() => { document.documentElement.lang = lang; document.documentElement.dir = lang === "ar" ? "rtl" : "ltr"; }, [lang]);

  // Arabic analyst summary from the Data Analysis step (validated records only, no external calls).
  useEffect(() => {
    if (!apiKey || !insight || lang !== "ar") { setCoordinated(null); return; }
    authFetch(`${API}/analysis/coordinate`, { method: "POST", headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" }, body: JSON.stringify({ language: "ar" }) })
      .then((response) => (response.ok ? response.json() : null))
      .then((result) => setCoordinated(result))
      .catch(() => setCoordinated(null));
  }, [apiKey, lang, insight]);

  // Use the workspace default on first visit, until the person chooses a display language.
  useEffect(() => {
    if (!hasAccess() || languageChosen.current) return;
    const controller = new AbortController();
    authFetch(`${API}/settings/language`, { signal: controller.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((result) => {
        if (!controller.signal.aborted && !languageChosen.current && (result?.language === "ar" || result?.language === "en")) {
          setLang(result.language);
        }
      })
      .catch(() => { /* keep the local choice */ });
    return () => controller.abort();
  }, [apiKey, session]);

  return <div className="shell" dir={lang === "ar" ? "rtl" : "ltr"}>
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><RafiqMark size={38} label="Rafiq" /></span><div><b>{tr(lang,"Rafiq")}</b><small>{tr(lang,"Feedback workspace")}</small></div></div>
      <button className="lang-switch" onClick={()=>setLanguage(lang==="en"?"ar":"en")}>{t(lang,"lang_switch")}</button>
      <nav aria-label={tr(lang,"Workspace navigation")}>
        {["overview","feedback","actions","insights","assistant"].map(id=>nav.find(item=>item[0]===id)!).map(([id,key,Icon])=><button data-page={id} key={id} aria-current={tab===id?"page":undefined} className={tab===id?"active":""} onClick={()=>navigate(id)}><Icon size={17}/>{id==="actions"?tr(lang,"Action board"):id==="feedback"?tr(lang,"Customer inbox"):id==="assistant"?tr(lang,"Ask Rafiq"):t(lang,key)}</button>)}
        <details className={"workspace-menu" + (visibleTabs("setup") ? "" : " workspace-mobile-only")}>
          <summary>{tr(lang,"More tools")}</summary>
          {nav.filter(([id])=>id==="insights"||id==="assistant"||id==="competitors").map(([id,key,Icon])=>
            <button className={id==="competitors"?undefined:"workspace-mobile-only"} key={id} aria-current={tab===id?"page":undefined} onClick={()=>navigate(id)}>
              <Icon size={17}/>{id==="assistant"?tr(lang,"Ask Rafiq"):t(lang,key)}
            </button>)}
          {nav.filter(([id])=>ADMIN_TABS.has(id) && visibleTabs(id)).map(([id,key,Icon])=>
            <button key={id} aria-current={tab===id?"page":undefined} className={tab===id?"active":""} onClick={()=>navigate(id)}>
              <Icon size={17}/>{t(lang,key)}
            </button>)}
          {dashboard && !session && <button onClick={()=>changeApiKey("")}><ShieldCheck size={17}/>{tr(lang,"Disconnect API key")}</button>}
        </details>
      </nav>
      <div className="sidebar-bottom"><ShieldCheck size={16}/> {t(lang,"tenant_scoped")}</div>
    </aside>
    <main className="workspace-main">
      <header><div><h1>{tab==="overview"?tr(lang,"Quality journey"):tab==="feedback"?tr(lang,"Customer inbox"):tab==="research"?tr(lang,"Business and competitor research"):tab==="insights"?t(lang,"title_insights"):tab==="actions"?t(lang,"title_actions"):tab==="assistant"?tr(lang,"Ask Rafiq"):tab==="integrations"?t(lang,"title_integrations"):tab==="setup"?t(lang,"nav_setup"):tab==="whatsapp"?t(lang,"nav_whatsapp"):tab==="branding"?t(lang,"nav_branding"):tab==="customers"?t(lang,"nav_customers"):tab==="competitors"?t(lang,"nav_competitors"):t(lang,"title_sources")}</h1></div><button className="refresh" onClick={()=>void load()} disabled={loading}><RefreshCw size={16} className={loading?"spin":""}/> {tr(lang,"Refresh")}</button></header>
      {inviteToken && !session && <AcceptInvite api={API} lang={lang} token={inviteToken} />}
      {(session || !dashboard) && <div className="session-bar">
        {session
          ? <><span>{t(lang,"signed_in_as")} {session.email} · {session.role}</span><button onClick={signOut}>{t(lang,"sign_out")}</button></>
          : <a className="google-sign-in" href={`${API}/auth/google/start`}>{t(lang,"sign_in_google")}</a>}
        {signInFailed && !session && <span className="session-error">{t(lang,"sign_in_failed")}</span>}
      </div>}
      {!dashboard && <section className="connect"><div><b>{t(lang,"connect_title")}</b><p>{t(lang,"connect_help")}</p></div><div className="key-form"><input type="password" value={apiKey} onChange={e=>changeApiKey(e.target.value)} placeholder={t(lang,"api_key_placeholder")}/><button onClick={()=>void load()} disabled={loading}>{t(lang,"connect_button")}</button></div></section>}
      {error && <div className="error"><AlertCircle size={17}/>{error}</div>}

      {tab==="overview" && dashboard && <>
        {LOCAL_DEMO && apiKey === LOCAL_DEMO_KEY &&
          <p className="demo-banner">{tr(lang,"Synthetic sample workspace")}</p>}
        <WorkspaceOverview lang={lang} summary={dashboard} issues={issues} branches={branches} loading={loading}
          navigate={navigate} canReviewResearch={visibleTabs("research")}
          openIssue={id=>{setBoardIssue(id);setBoardCompleted(false);setTab("actions");}}
          setPeriod={days=>void load(days)}
          openEvidence={id=>{setEvidenceId(id);setTab("feedback");}} />
      </>}
      {tab==="feedback" && dashboard && <FeedbackInbox key={tenantSession.current} api={API} lang={lang} request={authFetch}
        branches={branches} revision={dashboard.generated_at} selectedId={evidenceId} setSelectedId={setEvidenceId}
        draft={canWrite ? record=>{setIssueEvidence(record);setShowIssueForm(true);navigate("actions");} : undefined} />}

      {tab==="insights" && <section className="panel"><div className="panel-head"><div><span className="eyebrow">{t(lang,"intel_eyebrow")}</span><h2>{t(lang,"intel_title")}</h2></div><Sparkles size={18}/></div><div className="analysis-controls"><button className="text-button" onClick={runQuality} disabled={analysisLoading||!apiKey}>{t(lang,"intel_validate")}</button><button className="text-button" onClick={()=>runAnalysis(false)} disabled={analysisLoading||!apiKey}>{t(lang,"intel_run")}</button><button className="text-button" onClick={queueBaselineAnalysis} disabled={analysisLoading||!apiKey}>{t(lang,"intel_queue")}</button>{analysisJobId&&<button className="text-button" onClick={refreshAnalysisJob} disabled={analysisLoading||analysisJobStatus==="completed"}>{t(lang,"intel_check_job")}</button>}<label className="consent"><input type="checkbox" checked={analysisConsent} onChange={e=>setAnalysisConsent(e.target.checked)}/> {t(lang,"intel_consent")}</label><button className="refresh" onClick={()=>runAnalysis(true)} disabled={analysisLoading||!apiKey||!analysisConsent}>{analysisLoading?tr(lang,"Analyzing…"):t(lang,"intel_analyze_gemini")}</button>{analysisStatus&&<small className="disclaimer">{analysisStatus}</small>}</div>
        {!insight?(analysisLoading?<div className="empty loading" role="status" aria-live="polite"><Sparkles size={24}/><b>{t(lang,"intel_loading")}</b></div>:<div className="empty"><Sparkles size={24}/><b>{t(lang,"intel_empty_title")}</b><p>{t(lang,"intel_empty_body")}</p></div>):<><div className="insight-number">{insight.records_covered ?? 0}<small>{t(lang,"intel_records")}</small></div><p className="insight-summary">{insight.summary?tr(lang,insight.summary):""}</p>{lang==="ar" && coordinated?.summary && <p className="insight-summary" lang="ar" dir="rtl">{coordinated.summary}</p>}{insight.frequent_terms?.map(t=><div className="term" key={t.term}><span>{t.term}</span><b>{t.count}</b></div>)}<section className="evidence" aria-label={tr(lang,"Evidence for this analysis")}><b>{t(lang,"intel_evidence")}</b><p className="evidence-note">{insight.evidence_ids?.length ?? 0} {tr(lang,"validated feedback IDs are cited (sample up to 100). Each ID links to a source record in the feedback list.")}</p><ul className="evidence-ids">{(insight.evidence_ids ?? []).slice(0,10).map(id=><li key={id}><button className="workspace-link" onClick={()=>{setEvidenceId(id);setTab("feedback");}}><code>{id}</code></button></li>)}</ul></section>{insight.limitations?.length ? <ul className="limits">{insight.limitations.map(l=><li key={l}>{tr(lang,l)}</li>)}</ul> : null}<small className="disclaimer">{t(lang,"intel_disclaimer")}</small></>}
      </section>}

      {tab==="actions" && hasAccess() && <div className={"action-workspace" + (showIssueForm ? " drafting" : "")}>
        {canWrite && <details className="work-proposal" open={showIssueForm} onToggle={event=>setShowIssueForm(event.currentTarget.open)}>
          <summary>{tr(lang,"Draft action")}</summary>
        <div className="issue-create">
          {issueEvidence && <p>{tr(lang,"Linked feedback")}: <bdi>{issueEvidence.text || issueEvidence.id}</bdi></p>}
          <label>{tr(lang,"Problem to address")}<input maxLength={240} value={issueTitle} onChange={e=>setIssueTitle(e.target.value)} placeholder={tr(lang,"Action title (at least 3 characters)")}/></label>
          <label>{tr(lang,"Proposed change")}<textarea maxLength={10000} value={issueDescription} onChange={e=>setIssueDescription(e.target.value)} placeholder={tr(lang,"Describe the customer problem and intended fix…")}/></label>
          <div className="key-form">
            <select value={issuePriority} onChange={e=>setIssuePriority(e.target.value)}><option value="low">{tr(lang,"Low priority")}</option><option value="medium">{tr(lang,"Medium priority")}</option><option value="high">{tr(lang,"High priority")}</option><option value="critical">{tr(lang,tr(lang,"Critical priority"))}</option></select>
            <input value={issueOwner} onChange={e=>setIssueOwner(e.target.value)} placeholder={tr(lang,tr(lang,"Owner (optional)"))}/>
            <button onClick={createIssue} style={{whiteSpace:"nowrap"}} disabled={!canWrite||issueTitle.trim().length<3||!issueDescription.trim()}>{tr(lang,"Create action")}</button>
          </div>
          {issueMessage&&<small className="disclaimer">{issueMessage}</small>}
        </div>
        </details>}
        {issueMessage && <p role="status">{issueMessage}</p>}
        <ActionLoopPanel key={tenantSession.current + ":" + boardIssue + ":" + boardCompleted} focusIssue={boardIssue} completedFirst={boardCompleted} api={API} lang={lang} request={authFetch} role={role} branches={branches} issues={issues}
          revision={dashboard?.generated_at} reloadWorkspace={()=>load()}
          openEvidence={id=>{setEvidenceId(id);setTab("feedback");}} />
        {canWrite && issues.length > 0 && <details className="work-archive"><summary>{tr(lang,"Manage action status")}</summary>
          {issues.map(issue=><div className="feedback-row" key={issue.id}><span className="feedback-body">{issue.title}</span>
            <button className="text-button" onClick={()=>updateIssueStatus(issue)}>{issue.status==="resolved"?tr(lang,"Reopen"):tr(lang,"Mark resolved")}</button></div>)}
        </details>}
      </div>}

      {tab==="sources" && <>
        <section className="panel">
          <div className="panel-head"><div><span className="eyebrow">{tr(lang,"AUTHORIZED DATA IMPORT")}</span><h2>{tr(lang,"Import customer feedback")}</h2></div><Database size={18}/></div>
          <p className="assistant-note">{tr(lang,"Upload a CSV or XLSX file with rating and text columns. Optional columns: external_id, branch_id, product_id, occurred_at. XLSX formulas are rejected. Maximum size: 5 MB.")}</p>
          <div className="key-form"><input type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={e=>setCsvFile(e.target.files?.[0] || null)}/><button onClick={importCsv} disabled={!apiKey||!csvFile||!importAuthorized}>{tr(lang,"Import CSV")}</button></div>
          <label className="consent"><input type="checkbox" checked={importAuthorized} onChange={e=>setImportAuthorized(e.target.checked)}/> {tr(lang,"I confirm I am authorized to import this business feedback into this CFI workspace.")}</label>
          {sourceMessage&&<small className="disclaimer">{sourceMessage}</small>}
        </section>
        <section className="panel">
          <div className="panel-head"><div><span className="eyebrow">{tr(lang,"CUSTOMER FEEDBACK PORTAL")}</span><h2>{tr(lang,"Create a branch QR code")}</h2></div><Coffee size={18}/></div>
          <p className="assistant-note">{tr(lang,"Create a dynamic QR code that opens the anonymous customer feedback form. Print and place it at the relevant branch.")}</p>
          <div className="key-form"><input value={qrLabel} onChange={e=>setQrLabel(e.target.value)} placeholder={tr(lang,tr(lang,"QR label (e.g. Nasr City counter)"))}/><select value={qrBranch} onChange={e=>setQrBranch(e.target.value)}><option value="">{tr(lang,"No branch selected")}</option>{branches.map(branch=><option key={branch.id} value={branch.id}>{branch.name}</option>)}</select><button onClick={createQrTarget} disabled={!apiKey||qrLabel.trim().length<2}>{tr(lang,"Create QR")}</button></div>
          {qrMessage&&<small className="disclaimer">{qrMessage}</small>}
          {qrImageUrl&&<div className="qr-preview"><img src={qrImageUrl} alt={tr(lang,"Customer feedback QR code")}/><a href={qrImageUrl} download="cfi-feedback-qr.png">{tr(lang,"Download QR PNG")}</a></div>}
        </section>
        <section className="panel">
          <div className="panel-head"><div><span className="eyebrow">{tr(lang,"BUSINESS CATALOG")}</span><h2>{tr(lang,"Branches and products")}</h2></div><Database size={18}/></div>
          <div className="issue-create"><b>{tr(lang,"Add a branch")}</b><div className="key-form"><input value={branchName} onChange={e=>setBranchName(e.target.value)} placeholder={tr(lang,tr(lang,"Branch name"))}/><input value={branchAddress} onChange={e=>setBranchAddress(e.target.value)} placeholder={tr(lang,tr(lang,"Address (optional)"))}/><button onClick={createBranch} disabled={!apiKey||branchName.trim().length<2}>{tr(lang,"Add branch")}</button></div>
          <small className="disclaimer">{branches.length} {tr(lang,"active branches")} · {branches.map(x=>x.name).join(", ") || tr(lang,"No branches yet")}</small></div>
          <div className="issue-create"><b>{tr(lang,"Add a product")}</b><div className="key-form"><input value={productName} onChange={e=>setProductName(e.target.value)} placeholder={tr(lang,tr(lang,"Product name"))}/><input value={productCategory} onChange={e=>setProductCategory(e.target.value)} placeholder={tr(lang,tr(lang,"Category (optional)"))}/><button onClick={createProduct} disabled={!apiKey||productName.trim().length<2}>{tr(lang,"Add product")}</button></div>
          <small className="disclaimer">{products.length} {tr(lang,"active products")} · {products.map(x=>x.name).join(", ") || tr(lang,"No products yet")}</small></div>
        </section>
        <section className="panel">
          <div className="panel-head"><div><span className="eyebrow">{tr(lang,"DATA CONTROL")}</span><h2>{tr(lang,"Export workspace data")}</h2></div><ShieldCheck size={18}/></div>
          <p className="assistant-note">{tr(lang,"Download tenant feedback and raw source payloads, analysis, actions, QR targets, branches and products as JSON.")}</p>
          <button className="text-button" onClick={exportTenantData} disabled={!apiKey}>{tr(lang,"Export workspace data")}</button>
          {privacyMessage&&<small className="disclaimer">{privacyMessage}</small>}
        </section>
        <section className="panel"><div className="panel-head"><div><span className="eyebrow">{tr(lang,"CONNECTORS")}</span><h2>{tr(lang,"Other data sources")}</h2></div><Database size={18}/></div><div className="empty"><Database size={24}/><b>{tr(lang,"Official connector catalog")}</b><p>{tr(lang,"POS, social, messaging, app-store, CRM and Drive connectors require official provider access. No unauthorized scraping or access is performed. See docs/integrations/CONNECTOR_CATALOG.md.")}</p></div></section>
      </>}

      {tab==="research" && dashboard && visibleTabs("research") &&
        <ResearchHandoff key={tenantSession.current} api={API} lang={lang} request={authFetch} revision={dashboard.generated_at}
          openEvidence={id=>{setEvidenceId(id);setTab("feedback");}} navigate={navigate} onCompleted={()=>void load()} />}
      {tab==="setup" && <SetupPanel api={API} apiKey={apiKey} lang={lang} request={authFetch} />}
      {tab==="setup" && <AIChoicePanel api={API} lang={lang} request={authFetch} />}
      {tab==="setup" && dashboard && visibleTabs("setup") && <StaffAccess key={tenantSession.current} api={API} lang={lang} request={authFetch} branches={branches} />}
      {tab==="setup" && <InvitesPanel api={API} lang={lang} request={authFetch} />}
      {tab==="integrations" && <IntegrationsPanel api={API} apiKey={apiKey} lang={lang} request={authFetch} />}
      {tab==="whatsapp" && <WhatsAppPanel api={API} lang={lang} request={authFetch} role={role} />}
      {tab==="competitors" && <CompetitorsPanel api={API} lang={lang} request={authFetch} role={role} onOpenActions={() => { void load(); setTab("actions"); }} />}
      {tab==="customers" && <CustomersPanel api={API} lang={lang} request={authFetch} role={role} />}
      {tab==="branding" && <BrandingPanel api={API} lang={lang} request={authFetch} role={role} />}
      {tab==="assistant" && <section className="panel assistant-panel"><div className="panel-head"><div><span className="eyebrow">{tr(lang,"READ-ONLY BUSINESS ASSISTANT")}</span><h2>{tr(lang,"Ask questions about your feedback")}</h2></div><RafiqMark size={32} expression={assistantLoading?"thinking":"default"} label="Rafiq" /></div><p className="assistant-note">{tr(lang,"Questions are answered using a limited, tenant-scoped set of recent feedback, issues and the latest analysis. The assistant cannot change records.")}</p><textarea className="assistant-input" value={assistantQuestion} onChange={e=>setAssistantQuestion(e.target.value)} placeholder={tr(lang,tr(lang,"What are the most common problems customers are reporting?"))}/><label className="consent"><input type="checkbox" checked={confirmExternal} onChange={e=>setConfirmExternal(e.target.checked)}/> {tr(lang,"I understand selected business feedback and issue data will be sent to the configured OpenAI service to answer this question.")}</label><button className="refresh" onClick={askAssistant} disabled={assistantLoading||!apiKey||!assistantQuestion.trim()||!confirmExternal}>{assistantLoading?tr(lang,"Thinking…"):tr(lang,"Ask CFI")}</button>{assistantAnswer&&<div className="assistant-answer"><b>{tr(lang,"Answer")}</b><p>{assistantAnswer}</p><small>{tr(lang,"Available evidence IDs")}: {assistantEvidence.length?assistantEvidence.join(", "):tr(lang,"No evidence IDs returned")}</small></div>}</section>}

      <footer><a href="https://github.com/Talal16/-coffee-feedback-intelligence">{tr(lang,"Powered by Coffee Feedback Intelligence")}</a> <span>{tr(lang,"Initiated and led by Talal Ibrahim")}</span></footer>
    </main>
  </div>;
}
