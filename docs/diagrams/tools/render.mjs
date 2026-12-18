// Renders ../*.svg to ../*.png at 2x with the pre-installed Playwright Chromium.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_PATH || "playwright");
const here = path.dirname(fileURLToPath(import.meta.url));
const dir = path.resolve(here, "..");
const browser = await chromium.launch();
for (const f of fs.readdirSync(dir).filter((f) => f.endsWith(".svg"))) {
  const svg = fs.readFileSync(path.join(dir, f), "utf8");
  const [, w, h] = svg.match(/width="(\d+)" height="(\d+)"/);
  const page = await browser.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: 2 });
  await page.setContent(`<html><body style="margin:0">${svg}</body></html>`);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(150);
  await page.screenshot({ path: path.join(dir, f.replace(/\.svg$/, ".png")) });
  await page.close();
  console.log("rendered", f);
}
await browser.close();
