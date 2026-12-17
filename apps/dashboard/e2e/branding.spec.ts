import { expect, test } from "@playwright/test";

// Owner branding: upload a logo, create a branch QR, and download the poster in every format.
const API = "http://localhost:8000/api/v1";
const KEY = process.env.CFI_E2E_KEY || "e2e-test-key";

// 2x1 teal PNG (synthetic, no customer data).
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAECAYAAACzzX7wAAAAFUlEQVR4nGPkj4v6z4AHMOGTpI4CAObXAc5ZBNuBAAAAAElFTkSuQmCC",
  "base64",
);

test("owner uploads a logo and downloads QR posters", async ({ page, request }) => {
  const auth = { Authorization: `Bearer ${KEY}` };
  await request.put(`${API}/settings/language`, { headers: auth, data: { language: "en" } });
  const branch = await request.post(`${API}/catalog/branches`, { headers: auth, data: { name: `Poster branch ${Date.now()}` } });
  expect(branch.status()).toBe(201);
  const branchName = (await branch.json()).name as string;

  await page.goto("/");
  await page.locator('input[type="password"]').first().fill(KEY);
  await page.locator(".workspace-menu > summary").click();
  await page.getByRole("button", { name: "Logo & QR" }).first().click();

  await page.getByTestId("logo-input").setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: PNG });
  await expect(page.getByText("Logo saved.")).toBeVisible();
  await expect(page.getByTestId("logo-preview")).toBeVisible();

  await page.getByRole("button", { name: `Create QR for ${branchName}` }).click();
  await expect(page.getByText("QR created.")).toBeVisible();
  const row = page.getByTestId("qr-target").filter({ hasText: branchName });
  await expect(row).toBeVisible();

  for (const [label, ext] of [["PDF A4", ".pdf"], ["PDF A5", ".pdf"], ["PNG", ".png"]] as const) {
    const download = page.waitForEvent("download");
    await row.getByRole("button", { name: label, exact: true }).click();
    expect((await download).suggestedFilename()).toMatch(new RegExp(`\\${ext}$`));
  }
});
