// Render the fixed poster artwork (Arabic + English text and the Rafiq mark) to PNG with a real browser,
// so the server can build posters with Pillow without Arabic text shaping. Re-run after changing wording:
//   cd apps/dashboard && node ../../scripts/render_poster_assets.mjs
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(join(process.cwd(), "package.json"))("@playwright/test");
const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "cfi", "assets", "poster");
const mark = readFileSync(join(root, "apps", "customer-portal", "public", "brand", "mark.svg"), "utf8");
const avatar = readFileSync(join(root, "docs", "brand", "avatar.svg"), "utf8"); // full-bleed square, safe for masks
const font = "'IBM Plex Sans Arabic','Segoe UI',Tahoma,'Noto Sans Arabic',Arial,sans-serif";

const parts = {
  "cta.png": `<div style="text-align:center;padding:8px 24px">
      <div dir="rtl" style="font:800 64px ${font};color:#12211F">امسح الكود وقولّنا رأيك</div>
      <div style="font:600 34px ${font};color:#0F5E5A;margin-top:10px">Scan to share your feedback</div>
    </div>`,
  "footer.png": `<div style="display:flex;align-items:center;gap:22px;padding:8px 20px">
      <div style="width:92px;height:92px">${mark.replace("<svg ", '<svg width="92" height="92" ')}</div>
      <div style="font:700 36px ${font};color:#12211F;white-space:nowrap"><bdi dir="rtl">رفيق بيسمعك</bdi> <span style="color:#D99A1E">·</span> <span style="font-weight:500;color:#0F5E5A">Powered by Coffee Feedback Intelligence</span></div>
    </div>`,
};

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
const page = await browser.newPage({ deviceScaleFactor: 2 });
for (const [name, html] of Object.entries(parts)) {
  await page.setContent(`<html><body style="margin:0;background:transparent"><div id="x" style="display:inline-block">${html}</div></body></html>`);
  await page.locator("#x").screenshot({ path: join(out, name), omitBackground: true });
}
// PWA icons for the customer portal and the staff app (plain, and maskable with a safe-zone margin).
const iconPage = await browser.newPage({ deviceScaleFactor: 1 });
for (const [name, size, art] of [["icon-192.png", 192, mark], ["icon-512.png", 512, mark], ["maskable-512.png", 512, avatar]]) {
  await iconPage.setViewportSize({ width: size, height: size });
  await iconPage.setContent(`<html><body style="margin:0;background:transparent">${art.replace("<svg ", `<svg style="display:block" width="${size}" height="${size}" `)}</body></html>`);
  for (const app of ["customer-portal", "staff-pwa"]) {
    await iconPage.screenshot({ path: join(root, "apps", app, "public", "icons", name), omitBackground: true });
  }
}
await browser.close();
console.log("poster assets written to", out);
