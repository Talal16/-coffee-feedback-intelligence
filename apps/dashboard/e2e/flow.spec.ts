import { expect, test } from "@playwright/test";

// Fixed test values. The API key is a test key for a test tenant started by scripts/run_e2e.py.
const API = "http://127.0.0.1:8000/api/v1";
const KEY = process.env.CFI_E2E_KEY || "e2e-test-key";

const CSV = [
  "source,external_id,rating,text,occurred_at",
  "csv,e2e-1,2,The coffee was cold and the wait was long,2026-01-05T10:00:00Z",
  "csv,e2e-2,2,Cold coffee again this morning,2026-01-06T10:00:00Z",
  "csv,e2e-3,4,Friendly staff and good coffee,2026-01-07T10:00:00Z",
].join("\n");

test("import, quality, analysis, action and verification", async ({ page, request }) => {
  const auth = { Authorization: `Bearer ${KEY}` };

  // 1. Import: upload the CSV through the API, the same route the dashboard uses.
  const imported = await request.post(`${API}/imports/csv?permissions_verified=true`, {
    headers: auth,
    multipart: { file: { name: "e2e.csv", mimeType: "text/csv", buffer: Buffer.from(CSV) } },
  });
  expect(imported.status(), await imported.text()).toBeLessThan(300);

  // 2. Dashboard opens and accepts the key.
  await page.goto("/");
  await page.locator('input[type="password"]').first().fill(KEY);

  // 3. Open the insights tab, then validate pending records in the UI.
  await page.getByRole("button", { name: /intelligence/i }).first().click();
  await page.getByRole("button", { name: "Validate pending feedback" }).click();
  await expect(page.getByText(/validated/i).first()).toBeVisible({ timeout: 30_000 });

  // 4. Analysis: run the baseline analysis and check the summary is shown.
  await page.getByRole("button", { name: "Run baseline analysis" }).click();
  await expect(page.getByText(/Deterministic baseline/i).first()).toBeVisible({ timeout: 60_000 });

  // 5. Issue: create an action with a measurable baseline and target through the API the UI calls.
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

  // Record an outcome that meets the target, then verification reports target_met.
  await request.patch(`${API}/issues/${issueId}`, { headers: auth, data: { outcome_value: 4.2 } });
  const after = await request.get(`${API}/issues/${issueId}/verification`, { headers: auth });
  const body = await after.json();
  expect(body.status).toBe("target_met");
  expect(body.claim_type).toBe("correlation");
});
