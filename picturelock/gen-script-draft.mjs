import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { resolve, dirname, join, basename } from "node:path";

/**
 * Auto-draft voiceover narration — the last human step, automated. Reads a
 * `voiceover_script.md` (from `picturelock script`), drafts budget-fitted
 * narration for each segment with Claude (vision-grounded on the segment's
 * keyframes), and emits a recorder script module `script-<id>.js`.
 *
 * That module feeds BOTH downstream producers unchanged: a human records it in
 * the browser recorder, OR gen-voiceover-tts.mjs synthesizes it. So this closes
 * the loop — an agent can go from silent clips to a finished narrated video
 * with no human in the path.
 *
 * Why Claude: drafting is reasoning + constrained writing, and attaching the
 * keyframe PNGs (Claude is vision-capable) grounds the narration in what's
 * actually on screen rather than guessing from filenames. TTS stays on OpenAI
 * (the onyx voice) — different capability, different tool.
 *
 * Usage:
 *   ANTHROPIC_API_KEY=... \
 *     node gen-script-draft.mjs <voiceover_script.md> <out/script-<id>.js> [options]
 *
 * Options:
 *   --clip-id <id>    id baked into the module (default: derived from out file)
 *   --video <name>    videoFile for the module (default: trimmed.mp4)
 *   --wps <n>         words/sec pacing budget (default: 2.5 — CLAUDE.md rule #3)
 *   --model <name>    Anthropic model (default: claude-sonnet-4-6)
 *   --max-kf <n>      keyframes attached per segment for vision (default: 2)
 *   --dry-run         skip the API; emit budget-length placeholder text so the
 *                     .md parse + module emit + downstream chain are verifiable
 *                     offline with no API key.
 */

const WPS_DEFAULT = 2.5;

function parseArgs(argv) {
  const positional = [];
  const opts = {
    clipId: null, video: "trimmed.mp4", wps: WPS_DEFAULT,
    model: "claude-sonnet-4-6", maxKf: 2, dryRun: false,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--dry-run") opts.dryRun = true;
    else if (a === "--clip-id") opts.clipId = argv[++i];
    else if (a === "--video") opts.video = argv[++i];
    else if (a === "--wps") opts.wps = Number(argv[++i]);
    else if (a === "--model") opts.model = argv[++i];
    else if (a === "--max-kf") opts.maxKf = Number(argv[++i]);
    else positional.push(a);
  }
  return { positional, opts };
}

function die(msg) {
  console.error(`✗ ${msg}`);
  process.exit(1);
}

function mmssToSeconds(s) {
  const [m, sec] = s.split(":").map(Number);
  return m * 60 + sec;
}

/** Parse the voiceover_script.md emitted by ScriptStage into structured
 *  segments. Mirrors the exact format _write_voiceover_script writes. */
