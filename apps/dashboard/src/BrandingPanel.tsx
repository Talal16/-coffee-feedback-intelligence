import { useEffect, useState } from "react";
import { tr, type Lang } from "./i18n";
import { RafiqMark } from "./brand";

// Owner branding and QR posters. The server validates and sanitises every logo; this panel only uploads
// the owner's file (plus a PNG rendition of an SVG for the printed poster) and downloads what the API builds.
type Branding = { has_logo: boolean; content_type: string | null; poster_ready: boolean; max_upload_bytes: number };
type Branch = { id: string; name: string };
type Target = { id: string; label: string; branch_id: string | null; feedback_url: string };

type Props = {
  api: string;
  lang: Lang;
  request: (url: string, init?: RequestInit) => Promise<Response>;
  role: string;
};

const MAX_BYTES = 512 * 1024;

// Render an SVG file to a PNG in the browser (an <img> never runs scripts), so posters can include it.
async function svgToPng(file: File): Promise<Blob | null> {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    await new Promise((resolve, reject) => { img.onload = resolve; img.onerror = reject; img.src = url; });
    const w = img.naturalWidth || 512, h = img.naturalHeight || 512;
    const scale = 1024 / Math.max(w, h);
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(w * scale); canvas.height = Math.round(h * scale);
    canvas.getContext("2d")?.drawImage(img, 0, 0, canvas.width, canvas.height);
    return await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  } catch {
    return null;
  } finally {
    URL.revokeObjectURL(url);
  }
}

