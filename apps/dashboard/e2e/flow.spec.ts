import { expect, test, type Page, type APIRequestContext } from "@playwright/test";

// Fixed test values. The API key is a test key for a test tenant started by scripts/run_e2e.py.
const API = "http://localhost:8000/api/v1";
const KEY = process.env.CFI_E2E_KEY || "e2e-test-key";

const CSV = [
  "source,external_id,rating,text,occurred_at",
  "csv,e2e-1,2,The coffee was cold and the wait was long,2026-01-05T10:00:00Z",
  "csv,e2e-2,2,Cold coffee again this morning,2026-01-06T10:00:00Z",
  "csv,e2e-3,4,Friendly staff and good coffee,2026-01-07T10:00:00Z",
].join("\n");

// Button labels in each language, taken from the dashboard's translations.
const LABELS = {
  en: { insights: /intelligence/i, validate: "Validate pending feedback", run: "Run baseline analysis" },
  ar: { insights: /التحليل/, validate: "التحقق من الملاحظات المعلقة", run: "تشغيل التحليل الأساسي" },
} as const;

async function runFlow(page: Page, request: APIRequestContext, lang: "en" | "ar") {
  const auth = { Authorization: `Bearer ${KEY}` };
  const labels = LABELS[lang];

  // The owner's saved language decides how the dashboard opens, so set it for this tenant first.
  const saved = await request.put(`${API}/settings/language`, { headers: auth, data: { language: lang } });
  expect(saved.status()).toBe(200);

  // 1. Import: upload the CSV through the API, the same route the dashboard uses.
  const imported = await request.post(`${API}/imports/csv?permissions_verified=true`, {
    headers: auth,
    multipart: { file: { name: "e2e.csv", mimeType: "text/csv", buffer: Buffer.from(CSV) } },
  });
  expect(imported.status(), await imported.text()).toBeLessThan(300);

  // 2. Dashboard opens in the chosen language and accepts the key.
  await page.goto("/");
  await page.locator('input[type="password"]').first().fill(KEY);
  if (lang === "ar") {
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  }

  // 3. Open the intelligence tab, then validate pending records in the UI.
  await page.getByRole("button", { name: labels.insights }).first().click();
  await page.getByRole("button", { name: labels.validate }).click();

  // 4. Analysis: run the baseline analysis in the UI and check the summary is shown.
  await page.getByRole("button", { name: labels.run }).click();
  await expect(page.getByText(/Deterministic baseline|التحليل/i).first()).toBeVisible({ timeout: 60_000 });
  if (lang === "ar") {
    // The Arabic analyst summary is shown alongside the baseline when the owner works in Arabic.
    await expect(page.getByText(/تم تحليل/).first()).toBeVisible({ timeout: 60_000 });
  }

  // 5. Action: create one with a measurable baseline and target through the API the UI calls.
  const created = await request.post(`${API}/issues`, {
    headers: auth,
    data: {
      title: "Reduce cold coffee complaints",
      baseline_value: 2.0,
      target_value: 4.0,
      metric_name: "rating",
      metric_direction: "increase",
    },
  });
  expect(created.status()).toBe(201);
  const issueId = (await created.json()).id as string;

  // 6. Verify: before an outcome is recorded the check reports awaiting_outcome.
  const before = await request.get(`${API}/issues/${issueId}/verification`, { headers: auth });
  expect((await before.json()).status).toBe("awaiting_outcome");

  // Record an outcome that meets the target; verification then reports target_met as a correlation.
  await request.patch(`${API}/issues/${issueId}`, { headers: auth, data: { outcome_value: 4.2 } });
  const body = await (await request.get(`${API}/issues/${issueId}/verification`, { headers: auth })).json();
  expect(body.status).toBe("target_met");
  expect(body.claim_type).toBe("correlation");
}

test("English: import, quality, analysis, action and verification", async ({ page, request }) => {
  await runFlow(page, request, "en");
});

test("Arabic RTL: the same flow in ar", async ({ page, request }) => {
  await runFlow(page, request, "ar");
});
