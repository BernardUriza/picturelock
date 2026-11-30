// TikTok Studio upload for @plusvalialeaks over the debug Chrome (CDP :9333). NEVER posts.
//
//   node tt_upload.mjs open  <video.mp4>                  own tab, verify the account, attach the video
//   node tt_upload.mjs fill  <description.md> <cover.jpg> caption + AI label + cover + privacy in that tab
//   node tt_upload.mjs privacy ["Only you"]                set "Who can watch this video" by hand
//   node tt_upload.mjs check <screenshot.png> <description.md>  account, caption as typed, privacy; exit 1 on a mismatch
//   node tt_upload.mjs upload <video.mp4> <description.md> <cover.jpg> <screenshot.png>
//        the same four steps in the channel's OWN browser context (default since 2026-10-08):
//        Bernard's personal TikTok in the default context is never touched or logged out
//
// `upload` creates an isolated context in the debug Chrome (its own window, its own cookies)
// from the session saved in ~/.cache/tt-plusvalialeaks/state.json. With no session (or an
// expired one) it logs in from ~/.secrets/tiktok-plusvalialeaks.txt — never printed — and
// waits for Bernard to type TikTok's 6-digit code (and any captcha) in that window. The
// process STAYS ALIVE until he posts or closes the tab: a CDP-created context dies with the
// connection, and the filled form must survive until his click. The session is saved again
// on the way out, so the next video needs no code.
//
// Privacy is a CONTRACT of the description, not a step to remember: a line `privacy: Only you`
// in description-<id>.md's header (above the first ---). No line = Everyone. fill applies it and
// check fails when the form disagrees, so a video tied to a live dispute (El cambiazo, La denuncia,
// A satisfacción, 2026-10-07) cannot reach Post as public by someone skipping a step.
//
// Run from picturelock/. The Post click is Bernard's: posting is outward-facing and the auto-mode
// classifier blocks it ([Real-World Transactions], 2026-10-07). Hand him the filled tab.
// Every command re-checks the account and exits 2 when it is not the channel.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(`${process.env.HOME}/Documents/free-intelligence/apps/server-bot/arbor-tts/package.json`);
const { chromium } = require("playwright");

// @plusvalialeaks by its user ID. The NickName is a display name TikTok can change under us
// (user12679347118 on 2026-10-06, user37493839775 on 2026-10-08): matching on it stopped the
// upload as "NOT the channel" while the channel itself was logged in.
const CHANNEL = "7693691838793188359";
const [cmd, ...args] = process.argv.slice(2);
const log = (...a) => console.log(...a);
const PRIVACY = /^(Everyone|Friends|Only you)$/; // the trigger shows the current value

function descParts(file) {
  const [header, caption = ""] = fs.readFileSync(file, "utf8").split(/^---\s*$/m);
  const privacy = (header.match(/^privacy:\s*(.+?)\s*$/m) || [])[1] || "Everyone";
  if (!PRIVACY.test(privacy)) { log(`bad privacy "${privacy}" in ${file}; one of ${PRIVACY}`); process.exit(1); }
  return { caption: caption.trim(), privacy };
}

// Attach a LOCAL file through CDP. Playwright's setInputFiles refuses files over 50 MB on a
// CDP-attached browser ("not co-located with the server") although Chrome runs on this Mac;
// DOM.setFileInputFiles takes the path and has no such cap (El turismo del fracaso: 91 MB, 2026-10-07).
async function attachLocal(page, selector, file) {
  const abs = path.resolve(file);
  if (!fs.existsSync(abs)) { log(`no such file: ${abs}`); process.exit(1); }
  const cdp = await page.context().newCDPSession(page);
  const { result } = await cdp.send("Runtime.evaluate", { expression: `document.querySelector(${JSON.stringify(selector)})` });
  if (!result.objectId) { log(`no ${selector} on the page`); process.exit(1); }
  await cdp.send("DOM.setFileInputFiles", { files: [abs], objectId: result.objectId });
  // React listens for the change event, which the CDP path does not fire by itself.
  await cdp.send("Runtime.callFunctionOn", {
    objectId: result.objectId,
    functionDeclaration: "function () { this.dispatchEvent(new Event('input', { bubbles: true })); this.dispatchEvent(new Event('change', { bubbles: true })); }",
  });
  await cdp.detach();
}

