import { useEffect, useState } from "react";
import "./staff-access.css";

type Access = {
  id: string;
  name: string;
  branch_id: string;
  role: string;
  active: boolean;
  expires_at: string;
};
type Props = {
  api: string;
  lang: string;
  branches: { id: string; name: string; active: boolean }[];
  request: (url: string, init?: RequestInit) => Promise<Response>;
};

export function StaffAccess({ api, lang, branches, request }: Props) {
  const [keys, setKeys] = useState<Access[]>([]);
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(true);
  const [failed, setFailed] = useState(false);
  const [branch, setBranch] = useState("");
  const [label, setLabel] = useState("");
  const [days, setDays] = useState(7);
  const [forbidden, setForbidden] = useState(false);
  const t = (ar: string, en: string) => (lang === "ar" ? ar : en);
  const url = api + "/api-keys";
  const active = branches.filter((b) => b.active);
  useEffect(() => {
    const controller = new AbortController();
    request(url, { signal: controller.signal })
      .then(async (res) => {
        if (res.status === 403) return setForbidden(true);
        if (!res.ok) throw Error();
        setKeys(
          (await res.json()).filter(
            (k: Access) => k.role === "staff" && k.active,
          ),
        );
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [url]);
  useEffect(() => {
    if (!secret) return;
    const timer = window.setTimeout(() => setSecret(""), 60000);
    return () => window.clearTimeout(timer);
  }, [secret]);

  async function update(key?: Access) {
    if (
      busy ||
      (key && !confirm(t("إلغاء الوصول فورًا؟", "Revoke access immediately?")))
    )
      return;
    setBusy(true);
    setFailed(false);
    setSecret("");
    try {
      const res = key
        ? await request(url + "/" + key.id, { method: "DELETE" })
        : await request(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              name: label.trim(),
              role: "staff",
              branch_id: branch,
              expires_in_days: days,
            }),
          });
      if (!res.ok) throw Error();
      if (key) setKeys((current) => current.filter((k) => k.id !== key.id));
      else {
        const { api_key, ...created } = await res.json();
        setKeys((current) => [created, ...current]);
        setSecret(api_key);
        setLabel("");
      }
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  if (forbidden) return null;
  return (
    <section className="staff-access">
      <h2>{t("وصول الموظفين", "Staff access")}</h2>
      <p>
        {t(
          "أصدر رمزًا منفصلًا لكل موظف. يقدر يشوف مهام الفريق في فرعه ويسجّل التنفيذ. الاعتماد للإدارة فقط.",
          "Issue a separate key per person. Staff can see their branch’s team tasks and mark them done. Managers with admin access verify completion.",
        )}
      </p>
      {!active.length ? (
        <p>{t("فعّل فرعًا أولًا.", "Activate a branch first.")}</p>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void update();
          }}
        >
          <label>
            {t("اسم الرمز", "Key label")}
            <input
              required
              maxLength={120}
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
          </label>
          <label>
            {t("الفرع", "Branch")}
            <select
              required
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
            >
              <option value="">{t("اختر الفرع", "Select branch")}</option>
              {active.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("المدة بالأيام", "Days")}
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              {[1, 7, 14, 30].map((d) => (
                <option key={d}>{d}</option>
              ))}
            </select>
          </label>
          <button
            disabled={
              busy ||
              !!secret ||
              !label.trim() ||
              !active.some((b) => b.id === branch)
            }
          >
            {t("إصدار رمز", "Issue key")}
          </button>
        </form>
      )}
      {failed && (
        <p role="alert">
          {t(
            "تعذّر تحديث الوصول. أعد فتح الإعدادات للتأكد من حالة الرموز.",
            "Could not update access. Reopen settings to check key status.",
          )}
        </p>
      )}
      {secret && (
        <aside>
          <p>
            {t(
              "انسخ الرمز الآن وشاركه بأمان. هيختفي خلال دقيقة ومش هتقدر تعرضه تاني.",
              "Copy now and share securely. This key disappears in one minute and cannot be shown again.",
            )}
          </p>
          <code dir="ltr">{secret}</code>
          <button onClick={() => setSecret("")}>{t("إخفاء", "Hide")}</button>
        </aside>
      )}
      {keys.map((k) => (
        <div key={k.id}>
          <span>
            <b>{k.name}</b> ·{" "}
            {active.find((b) => b.id === k.branch_id)?.name ??
              t("فرع غير نشط", "Inactive branch")}
            <br />
            {t("ينتهي في ", "Expires ")}
            {new Date(k.expires_at).toLocaleString(lang)}
          </span>
          <button disabled={busy} onClick={() => void update(k)}>
            {t("إلغاء الوصول", "Revoke")}
          </button>
        </div>
      ))}
    </section>
  );
}
