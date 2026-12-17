import { expect, test } from "@playwright/test";

// Owner setup: choose the AI provider. Free tier needs consent; paid needs consent and paid approval.
// No provider keys exist in E2E, so a chosen external provider waits for its key. Nothing is sent.
const API = "http://localhost:8000/api/v1";
const KEY = process.env.CFI_E2E_KEY || "e2e-test-key";

test("owner picks free, then paid only after approving paid usage", async ({ page, request }) => {
  const auth = { Authorization: `Bearer ${KEY}` };
  await page.goto("/");
  await page.locator('input[type="password"]').first().fill(KEY);
  await page.locator(".workspace-menu > summary").click();
  await page.getByRole("button", { name: /Owner setup|إعداد النشاط/ }).first().click();
  const panel = page.getByTestId("ai-choice");
  await expect(panel).toBeVisible();
  const save = panel.locator("button.refresh");

  // Free tier: the #76 warning appears and save waits for consent.
  await panel.locator('input[value="gemini"]').check();
  await expect(panel.getByTestId("ai-warning")).toBeVisible();
  await expect(save).toBeDisabled();
  await panel.locator(".consent input").first().check();
  await expect(save).toBeEnabled();
  await save.click();
  await expect.poll(async () => (await (await request.get(`${API}/ai/choice`, { headers: auth })).json()).choice).toBe("gemini");

  // Paid: consent alone is not enough; the paid notice and its own approval are required.
  await panel.locator('input[value="anthropic"]').check();
  await expect(panel.getByTestId("ai-paid-notice")).toBeVisible();
  await panel.locator(".consent input").first().check();
  await expect(save).toBeDisabled();
  await panel.locator(".consent input").nth(1).check();
  await save.click();
  await expect.poll(async () => (await (await request.get(`${API}/ai/choice`, { headers: auth })).json()).choice).toBe("anthropic");
  await expect(panel.getByTestId("ai-status")).toHaveText(/key|المفتاح/);

  // Back to the free baseline: nothing external.
  await panel.locator('input[value="none"]').check();
  await save.click();
  await expect.poll(async () => (await (await request.get(`${API}/ai/choice`, { headers: auth })).json()).consented_provider).toBeNull();
});