// TikTok's Select, labelled by its current value (not a <select>). The upload form says
// "Only you"; the Studio posts list calls the same thing "Only me".
const privacyTrigger = (page) => page.locator("button.Select__trigger").filter({ hasText: PRIVACY }).first();
const privacyNow = async (page) => (await privacyTrigger(page).innerText().catch(() => "?")).trim();

async function setPrivacy(page, want) {
  const trigger = privacyTrigger(page);
  await trigger.scrollIntoViewIfNeeded();
  if ((await privacyNow(page)) === want) return want;
  if ((await trigger.getAttribute("aria-expanded")) !== "true") await trigger.click();
  await page.locator(".Select__item").filter({ hasText: new RegExp(`^${want}`) }).first().click();
  await page.waitForTimeout(800);
  return privacyNow(page);
}

const browser = await chromium.connectOverCDP("http://127.0.0.1:9333");
// connectOverCDP sends Browser.setDownloadBehavior allowAndName on the DEFAULT context (once, at
// connect; playwright-core lib/server/chromium/crBrowser.js CRBrowserContext._initialize), so while
// this process lives EVERY download of the shared Chrome, other sessions' WhatsApp audios included,
// lands in $TMPDIR/playwright-artifacts-*/<uuid> and is deleted on exit (History ids 331, 359, 360;
// 2026-10-28/29). Hand the downloads back to Chrome right away; no script here uses page downloads.
const browserCdp = await browser.newBrowserCDPSession();
await browserCdp.send("Browser.setDownloadBehavior", { behavior: "default" });
const uploadTab = () =>
  browser.contexts().flatMap((c) => c.pages()).find((p) => p.url().includes("tiktokstudio/upload"));

async function account(page) {
  return page.evaluate(async () => {
    const r = await fetch("/tiktokstudio/api/web/user?aid=1988", { credentials: "include" });
    const u = (await r.json().catch(() => ({}))).userBaseInfo?.UserProfile?.UserBase ?? {};
    return u.Id ? `${u.Id}` : null;
  });
}

async function requireChannel(page) {
  const nick = await account(page);
  log("account id:", nick, nick === CHANNEL ? "(@plusvalialeaks)" : "");
  if (nick !== CHANNEL) {
    log(`NOT the channel (${CHANNEL}) — stop; switching accounts is in SKILL.md step 6`);
    process.exit(2);
  }
}

