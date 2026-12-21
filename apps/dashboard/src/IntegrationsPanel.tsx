import { useEffect, useState } from "react";
import { tr, type Lang } from "./i18n";

type Connection = { status: string; last_sync_at: string | null; last_error_code: string | null };
type OwnerView = {
  provider: string;
  enabled: boolean;
  ready_to_connect: boolean;
  missing: string[];
  permission: { scopes: string[]; operations: string[]; scope_is_broader_than_use: boolean };
  prerequisites: string[];
  locations_selected: number;
  collection_authorized: boolean;
  connection: Connection;
};
type Connector = { provider: string; owner: OwnerView };
type Place = { parent: string; title: string; address: string; reason?: string };
type Listing = {
  locations: Place[];
  excluded: Place[];
  partial: boolean;
  branches: { id: string; name: string }[];
  selections: { parent: string; branch_id: string }[];
  collection_authorized: boolean;
};

const NAMES: Record<string, string> = {
  google_business_profile: "Google Business Profile",
  google_sheets: "Google Sheets",
};
// Plain words for what Rafiq does with each grant. Codes come from the server.
const OPERATIONS: Record<string, string> = {
  list_accounts: "List the business accounts you manage",
  list_locations: "List the locations in those accounts",
  read_reviews: "Read reviews of the locations you choose",
  read_selected_range: "Read the one range you choose",
};
const PREREQUISITES: Record<string, string> = {
  gbp_api_access_approved: "Google must approve API access for this Rafiq deployment first.",
  verified_managed_location: "Each location must be verified and managed by you on Google.",
};
const MISSING: Record<string, string> = {
  deployment_not_enabled: "Not offered on this deployment yet. Ask your Rafiq operator.",
  operator_credentials_missing: "Your Rafiq operator has not finished the setup for this connection.",
};
const RESULTS: Record<string, string> = {
  connected: "Connected.",
  authorization_denied: "You declined on the provider's page. Nothing was connected.",
  scope_not_granted: "Not connected: a required permission was unticked. Nothing was kept.",
  scope_not_confirmed: "Not connected: the provider did not confirm the permission. Nothing was kept.",
  browser_mismatch: "Not connected: please finish in the same browser where you pressed Connect.",
  initiator_not_valid: "Not connected: your sign-in ended. Sign in and try again.",
  invalid_state: "Not connected: this link is old. Press Connect again.",
  no_pending_authorization: "Not connected: this link was already used. Press Connect again.",
  authorization_expired: "Not connected: the link expired. Press Connect again.",
  gbp_api_access_not_approved: "Google has not approved API access for this deployment yet.",
};

