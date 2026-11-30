import { readFileSync, writeFileSync } from "node:fs";

/**
 * Builds a clean SRT from the manifest's SCRIPT text (correct words, not the
 * Whisper transcript). Splits each phrase into sentences and distributes the
 * phrase's [start,end] window proportionally by length for readability.
 *
 * Usage: node gen-srt.mjs <manifest.json> <out.srt>
 */
const [, , manifestPath, outPath] = process.argv;
const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));

const fmt = (s) => {
  const ms = Math.round((s % 1) * 1000);
  const total = Math.floor(s);
  const hh = String(Math.floor(total / 3600)).padStart(2, "0");
  const mm = String(Math.floor((total % 3600) / 60)).padStart(2, "0");
  const ss = String(total % 60).padStart(2, "0");
  return `${hh}:${mm}:${ss},${String(ms).padStart(3, "0")}`;
};

const EMDASH = "—";

// Split into sentence-ish chunks: on sentence-ending ". " and on em-dash clauses.
function chunk(text) {
  const reEmdash = new RegExp(`\\s+${EMDASH}\\s+`);
  const parts = text
    .split(/(?<=[.])\s+/)
    .flatMap((s) => s.split(reEmdash))
    .map((s) => s.trim())
    .filter(Boolean);
  return parts.length ? parts : [text];
}

let idx = 1;
const lines = [];
for (const p of manifest.phrases) {
  const chunks = chunk(p.text);
  const totalLen = chunks.reduce((a, c) => a + c.length, 0);
  let t = p.start;
  const span = p.end - p.start;
  chunks.forEach((c, i) => {
    const frac = c.length / totalLen;
    const dur = i === chunks.length - 1 ? p.end - t : span * frac;
    const start = t;
    const end = Math.min(p.end, t + dur);
    lines.push(`${idx++}`);
    lines.push(`${fmt(start)} --> ${fmt(end)}`);
    lines.push(c);
    lines.push("");
    t = end;
  });
}

writeFileSync(outPath, lines.join("\n"), "utf8");
console.log(`wrote ${outPath} - ${idx - 1} cues`);
