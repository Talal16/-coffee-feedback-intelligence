import { expect, test } from "@playwright/test";
import * as fs from "node:fs";
import * as path from "node:path";

// Customer PWA: rate with a face, attach a photo, register with consent, follow the status the owner sets.
// Synthetic data only. The portal runs on 5174 (scripts/run_e2e.py).
const API = "http://localhost:8000/api/v1";
const PORTAL = "http://localhost:5174";
const KEY = process.env.CFI_E2E_KEY || "e2e-test-key";
const OUT = path.join(process.cwd(), "e2e-screenshots");
const auth = { Authorization: `Bearer ${KEY}` };

const JPEG = Buffer.from(
  "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAMABADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwCOiiivmj6Q/9k=",
  "base64",
);

test("customer rates, attaches a photo, registers and follows the status", async ({ page, request }) => {
  fs.mkdirSync(OUT, { recursive: true });
  const qr = await (await request.post(`${API}/qr/targets`, { headers: auth, data: { label: `Portal ${Date.now()}` } })).json();
  await page.setViewportSize({ width: 390, height: 844 });

  // Installable PWA: manifest is linked and served.
  await page.goto(`${PORTAL}/q/${qr.token}?lang=ar`);
  const manifest = await page.locator('link[rel="manifest"]').getAttribute("href");
  expect((await request.get(`${PORTAL}${manifest}`)).status()).toBe(200);
  await expect(page.locator("main.portal")).toHaveAttribute("dir", "rtl");

  // Anonymous feedback with a photo.
  await page.getByRole("button", { name: /^2 —/ }).click();
  await page.locator("#comment").fill("القهوة كانت باردة");
  await page.getByTestId("photo-input").setInputFiles({ name: "p.jpg", mimeType: "image/jpeg", buffer: JPEG });
  await page.screenshot({ path: path.join(OUT, "pwa-rate-ar.png"), fullPage: true });
  await page.getByRole("button", { name: "ابعت رأيك" }).click();
  await expect(page.getByRole("heading", { name: "شكراً ليك." })).toBeVisible();

  // Optional registration with explicit consent.
  await page.getByRole("button", { name: "سجّل", exact: true }).click();
  await page.locator("#reg-name").fill("Test Customer");
  await page.locator("#reg-phone").fill("01000000000");
  await page.getByRole("button", { name: "حفظ" }).click();
  await expect(page.getByRole("alert")).toBeVisible(); // consent to store is required
  await page.locator(".consent input").first().check();
  await page.locator(".consent input").nth(1).check();
  await page.getByRole("button", { name: "حفظ" }).click();
  await expect(page.getByRole("heading", { name: "أهلاً Test Customer" })).toBeVisible();
  await expect(page.getByTestId("case")).toHaveCount(1);
  await expect(page.getByTestId("case")).toContainText("صورة واحدة");

  // A second visit while registered appears in the same history.
  await page.getByRole("tab", { name: "قيّم" }).click();
  await page.getByRole("button", { name: /^5 —/ }).click();
  await page.getByRole("button", { name: "ابعت رأيك" }).click();
  await page.getByRole("button", { name: "تابع ملاحظاتي" }).click();
  await expect(page.getByTestId("case")).toHaveCount(2);

  // Owner moves the complaint to resolved; the customer sees it.
  const cases = (await (await request.get(`${API}/customer-care/cases`, { headers: auth })).json()).items;
  const complaint = cases.find((c: { text: string }) => c.text === "القهوة كانت باردة");
  expect(complaint.customer).toBeNull(); // sent before registering: stays anonymous
  expect(complaint.photo_ids).toHaveLength(1);
  const patched = await request.patch(`${API}/customer-care/cases/${complaint.id}`, { headers: auth, data: { status: "resolved" } });
  expect(patched.status()).toBe(200);

  await page.reload();
  await page.getByRole("tab", { name: "ملاحظاتي" }).click();
  const resolved = page.getByTestId("case").filter({ hasText: "القهوة كانت باردة" });
  await expect(resolved.locator("ol.steps")).toHaveClass(/s-resolved/);
  await page.screenshot({ path: path.join(OUT, "pwa-history-ar.png"), fullPage: true });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(2);
});

test("owner sees customer cases and changes status in the dashboard", async ({ page, request }) => {
  const qr = await (await request.post(`${API}/qr/targets`, { headers: auth, data: { label: `Owner ${Date.now()}` } })).json();
  const sent = await request.post(`${API}/public/qr/${qr.token}/feedback`, { data: { rating: 1, text: "Owner view check" } });
  expect(sent.status()).toBe(201);

  await page.goto("/");
  await page.locator('input[type="password"]').first().fill(KEY);
  // The language setting is shared with the parallel screen tests, so match either language.
  await page.locator(".workspace-menu > summary").click();
  await page.getByRole("button", { name: /^(Customers|العملاء)$/ }).first().click();
  const row = page.getByTestId("case-row").filter({ hasText: "Owner view check" });
  await expect(row).toBeVisible();
  await row.getByRole("combobox").selectOption("in_progress");
  await expect(page.getByRole("status")).toHaveText(/Status updated|تم تحديث الحالة/);
  const cases = (await (await request.get(`${API}/customer-care/cases`, { headers: auth })).json()).items;
  expect(cases.find((c: { text: string }) => c.text === "Owner view check").status).toBe("in_progress");
});

