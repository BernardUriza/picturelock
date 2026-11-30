// A web page -> a "receipt" crop with the key sentence highlighted, over the debug Chrome (CDP :9333).
//
//   node web_receipt.mjs <url> <out.png> --find "<text on the page>" [--find "<more>"] \
//        [--width 1100] [--pad 140] [--scale 2] [--wait 2500] [--selector "<css>"]
//
// Opens ITS OWN tab (never touches Bernard's), loads the page at a readable width, finds the
// first element whose text contains each --find string (case/whitespace-insensitive), wraps the
// matching characters in a yellow <mark>, scrolls the first match into view and screenshots the
// box that contains every match plus --pad px of context. The PNG goes straight into
// receipt_card.py as a panel (no y bands needed: the marker is already on the image). It also
// writes <out>.json with the url, title, fetch time and the matched strings, for sources-<id>.md.
//
// --open first opens every <details> and clicks every [aria-expanded="false"] toggle (FAQ accordions).
// --selector restricts the search (e.g. "article", "table"), which keeps nav text and cookie
// banners out. Exit 1 when a --find string is not on the page: a receipt that is not there is
// not a receipt. Look at the PNG before using it (paywall, consent overlay, a wrong match).
import fs from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(`${process.env.HOME}/Documents/free-intelligence/apps/server-bot/arbor-tts/package.json`);
const { chromium } = require("playwright");

const argv = process.argv.slice(2);
const [url, out] = argv;
const opt = { find: [], width: 1100, pad: 140, scale: 2, wait: 2500, selector: "body", open: false };
for (let i = 2; i < argv.length; i++) {
  const k = argv[i].replace(/^--/, "");
  if (k === "find") opt.find.push(argv[++i]);
  else if (k === "open") opt.open = true;
  else if (k in opt) opt[k] = argv[++i];
}
if (!url || !out || !opt.find.length) {
  console.error('usage: web_receipt.mjs <url> <out.png> --find "<text>" [--find ...] [--width N] [--pad N] [--selector css]');
  process.exit(1);
}

