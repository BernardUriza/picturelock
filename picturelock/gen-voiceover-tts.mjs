import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { pathToFileURL, fileURLToPath } from "node:url";
import { resolve, join } from "node:path";

/**
 * Synthetic voiceover producer — the agent-side counterpart to the browser
 * recorder. Reads a recorder script module (the same `script-<id>.js` a human
 * would record against) and emits the EXACT same bundle `picturelock mix-audio`
 * consumes: a directory of `phrase-NN.mp3` files + a `manifest.json`.
 *
 * Because the output contract is identical to the recorder's download bundle,
 * the human recorder and this generator are interchangeable producers — use a
 * real voice when you want one, synthesize when an agent drives the pipeline
 * end-to-end. Neither knows about the other; they only share the file contract.
 *
 * Voice: OpenAI TTS, `onyx` by default — the same voice the recorder's
 * pronunciation helper (tts.js) uses, so reference and result match.
 *
 * Two providers, same output contract:
 *   - OpenAI (default): public api.openai.com, OPENAI_API_KEY (Bearer auth).
 *   - Azure OpenAI: your own deployment, api-key auth. Active when --azure is
 *     passed OR a complete Azure config is present in flags/env. The deployment
 *     name (not the model name) selects the model on Azure.
 *
 * Usage:
 *   # OpenAI
 *   OPENAI_API_KEY=sk-... \
 *     node gen-voiceover-tts.mjs <script-module.js> <out-dir> [options]
 *
 *   # Azure OpenAI (flags)
 *   AZURE_OPENAI_TTS_KEY=... \
 *     node gen-voiceover-tts.mjs <script-module.js> <out-dir> \
 *       --azure --endpoint https://<res>.openai.azure.com/ --deployment <tts-deploy>
 *
 *   # Azure OpenAI (env — auto-detected, no --azure needed)
 *   AZURE_OPENAI_ENDPOINT=https://<res>.openai.azure.com/ \
 *   AZURE_OPENAI_TTS_DEPLOYMENT=<tts-deploy> \
 *   AZURE_OPENAI_TTS_KEY=... \
 *     node gen-voiceover-tts.mjs <script-module.js> <out-dir>
 *
 * Options:
 *   --voice <name>      Voice (default: onyx)
 *   --model <name>      OpenAI TTS model (default: gpt-4o-mini-tts). Ignored on
 *                       Azure — the deployment encodes the model there.
 *   --speed <n>         TTS speed 0.25–4.0 (default: 1.0)
 *   --azure             Force the Azure provider.
 *   --endpoint <url>    Azure resource endpoint (or AZURE_OPENAI_ENDPOINT).
 *   --deployment <name> Azure TTS deployment (or AZURE_OPENAI_TTS_DEPLOYMENT).
 *   --api-version <v>   Azure api-version (or AZURE_OPENAI_API_VERSION;
 *                       default 2024-02-15-preview).
 *   --only <ids>        Re-synthesize only these phrase ids (comma list, e.g.
 *                       5,6); the others keep their existing mp3. Used to redo
 *                       takes that failed the Whisper QA — TTS output is not
 *                       deterministic and occasionally garbles a line.
 *   --dry-run           Skip the API; synthesize SILENCE (ffmpeg) at each
 *                       phrase's budget length. Validates the bundle + mix-audio
 *                       offline, no key needed.
 *
 * Azure key resolution: AZURE_OPENAI_TTS_KEY, then AZURE_OPENAI_KEY.
 *
 * Then: picturelock mix-audio --video build/trimmed.mp4 \
 *                             --voiceover <out-dir> --output build/final.mp4
 */

function parseArgs(argv) {
  const positional = [];
  const opts = {
    voice: "onyx", model: "gpt-4o-mini-tts", speed: 1.0, dryRun: false,
    azure: false, endpoint: undefined, deployment: undefined, apiVersion: undefined,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--dry-run") opts.dryRun = true;
    else if (a === "--azure") opts.azure = true;
    else if (a === "--voice") opts.voice = argv[++i];
    else if (a === "--model") opts.model = argv[++i];
    else if (a === "--speed") opts.speed = Number(argv[++i]);
    else if (a === "--endpoint") opts.endpoint = argv[++i];
    else if (a === "--deployment") opts.deployment = argv[++i];
    else if (a === "--api-version") opts.apiVersion = argv[++i];
    else if (a === "--only") opts.only = new Set(argv[++i].split(",").map((x) => Number(x.trim())));
    else positional.push(a);
  }
  return { positional, opts };
}

