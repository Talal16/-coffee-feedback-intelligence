import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

// Invitations: an admin creates and revokes an invite in the dashboard, and the accept page is shown.
// Accepting through real Google sign-in cannot run in E2E (no network, no OAuth client); the accept
// callback is covered in tests/test_invitations.py with a mocked JWKS and token exchange.
const API = "http://localhost:8000/api/v1";
const DASHBOARD = "http://localhost:5173/";

function seedAdminSession(): { cookie: string; csrf: string } {
  const repoRoot = path.resolve(process.cwd(), "..", "..");
  const python = process.env.E2E_PYTHON || "python";
  const out = execFileSync(python, ["scripts/e2e_seed_session.py", "e2e-staff@example.com", "admin"], {
    cwd: repoRoot, env: process.env, encoding: "utf8",
  });
  return JSON.parse(out.trim().split("\n").pop() ?? "{}");
}

// Same cookie attributes as session.spec.ts: Playwright refuses Secure cookies over http.
function sessionCookie(value: string) {
  return { name: "cfi_session", value, url: "http://localhost:8000", httpOnly: true, secure: false, sameSite: "Lax" as const };
}

test("admin creates, lists and revokes an invitation; the accept page opens from the link", async ({ page, context, browser }) => {
  const { cookie } = seedAdminSession();
  await context.addCookies([sessionCookie(cookie)]);
  // Specs share one workspace and another spec saves Arabic as its default, so pin this browser to English.
  await context.addInitScript(() => window.localStorage.setItem("cfi-lang", "en"));
  const inviteeEmail = `e2e-invitee-${Date.now()}@example.com`;

  await page.goto(DASHBOARD);
  await page.locator(".workspace-menu > summary").click();
  await page.getByRole("button", { name: "Owner setup" }).click();
  await expect(page.getByRole("heading", { name: "Team invitations" })).toBeVisible();

  // 1. Create an analyst invitation and read the one-time link.
  await page.getByLabel("Invitee email").fill(inviteeEmail);
  await page.getByLabel("Role").selectOption("analyst");
  await page.getByRole("button", { name: "Create invitation" }).click();
  const link = await page.getByLabel("Invitation link").inputValue();
  expect(link).toContain("?invite=");
  const token = new URL(link).searchParams.get("invite") ?? "";
  expect(token.length).toBeGreaterThan(20);

  // 2. It is listed as pending, and the token is not shown in the table.
  const row = page.locator("table.invite-table tr", { hasText: inviteeEmail });
  await expect(row).toContainText("Pending");
  await expect(row).toContainText("analyst");
  await expect(page.locator("table.invite-table")).not.toContainText(token);

  // 3. Revoke it: the row shows Revoked and no Revoke button remains.
  await row.getByRole("button", { name: "Revoke" }).click();
  await expect(row).toContainText("Revoked");
  await expect(row.getByRole("button", { name: "Revoke" })).toHaveCount(0);

  // 4. The accept page, opened without a session (a fresh browser context), offers Google sign-in.
  const anonymous = await browser.newContext();
  const invitee = await anonymous.newPage();
  await invitee.goto(`${DASHBOARD}?invite=${encodeURIComponent(token)}`);
  await expect(invitee.getByRole("heading", { name: "Accept your invitation" })).toBeVisible();
  const signIn = invitee.getByRole("link", { name: "Sign in with Google to accept" });
  await expect(signIn).toHaveAttribute("href", `${API}/auth/google/start?invite=${token}`);
  await anonymous.close();
});
