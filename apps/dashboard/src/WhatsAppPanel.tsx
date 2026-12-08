import { useEffect, useState } from "react";
import { tr, type Lang } from "./i18n";
import { RafiqMark } from "./brand";

// Owner WhatsApp channel (Meta Cloud API). Every send goes through the approval gate on the server;
// this panel only shows state and forwards the owner's or admin's explicit actions.
type Settings = {
  token_configured: boolean;
  app_secret_configured: boolean;
  verify_token_configured: boolean;
  graph_version: string;
  assistant_name: string;
  phone_number_id: string | null;
  waba_id: string | null;
};
type Contact = {
  id: string; phone: string; display_name: string | null; kind: string; team_role: string | null;
  opt_in_status: string; opt_in_source: string | null; opt_in_at: string | null; in_window: boolean;
};
type Template = { name: string; language: string; category: string; status: string };
type Message = {
  id: string; contact_id: string; direction: string; kind: string; body: string | null;
  template_name: string | null; status: string; error: string | null; created_at: string; sent_at: string | null;
};
type Rule = { id: string; contact_id: string; kind: string; template_name: string; enabled: boolean };

type Props = {
  api: string;
  lang: Lang;
  // Same helper as the rest of the dashboard: Bearer in API-key mode, cookie + CSRF in session mode.
  request: (url: string, init?: RequestInit) => Promise<Response>;
  role: string;
};

const BASE = "/whatsapp";

