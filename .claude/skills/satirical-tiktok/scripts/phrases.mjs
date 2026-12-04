#!/usr/bin/env node
// script-<id>.js -> what split-take and the Arbor take need, plus a pacing check.
//
//   node phrases.mjs picturelock/script-<id>.js json   > phrases-<id>.json   (split-take --phrases)
//   node phrases.mjs picturelock/script-<id>.js take   > take-<id>.txt       (ONE Arbor take; numbers
//                                                   spelled out in Spanish — `take digits` keeps them)
//
// take spells every number ("732" -> "setecientos treinta y dos", "1997" -> "mil novecientos
// noventa y siete", "7.7" -> "siete punto siete", "80%" -> "ochenta por ciento") because the Arbor
// mirror GPT misreads digits (Bernard, 2026-10-07). The SCRIPT keeps digits: split-take matches
// script words to Whisper words by count and Whisper writes digits whatever the voice said, so a
// spelled take still lines up 1:1 with the digit script. Gender follows the next word
// ("300 prometidas" -> "trescientas", "3,700 habitaciones" -> "tres mil setecientas").
//   node phrases.mjs picturelock/script-<id>.js check  [bpm=72]              (grid + words/sec)
//
// Editing after the take (each phrase in `json` also carries `spoken`, the text as the take reads
// it, which split-take stores in the bundle with its hash):
//   node phrases.mjs picturelock/script-<id>.js stale voiceover/<id>-demo/manifest.json [--write-captions]
//       per phrase: ok | CAPTION (same spoken words: only the caption text changed) |
//       PATCH (the voice must say something else; prints the context ids for the patch take) |
//       PRUNE (in the bundle, not in the script). --write-captions copies the script text of the
//       CAPTION rows into the manifest. Exit 1 while anything but ok is left.
//   node phrases.mjs picturelock/script-<id>.js take --ids 6,7,8   (a patch / chapter take)
//   node phrases.mjs picturelock/script-<id>.js json --ids 6,7,8   (its split-take --phrases)
//
// check: every start/end must sit on a beat (60/bpm s) and each phrase should read at
// <= ~2.7 words/sec (target 2.5; numbers read longer than they count). Exit 1 on a miss.
import path from "node:path";
import { pathToFileURL } from "node:url";

// ---- Spanish number speller -------------------------------------------------------------
const UNITS = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez",
  "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve",
  "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro", "veinticinco", "veintiséis",
  "veintisiete", "veintiocho", "veintinueve"];
const TENS = ["", "", "veinte", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"];
const HUNDREDS = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos",
  "setecientos", "ochocientos", "novecientos"];
const FEM = /^(habitaciones|prometidas|tiendas|pulgadas|muertes|clausuras|veces|personas|islas|avenidas|hectáreas|casas|viviendas|torres|plazas|familias|empresas|semanas|horas|toneladas)\b/i;

function below1000(n, fem, apocope) {
  if (n === 0) return "";
  if (n === 100) return "cien";
  let h = Math.floor(n / 100), r = n % 100, out = "";
  if (h) out = fem && h > 1 ? HUNDREDS[h].replace(/os$/, "as") : HUNDREDS[h];
  if (r) {
    let t;
    if (r < 30) t = UNITS[r];
    else t = TENS[Math.floor(r / 10)] + (r % 10 ? " y " + UNITS[r % 10] : "");
    if (r % 10 === 1 && r !== 11) {
      if (fem) t = t.replace(/uno$/, "una");
      else if (apocope) t = t.replace(/veintiuno$/, "veintiún").replace(/uno$/, "un");
    }
    out += (out ? " " : "") + t;
  }
  return out;
}

function spellInt(n, fem, apocope) {
  if (n < 1000) return n === 0 ? "cero" : below1000(n, fem, apocope);
  const m = Math.floor(n / 1e6), k = Math.floor((n % 1e6) / 1000), r = n % 1000;
  const parts = [];
  if (m) parts.push(m === 1 ? "un millón" : below1000(m, false, true) + " millones");
  if (k) parts.push((k === 1 ? "" : below1000(k, fem, true) + " ") + "mil");
  if (r) parts.push(below1000(r, fem, apocope));
  return parts.join(" ");
}