function die(msg) {
  console.error(`✗ ${msg}`);
  process.exit(1);
}

/** Pull the SCRIPT object out of a recorder script module (named export, any
 *  name) — we match on "has a phrases array" rather than a fixed export name. */
async function loadScript(scriptPath) {
  const mod = await import(pathToFileURL(scriptPath).href);
  const candidates = Object.values(mod).filter(
    (v) => v && typeof v === "object" && Array.isArray(v.phrases),
  );
  if (candidates.length === 0) {
    die(`no exported object with a 'phrases' array found in ${scriptPath}`);
  }
  if (candidates.length > 1) {
    die(`ambiguous: ${candidates.length} exports with 'phrases' in ${scriptPath}`);
  }
  return candidates[0];
}

/** ffprobe a media file's duration in seconds (0 on failure). */
function probeDuration(path) {
  const r = spawnSync(
    "ffprobe",
    ["-v", "error", "-show_entries", "format=duration",
     "-of", "default=noprint_wrappers=1:nokey=1", path],
    { encoding: "utf8" },
  );
  return parseFloat((r.stdout || "0").trim()) || 0;
}

/** Decide OpenAI vs Azure OpenAI from flags + env and validate the chosen
 *  config. Azure wins when --azure is passed OR a complete Azure config
 *  (endpoint + deployment + key) is present; otherwise public OpenAI is used.
 *  Returns a provider descriptor used by synthesizePhrase. */
function resolveProvider(opts) {
  const endpoint = opts.endpoint || process.env.AZURE_OPENAI_ENDPOINT;
  const deployment = opts.deployment || process.env.AZURE_OPENAI_TTS_DEPLOYMENT;
  const azureKey = process.env.AZURE_OPENAI_TTS_KEY || process.env.AZURE_OPENAI_KEY;
  const apiVersion =
    opts.apiVersion || process.env.AZURE_OPENAI_API_VERSION || "2024-02-15-preview";

  const wantAzure = opts.azure || (!!endpoint && !!deployment && !!azureKey);
  if (wantAzure) {
    if (!endpoint) die("Azure: missing endpoint (--endpoint or AZURE_OPENAI_ENDPOINT)");
    if (!deployment) die("Azure: missing deployment (--deployment or AZURE_OPENAI_TTS_DEPLOYMENT)");
    if (!azureKey) die("Azure: missing key (AZURE_OPENAI_TTS_KEY or AZURE_OPENAI_KEY)");
    const base = endpoint.replace(/\/+$/, "");
    return {
      kind: "azure",
      url: `${base}/openai/deployments/${encodeURIComponent(deployment)}` +
           `/audio/speech?api-version=${apiVersion}`,
      headers: { "api-key": azureKey, "Content-Type": "application/json" },
      // Azure selects the model via the deployment; send the deployment as model.
      model: deployment,
      label: `azure-openai-tts:${deployment}`,
    };
  }
  if (!process.env.OPENAI_API_KEY) {
    die(
      "OPENAI_API_KEY is not set. For Azure pass --azure with --endpoint/--deployment " +
      "and AZURE_OPENAI_TTS_KEY, or use --dry-run to synthesize silence.",
    );
  }
  return {
    kind: "openai",
    url: "https://api.openai.com/v1/audio/speech",
    headers: {
      Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
      "Content-Type": "application/json",
    },
    model: opts.model,
    label: `openai-tts:${opts.model}`,
  };
}

