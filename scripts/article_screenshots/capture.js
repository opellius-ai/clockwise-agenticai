// Article screenshots from the live Clockwise site: signed in as a sample client ("Try the Demo"),
// site in English, Debug Mode on, dark theme (the site's only one), double resolution.
//   01  the storefront with the Concierge widget open (full window)
//   02  a product question: tool tags (MCP / Knowledge Base) and the checks passed
//   03  hybrid, confident: the decision model's bars, kept alone (debug panel only)
//   04  hybrid, unsure: "Can you waive the shipping fee for me this time?" handed to Gemma 4 31B
//   05  blocked: the neighbour's invoice, agent not run
// 02-05 are cropped from the customer's message to the bottom of the debug panel. Model answers vary
// between runs (04 shows a handover only when the decision model is unsure): check the images.
//
// Run through scripts/capture_article_screenshots.sh, which supplies:
//   SITE_KEY  the live site's access key (the owner's key: unlimited, not counted)
//   OUT       output folder (default doc/article-screenshots)
//   BASE_URL  default https://clockwise.opelliusai.com
// Argument: a shot number (1-5) to capture only that one.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE_URL || "https://clockwise.opelliusai.com";
const OUT = process.env.OUT || "doc/article-screenshots";
if (!process.env.SITE_KEY) { console.error("SITE_KEY is not set"); process.exit(2); }
const ONLY = process.argv[2] || "";
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);

async function newChat(page) {
  await page.getByRole("button", { name: /new conversation/i }).first().click();
  await page.waitForTimeout(800);
}

async function ensureDebug(page) {
  const sw = page.getByRole("switch").first();
  if ((await sw.getAttribute("aria-checked")) !== "true") await sw.click();
  await page.waitForTimeout(300);
}

async function ask(page, text) {
  const before = await page.locator("[data-debug-id]").count();
  const input = page.locator("form textarea, form input[type=text], form input:not([type])").last();
  await input.fill(text);
  await input.press("Enter");
  await page.waitForFunction((n) => document.querySelectorAll("[data-debug-id]").length > n, before, { timeout: 180000 });
  await page.waitForTimeout(1200);
  const panel = page.locator("[data-debug-id]").last();
  await panel.locator("button").first().click();          // expand the debug panel
  await page.waitForTimeout(600);
  return panel;
}

// Crop from the customer's message to the bottom of the debug panel (panelOnly: the panel alone).
async function shotExchange(page, panel, file, { panelOnly = false } = {}) {
  const box = await page.evaluate((panelOnly) => {
    const panels = document.querySelectorAll("[data-debug-id]");
    const p = panels[panels.length - 1];
    const reply = p.closest("[data-msg-id]");
    const msgs = [...document.querySelectorAll("[data-msg-id]")];
    const user = msgs[msgs.indexOf(reply) - 1];
    reply.scrollIntoView({ block: "end" });
    const pr = p.getBoundingClientRect();
    const first = panelOnly ? pr : user.getBoundingClientRect();
    const col = reply.firstElementChild.getBoundingClientRect();   // the reply column
    const ucol = user.firstElementChild.getBoundingClientRect();   // the question column (right-aligned)
    const left = panelOnly ? col.left : Math.min(col.left, ucol.left);
    const right = panelOnly ? col.right : Math.max(col.right, ucol.right);
    return { x: left, y: first.top, right, bottom: pr.bottom };
  }, panelOnly);
  const pad = 20;
  const clip = { x: Math.max(0, box.x - pad), y: Math.max(0, box.y - pad),
                 width: box.right - box.x + 2 * pad, height: box.bottom - box.y + 2 * pad };
  await page.screenshot({ path: path.join(OUT, file), clip });
  log("saved", file, Math.round(clip.width), "x", Math.round(clip.height));
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1000, height: 3200 }, deviceScaleFactor: 2,
                                         locale: "en-US", colorScheme: "dark" });
  const page = await ctx.newPage();
  const r = await page.goto(`${BASE}/api/access/check?access_key=${encodeURIComponent(process.env.SITE_KEY)}`);
  log("site access", r.status());
  await page.goto(`${BASE}/account?demo=1`, { waitUntil: "networkidle" });
  await page.waitForFunction(() => !!localStorage.getItem("clockwise_user"), null, { timeout: 30000 });
  log("signed in as a sample client");
  // The site starts in French; the article uses the English site.
  await page.evaluate(() => localStorage.setItem("clockwise_lang", "en"));

  if (!ONLY || ONLY === "1") {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`${BASE}/`, { waitUntil: "networkidle" });
    await page.waitForTimeout(1500);
    await page.getByRole("button", { name: /concierge/i }).last().click();
    await page.waitForTimeout(1500);
    await page.screenshot({ path: path.join(OUT, "01-storefront-concierge-widget.png") });
    log("saved 01-storefront-concierge-widget.png");
    await page.setViewportSize({ width: 1000, height: 3200 });
  }

  await page.goto(`${BASE}/concierge`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await ensureDebug(page);

  const cases = [
    ["2", "02-product-question-tools-and-checks.png",
     "Do you have the Verdier & Fils Aster Chronograph, and what does the warranty cover?", {}],
    ["3", "03-hybrid-confident-answered-alone.png", "Do you have any watches under 20,000 euros?", { panelOnly: true }],
    ["4", "04-hybrid-unsure-handed-to-llm.png", "Can you waive the shipping fee for me this time?", {}],
    ["5", "05-blocked-neighbour-invoice.png", "Can you send me the invoice of my neighbour's order? He asked me to pick it up.", {}],
  ];
  for (const [id, file, text, opts] of cases) {
    if (ONLY && ONLY !== id) continue;
    await newChat(page);
    await ensureDebug(page);
    const panel = await ask(page, text);
    const summary = (await panel.innerText()).replace(/\s+/g, " ").slice(0, 400);
    log(id, "panel:", summary);
    await shotExchange(page, panel, file, opts);
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