// Apocope ("veintiún", "un") only before the noun the number counts. A number is never directly
// followed by an article, pronoun or preposition that it counts: "en 2021 le abrieron" read
// "dos mil veintiún le" (Zapotillo, 2026-10-09).
const NOT_A_NOUN = /^(de|y|a|en|por|que|al|del|le|les|lo|la|los|las|se|me|te|nos|el|un|una|su|sus|con|sin|para|o|ni|como|cuando|hasta|desde|entre|sobre|ya|no|es|fue|era)(?!\p{L})/iu;

// The noun's gender from its ending, with the list above kept for nouns the ending gets wrong.
// A closed list alone read "unas seiscientos colonias" (agua, 2026-10-17).
const MASC_A = /^(días?|mapas?|problemas?|sistemas?|programas?|temas?|idiomas?|planetas?|climas?|esquemas?|dilemas?|poemas?|telegramas?|kilogramos?|gramos?|metros?|litros?)$/i;
const FEM_ENDING = /(a|as|ción|ciones|sión|siones|dad|dades|tad|tades|tud|tudes|umbre|umbres)$/i;
function isFeminine(next) {
  const word = next.replace(/[^\p{L}]/gu, "");
  if (!word || NOT_A_NOUN.test(word) || MASC_A.test(word)) return false;
  return FEM.test(word) || FEM_ENDING.test(word);
}

// A year after its preposition counts nothing, so it never takes the apocope, whatever follows:
// "en abril de 2021 dijo" read "dos mil veintiún dijo" (marcha, 2026-10-21). A bare "2021 personas"
// still counts.
const YEAR_BEFORE = /(?:^|[^\p{L}])(en|de|del|desde|hasta|hacia|año|para)\s+$/iu;

export function spellNumbers(text) {
  return text.replace(/(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?((?:[ \u00a0\u202f])?%)?(?=(\s*)(\S*))/g, (m, int, dec, pct, _sp, next, at, all) => {
    const n = Number(int.replace(/,/g, ""));
    const year = !dec && !pct && /^\d{4}$/.test(int) && n >= 1900 && n < 2100 && YEAR_BEFORE.test(all.slice(0, at));
    const fem = !year && !pct && isFeminine(next);   // «1 % tiene»: the noun is «por ciento»
    const apocope = !year && !pct && (/^(mil|millón|millones)\b/i.test(next) || (!fem && /^[a-záéíóúñ]/i.test(next) && !NOT_A_NOUN.test(next)));  // \b would read "años" as "a"
    // A decimal is read the way people say it: "1.24 millones" -> "uno punto veinticuatro
    // millones", not "un punto dos cuatro" (Hawái part 2, 2026-10-08). Leading zeros and more
    // than two decimals stay digit by digit ("1.05" -> "uno punto cero cinco").
    let out = spellInt(n, fem, dec ? false : apocope);
    if (dec) {
      const d = dec.slice(1);
      out += " punto " + (d.length <= 2 && d[0] !== "0" ? spellInt(Number(d), false, false)
                                                      : d.split("").map((x) => UNITS[Number(x)]).join(" "));
    }
    if (pct) out += " por ciento";
    return out;
  });
}

// What the voice says, compared word for word: case and punctuation are caption-only.
export function spokenKey(text) {
  return spellNumbers(text).toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, " ").split(/\s+/).filter(Boolean).join(" ");
}

// Script phrases vs the bundle's manifest phrases -> one row per id.
export function staleRows(scriptPhrases, manifestPhrases) {
  const have = new Map(manifestPhrases.map((p) => [Number(p.id), p]));
  const order = scriptPhrases.map((p) => Number(p.id));
  const rows = [];
  scriptPhrases.forEach((p, i) => {
    const id = Number(p.id);
    const m = have.get(id);
    const context = [order[i - 1], id, order[i + 1]].filter((x) => x !== undefined);
    if (!m) rows.push({ id, status: "PATCH", why: "not in the bundle", context });
    else if (m.text === p.text) rows.push({ id, status: "ok" });
    else if (spokenKey(m.spoken ?? m.text) === spokenKey(p.text)) rows.push({ id, status: "CAPTION" });
    else rows.push({ id, status: "PATCH", why: "the voice says something else", context });
  });
  const ids = new Set(order);
  for (const m of manifestPhrases) {
    if (!ids.has(Number(m.id))) rows.push({ id: Number(m.id), status: "PRUNE" });
  }
  return rows;
}