function parseSegments(md) {
  const headerRe =
    /^##\s+Segment\s+(\d+)\s*\.\s*`([^`]+)`\s*`\[(\d+:\d+)\s*-\s*(\d+:\d+)\]`\s*\(duration:\s*(\d+:\d+)\)/gm;
  const matches = [...md.matchAll(headerRe)];
  if (matches.length === 0) {
    die("no '## Segment NN ...' headers found — is this a voiceover_script.md from `picturelock script`?");
  }
  const segs = [];
  for (let i = 0; i < matches.length; i++) {
    const m = matches[i];
    const blockStart = m.index + m[0].length;
    const blockEnd = i + 1 < matches.length ? matches[i + 1].index : md.length;
    const block = md.slice(blockStart, blockEnd);
    const keyframes = [...block.matchAll(/`(keyframes\/[^`]+)`/g)].map((x) => x[1]);
    const zoomCues = [...block.matchAll(/zoom\s+[\d.]+×[^\n]*?(?:—\s*_([^_]+)_)?$/gm)]
      .map((x) => x[1])
      .filter(Boolean);
    segs.push({
      num: Number(m[1]),
      label: m[2],
      start: mmssToSeconds(m[3]),
      end: mmssToSeconds(m[4]),
      duration: mmssToSeconds(m[5]),
      keyframes,
      zoomCues,
    });
  }
  return segs;
}

function extractTotalRuntime(md, fallback) {
  const m = md.match(/Total runtime:\s*\*\*(\d+:\d+)\*\*/);
  return m ? mmssToSeconds(m[1]) : fallback;
}

function constNameFromId(id) {
  let s = id.toUpperCase().replace(/[^A-Z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  if (/^[0-9]/.test(s)) s = `CLIP_${s}`;
  return s || "SCRIPT";
}

function wordBudget(durationSeconds, wps) {
  return Math.max(3, Math.round(durationSeconds * wps));
}

/** Build the cue string surfaced to the recorder/narrator for a segment. */
function segmentCue(seg) {
  const bits = [];
  if (seg.zoomCues.length) bits.push(`zoom: ${seg.zoomCues.join(", ")}`);
  if (seg.keyframes.length) bits.push(`${seg.keyframes.length} keyframe(s)`);
  return bits.join(" · ") || seg.label;
}

/** Read a keyframe PNG as a base64 image content block for Claude vision. */
function imageBlock(mdDir, kfRel) {
  const path = resolve(mdDir, kfRel);
  if (!existsSync(path)) return null;
  const data = readFileSync(path).toString("base64");
  return { type: "image", source: { type: "base64", media_type: "image/png", data } };
}

/** Call Claude once with all segments (text + keyframe images) and parse the
 *  JSON array of drafted narration back. */
async function draftWithClaude(segments, mdDir, opts) {
  const content = [];
  content.push({
    type: "text",
    text:
      "You are drafting the spoken voiceover for a screencast demo video. " +
      "Below is one block per segment: its visual context (keyframe images), " +
      "how long the segment lasts, and a hard word budget. Write natural " +
      "spoken narration for each segment.\n\n" +
      "Rules:\n" +
      "- Stay AT OR UNDER each segment's max word count — over-budget lines " +
      "don't fit the clip.\n" +
      "- Sound like a person talking through what's on screen, not marketing " +
      "copy. Plain, specific, confident.\n" +
      "- Make the segments flow as one continuous script (segment N should " +
      "follow naturally from N-1).\n" +
      "- Ground every line in what the keyframes actually show.\n",
  });
  for (const seg of segments) {
    const budget = wordBudget(seg.duration, opts.wps);
    content.push({
      type: "text",
      text:
        `\n=== Segment ${seg.num} (id ${seg.num}) — "${seg.label}" ===\n` +
        `Duration: ${seg.duration}s · MAX ${budget} words` +
        (seg.zoomCues.length ? ` · camera focus: ${seg.zoomCues.join(", ")}` : "") +
        `\nKeyframes:`,
    });
    for (const kf of seg.keyframes.slice(0, opts.maxKf)) {
      const block = imageBlock(mdDir, kf);
      if (block) content.push(block);
    }
  }
  content.push({
    type: "text",
    text:
      "\nRespond with ONLY a JSON array, no prose, no code fences:\n" +
      '[{"id": <segment id>, "text": "<narration>"}, ...]',
  });

  const res = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "x-api-key": process.env.ANTHROPIC_API_KEY,
      "anthropic-version": "2023-06-01",
      "content-type": "application/json",
    },
    body: JSON.stringify({
      model: opts.model,
      max_tokens: 2048,
      messages: [{ role: "user", content }],
    }),
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(`Anthropic ${res.status}: ${detail.slice(0, 300)}`);
  }
  const data = await res.json();
  const text = (data.content || []).filter((b) => b.type === "text").map((b) => b.text).join("");
  const jsonStart = text.indexOf("[");
  const jsonEnd = text.lastIndexOf("]");
  if (jsonStart === -1 || jsonEnd === -1) {
    throw new Error(`could not find a JSON array in the model response: ${text.slice(0, 200)}`);
  }
  return JSON.parse(text.slice(jsonStart, jsonEnd + 1));
}

/** Dry-run stand-in: budget-length filler so the module + downstream chain are
 *  verifiable without the API. */
function draftPlaceholder(segments, opts) {
  return segments.map((seg) => ({
    id: seg.num,
    text: Array(wordBudget(seg.duration, opts.wps)).fill("narration").join(" ") + ".",
  }));
}

function emitModule(segments, drafts, { clipId, video, videoDuration }) {
  const byId = new Map(drafts.map((d) => [d.id, d.text]));
  const phrases = segments.map((seg) => ({
    id: seg.num,
    start: seg.start,
    end: seg.end,
    cue: segmentCue(seg),
    text: (byId.get(seg.num) || "").trim(),
  }));
  const phrasesJs = phrases
    .map(
      (p) =>
        `    {\n      id: ${p.id},\n      start: ${p.start},\n      end: ${p.end},\n` +
        `      cue: ${JSON.stringify(p.cue)},\n      text: ${JSON.stringify(p.text)},\n    },`,
    )
    .join("\n");
  return (
    `/**\n` +
    ` * Auto-drafted by gen-script-draft.mjs from voiceover_script.md.\n` +
    ` * REVIEW before recording — pacing target ~2.5 words/sec, drafts can run long.\n` +
    ` */\n` +
    `export const ${constNameFromId(clipId)} = {\n` +
    `  id: ${JSON.stringify(clipId)},\n` +
    `  videoFile: ${JSON.stringify(video)},\n` +
    `  videoDuration: ${videoDuration},\n` +
    `  phrases: [\n${phrasesJs}\n  ],\n};\n`
  );
}

async function main() {
  const { positional, opts } = parseArgs(process.argv.slice(2));
  const [mdArg, outArg] = positional;
  if (!mdArg || !outArg) {
    die("usage: node gen-script-draft.mjs <voiceover_script.md> <out/script-<id>.js> [--dry-run]");
  }
  if (!opts.dryRun && !process.env.ANTHROPIC_API_KEY) {
    die("ANTHROPIC_API_KEY is not set (or pass --dry-run to emit placeholder text)");
  }

  const mdPath = resolve(mdArg);
  const outPath = resolve(outArg);
  const md = readFileSync(mdPath, "utf8");
  const segments = parseSegments(md);
  const clipId =
    opts.clipId || basename(outPath).replace(/^script-/, "").replace(/\.js$/, "");
  const videoDuration = extractTotalRuntime(md, segments.at(-1)?.end ?? 0);

  console.log(
    `${opts.dryRun ? "[dry-run] " : ""}drafting ${segments.length} segment(s) for "${clipId}"` +
    (opts.dryRun ? "" : ` (model=${opts.model}, vision on keyframes)`),
  );
  for (const seg of segments) {
    console.log(`  seg ${seg.num} "${seg.label}" ${seg.duration}s → max ${wordBudget(seg.duration, opts.wps)} words`);
  }

  const drafts = opts.dryRun
    ? draftPlaceholder(segments, opts)
    : await draftWithClaude(segments, dirname(mdPath), opts);

  // Surface over-budget drafts instead of silencing them (CLAUDE.md rule #3).
  for (const seg of segments) {
    const draft = drafts.find((d) => d.id === seg.num);
    const words = (draft?.text || "").trim().split(/\s+/).filter(Boolean).length;
    const budget = wordBudget(seg.duration, opts.wps);
    if (words > budget) {
      console.warn(`  ⚠ seg ${seg.num}: ${words} words > ${budget} budget (will need atempo/freeze)`);
    }
  }

  const moduleJs = emitModule(segments, drafts, {
    clipId, video: opts.video, videoDuration,
  });
  writeFileSync(outPath, moduleJs);
  console.log(
    `✓ wrote ${outArg} — register it in recorder/src/voiceover/scripts-registry.js, ` +
    `then record OR run gen-voiceover-tts.mjs on it`,
  );
}

main().catch((err) => die(err.message ?? String(err)));
