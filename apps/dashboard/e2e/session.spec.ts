import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

// Google-sign-in session path: no API key in the dashboard, the browser holds only the httpOnly
// session cookie, and writes must send X-CSRF-Token from the /auth/session body.
const API = "http://localhost:8000/api/v1";
const DASHBOARD = "http://localhost:5173/";
const STAFF_EMAIL = "e2e-staff@example.com";

// Playwright refuses Secure cookies injected over plain http (even on localhost), so the E2E injects the
// same cookie without Secure and as SameSite=Lax (localhost:5173 and localhost:8000 are same-site).
// The production attributes (Secure, SameSite=None, HttpOnly) are asserted in tests/test_google_oidc.py.
function sessionCookie(value: string) {
  return { name: "cfi_session", value, url: "http://localhost:8000", httpOnly: true, secure: false, sameSite: "Lax" as const };
}

function seedSession(email = STAFF_EMAIL, role = "admin"): { cookie: string; csrf: string } {
  // Run from the repository root (playwright runs in apps/dashboard).
  const repoRoot = path.resolve(process.cwd(), "..", "..");
  const python = process.env.E2E_PYTHON || "python";
  const out = execFileSync(python, ["scripts/e2e_seed_session.py", email, role], {
    cwd: repoRoot,
    env: process.env,
    encoding: "utf8",
  });
  return JSON.parse(out.trim().split("\n").pop() ?? "{}");
}

test("staff signed in with Google: workspace loads, writes need CSRF", async ({ page, context }) => {
  const { cookie, csrf } = seedSession();
  expect(cookie).toBeTruthy();
  await context.addCookies([
    sessionCookie(cookie),
  ]);

  // 1. The dashboard opens with no API key and loads workspace data through the session cookie.
  const loaded = page.waitForResponse(r => r.url().startsWith(`${API}/dashboard/summary`) && r.status() === 200);
  await page.goto(DASHBOARD);
  await loaded;
  await expect(page.getByText(STAFF_EMAIL)).toBeVisible();
  await expect(page.getByText("API connection failed")).toHaveCount(0);
  // Admin role sees the admin-only tabs.
  await page.locator(".workspace-menu > summary").click();
  await expect(page.getByRole("button", { name: /^(Owner setup|إعداد النشاط)$/ })).toBeVisible();

  // 2. A write without the CSRF header is refused. The write is a new, unique allow-list entry, so it
  //    cannot change state other E2E tests depend on (for example the saved language).
  const guestEmail = `e2e-guest-${Date.now()}@example.com`;
  const withoutCsrf = await page.request.post(`${API}/auth/identities`, { data: { email: guestEmail, role: "viewer" } });
  expect(withoutCsrf.status()).toBe(403);

  // 3. The same write with the CSRF token from /auth/session succeeds.
  const session = await page.request.get(`${API}/auth/session`);
  expect(session.status()).toBe(200);
  expect((await session.json()).csrf_token).toBe(csrf);
  const withCsrf = await page.request.post(`${API}/auth/identities`, {
    data: { email: guestEmail, role: "viewer" },
    headers: { "X-CSRF-Token": csrf },
  });
  expect(withCsrf.status()).toBe(201);
});

test("viewer session does not see admin-only tabs", async ({ page, context }) => {
  const { cookie } = seedSession("e2e-viewer@example.com", "viewer");
  await context.addCookies([
    sessionCookie(cookie),
  ]);
  const loaded = page.waitForResponse(r => r.url().startsWith(`${API}/dashboard/summary`) && r.status() === 200);
  await page.goto(DASHBOARD);
  await loaded;
  await expect(page.getByText("e2e-viewer@example.com")).toBeVisible();
  await expect(page.locator(".workspace-menu").getByRole("button", { name: /^(Owner setup|إعداد النشاط)$/, includeHidden: true })).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Workspace navigation" }).getByRole("button", { name: "Customer inbox", exact: true })).toBeVisible();
});
