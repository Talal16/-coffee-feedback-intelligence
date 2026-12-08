import { useEffect, useState } from "react";
import { tr, type Lang } from "./i18n";

type Connection = { status: string; last_sync_at: string | null; last_error_code: string | null };
type Connector = {
  provider: string;
  enabled: boolean;
  client_id_set: boolean;
  secret_set: boolean;
  settings: Record<string, string>;
  connection: Connection;
};
type Draft = { enabled: boolean; clientId: string; secret: string; settings: Record<string, string> };

const NAMES: Record<string, string> = {
  google_business_profile: "Google Business Profile",
  google_sheets: "Google Sheets",
};
// Non-secret settings each connector needs. Keys match the server's REQUIRED_SETTINGS.
const FIELDS: Record<string, { key: string; label: string }[]> = {
  google_business_profile: [{ key: "location_parent", label: "Location (accounts/…/locations/…)" }],
  google_sheets: [
    { key: "spreadsheet_id", label: "Spreadsheet ID" },
    { key: "range", label: "Range (for example Feedback!A1:D500)" },
  ],
};

export function IntegrationsPanel({ api, apiKey, lang, request }: { api: string; apiKey: string; lang: Lang; request?: (url: string, init?: RequestInit) => Promise<Response> }) {
  const send = request ?? ((url: string, init?: RequestInit) => fetch(url, { ...init, headers: { ...(init?.headers as Record<string, string>), Authorization: `Bearer ${apiKey}` } }));
  const [items, setItems] = useState<Connector[]>([]);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [message, setMessage] = useState("");

  async function load() {
    const response = await send(`${api}/connectors`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Could not load connectors.");
    setItems(result.connectors);
  }

  useEffect(() => {
    if (apiKey) load().catch((error) => setMessage(String(error.message)));
  }, [apiKey]);

  function draftFor(c: Connector): Draft {
    return drafts[c.provider] ?? { enabled: c.enabled, clientId: "", secret: "", settings: { ...c.settings } };
  }

  function update(c: Connector, patch: Partial<Draft>) {
    setDrafts({ ...drafts, [c.provider]: { ...draftFor(c), ...patch } });
  }

  async function save(c: Connector) {
    const draft = draftFor(c);
    if (!draft.clientId.trim()) {
      setMessage(tr(lang, "Enter the client ID to save this connector."));
      return;
    }
    const body: Record<string, unknown> = {
      enabled: draft.enabled,
      client_id: draft.clientId.trim(),
      settings: draft.settings,
    };
    if (draft.secret) body.client_secret = draft.secret;
    const response = await send(`${api}/connectors/${c.provider}/config`, {
      method: "PUT",
      headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const result = await response.json();
    if (!response.ok) {
      setMessage(typeof result.detail === "string" ? result.detail : tr(lang, "Could not save."));
      return;
    }
    const next = { ...drafts };
    delete next[c.provider];
    setDrafts(next);
    setMessage(tr(lang, "Saved. The secret is stored encrypted and is not shown again."));
    await load();
  }

  function statusLabel(c: Connector): string {
    const s = c.connection.status;
    if (s === "connected") return tr(lang, "Connected");
    if (s === "failed") return `${tr(lang, "Failed")}${c.connection.last_error_code ? `: ${c.connection.last_error_code}` : ""}`;
    if (s === "revoked") return tr(lang, "Revoked");
    if (s === "pending") return tr(lang, "Pending");
    return tr(lang, "Not connected");
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <span className="eyebrow">{tr(lang, "OWNER INTEGRATIONS")}</span>
          <h2>{tr(lang, "Connect your systems")}</h2>
        </div>
      </div>
      <p>{tr(lang, "Only official connections are offered. Secrets are stored encrypted and are never shown after saving.")}</p>
      {message && <p className="status-line" role="status">{message}</p>}
      {items.map((c) => {
        const draft = draftFor(c);
        return (
          <div className="integration-card" key={c.provider}>
            <h3>{NAMES[c.provider] ?? c.provider}</h3>
            <p>
              <b>{tr(lang, "Status")}:</b> {statusLabel(c)}
              {c.connection.last_sync_at && <> · {tr(lang, "Last sync")}: {c.connection.last_sync_at}</>}
            </p>
            <p>
              {c.client_id_set ? tr(lang, "Client ID set") : tr(lang, "No client ID")} ·{" "}
              {c.secret_set ? tr(lang, "Secret stored") : tr(lang, "No secret stored")}
            </p>
            <label>
              <input type="checkbox" checked={draft.enabled}
                onChange={(e) => update(c, { enabled: e.target.checked })} />{" "}
              {tr(lang, "Enabled for this business")}
            </label>
            <label>
              {tr(lang, "Client ID")}
              <input value={draft.clientId} onChange={(e) => update(c, { clientId: e.target.value })} />
            </label>
            <label>
              {tr(lang, "Client secret (leave empty to keep the stored one)")}
              <input type="password" autoComplete="off" value={draft.secret}
                onChange={(e) => update(c, { secret: e.target.value })} />
            </label>
            {(FIELDS[c.provider] ?? []).map((f) => (
              <label key={f.key}>
                {tr(lang, f.label)}
                <input value={draft.settings[f.key] ?? ""}
                  onChange={(e) => update(c, { settings: { ...draft.settings, [f.key]: e.target.value } })} />
              </label>
            ))}
            <button className="text-button" onClick={() => save(c)}>{tr(lang, "Save")}</button>
          </div>
        );
      })}
    </section>
  );
}