function save(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function BrandingPanel({ api, lang, request, role }: Props) {
  const [branding, setBranding] = useState<Branding | null>(null);
  const [logoUrl, setLogoUrl] = useState("");
  const [branches, setBranches] = useState<Branch[]>([]);
  const [targets, setTargets] = useState<Target[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const canAdmin = role === "admin" || role === "owner";

  async function call(path: string, init?: RequestInit) {
    const response = await request(`${api}${path}`, init);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === "string" ? tr(lang, data.detail) : tr(lang, "Request failed."));
    return data;
  }

  async function refresh() {
    try {
      const info: Branding = await call("/branding");
      setBranding(info);
      if (info.has_logo) {
        const res = await request(`${api}/branding/logo`);
        if (res.ok) setLogoUrl(URL.createObjectURL(await res.blob()));
      } else setLogoUrl("");
      setBranches(await call("/catalog/branches"));
      setTargets((await call("/qr/targets")).items ?? []);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Request failed."));
    }
  }

  useEffect(() => { void refresh(); }, [role]);

  async function run(action: () => Promise<unknown>, success?: string) {
    setMessage(""); setBusy(true);
    try {
      await action();
      if (success) setMessage(success);
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : tr(lang, "Request failed."));
    } finally {
      setBusy(false);
    }
  }

  async function upload(file: File | undefined) {
    if (!file) return;
    const isSvg = file.type === "image/svg+xml" || file.name.toLowerCase().endsWith(".svg");
    if (!isSvg && file.type !== "image/png") { setMessage(tr(lang, "Use a PNG or SVG file.")); return; }
    if (file.size > MAX_BYTES) { setMessage(tr(lang, "The logo must be 512 KB or smaller.")); return; }
    await run(async () => {
      const form = new FormData();
      form.append("file", file);
      if (isSvg) {
        const png = await svgToPng(file);
        if (png) form.append("raster", png, "logo.png");
      }
      await call("/branding/logo", { method: "PUT", body: form });
    }, tr(lang, "Logo saved."));
  }

  async function poster(target: Target, format: "pdf" | "png", size: "a4" | "a5" | "share") {
    await run(async () => {
      const res = await request(`${api}/qr/targets/${target.id}/poster?format=${format}&size=${size}`);
      if (!res.ok) throw new Error(tr(lang, "Request failed."));
      save(await res.blob(), `qr-${target.label.replace(/[^\w-]+/g, "-")}-${size}.${format}`);
    });
  }

  async function copy(target: Target) {
    try {
      await navigator.clipboard.writeText(target.feedback_url);
      setMessage(tr(lang, "Link copied."));
    } catch {
      setMessage(target.feedback_url);
    }
  }

  async function share(target: Target) {
    try {
      const res = await request(`${api}/qr/targets/${target.id}/poster?format=png&size=share`);
      const file = new File([await res.blob()], "qr-poster.png", { type: "image/png" });
      const text = tr(lang, "Tell us how it was:");
      if (navigator.canShare?.({ files: [file] })) await navigator.share({ files: [file], text: `${text} ${target.feedback_url}` });
      else if (navigator.share) await navigator.share({ url: target.feedback_url, text });
      else await copy(target);
    } catch (error) {
      if (!(error instanceof DOMException && error.name === "AbortError")) await copy(target);
    }
  }

  const branchName = (id: string | null) => branches.find(b => b.id === id)?.name ?? tr(lang, "All branches");
  const missing = branches.filter(b => !targets.some(t => t.branch_id === b.id));

  return (
    <section className="panel branding-panel">
      <div className="panel-head">
        <div>
          <span className="eyebrow">{tr(lang, "BRANDING AND QR POSTERS")}</span>
          <h2>{tr(lang, "Your logo and feedback posters")}</h2>
        </div>
        <RafiqMark size={32} expression="happy" />
      </div>
      <p className="assistant-note">{tr(lang, "Your logo appears on the customer page and on every poster. PNG or SVG, up to 512 KB. SVG files are cleaned on the server before they are stored.")}</p>

      <h3>{tr(lang, "Business logo")}</h3>
      <div className="logo-row">
        <div className="logo-preview">{logoUrl ? <img src={logoUrl} alt={tr(lang, "Business logo")} data-testid="logo-preview" /> : <span>{tr(lang, "No logo yet")}</span>}</div>
        {canAdmin && <div className="whatsapp-actions">
          <label className="text-button file-button">{tr(lang, "Upload logo")}
            <input type="file" accept="image/png,image/svg+xml,.svg,.png" data-testid="logo-input" disabled={busy}
              onChange={e => { void upload(e.target.files?.[0]); e.target.value = ""; }} hidden /></label>
          {branding?.has_logo && <button className="text-button" disabled={busy} onClick={() => run(() => call("/branding/logo", { method: "DELETE" }), tr(lang, "Logo removed."))}>{tr(lang, "Remove logo")}</button>}
        </div>}
      </div>
      {branding?.has_logo && !branding.poster_ready && <p className="disclaimer">{tr(lang, "Upload the logo again from this dashboard so it can be printed on posters.")}</p>}

      <h3>{tr(lang, "QR poster per branch")}</h3>
      {canAdmin && missing.length > 0 && <div className="whatsapp-actions">
        {missing.map(b => <button key={b.id} className="text-button" disabled={busy}
          onClick={() => run(() => call("/qr/targets", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label: b.name, branch_id: b.id }) }), tr(lang, "QR created."))}>
          {tr(lang, "Create QR for")} {b.name}</button>)}
      </div>}
      {canAdmin && branches.length === 0 && targets.length === 0 && <button className="text-button" disabled={busy}
        onClick={() => run(() => call("/qr/targets", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label: tr(lang, "Main QR") }) }), tr(lang, "QR created."))}>{tr(lang, "Create a QR code")}</button>}
      {targets.length === 0 ? <p className="disclaimer">{tr(lang, "No QR codes yet.")}</p> : <div className="feedback-list">
        {targets.map(t => <div className="feedback-row" key={t.id} data-testid="qr-target">
          <div className="feedback-body"><b>{t.label}</b><small>{branchName(t.branch_id)} · <span dir="ltr">{t.feedback_url}</span></small></div>
          <div className="whatsapp-actions">
            <button className="text-button" disabled={busy} onClick={() => poster(t, "pdf", "a4")}>{tr(lang, "PDF A4")}</button>
            <button className="text-button" disabled={busy} onClick={() => poster(t, "pdf", "a5")}>{tr(lang, "PDF A5")}</button>
            <button className="text-button" disabled={busy} onClick={() => poster(t, "png", "share")}>{tr(lang, "PNG")}</button>
            <button className="text-button" onClick={() => copy(t)}>{tr(lang, "Copy link")}</button>
            <button className="text-button" onClick={() => share(t)}>{tr(lang, "Share")}</button>
          </div>
        </div>)}
      </div>}

      {message && <small className="disclaimer" role="status">{message}</small>}
    </section>
  );
}
