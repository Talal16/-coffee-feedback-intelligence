import { expect, test } from "@playwright/test";
import * as fs from "node:fs";
import * as path from "node:path";

// Rafiq's research → the owner confirms → opinions uploaded → comparison → a suggestion goes to the approval gate.
// Names are fictional. Labels accept both languages, because parallel specs change the tenant's saved language.
const API = "http://localhost:8000/api/v1";
const KEY = process.env.CFI_E2E_KEY || "e2e-test-key";
const OUT = path.join(process.cwd(), "e2e-screenshots");

test("owner confirms competitors, compares and sends an action for approval", async ({ page, request }) => {
  fs.mkdirSync(OUT, { recursive: true });
  const auth = { Authorization: `Bearer ${KEY}` };
  const stamp = Date.now();
  const names = ["Imaginary Hoopoe", "Make-Believe Cloud", "Fictional Lantern"].map((n) => `${n} ${stamp}`);
  const suggested = await request.post(`${API}/competitors/suggestions`, {
    headers: auth,
    data: { competitors: names.map((name) => ({
      name, area: "Zamalek", reason: "Same area and price level", evidence_links: ["https://example.com/guide"],
    })) },
  });
  expect(suggested.status()).toBe(201);

  await page.goto("/");
  await page.locator('input[type="password"]').first().fill(KEY);
  await page.getByRole("button", { name: /^(Competitors|المنافسين)$/ }).click();

  const cards = page.getByTestId("competitor-suggested");
  await cards.filter({ hasText: names[2] }).getByRole("button", { name: /Not a competitor|مش منافس/ }).click();
  await expect(cards.filter({ hasText: names[2] })).toHaveCount(0);
  for (const name of names.slice(0, 2)) {
    await cards.filter({ hasText: name }).getByRole("button", { name: /Yes, a competitor|أيوه، منافس/ }).click();
    await expect(page.getByTestId("competitor-confirmed").filter({ hasText: name })).toBeVisible();
  }

  const rows = ["competitor,text,rating,url"];
  for (const name of names) {
    for (let i = 0; i < 12; i++) rows.push(`${name},parking is a problem ${i},2,https://example.com/r/${i}`);
  }
  await page.locator("summary", { hasText: /Upload CSV or XLSX|ارفع CSV/ }).click();
  await page.locator('input[type="file"]').setInputFiles({ name: "c.csv", mimeType: "text/csv", buffer: Buffer.from(rows.join("\n")) });
  await page.getByLabel(/I am allowed to use this file|مسموح لي/).check();
  await page.getByRole("button", { name: /^(Upload|ارفع)$/ }).click();
  // The rejected competitor's rows are reported and not stored.
  await expect(page.getByRole("status")).toContainText("24");
  await expect(page.getByRole("status")).toContainText(names[2]);

  await expect(page.getByTestId("box-gaps")).toContainText(/Parking and access|الركن والوصول/);
  const action = page.getByTestId("competitor-action").filter({ hasText: /Parking and access|الركن والوصول/ });
  await expect(action.locator("a").first()).toHaveAttribute("href", /^https:\/\/example\.com\/r\//);
  await action.getByRole("button", { name: /Send for approval|ابعته للموافقة/ }).click();
  await expect(action).toContainText(/Waiting for your approval|مستني موافقتك/);

  // Screenshots in both languages and at phone width, without horizontal overflow.
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const lang of ["en", "ar"]) {
      if ((await page.locator("html").getAttribute("lang")) !== lang) await page.locator(".lang-switch").click({ force: true });
      await expect(page.locator("html")).toHaveAttribute("dir", lang === "ar" ? "rtl" : "ltr");
      await page.screenshot({ path: path.join(OUT, `competitors-${lang}-${width}.png`), fullPage: true });
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(overflow).toBeLessThanOrEqual(2);
    }
  }

  await page.setViewportSize({ width: 1280, height: 900 });
  await page.getByRole("button", { name: /Open Actions|افتح الإجراءات/ }).click();
  const issue = page.locator("section", { has: page.getByText(/From feedback to a verified change|من الرأي|ACTION LOOP/) })
    .locator(".feedback-row").filter({ hasText: "Lead the market on: Parking and access" });
  await expect(issue.first()).toBeVisible();
  const issues = await (await request.get(`${API}/issues`, { headers: auth })).json();
  const created = issues.find((i: { origin: string | null }) => i.origin === "competitor:gap:parking");
  expect(created.approval_status).toBe("proposed");
  expect(created.evidence_ids).toEqual([]);
});
