import { expect, test } from "@playwright/test";
import * as fs from "node:fs";
import * as path from "node:path";

// Screenshots of every dashboard screen in English and Arabic, saved for visual review and as CI artifacts.
const KEY = process.env.CFI_E2E_KEY || "e2e-test-key";
const OUT = path.join(process.cwd(), "e2e-screenshots");

const TABS = [
  { id: "overview", en: "Overview", ar: "نظرة عامة" },
  { id: "feedback", en: "Customer inbox", ar: "آراء العملاء" },
  { id: "insights", en: "Intelligence", ar: "التحليل" },
  { id: "actions", en: "Action board", ar: "لوحة المهام" },
  { id: "competitors", en: "Competitors", ar: "المنافسون" },
  { id: "research", en: "Research", ar: "البحث" },
  { id: "sources", en: "Data sources", ar: "مصادر البيانات" },
  { id: "setup", en: "Owner setup", ar: "إعداد النشاط" },
  { id: "integrations", en: "Integrations", ar: "التكاملات" },
  { id: "customers", en: "Customers", ar: "العملاء" },
  { id: "branding", en: "Logo & QR", ar: "الشعار و QR" },
  { id: "assistant", en: "Ask Rafiq", ar: "اسأل رفيق" },
] as const;

for (const lang of ["en", "ar"] as const) {
  test(`screens in ${lang}`, async ({ page }) => {
    fs.mkdirSync(OUT, { recursive: true });
    // This page only: the saved language belongs to the tenant that parallel specs share, and flow.spec.ts tests saving it.
    await page.route("**/settings/language", (route) => route.fulfill({ json: { language: lang } }));

    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/");
    await page.locator('input[type="password"]').first().fill(KEY);

    await page.getByRole("button", { name: /^(Connect|اتصال)$/ }).click();
    await expect(page.locator(".journey-steps")).toBeVisible();
    await page.locator(".workspace-menu > summary").click();
    const navigation = page.locator(".sidebar nav");

    for (const tab of TABS) {
      const label = lang === "ar" ? tab.ar : tab.en;
      await navigation.getByRole("button", { name: label, exact: true }).first().click();
      await page.waitForTimeout(400);
      await page.screenshot({ path: path.join(OUT, `dashboard-${lang}-${tab.id}.png`), fullPage: true });
    }

    // Layout sanity: in Arabic the document must be RTL, and nothing should overflow horizontally.
    const dir = await page.locator("html").getAttribute("dir");
    expect(dir).toBe(lang === "ar" ? "rtl" : "ltr");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(2);
  });
}

// Customer portal (public feedback form) in both languages, served by scripts/run_e2e.py on port 5174.
for (const lang of ["en", "ar"] as const) {
  test(`customer portal in ${lang}`, async ({ page }) => {
    fs.mkdirSync(OUT, { recursive: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`http://localhost:5174/e2e-token?lang=${lang}`);
    await expect(page.locator("main.portal")).toBeVisible();
    await page.screenshot({ path: path.join(OUT, `portal-${lang}.png`), fullPage: true });
    const dir = await page.locator("main.portal").getAttribute("dir");
    expect(dir).toBe(lang === "ar" ? "rtl" : "ltr");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(2);
  });
}