/** Render one phrase to mp3 via the resolved provider. Throws on a non-2xx. */
async function synthesizePhrase(text, outFile, provider, { voice, speed }) {
  const res = await fetch(provider.url, {
    method: "POST",
    headers: provider.headers,
    body: JSON.stringify({
      model: provider.model, voice, input: text, response_format: "mp3", speed,
    }),
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(`${provider.kind} TTS ${res.status}: ${detail.slice(0, 300)}`);
  }
  const buf = Buffer.from(await res.arrayBuffer());
  writeFileSync(outFile, buf);
}

/** Dry-run stand-in: synthesize SILENCE at the phrase's budget length so the
 *  bundle is shaped exactly like a real one without any API call. */
function synthesizeSilence(seconds, outFile) {
  const dur = Math.max(0.3, seconds);
  const r = spawnSync(
    "ffmpeg",
    ["-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
     "-t", dur.toFixed(3), "-q:a", "9", "-acodec", "libmp3lame", outFile],
    { encoding: "utf8" },
  );
  if (r.status !== 0) die(`ffmpeg silence failed: ${r.stderr?.slice(0, 300)}`);
}

async function main() {
  const { positional, opts } = parseArgs(process.argv.slice(2));
  const [scriptArg, outArg] = positional;
  if (!scriptArg || !outArg) {
    die("usage: node gen-voiceover-tts.mjs <script-module.js> <out-dir> [--dry-run]");
  }
  const provider = opts.dryRun ? null : resolveProvider(opts);

  const scriptPath = resolve(scriptArg);
  const outDir = resolve(outArg);
  const script = await loadScript(scriptPath);
  mkdirSync(outDir, { recursive: true });

  if (opts.only) {
    const known = new Set(script.phrases.map((p) => p.id));
    const unknown = [...opts.only].filter((id) => !known.has(id));
    if (unknown.length) die(`--only: unknown phrase id(s) ${unknown.join(", ")}`);
  }
  const todo = opts.only ? script.phrases.filter((p) => opts.only.has(p.id)) : script.phrases;
  console.log(
    `${opts.dryRun ? "[dry-run] " : ""}synthesizing ${todo.length} ` +
    `phrase(s) for "${script.id}" → ${outDir}` +
    (opts.dryRun ? "" : ` (voice=${opts.voice}, ${provider.label})`),
  );

  const manifestPhrases = [];
  for (const phrase of script.phrases) {
    const fileName = `phrase-${String(phrase.id).padStart(2, "0")}.mp3`;
    const outFile = join(outDir, fileName);
    const budget = Math.max(0, (phrase.end ?? 0) - (phrase.start ?? 0));

    const keep = opts.only && !opts.only.has(phrase.id);
    if (keep && !existsSync(outFile)) die(`--only: ${fileName} missing — synthesize the full bundle first`);
    if (!keep) {
      if (opts.dryRun) {
        synthesizeSilence(budget, outFile);
      } else {
        await synthesizePhrase(phrase.text, outFile, provider, opts);
      }
      // A new take invalidates its Whisper word timing (mix-audio reads it).
      rmSync(join(outDir, fileName.replace(/\.mp3$/, ".transcript.json")), { force: true });
    }

    const duration = probeDuration(outFile);
    // Surface the pacing signal instead of silencing it (CLAUDE.md rule #3):
    // mix-audio will atempo (≤1.5×) or freeze-frame to fit, but a big overrun
    // means the line is too long for its slot — worth knowing.
    if (budget > 0 && duration > budget) {
      console.warn(
        `  ⚠ phrase ${phrase.id}: ${duration.toFixed(1)}s > ${budget.toFixed(1)}s budget ` +
        `(over by ${(duration - budget).toFixed(1)}s)`,
      );
    }

    manifestPhrases.push({
      id: phrase.id,
      start: phrase.start,
      end: phrase.end,
      text: phrase.text,
      audioFile: fileName,
      recordedDurationSeconds: Number(duration.toFixed(2)),
      mimeType: "audio/mpeg",
    });
    console.log(`  ${keep ? "·" : "✓"} ${fileName} (${duration.toFixed(1)}s)${keep ? " kept" : ""}`);
  }

  const manifest = {
    clip: script.id,
    videoFile: script.videoFile,
    videoDuration: script.videoDuration,
    generatedAt: new Date().toISOString(),
    source: opts.dryRun ? "tts-dry-run-silence" : `${provider.label}:${opts.voice}`,
    phrases: manifestPhrases,
  };
  writeFileSync(join(outDir, "manifest.json"), JSON.stringify(manifest, null, 2));
  console.log(`✓ wrote manifest.json — feed it to: picturelock mix-audio --voiceover ${outArg}`);
}

main().catch((err) => die(err.message ?? String(err)));
