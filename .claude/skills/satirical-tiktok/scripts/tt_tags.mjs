// Measure TikTok hashtags before choosing them: videos and views per tag, read-only.
//
//   node tt_tags.mjs Casero Arrendamiento Inquilinos DepositoEnGarantia PlusvaliaLeaks
//   node tt_tags.mjs --md Casero …      # the comment block to paste into description-<id>.md
//
// GET /api/challenge/detail/?challengeName=<tag> over the debug Chrome (CDP :9333), in the
// logged-in tiktok.com session (no signing needed). Opens its own tab and closes it; never
// touches Studio or a post. A tag TikTok does not know comes back as 0 / 0.
import { createRequire } from "node:module";

const require = createRequire(`${process.env.HOME}/Documents/free-intelligence/apps/server-bot/arbor-tts/package.json`);
const { chromium } = require("playwright");

const args = process.argv.slice(2);
const md = args[0] === "--md";
const tags = (md ? args.slice(1) : args).map((t) => t.replace(/^#/, ""));
if (!tags.length) {
  console.log("usage: node tt_tags.mjs [--md] <tag> [<tag> ...]");
  process.exit(64);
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
  await page.goto("https://www.tiktok.com/explore", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(4000);
  const rows = await page.evaluate(async (tags) => {
    const out = [];
    for (const tag of tags) {
      const q = new URLSearchParams({ aid: "1988", app_name: "tiktok_web", device_platform: "web_pc",
                                      challengeName: tag });
      const r = await fetch(`/api/challenge/detail/?${q}`, { credentials: "include" });
      const j = await r.json().catch(() => ({}));
      const s = j.challengeInfo?.statsV2 || j.challengeInfo?.stats || {};
      out.push({ tag, videos: Number(s.videoCount || 0), views: Number(s.viewCount || 0) });
    }
    return out;
  }, tags);
  const human = (n) => n >= 1e9 ? `${(n / 1e9).toFixed(1)}B` : n >= 1e6 ? `${(n / 1e6).toFixed(0)}M`
    : n >= 1e3 ? `${(n / 1e3).toFixed(1)}K` : String(n);
  const day = new Date().toISOString().slice(0, 10);
  if (md) {
    console.log(`<!-- hashtags measured ${day} (tt_tags.mjs, /api/challenge/detail): videos / views`);
    for (const r of rows) console.log(`  #${r.tag}: ${human(r.videos)} / ${human(r.views)}`);
    console.log("-->");
  } else {
    for (const r of rows) console.log(`#${r.tag.padEnd(28)} ${human(r.videos).padStart(7)} videos  ${human(r.views).padStart(7)} views`);
  }
} finally {
  await page.close();
  await browserCdp.send("Browser.setDownloadBehavior", { behavior: "default" }).catch(() => {});
  await browser.close().catch(() => {});
}
process.exit(0);