const browser = await chromium.connectOverCDP("http://127.0.0.1:9333");
// connectOverCDP sends Browser.setDownloadBehavior allowAndName on the DEFAULT context (once, at
// connect; playwright-core lib/server/chromium/crBrowser.js CRBrowserContext._initialize), so while
// this process lives EVERY download of the shared Chrome, other sessions' WhatsApp audios included,
// lands in $TMPDIR/playwright-artifacts-*/<uuid> and is deleted on exit (History ids 331, 359, 360;
// 2026-10-28/29). Hand the downloads back to Chrome right away; no script here uses page downloads.
const browserCdp = await browser.newBrowserCDPSession();
await browserCdp.send("Browser.setDownloadBehavior", { behavior: "default" });
const page = await browser.contexts()[0].newPage();
try {
  await page.setViewportSize({ width: Number(opt.width), height: 1400 });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width: Number(opt.width), height: 1400, deviceScaleFactor: Number(opt.scale), mobile: false,
  });
  await page.goto(url, { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForTimeout(Number(opt.wait));
  // Consent walls dim or cover the text: click the first visible accept button, if any.
  await page.evaluate(() => {
    const re = /^(accept( all)?( cookies)?|i agree|agree|aceptar( todo| todas)?|akzeptieren|alle akzeptieren|got it|ok|allow all|continue|consent|agree( and| &) (close|continue))$/i;
    const b = [...document.querySelectorAll("button, a, [role=button]")]
      .find((el) => re.test((el.innerText || "").trim()) && el.getBoundingClientRect().height > 0);
    if (b) b.click();
  }).catch(() => {});
  await page.waitForTimeout(600);
  // Whatever is left fixed over the page (a dimmer, a subscribe modal) is hidden; the text is the receipt.
  // Run again right before the screenshot: consent managers often inject their modal late, after
  // the scroll (Cyprus Mail, 2026-10-08: the CMP covered the quote in the first crop).
  // final = the pass right before the capture: then ANY fixed/sticky element is hidden unless it holds the
  // marked text, because a small floating one (a "follow us" pill, a share bar) lands on top of the quote
  // in the crop (El Universal, 2026-10-26: Google's "Añadir a fuentes preferidas" covered «12 de las 25»).
  const hideOverlays = (final = false) => page.evaluate((final) => {
    const vw = innerWidth, vh = innerHeight;
    for (const el of document.querySelectorAll("body *")) {
      const cs = getComputedStyle(el);
      if (cs.position !== "fixed" && cs.position !== "sticky") continue;
      if (final && !el.querySelector("[data-receipt], [data-receipt-root]") && !el.closest("[data-receipt-root]")?.isSameNode(el)) { el.style.setProperty("display", "none", "important"); continue; }
      const r = el.getBoundingClientRect();
      if (r.width * r.height > 0.4 * vw * vh) el.style.setProperty("display", "none", "important");
    }
    // A clipping ancestor (overflow:hidden, a teaser max-height) cut the first marked line in half in the
    // capture (El Universal, 2026-10-26): open every ancestor of the marked text.
    if (final) for (const m of document.querySelectorAll("[data-receipt]")) {
      for (let e = m.parentElement; e && e !== document.body; e = e.parentElement) {
        const cs = getComputedStyle(e);
        if (cs.overflow !== "visible" || cs.maxHeight !== "none") { e.style.setProperty("overflow", "visible", "important"); e.style.setProperty("max-height", "none", "important"); }
      }
    }
    document.documentElement.style.overflow = "auto";
    document.body.style.overflow = "auto";
  }, final).catch(() => {});
  await hideOverlays();
  if (opt.open) {
    // FAQ accordions: open every <details> and click every collapsed toggle, so the answer is laid out.
    await page.evaluate(() => {
      document.querySelectorAll("details").forEach((d) => { d.open = true; });
      document.querySelectorAll('[aria-expanded="false"]').forEach((b) => { try { b.click(); } catch {} });
    });
    await page.waitForTimeout(800);
  }

  // Lazy bodies: El Informador (2026-10-26) renders the article text only after a scroll, so the
  // needle was "NOT ON PAGE" while curl had it. One capped sweep down and back loads it; the cap
  // stops infinite-scroll pages from appending the next article forever.
  await page.evaluate(async () => {
    for (let i = 0, y = 0; i < 30 && y < document.body.scrollHeight; i++, y += innerHeight * 0.8) {
      scrollTo(0, y);
      await new Promise((r) => setTimeout(r, 150));
    }
    scrollTo(0, 0);
  }).catch(() => {});
  await page.waitForTimeout(600);
  const result = await page.evaluate(({ finds, selector }) => {
    const norm = (s) => s.replace(/\s+/g, " ").toLowerCase();
    const root = document.querySelector(selector) || document.body;
    const missing = [];
    const rects = [];
    for (const needle of finds) {
      const n = norm(needle);
      // Smallest element whose text holds the needle.
      let best = null;
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
      for (let el = walker.currentNode; el; el = walker.nextNode()) {
        // nodeType, not instanceof HTMLElement: AMP pages (El Informador, 2026-10-26) replace
        // window.HTMLElement, so instanceof was false for every node, even <body>, and every
        // needle came back "NOT ON PAGE".
        if (el.nodeType !== 1 || typeof el.innerText !== "string") continue;
        if (["SCRIPT", "STYLE", "NOSCRIPT"].includes(el.tagName)) continue;
        if (norm(el.innerText || "").includes(n) && (!best || el.innerText.length < best.innerText.length)) best = el;
      }
      if (!best) { missing.push(needle); continue; }
      // Wrap the matching characters across text nodes in <mark>.
      const tw = document.createTreeWalker(best, NodeFilter.SHOW_TEXT);
      const nodes = [];
      let full = "";
      for (let t = tw.nextNode(); t; t = tw.nextNode()) { nodes.push({ t, start: full.length }); full += t.data; }
      const idx = norm(full).indexOf(n);
      let marked = false;
      if (idx >= 0) {
        // norm() collapses whitespace, so map back by walking the raw string.
        let raw = 0, seen = 0, from = -1, to = -1;
        for (; raw < full.length; raw++) {
          const ch = full[raw];
          const ws = /\s/.test(ch);
          if (ws && raw > 0 && /\s/.test(full[raw - 1])) continue;
          if (seen === idx) from = raw;
          seen++;
          if (seen === idx + n.length) { to = raw + 1; break; }
        }
        if (from >= 0 && to > from) {
          const range = document.createRange();
          const locate = (pos, end) => {
            for (let i = nodes.length - 1; i >= 0; i--) {
              const { t, start } = nodes[i];
              if (pos >= start && (end ? pos <= start + t.data.length : pos < start + t.data.length)) return [t, pos - start];
            }
            return [nodes[0].t, 0];
          };
          const [sn, so] = locate(from, false);
          const [en, eo] = locate(to, true);
          range.setStart(sn, so); range.setEnd(en, eo);
          const mark = document.createElement("mark");
          mark.style.cssText = "background:#ffe74c;color:#111;padding:0 2px;box-decoration-break:clone;-webkit-box-decoration-break:clone";
          try { range.surroundContents(mark); marked = true; } catch {
            // The match crosses an element (<em>, <a>, <strong>): mark it one text node at a time,
            // so only the sentence is yellow, not the whole paragraph (marcha, 2026-10-20).
            for (const { t, start } of nodes) {
              const a = Math.max(from, start), b = Math.min(to, start + t.data.length);
              if (b <= a) continue;
              const r = document.createRange();
              r.setStart(t, a - start); r.setEnd(t, b - start);
              const m = mark.cloneNode();
              try { r.surroundContents(m); marked = true; } catch {}
            }
          }
        }
      }
      let target = best;
      if (!marked) best.style.cssText += ";background:#ffe74c";
      else target = best.querySelector("mark:last-of-type") || best;   // crop around the marked lines, not the container
      target.setAttribute("data-receipt", "1");
      target.scrollIntoView({ block: "center" });
    }
    root.setAttribute("data-receipt-root", "1");
    return { missing, title: document.title, textLen: (root.innerText || "").length };
  }, { finds: opt.find, selector: opt.selector });
  await page.waitForTimeout(1200);
  await hideOverlays(true);
  const geom = await page.evaluate(() => {
    const rects = [...document.querySelectorAll("[data-receipt]")].map((el) => {
      const r = el.getBoundingClientRect();
      return { x: r.x + window.scrollX, y: r.y + window.scrollY, w: r.width, h: r.height };
    });
    const rr = (document.querySelector("[data-receipt-root]") || document.body).getBoundingClientRect();
    return { rects, rootRect: { x: rr.x + window.scrollX, w: rr.width } };
  });
  Object.assign(result, geom);

  if (result.missing.length) {
    console.error(`NOT ON PAGE (${result.title}, ${result.textLen} chars): ${result.missing.map((m) => JSON.stringify(m)).join(", ")}`);
    await page.screenshot({ path: out.replace(/\.png$/, "-miss.png"), fullPage: false });
    // exitCode, not exit(): exit() skipped the finally and left the tab open in Bernard's Chrome
    // (six El Informador tabs, 2026-10-26).
    process.exitCode = 1;
  } else {
  const pad = Number(opt.pad);
  // Full width of the container (the column of text), context above and below the matches.
  const x0 = Math.max(0, result.rootRect.x - 16);
  const x1 = Math.min(Number(opt.width), result.rootRect.x + result.rootRect.w + 16);
  const y0 = Math.max(0, Math.min(...result.rects.map((r) => r.y)) - pad);
  const y1 = Math.max(...result.rects.map((r) => r.y + r.h)) + pad;
  // CDP capture: Playwright's screenshot ignores the emulated DPR on a CDP-attached page.
  const shot = await cdp.send("Page.captureScreenshot", {
    format: "png", captureBeyondViewport: true,
    clip: { x: x0, y: y0, width: x1 - x0, height: y1 - y0, scale: 1 }, // DPR already = --scale
  });
  fs.writeFileSync(out, Buffer.from(shot.data, "base64"));
  fs.writeFileSync(out.replace(/\.png$/, ".json"), JSON.stringify({
    url, title: result.title, fetched: new Date().toISOString(), find: opt.find, clip: { x0, y0, x1, y1 },
  }, null, 2));
  console.log(`${out}: ${Math.round(x1 - x0)}x${Math.round(y1 - y0)} css px · "${result.title}"`);
  }
} finally {
  await page.close();
  await browserCdp.send("Browser.setDownloadBehavior", { behavior: "default" }).catch(() => {});
  await browser.close();
}
