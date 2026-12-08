import { useEffect, useState } from "react";
import { tr, type Lang } from "./i18n";

type Invite = {
  id: string;
  email: string;
  role: string;
  status: "pending" | "used" | "revoked" | "expired";
  expires_at: string;
};

type Props = {
  api: string;
  lang: Lang;
  // Same helper as the rest of the dashboard: Bearer in API-key mode, cookie + CSRF in session mode.
  request: (url: string, init?: RequestInit) => Promise<Response>;
};

// Create, copy, list and revoke invitations. The raw invite link is shown once, after creation.
export function InvitesPanel({ api, lang, request }: Props) {
  const [items, setItems] = useState<Invite[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("viewer");
  const [link, setLink] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function refresh() {
    try {
      const response = await request(`${api}/auth/invitations`);
      if (!response.ok) return;
      const data = await response.json();
      setItems(data.items ?? []);
    } catch {
      setItems([]);
    }
  }

  useEffect(() => { void refresh(); }, []);

  async function create() {
    setBusy(true); setMessage(""); setLink("");
    try {
      const response = await request(`${api}/auth/invitations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), role }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Invitation failed.");
      setLink(data.invite_url);
      setEmail("");
      setMessage(tr(lang, "Invitation created. Copy the link now: it is shown only once."));
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Invitation failed."));
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id: string) {
    setMessage("");
    const response = await request(`${api}/auth/invitations/${encodeURIComponent(id)}`, { method: "DELETE" });
    setMessage(response.ok ? tr(lang, "Invitation revoked.") : tr(lang, "Could not revoke this invitation."));
    await refresh();
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setMessage(tr(lang, "Link copied."));
    } catch {
      setMessage(tr(lang, "Copy failed. Select the link and copy it manually."));
    }
  }

  const statusLabel: Record<Invite["status"], string> = {
    pending: tr(lang, "Pending"), used: tr(lang, "Used"), revoked: tr(lang, "Revoked"), expired: tr(lang, "Expired"),
  };

  return (
    <section className="invites-panel">
      <h2>{tr(lang, "Team invitations")}</h2>
      <p>{tr(lang, "Invitees sign in with Google using the invited email. Each link works once and expires.")}</p>
      <div className="invite-form">
        <input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder={tr(lang, "name@company.com")} aria-label={tr(lang, "Invitee email")} />
        <select value={role} onChange={e => setRole(e.target.value)} aria-label={tr(lang, "Role")}>
          <option value="viewer">{tr(lang, "Viewer")}</option>
          <option value="analyst">{tr(lang, "Analyst")}</option>
          <option value="admin">{tr(lang, "Admin (owner only)")}</option>
        </select>
        <button onClick={create} disabled={busy || !email.trim()}>{tr(lang, "Create invitation")}</button>
      </div>
      {link && (
        <div className="invite-link">
          <input readOnly value={link} aria-label={tr(lang, "Invitation link")} onFocus={e => e.currentTarget.select()} />
          <button onClick={copy}>{tr(lang, "Copy link")}</button>
        </div>
      )}
      {message && <p className="invite-message" role="status">{message}</p>}
      <table className="invite-table">
        <thead><tr><th>{tr(lang, "Email")}</th><th>{tr(lang, "Role")}</th><th>{tr(lang, "Status")}</th><th>{tr(lang, "Expires")}</th><th /></tr></thead>
        <tbody>
          {items.map(i => (
            <tr key={i.id}>
              <td>{i.email}</td>
              <td>{i.role}</td>
              <td>{statusLabel[i.status]}</td>
              <td>{new Date(i.expires_at).toLocaleString(lang === "ar" ? "ar-EG" : "en-GB")}</td>
              <td>{i.status === "pending" && <button onClick={() => revoke(i.id)}>{tr(lang, "Revoke")}</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// Accept page: shown when the dashboard opens with ?invite=... The invite is checked by the server
// only after Google sign-in, so this page reveals nothing about whether the link is valid.
export function AcceptInvite({ api, lang, token }: { api: string; lang: Lang; token: string }) {
  return (
    <section className="invite-accept">
      <h2>{tr(lang, "Accept your invitation")}</h2>
      <p>{tr(lang, "Sign in with Google using the email address this invitation was sent to.")}</p>
      <a className="google-sign-in" href={`${api}/auth/google/start?invite=${encodeURIComponent(token)}`}>
        {tr(lang, "Sign in with Google to accept")}
      </a>
      <p className="invite-help">{tr(lang, "Your Google account handles two-step verification. CFI does not store passwords or MFA codes.")}</p>
    </section>
  );
}
