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
const mark = readFileSync(join(root, "apps", "customer-portal", "public", "brand", "2a-ra-eyes.svg"), "utf8");
const font = "'Segoe UI','IBM Plex Sans Arabic',Tahoma,'Noto Sans Arabic',Arial,sans-serif";

const parts = {
  "cta.png": `<div style="text-align:center;padding:8px 24px">
      <div dir="rtl" style="font:800 64px ${font};color:#2B1E17">امسح الكود وقولّنا رأيك</div>
      <div style="font:600 34px ${font};color:#0F5E5A;margin-top:10px">Scan to share your feedback</div>
    </div>`,
  "footer.png": `<div style="display:flex;align-items:center;gap:22px;padding:8px 20px">
      <div style="width:92px;height:92px">${mark.replace("<svg ", '<svg width="92" height="92" ')}</div>
      <div style="font:700 36px ${font};color:#2B1E17;white-space:nowrap"><bdi dir="rtl">رفيق بيسمعك</bdi> <span style="color:#D99A1E">·</span> <span style="font-weight:500;color:#0F5E5A">Powered by Coffee Feedback Intelligence</span></div>
    </div>`,
};

const browser = await chromium.launch();
const page = await browser.newPage({ deviceScaleFactor: 2 });
for (const [name, html] of Object.entries(parts)) {
  await page.setContent(`<html><body style="margin:0;background:transparent"><div id="x" style="display:inline-block">${html}</div></body></html>`);
  await page.locator("#x").screenshot({ path: join(out, name), omitBackground: true });
}
// PWA icons for the customer portal (plain and maskable with a safe-zone margin).
const icons = join(root, "apps", "customer-portal", "public", "icons");
const iconPage = await browser.newPage({ deviceScaleFactor: 1 });
for (const [name, size, pad] of [["icon-192.png", 192, 0], ["icon-512.png", 512, 0], ["maskable-512.png", 512, 0.12]]) {
  const inner = Math.round(size * (1 - 2 * pad));
  await iconPage.setViewportSize({ width: size, height: size });
  await iconPage.setContent(`<html><body style="margin:0;background:#0F5E5A;display:grid;place-items:center;width:${size}px;height:${size}px">${mark.replace("<svg ", `<svg width="${inner}" height="${inner}" `)}</body></html>`);
  await iconPage.screenshot({ path: join(icons, name), clip: { x: 0, y: 0, width: size, height: size } });
}
await browser.close();
console.log("poster assets written to", out);