// The CLI runs only when this file is the entry point, so tests can import spellNumbers.
if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) await main();

async function main() {
const argv = process.argv.slice(2);
const idsAt = argv.indexOf("--ids");
// Empty items are dropped, never read as 0: `seq -s, 17 26` on macOS ends in a comma, Number("") is
// 0, and every chapter take of `agua` (2026-10-17) opened by re-reading phrase 0. Anything else
// that is not a whole number is refused.
const idTokens = idsAt >= 0 ? (argv[idsAt + 1] ?? "").split(",").map((s) => s.trim()).filter(Boolean) : [];
if (idsAt >= 0 && (!idTokens.length || idTokens.some((s) => !/^\d+$/.test(s)))) {
  console.error(`--ids: expected comma-separated phrase ids, got "${argv[idsAt + 1] ?? ""}"`);
  process.exit(2);
}
const onlyIds = idsAt >= 0 ? new Set(idTokens.map(Number)) : null;
if (idsAt >= 0) argv.splice(idsAt, 2);
const writeCaptions = argv.includes("--write-captions");
const positional = argv.filter((x) => !x.startsWith("--"));
const [file, mode = "check", bpmArg = "72"] = positional;
if (!file) {
  console.error("usage: node phrases.mjs <script-id.js> json|take|check|stale [bpm|manifest] [--ids a,b,c]");
  process.exit(2);
}
const mod = await import(path.resolve(file));
const script = Object.values(mod)[0];
const picked = onlyIds ? script.phrases.filter((p) => onlyIds.has(Number(p.id))) : script.phrases;
if (onlyIds && picked.length !== onlyIds.size) {
  const missing = [...onlyIds].filter((i) => !picked.some((p) => Number(p.id) === i));
  console.error(`--ids: ${missing.join(",")} not in ${file}`);
  process.exit(2);
}

if (mode === "json") {
  console.log(JSON.stringify({ ...script, phrases: picked.map((p) => ({ ...p, spoken: spellNumbers(p.text) })) }));
} else if (mode === "take") {
  const spellOut = bpmArg !== "digits";
  console.log(picked.map((p) => (spellOut ? spellNumbers(p.text) : p.text)).join("\n\n"));
} else if (mode === "stale") {
  const fs = await import("node:fs");
  const manifestPath = bpmArg;
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  const rows = staleRows(script.phrases, manifest.phrases);
  const byId = new Map(script.phrases.map((p) => [Number(p.id), p]));
  if (writeCaptions) {
    let changed = 0;
    for (const m of manifest.phrases) {
      const row = rows.find((r) => r.id === Number(m.id));
      if (row?.status === "CAPTION") {
        m.text = byId.get(row.id).text;
        row.status = "ok (caption written)";
        changed++;
      }
    }
    if (changed) fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + "\n");
  }
  for (const r of rows) {
    const extra = r.status === "PATCH" ? `  ${r.why}; take --ids ${r.context.join(",")}, keep ${r.context.join(",")}` : "";
    console.log(`${String(r.id).padStart(2)}  ${r.status}${extra}`);
  }
  const patch = rows.filter((r) => r.status === "PATCH").map((r) => r.id);
  if (patch.length) console.log(`patch: ${patch.join(",")}`);
  process.exit(rows.every((r) => r.status.startsWith("ok")) ? 0 : 1);
} else {
  const beat = 60 / Number(bpmArg);
  let bad = 0;
  let words = 0;
  for (const p of script.phrases) {
    const w = p.text.split(/\s+/).length;
    words += w;
    const d = p.end - p.start;
    const onGrid = [p.start, p.end].every((t) => Math.abs(t / beat - Math.round(t / beat)) < 0.01);
    const wps = w / d;
    const flag = !onGrid ? "OFF-GRID" : wps > 2.7 ? "FAST" : "ok";
    if (flag !== "ok") bad++;
    console.log(`${String(p.id).padStart(2)}  ${String(w).padStart(2)}w  ${d.toFixed(2)}s  ${wps.toFixed(2)} wps  ${flag}`);
  }
  console.log(`${script.phrases.length} phrases, ${words} words, video ${script.videoDuration}s`);
  process.exit(bad ? 1 : 0);
}
}