async function fillForm(page, descFile, coverFile) {
  const { caption, privacy } = descParts(descFile);
  // A character followed by U+FE0F (✍️, ✔️) made TikTok's Draft editor drop the WHOLE line
  // (cambiazo, 2026-10-07). Refuse it here; use single-code-point emoji (📝, ✅).
  const bad = caption.split("\n").filter((l) => l.includes("️"));
  if (bad.length) { log("emoji with U+FE0F in:", bad); return false; }
  const lines = caption.split("\n");
  const tags = (lines[lines.length - 1].startsWith("#") ? lines.pop() : "").split(/\s+/).filter(Boolean);

  for (const name of ["Got it", "Turn on"]) {
    const b = page.getByRole("button", { name, exact: true });
    if (await b.count()) await b.first().click().catch(() => {});
  }
  await page.getByText("Uploaded", { exact: false }).first().waitFor({ timeout: 120000 })
    .catch(() => log("no 'Uploaded' text yet; continuing"));

  const ed = page.locator(".public-DraftEditor-content");
  await ed.click();
  await page.keyboard.press("Meta+A");
  await page.keyboard.press("Backspace");
  for (let i = 0; i < lines.length; i++) {
    if (lines[i]) await page.keyboard.insertText(lines[i]);
    // TikTok turns a URL into a link entity asynchronously; text inserted before that settles
    // is lost — the line after the receipt URL vanished (La denuncia, 2026-10-07).
    if (/https?:\/\//.test(lines[i])) await page.waitForTimeout(1500);
    if (i < lines.length - 1) await page.keyboard.press("Shift+Enter");
    if (/https?:\/\//.test(lines[i])) await page.waitForTimeout(800);
  }
  await page.keyboard.press("Shift+Enter");
  for (const t of tags) {
    await page.keyboard.type(t, { delay: 40 });
    await page.waitForTimeout(900);
    await page.keyboard.press("Space");
    await page.waitForTimeout(300);
  }
  let typed = await ed.innerText();
  // The FIRST line (the keyword paragraph, the one search reads) came out blank on Casas
  // (2026-10-08) while every later line landed: the editor drops the first insert. Put it back
  // at the very start and read the editor again.
  const first = lines.find((l) => l.trim());
  if (first && !typed.includes(first.trim().slice(0, 40))) {
    await ed.click();
    await page.keyboard.press("Meta+ArrowUp");
    await page.waitForTimeout(400);
    await page.keyboard.insertText(first);
    await page.waitForTimeout(800);
    typed = await ed.innerText();
    log("first line re-inserted:", typed.includes(first.trim().slice(0, 40)));
  }
  const missing = lines.filter((l) => l.trim() && !typed.includes(l.trim().slice(0, 40)));
  log("caption chars:", typed.length, missing.length ? `MISSING LINES: ${JSON.stringify(missing)}` : "all lines present");

  const more = page.getByText("Show more", { exact: true });
  if (await more.count()) await more.first().click();
  await page.getByText("AI-generated content", { exact: false }).first().scrollIntoViewIfNeeded();
  const sw = page.locator("xpath=//*[contains(text(),'AI-generated content')]/ancestor::*[.//*[contains(@class,'Switch__content')]][1]//*[contains(@class,'Switch__content')]").first();
  const box = page.locator("xpath=//*[contains(text(),'AI-generated content')]/ancestor::*[.//*[@role='switch' or self::input[@type='checkbox']]][1]//*[@role='switch' or self::input[@type='checkbox']]").first();
  if (!(await box.isChecked().catch(() => false))) {
    await sw.click({ force: true }); // the thumb span intercepts a normal click
    await page.waitForTimeout(800);
    const turnOn = page.getByRole("button", { name: "Turn on", exact: true });
    if (await turnOn.count()) await turnOn.first().click();
    await page.waitForTimeout(800);
  }
  log("AI label on:", await box.isChecked().catch(() => "?"));

  await page.getByText("Edit cover", { exact: true }).first().click();
  await page.getByText("Upload cover", { exact: false }).first().click();
  await page.locator('input[type="file"][accept*="image"]').first().setInputFiles(coverFile);
  await page.waitForTimeout(4000);
  for (const name of ["Confirm", "Save"]) {
    const b = page.getByRole("button", { name, exact: true });
    if (await b.count()) { await b.last().click(); log("cover:", name); break; }
  }
  await page.waitForTimeout(3000);
  const set = await setPrivacy(page, privacy);
  log("privacy:", set, set === privacy ? "" : `— WANTED ${privacy}`);
  if (set !== privacy) return false;
  log("post button enabled:", await page.locator('[data-e2e="post_video_button"]').isEnabled().catch(() => "?"));
  log("Leave location empty. Bernard clicks Post.");
  return true;
}

async function checkForm(page, shot, descFile) {
  const { privacy } = descParts(descFile);
  const now = await privacyNow(page);
  log("privacy:", now, now === privacy ? "(matches the description)" : `— MISMATCH, description says ${privacy}`);
  log("caption:\n" + (await page.locator(".public-DraftEditor-content").innerText()));
  await page.screenshot({ path: shot, fullPage: true });
  log("screenshot:", shot);
  return now === privacy;
}

const STATE = `${process.env.HOME}/.cache/tt-plusvalialeaks/state.json`;
const UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload?from=webapp";

function secrets() {
  const env = {};
  for (const line of fs.readFileSync(`${process.env.HOME}/.secrets/tiktok-plusvalialeaks.txt`, "utf8").split("\n")) {
    const m = line.match(/^([A-Z_]+)=(.*)$/);
    if (m) env[m[1]] = m[2].trim();
  }
  if (!env.TIKTOK_EMAIL || !env.TIKTOK_PASSWORD) { log("~/.secrets/tiktok-plusvalialeaks.txt lacks TIKTOK_EMAIL / TIKTOK_PASSWORD"); process.exit(1); }
  return env;
}

async function saveState(ctx) {
  fs.mkdirSync(path.dirname(STATE), { recursive: true });
  await ctx.storageState({ path: STATE });
  fs.chmodSync(STATE, 0o600);
}

async function waitForChannel(page, minutes) {
  for (let i = 0; i < minutes * 12; i++) {
    if ((await account(page).catch(() => null)) === CHANNEL) return true;
    await page.waitForTimeout(5000);
  }
  return false;
}

async function isolatedUpload(video, descFile, coverFile, shot) {
  if (!shot) { log("usage: upload <video.mp4> <description.md> <cover.jpg> <screenshot.png>"); process.exit(64); }
  descParts(descFile); // fail on a bad privacy line before opening anything
  const ctx = await browser.newContext(fs.existsSync(STATE) ? { storageState: STATE } : {});
  const page = await ctx.newPage();
  await page.goto(UPLOAD_URL, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(5000);
  let nick = await account(page).catch(() => null);
  log("isolated context account:", nick);
  if (nick !== CHANNEL) {
    const { TIKTOK_EMAIL, TIKTOK_PASSWORD } = secrets();
    await page.goto("https://www.tiktok.com/login/phone-or-email/email", { waitUntil: "domcontentloaded" });
    await page.locator('input[name="username"]').fill(TIKTOK_EMAIL, { timeout: 30000 });
    await page.locator('input[type="password"]').fill(TIKTOK_PASSWORD);
    await page.locator('button[type="submit"], [data-e2e="login-button"]').first().click();
    log("login sent — Bernard: type TikTok's 6-digit code (and any captcha) in the new Chrome window");
    if (!(await waitForChannel(page, 15))) { log("the channel did not log in within 15 min — stop"); process.exit(2); }
    await saveState(ctx);
    log("logged in; session saved for the next upload");
    await page.goto(UPLOAD_URL, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(5000);
  }
  await requireChannel(page);
  await attachLocal(page, 'input[type="file"]', video);
  log("video attached:", video);
  if (!(await fillForm(page, descFile, coverFile))) { log("fill failed — the tab stays open for Bernard"); }
  const ok = await checkForm(page, shot, descFile);
  await saveState(ctx);
  log(ok ? "READY — Bernard clicks Post in the PlusvaliaLeaks window. Waiting (30 min max)…" : "CHECK FAILED — read the screenshot; the tab stays open");
  // Stay alive: closing the connection would dispose the context and the filled form with it.
  for (let i = 0; i < 360 && !page.isClosed(); i++) {
    if (!page.url().includes("tiktokstudio/upload")) { log("left the upload page:", page.url()); break; }
    await new Promise((r) => setTimeout(r, 5000));
  }
  if (!page.isClosed()) await saveState(ctx).catch(() => {});
  log("done; verify the post on /tiktokstudio/content");
}

if (cmd === "open") {
  const page = await browser.contexts()[0].newPage();
  await page.goto("https://www.tiktok.com/tiktokstudio/upload?from=webapp", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(5000);
  await requireChannel(page);
  await attachLocal(page, 'input[type="file"]', args[0]);
  log("video attached:", args[0]);
} else if (cmd === "fill") {
  const page = uploadTab();
  if (!page) { log("no upload tab — run `open` first"); process.exit(1); }
  await requireChannel(page);
  if (!(await fillForm(page, args[0], args[1]))) process.exit(1);
} else if (cmd === "privacy") {
  const page = uploadTab();
  if (!page) { log("no upload tab — run `open` first"); process.exit(1); }
  await requireChannel(page);
  const want = args[0] || "Only you";
  const now = await setPrivacy(page, want);
  log("privacy:", now);
  if (now !== want) process.exit(1);
} else if (cmd === "check") {
  const page = uploadTab();
  if (!page) { log("no upload tab"); process.exit(1); }
  await requireChannel(page);
  if (!args[1]) { log("check needs the description too: check <shot.png> <description.md>"); process.exit(64); }
  if (!(await checkForm(page, args[0], args[1]))) process.exit(1);
} else if (cmd === "upload") {
  await isolatedUpload(...args);
} else {
  log("usage: tt_upload.mjs upload <video> <description.md> <cover.jpg> <shot.png> | open <video> | fill <description.md> <cover.jpg> | privacy [\"Only you\"] | check <shot.png> <description.md>");
  process.exit(64);
}
await browserCdp.send("Browser.setDownloadBehavior", { behavior: "default" }).catch(() => {});
await browser.close().catch(() => {}); // disconnects the CDP session; Chrome and the tab stay
process.exit(0);