export function IntegrationsPanel({ api, apiKey, lang, request }: { api: string; apiKey: string; lang: Lang; request?: (url: string, init?: RequestInit) => Promise<Response> }) {
  const send = request ?? ((url: string, init?: RequestInit) => fetch(url, { ...init, headers: { ...(init?.headers as Record<string, string>), Authorization: `Bearer ${apiKey}` } }));
  const [items, setItems] = useState<Connector[]>([]);
  const [message, setMessage] = useState("");
  const [listing, setListing] = useState<Listing | null>(null);
  const [choices, setChoices] = useState<Record<string, { branch: string; confirmed: boolean }>>({});
  const [collect, setCollect] = useState(false);

  const say = (code: string) => setMessage(tr(lang, RESULTS[code] ?? code));

  async function load() {
    const response = await send(`${api}/connectors`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Could not load connectors.");
    setItems(result.connectors);
  }

  useEffect(() => {
    // Returning from the provider: show the short result, then remove it from the address bar.
    const params = new URLSearchParams(window.location.search);
    const result = params.get("connector_result");
    if (result) {
      say(result);
      params.delete("connector_result");
      params.delete("connector");
      const rest = params.toString();
      window.history.replaceState(null, "", window.location.pathname + (rest ? `?${rest}` : ""));
    }
    if (apiKey) load().catch((error) => setMessage(String(error.message)));
  }, [apiKey]);

  async function post(url: string, init: RequestInit = {}) {
    const response = await send(url, { ...init, headers: { ...(init.headers as Record<string, string>), "Content-Type": "application/json" } });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "failed");
    return result;
  }

  async function setEnabled(c: Connector, enabled: boolean) {
    try { await post(`${api}/connectors/${c.provider}/enabled`, { method: "PUT", body: JSON.stringify({ enabled }) }); await load(); }
    catch (error) { say(String((error as Error).message)); }
  }

  async function connect(c: Connector) {
    try {
      const result = await post(`${api}/connectors/${c.provider}/authorize`, { method: "POST" });
      // Same tab: the provider's consent page, then back here.
      window.location.assign(result.authorization_url);
    } catch (error) { say(String((error as Error).message)); }
  }

  async function disconnect(c: Connector) {
    if (!window.confirm(tr(lang, "Disconnect? Rafiq will ask the provider to revoke access and delete the stored access, location choices and collection consent."))) return;
    try {
      const result = await post(`${api}/connectors/${c.provider}/disconnect`, { method: "POST" });
      setMessage(result.provider_revocation === "revoked"
        ? tr(lang, "Disconnected. The provider confirmed the access was revoked.")
        : tr(lang, "Disconnected here. Please also remove Rafiq's access in your provider account settings."));
      setListing(null);
      await load();
    } catch (error) { say(String((error as Error).message)); }
  }

  async function openLocations() {
    try {
      const result: Listing = await post(`${api}/connectors/google_business_profile/locations`, { method: "GET" });
      setListing(result);
      const next: Record<string, { branch: string; confirmed: boolean }> = {};
      for (const s of result.selections) next[s.parent] = { branch: s.branch_id, confirmed: true };
      setChoices(next);
      setCollect(result.collection_authorized);
    } catch (error) { say(String((error as Error).message)); }
  }

  async function saveLocations() {
    const selections = Object.entries(choices)
      .filter(([, v]) => v.branch)
      .map(([parent, v]) => ({ parent, branch_id: v.branch, confirmed: v.confirmed }));
    try {
      const result = await post(`${api}/connectors/google_business_profile/locations`, {
        method: "PUT", body: JSON.stringify({ selections, collection_authorized: collect }),
      });
      setMessage(result.collection_authorized
        ? tr(lang, "Saved. Reviews will be collected only for the locations you confirmed.")
        : tr(lang, "Saved. Collection is off until you authorize it."));
      await load();
    } catch (error) {
      const code = String((error as Error).message);
      setMessage(code === "mapping_not_confirmed" ? tr(lang, "Tick “this is my branch” for every location you map.") : tr(lang, RESULTS[code] ?? code));
    }
  }

  function statusLabel(c: Connection): string {
    const s = c.status;
    if (s === "connected") return tr(lang, "Connected");
    if (s === "failed") return `${tr(lang, "Failed")}${c.last_error_code ? `: ${c.last_error_code}` : ""}`;
    if (s === "revoked") return tr(lang, "Disconnected");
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
      <p>{tr(lang, "Only official connections. You sign in on the provider's own page; Rafiq never sees your password.")}</p>
      {message && <p className="status-line" role="status">{message}</p>}
      {items.map(({ provider, owner }) => {
        const c = { provider, owner } as Connector;
        const connected = owner.connection.status === "connected" || owner.connection.status === "failed";
        return (
          <div className="integration-card" key={provider}>
            <h3>{NAMES[provider] ?? provider}</h3>
            <p><b>{tr(lang, "Status")}:</b> {statusLabel(owner.connection)}
              {owner.connection.last_sync_at && <> · {tr(lang, "Last sync")}: {owner.connection.last_sync_at}</>}</p>
            <div className="permission-box">
              <b>{tr(lang, "What you will be asked to allow")}</b>
              <ul>{owner.permission.scopes.map((s) => <li key={s}><code dir="ltr">{s}</code></li>)}</ul>
              {owner.permission.scope_is_broader_than_use && (
                <p>{tr(lang, "Google only offers a broad “manage” permission for this. Rafiq uses it read-only and never replies, edits or posts.")}</p>
              )}
              <b>{tr(lang, "What Rafiq does with it")}</b>
              <ul>{owner.permission.operations.map((o) => <li key={o}>{tr(lang, OPERATIONS[o] ?? o)}</li>)}</ul>
              {owner.prerequisites.map((p) => <p key={p}>• {tr(lang, PREREQUISITES[p] ?? p)}</p>)}
            </div>
            {owner.missing.map((m) => <p key={m} className="status-line">{tr(lang, MISSING[m] ?? m)}</p>)}
            <label>
              <input type="checkbox" checked={owner.enabled} onChange={(e) => setEnabled(c, e.target.checked)} />{" "}
              {tr(lang, "Offer this connection for my business")}
            </label>
            <div className="integration-actions">
              {!connected && <button className="text-button" disabled={!owner.ready_to_connect} onClick={() => connect(c)}>{tr(lang, "Connect")}</button>}
              {connected && provider === "google_business_profile" && <button className="text-button" onClick={openLocations}>{tr(lang, "Choose locations")}</button>}
              {(connected || owner.connection.status === "pending") && <button className="text-button" onClick={() => disconnect(c)}>{tr(lang, "Disconnect")}</button>}
            </div>
            {provider === "google_business_profile" && connected && (
              <p>{owner.locations_selected} {tr(lang, "locations confirmed")} · {owner.collection_authorized ? tr(lang, "Collection authorized") : tr(lang, "Collection off")}</p>
            )}
          </div>
        );
      })}
      {listing && (
        <div className="integration-card">
          <h3>{tr(lang, "Your Google locations")}</h3>
          <p>{tr(lang, "Match each location to one of your branches. A shared name or a nearby address is not enough: confirm each one yourself.")}</p>
          {listing.partial && <p className="status-line">{tr(lang, "Google returned more locations than Rafiq lists at once. Some may be missing.")}</p>}
          {listing.locations.map((place) => {
            const choice = choices[place.parent] ?? { branch: "", confirmed: false };
            return (
              <fieldset key={place.parent}>
                <legend>{place.title} <small dir="ltr">{place.address}</small></legend>
                <select value={choice.branch} onChange={(e) => setChoices({ ...choices, [place.parent]: { branch: e.target.value, confirmed: false } })}>
                  <option value="">{tr(lang, "Do not use this location")}</option>
                  {listing.branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                </select>
                {choice.branch && (
                  <label><input type="checkbox" checked={choice.confirmed}
                    onChange={(e) => setChoices({ ...choices, [place.parent]: { ...choice, confirmed: e.target.checked } })} />{" "}
                    {tr(lang, "I confirm this Google location is this branch")}</label>
                )}
              </fieldset>
            );
          })}
          {listing.excluded.length > 0 && (
            <>
              <b>{tr(lang, "Not available")} ({listing.excluded.length})</b>
              <ul>{listing.excluded.map((p) => <li key={p.parent}>{p.title} — {tr(lang, "not verified or not managed by you on Google")}</li>)}</ul>
            </>
          )}
          <label><input type="checkbox" checked={collect} onChange={(e) => setCollect(e.target.checked)} />{" "}
            {tr(lang, "I authorize Rafiq to collect reviews from the confirmed locations")}</label>
          <button className="text-button" onClick={saveLocations}>{tr(lang, "Save")}</button>
        </div>
      )}
    </section>
  );
}