test("owner replies in the thread and a resolved improvement tells the customer it was fixed", async ({ browser, request }) => {
  const qr = await (await request.post(`${API}/qr/targets`, { headers: auth, data: { label: `Loop ${Date.now()}` } })).json();
  const complaint = `Loop check ${Date.now()}`;

  // Customer sends a complaint from the PWA (anonymous; the device keeps the receipt).
  const customer = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await customer.goto(`${PORTAL}/q/${qr.token}?lang=ar`);
  await customer.getByRole("button", { name: /^1 —/ }).click();
  await customer.locator("#comment").fill(complaint);
  await customer.getByRole("button", { name: "ابعت رأيك" }).click();
  await expect(customer.getByRole("heading", { name: "شكراً ليك." })).toBeVisible();

  // Owner replies from the dashboard and proposes an improvement from the case.
  const owner = await browser.newPage({ baseURL: "http://localhost:5173" });
  await owner.goto("/");
  await owner.locator('input[type="password"]').first().fill(KEY);
  await owner.locator(".workspace-menu > summary").click();
  await owner.getByRole("button", { name: /^(Customers|العملاء)$/ }).first().click();
  const row = owner.getByTestId("case-row").filter({ hasText: complaint });
  await row.getByRole("button", { name: /Conversation|المحادثة/ }).click();
  await row.getByRole("textbox").fill("Sorry about that, we are checking the machine.");
  await row.getByRole("button", { name: /^(Reply|رد)$/ }).click();
  await expect(row.getByTestId("thread")).toContainText("Sorry about that");
  await expect(row.getByTestId("thread")).toContainText(/anonymous|مجهول/); // no WhatsApp for anonymous
  await row.getByRole("button", { name: /Create improvement|إنشاء تحسين/ }).click();
  await expect(row).toContainText(/Linked to an improvement|مرتبطة بتحسين/);

  // The owner approves the improvement and marks it resolved: the loop closes.
  const cases = (await (await request.get(`${API}/customer-care/cases`, { headers: auth })).json()).items;
  const issueId = cases.find((c: { text: string }) => c.text === complaint).issue_id;
  expect((await request.post(`${API}/issues/${issueId}/approval`, { headers: auth, data: { approve: true } })).status()).toBe(200);
  expect((await request.patch(`${API}/issues/${issueId}`, { headers: auth, data: { status: "resolved" } })).status()).toBe(200);

  await customer.getByRole("button", { name: "تابع ملاحظاتي" }).click();
  const card = customer.getByTestId("case").filter({ hasText: complaint });
  await expect(card.getByTestId("message")).toHaveCount(2);
  await expect(card).toContainText("Sorry about that");
  await expect(card).toContainText("اتصلّحت، جرّب تاني وقولنا");
  await expect(card.locator("ol.steps")).toHaveClass(/s-resolved/);

  // The customer answers in the same thread.
  await card.getByRole("button", { name: "رد" }).click();
  await card.getByRole("textbox").fill("تمام، شكراً");
  await card.getByRole("button", { name: "ابعت" }).click();
  await expect(card.getByTestId("message")).toHaveCount(3);
  await customer.screenshot({ path: path.join(OUT, "pwa-thread-ar.png"), fullPage: true });
});

test("a follow link adds the feedback to a new device and is removed from the address bar", async ({ page, request }) => {
  const qr = await (await request.post(`${API}/qr/targets`, { headers: auth, data: { label: `Follow ${Date.now()}` } })).json();
  const sent = await (await request.post(`${API}/public/qr/${qr.token}/feedback`, {
    data: { rating: 2, text: "Synthetic follow-link complaint" },
  })).json();
  await page.goto(`${PORTAL}/q/${qr.token}?lang=en#follow=${sent.case_id}.${sent.receipt}`);
  await expect(page.getByTestId("case")).toHaveCount(1);
  await expect(page.getByTestId("case")).toContainText("Synthetic follow-link complaint");
  expect(new URL(page.url()).hash).toBe("");
  // A bad fragment is ignored: the app opens on the rate form as usual.
  await page.goto("about:blank");
  await page.goto(`${PORTAL}/q/${qr.token}?lang=en#follow=not-a-case.x`);
  await expect(page.getByRole("tab", { name: "Rate" })).toHaveAttribute("aria-selected", "true");
});