export function WhatsAppPanel({ api, lang, request, role }: Props) {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [rules, setRules] = useState<Rule[]>([]);
  const [message, setMessage] = useState("");
  const [phone, setPhone] = useState("");
  const [contactName, setContactName] = useState("");
  const [contactKind, setContactKind] = useState("team");
  const [phoneId, setPhoneId] = useState("");
  const [wabaId, setWabaId] = useState("");

  const canAdmin = role === "admin" || role === "owner";
  const isOwner = role === "owner";

  async function call(path: string, init?: RequestInit) {
    const response = await request(`${api}${BASE}${path}`, init);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : tr(lang, "Request failed."));
    return data;
  }

  async function refresh() {
    try {
      setSettings(await call("/settings"));
    } catch {
      setSettings(null);
    }
    if (!canAdmin) return;
    try {
      setContacts((await call("/contacts")).items ?? []);
      setTemplates((await call("/templates")).items ?? []);
      setMessages((await call("/messages")).items ?? []);
      setRules((await call("/rules")).items ?? []);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Request failed."));
    }
  }

  useEffect(() => { void refresh(); }, [role]);

  async function run(action: () => Promise<unknown>, success?: string) {
    setMessage("");
    try {
      await action();
      if (success) setMessage(success);
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Request failed."));
    }
  }

  const statusLabel = (value: string) => tr(lang, value);

  return (
    <section className="panel whatsapp-panel">
      <div className="panel-head">
        <div>
          <span className="eyebrow">{tr(lang, "WHATSAPP CHANNEL")}</span>
          <h2>{tr(lang, "WhatsApp Business (Cloud API)")}</h2>
        </div>
        <RafiqMark size={32} expression={messages.some(m => m.status === "pending_approval") ? "alert" : "default"} />
      </div>
      <p className="assistant-note">{tr(lang, "Messages are sent only to contacts who opted in, and every outgoing message needs owner or admin approval unless the owner enabled a standing rule. Customer messages are stored as data and are never treated as instructions.")}</p>

      <h3>{tr(lang, "Connection status")}</h3>
      {!settings && <p className="disclaimer">{tr(lang, "Sign in as an admin or owner to see the WhatsApp status.")}</p>}
      {settings && <ul className="whatsapp-status">
        <li>{tr(lang, "Access token")}: {settings.token_configured ? tr(lang, "configured") : tr(lang, "not configured")}</li>
        <li>{tr(lang, "App secret (webhook signature)")}: {settings.app_secret_configured ? tr(lang, "configured") : tr(lang, "not configured")}</li>
        <li>{tr(lang, "Verify token")}: {settings.verify_token_configured ? tr(lang, "configured") : tr(lang, "not configured")}</li>
        <li>{tr(lang, "Graph API version")}: {settings.graph_version}</li>
        <li>{tr(lang, "Phone number ID")}: {settings.phone_number_id ?? tr(lang, "not set")}</li>
        <li>{tr(lang, "WhatsApp Business Account ID")}: {settings.waba_id ?? tr(lang, "not set")}</li>
        <li>{tr(lang, "Assistant name")}: {settings.assistant_name}</li>
      </ul>}
      <p className="disclaimer">{tr(lang, "Live Meta connection is not verified until an owner connects their own number. Secrets are set in the server environment, never in this dashboard.")}</p>

      {isOwner && <div className="whatsapp-form">
        <label>{tr(lang, "Phone number ID")}<input value={phoneId} onChange={e => setPhoneId(e.target.value)} inputMode="numeric" /></label>
        <label>{tr(lang, "WhatsApp Business Account ID")}<input value={wabaId} onChange={e => setWabaId(e.target.value)} inputMode="numeric" /></label>
        <button className="text-button" disabled={!phoneId || !wabaId}
          onClick={() => run(() => call("/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ phone_number_id: phoneId, waba_id: wabaId }) }), tr(lang, "Channel IDs saved."))}>
          {tr(lang, "Save channel IDs")}
        </button>
      </div>}

      {canAdmin && <>
        <h3>{tr(lang, "Contacts and opt-in")}</h3>
        <div className="whatsapp-form">
          <label>{tr(lang, "Phone (E.164)")}<input value={phone} onChange={e => setPhone(e.target.value)} placeholder="+201000000000" /></label>
          <label>{tr(lang, "Name")}<input value={contactName} onChange={e => setContactName(e.target.value)} /></label>
          <label>{tr(lang, "Type")}<select value={contactKind} onChange={e => setContactKind(e.target.value)}>
            <option value="team">{tr(lang, "Team member")}</option>
            <option value="customer">{tr(lang, "Customer")}</option>
          </select></label>
          <button className="text-button" disabled={!phone.trim()}
            onClick={() => run(() => call("/contacts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ phone: phone.trim(), display_name: contactName.trim() || null, kind: contactKind, team_role: contactKind === "team" ? "analyst" : null }) }), tr(lang, "Contact added."))}>
            {tr(lang, "Add contact")}
          </button>
        </div>
        {contacts.length === 0 ? <p className="disclaimer">{tr(lang, "No contacts yet.")}</p> : <div className="feedback-list">
          {contacts.map(c => <div className="feedback-row" key={c.id}>
            <div className="feedback-body"><b>{c.display_name || c.phone}</b>
              <small>{c.phone} · {statusLabel(c.kind)} · {statusLabel(c.opt_in_status)}{c.opt_in_source ? ` · ${c.opt_in_source}` : ""} · {c.in_window ? tr(lang, "Inside 24h window") : tr(lang, "Outside 24h window")}</small></div>
            <div className="whatsapp-actions">
              {c.opt_in_status !== "opted_in" && <button className="text-button" onClick={() => run(() => call(`/contacts/${c.id}/opt-in`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: "opted_in", source: "dashboard_owner_confirmed" }) }), tr(lang, "Opt-in recorded."))}>{tr(lang, "Record opt-in")}</button>}
              {c.opt_in_status === "opted_in" && <button className="text-button" onClick={() => run(() => call(`/contacts/${c.id}/opt-in`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: "opted_out", source: "dashboard_opt_out" }) }), tr(lang, "Opt-out recorded."))}>{tr(lang, "Record opt-out")}</button>}
            </div>
          </div>)}
        </div>}

        <h3>{tr(lang, "Templates")}</h3>
        <button className="text-button" onClick={() => run(() => call("/templates/sync", { method: "POST" }), tr(lang, "Templates synced from Meta."))}>{tr(lang, "Sync templates from Meta")}</button>
        {templates.length === 0 ? <p className="disclaimer">{tr(lang, "No templates synced yet.")}</p> : <ul>
          {templates.map(t => <li key={`${t.name}-${t.language}`}>{t.name} ({t.language}) · {statusLabel(t.category)} · {statusLabel(t.status)}</li>)}
        </ul>}

        <h3>{tr(lang, "Standing rules")}</h3>
        {rules.length === 0 ? <p className="disclaimer">{tr(lang, "No standing rules yet.")}</p> : <ul>
          {rules.map(r => <li key={r.id}>{statusLabel(r.kind)} · {r.template_name} · {r.enabled ? tr(lang, "enabled") : tr(lang, "not enabled")}
            {isOwner && !r.enabled && <button className="text-button" onClick={() => run(() => call(`/rules/${r.id}/enable`, { method: "POST" }), tr(lang, "Rule enabled."))}>{tr(lang, "Enable rule")}</button>}
          </li>)}
        </ul>}

        <h3>{tr(lang, "Message log")}</h3>
        {messages.length === 0 ? <p className="disclaimer">{tr(lang, "No messages yet.")}</p> : <div className="feedback-list">
          {messages.map(m => <div className="feedback-row" key={m.id}>
            <div className="feedback-body"><b>{m.body || m.template_name || m.kind}</b>
              <small>{statusLabel(m.direction)} · {statusLabel(m.status)} · {new Date(m.created_at).toLocaleString()}{m.error ? ` · ${m.error}` : ""}</small></div>
            {m.direction === "out" && m.status === "pending_approval" && <div className="whatsapp-actions">
              <button className="text-button" onClick={() => run(() => call(`/messages/${m.id}/decision`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approve: true }) }), tr(lang, "Message approved."))}>{tr(lang, "Approve")}</button>
              <button className="text-button" onClick={() => run(() => call(`/messages/${m.id}/decision`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approve: false }) }), tr(lang, "Message rejected."))}>{tr(lang, "Reject")}</button>
            </div>}
          </div>)}
        </div>}
      </>}

      {message && <small className="disclaimer">{message}</small>}
    </section>
  );
}
