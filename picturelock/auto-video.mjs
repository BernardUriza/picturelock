import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { resolve, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

/**
 * One-command agent-driven video build. Chains the whole layer from a folder
 * of silent clips to a finished narrated MP4 — the single entry point an agent
 * (or you) calls instead of running four tools by hand:
 *
 *   recordings/ ──picturelock run──▶ trimmed.mp4 + voiceover_script.md
 *               ──gen-script-draft─▶ script-<id>.js   (Claude, vision)
 *               ──gen-voiceover-tts▶ voiceover bundle  (OpenAI onyx)
 *               ──picturelock transcribe▶ word timing (Whisper, timing only)
 *               ──picturelock mix──▶ narrated.mp4 + srt (script text)
 *               ──picturelock loudnorm▶ final.mp4 (-14 LUFS / -1.5 dBTP)
 *               ──burn-subtitles --tiktok-mode▶ final-tiktok.mp4 (with --tiktok)
 *
 * Each step stays an independent tool (this only orchestrates subprocesses, so
 * the boundaries hold). Acquiring the clips is the upstream, product-specific
 * step — run `autorecorder run --all` first, or drop your own silent clips into
 * the recordings dir; this starts from there.
 *
 * Usage:
 *   node picturelock/auto-video.mjs <recordings-dir> <build-dir> [options]
 *
 * Options:
 *   --clip-id <id>     id for the drafted module + bundle (default: auto)
 *   --wps <n>          pacing budget passed to the drafter (default: 2.5)
 *   --draft-model <m>  Anthropic model for drafting (default: claude-sonnet-4-6)
 *   --tts-model <m>    OpenAI TTS model (default: gpt-4o-mini-tts)
 *   --voice <name>     OpenAI voice (default: onyx)
 *   --tiktok           also render final-tiktok.mp4: vertical phone canvas,
 *                      1-3 word captions, optional --hook
 *   --hook <text>      hook line shown big over the first 2 s (with --tiktok)
 *   --dry-run          pass through to both gen-*.mjs — runs the WHOLE chain
 *                      offline (silence + placeholder text), no API keys.
 *
 * Real run needs ANTHROPIC_API_KEY (drafting) and OPENAI_API_KEY (TTS).
 */

const __dirname = dirname(fileURLToPath(import.meta.url));

function die(msg) {
  console.error(`\n✗ ${msg}`);
  process.exit(1);
}

function parseArgs(argv) {
  const positional = [];
  const opts = {
    clipId: "auto", wps: "2.5", draftModel: "claude-sonnet-4-6",
    ttsModel: "gpt-4o-mini-tts", voice: "onyx", dryRun: false,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--dry-run") opts.dryRun = true;
    else if (a === "--tiktok") opts.tiktok = true;
    else if (a === "--hook") opts.hook = argv[++i];
    else if (a === "--clip-id") opts.clipId = argv[++i];
    else if (a === "--wps") opts.wps = argv[++i];
    else if (a === "--draft-model") opts.draftModel = argv[++i];
    else if (a === "--tts-model") opts.ttsModel = argv[++i];
    else if (a === "--voice") opts.voice = argv[++i];
    else positional.push(a);
  }
  return { positional, opts };
}

// Whisper similarity below this = the TTS garbled the take (it is not
// deterministic: the same line can come back as accent-drifted gibberish).
// Whisper's own mishearings of correct takes stay well above it.
const QA_MIN_SIMILARITY = 0.5;
const QA_MAX_ROUNDS = 3;

function failedTakes(voiceoverDir) {
  return readdirSync(voiceoverDir)
    .filter((f) => /^phrase-\d+\.transcript\.json$/.test(f))
    .map((f) => JSON.parse(readFileSync(join(voiceoverDir, f), "utf8")))
    .filter((t) => t.similarity < QA_MIN_SIMILARITY)
    .map((t) => t.phraseId);
}

let stepNo = 0;
let TOTAL = 6;
function step(label, cmd, args, { cwd } = {}) {
  stepNo += 1;
  console.log(`\n\x1b[1m[${stepNo}/${TOTAL}] ${label}\x1b[0m`);
  console.log(`  $ ${cmd} ${args.join(" ")}`);
  const r = spawnSync(cmd, args, { stdio: "inherit", cwd });
  if (r.error) die(`step ${stepNo} (${label}) could not start: ${r.error.message}`);
  if (r.status !== 0) die(`step ${stepNo} (${label}) failed with exit ${r.status}`);
}

function main() {
  const { positional, opts } = parseArgs(process.argv.slice(2));
  const [recArg, buildArg] = positional;
  if (!recArg || !buildArg) {
    die("usage: node picturelock/auto-video.mjs <recordings-dir> <build-dir> [--dry-run]");
  }
  const recordings = resolve(recArg);
  const build = resolve(buildArg);
  if (!existsSync(recordings)) die(`recordings dir not found: ${recordings}`);

  if (!opts.dryRun) {
    if (!process.env.ANTHROPIC_API_KEY) die("ANTHROPIC_API_KEY not set (drafting). Pass --dry-run for an offline test.");
    if (!process.env.OPENAI_API_KEY) die("OPENAI_API_KEY not set (TTS). Pass --dry-run for an offline test.");
  }

  const scriptModule = join(build, `script-${opts.clipId}.js`);
  const voiceoverDir = join(build, "voiceover", opts.clipId);
  const narratedMp4 = join(build, "narrated.mp4");
  const finalMp4 = join(build, "final.mp4");
  const tiktokMp4 = join(build, "final-tiktok.mp4");
  if (opts.tiktok) TOTAL += 1;
  if (opts.dryRun) TOTAL -= 1;
  const dry = opts.dryRun ? ["--dry-run"] : [];
  const genDraft = join(__dirname, "gen-script-draft.mjs");
  const genTts = join(__dirname, "gen-voiceover-tts.mjs");

  console.log(
    `\x1b[1magent-video\x1b[0m ${opts.dryRun ? "(dry-run, offline) " : ""}` +
    `${recordings} → ${finalMp4}`,
  );

  // 1. Assemble the silent video + draft script. `picturelock` runs inside its
  //    own project dir (where pyproject + uv.lock live) — that's this file's dir.
  step("assemble silent video + script", "uv", [
    "run", "picturelock", "run", "--input", recordings, "--output", build,
  ], { cwd: __dirname });

  const scriptMd = join(build, "voiceover_script.md");
  if (!existsSync(scriptMd)) die(`expected ${scriptMd} after picturelock run — did the run succeed?`);

  // 2. Draft narration (Claude, vision on keyframes).
  step("draft narration", "node", [
    genDraft, scriptMd, scriptModule,
    "--clip-id", opts.clipId, "--wps", opts.wps, "--model", opts.draftModel, ...dry,
  ]);

  // 3. Synthesize the voiceover bundle (OpenAI onyx).
  step("synthesize voiceover", "node", [
    genTts, scriptModule, voiceoverDir,
    "--voice", opts.voice, "--model", opts.ttsModel, ...dry,
  ]);

  // 4. Word timing for the captions (Whisper supplies TIMING only — caption
  //    text always comes from the script). Skipped in --dry-run: the voice is
  //    silence (no words to time) and the model download would break the
  //    offline promise; mix-audio then spreads captions evenly.
  if (!opts.dryRun) {
    step("word timing + voice QA (Whisper)", "uv", [
      "run", "picturelock", "transcribe", "--voiceover", voiceoverDir,
    ], { cwd: __dirname });
    for (let round = 1; round <= QA_MAX_ROUNDS; round++) {
      const failed = failedTakes(voiceoverDir);
      if (!failed.length) break;
      if (round === QA_MAX_ROUNDS) {
        die(`voice QA: phrase(s) ${failed.join(", ")} still garbled after ${QA_MAX_ROUNDS - 1} re-takes — ` +
            `see ${join(voiceoverDir, "qa-report.md")}`);
      }
      console.log(`  ↻ re-synthesizing garbled take(s) ${failed.join(", ")} (round ${round})`);
      const retake = spawnSync("node", [
        genTts, scriptModule, voiceoverDir, "--voice", opts.voice, "--model", opts.ttsModel,
        "--only", failed.join(","),
      ], { stdio: "inherit" });
      if (retake.status !== 0) die("voice QA: re-synthesis failed");
      const qa = spawnSync("uv", ["run", "picturelock", "transcribe", "--voiceover", voiceoverDir],
        { stdio: "inherit", cwd: __dirname });
      if (qa.status !== 0) die("voice QA: transcribe failed");
    }
  }

  // 5. Mix voiceover onto the silent video (+ script-text SRT).
  step("mix audio onto video", "uv", [
    "run", "picturelock", "mix-audio",
    "--video", join(build, "trimmed.mp4"), "--voiceover", voiceoverDir, "--output", narratedMp4,
    ...(opts.tiktok ? ["--words-per-chunk", "3"] : []),
  ], { cwd: __dirname });

  // 6. Master loudness — an unmastered TTS mix sits ~-26 LUFS, and no
  //    platform turns quiet uploads up.
  step("master loudness", "uv", [
    "run", "picturelock", "loudnorm", "--video", narratedMp4, "--output", finalMp4,
  ], { cwd: __dirname });

  if (opts.tiktok) {
    step("tiktok render", "uv", [
      "run", "picturelock", "burn-subtitles",
      "--video", finalMp4, "--subtitles", narratedMp4.replace(/\.mp4$/, ".srt"),
      "--output", tiktokMp4, "--tiktok-mode",
      ...(opts.hook ? ["--hook", opts.hook] : []),
    ], { cwd: __dirname });
  }

  console.log(`\n\x1b[32m✓ done\x1b[0m → ${opts.tiktok ? tiktokMp4 : finalMp4}`);
  if (opts.dryRun) {
    console.log("  (dry-run: the voiceover is SILENCE and the script is placeholder text —");
    console.log("   set ANTHROPIC_API_KEY + OPENAI_API_KEY and drop --dry-run for the real thing.)");
  }
}

main();
