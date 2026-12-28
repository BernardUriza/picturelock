#!/usr/bin/env python3
"""Check a render the way the receipts demand, not the way the container claims.

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/verify_render.py <id> [--scratch DIR]
        [--upto trimmed|narrated|mastered|tiktok]

Exit 1 on any failure; a stage up to --upto (default tiktok) that is not rendered is a failure,
never a silent skip. Checks, in pipeline order:
- shots/<id>.json is in filename order (picturelock's discover stage concatenates by name, so a
  JSON order that differs renders another sequence than the script and the music assume).
- recordings_<id>/ holds exactly the shot list's clips, all with ONE set of colour tags (mixed
  tags cut El cambiazo's video at 19.1 s under 63 s of audio), none older than the shot list.
- music/<id>.json spans the same beats as the shots (bars x beats_per_bar).
- voiceover/<id>-demo/manifest.json says, phrase by phrase, the same TEXT as script-<id>.js
  (a phrase rewritten after the take keeps the old audio); qa-report.md is newer than the audio
  it graded (a retempo needs `transcribe --qa-only` after it) and no kept phrase is RE-RECORD or
  REVIEW (lost: ...) in it. A plain REVIEW is printed as a warning.
- trimmed / <id>-narrated / <id>-mastered / <id>-tiktok each decode to beats x frames-per-beat
  VIDEO frames (format=duration reports the audio and hid that cut), and each is newer than
  every input of its stage (a stale tiktok has the same frame count as a fresh one): narrated
  reads the bundle, its transcripts, the bed, the SFX stem, inserts.json and the insert audio;
  the final file reads cards/<id>.json, <id>-narrated.srt, shots/<id>.json, the transcripts and
  the cover.
- every card's background is free of letters: bg_text_check.py OCRs 2 frames per card-carrying shot
  (a lower third, ticker, clock or bug under a card FAILS; "bg_text_ok": true on a shot downgrades it
  to a WARN, for footage dimmed past reading), and writes <scratch>/<id>-backgrounds.jpg to read by eye.
- --target reel checks build_<id>/<id>-reel.mp4 instead of the tiktok file (render_target.py):
  same frame count, plus Meta's Reels spec (1080x1920 h264 yuv420p, fixed 30 fps, keyframes
  2-5 s apart, AAC-LC 48 kHz stereo >= 128 kbps, 3-90 s), and its burned .ass opens on the
  reel hook of cards/<id>.json before 3 s. Every target's hook is checked the same way.
Then writes <scratch>/<id>-strip.png (12 frames of the final file across the whole timeline)
and <scratch>/<id>-peaks.png (each shot at its zoom peak, where a receipt loses its edges):
read both before calling the video done.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Where the voice bundles live. picturelock/voiceover is a symlink to the external disk; a video recorded
# while that disk is away keeps its bundle elsewhere and points here (2026-12-28, bahia-banderas).
VOICEOVER = os.environ.get("PICTURELOCK_VOICEOVER", "voiceover")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bg_text_check  # noqa: E402

FPS = 30
STAGES = ["trimmed", "narrated", "mastered", "tiktok"]
TARGETS = ("tiktok", "reel", "youtube")
HOOK_DEADLINE = 3.0
REEL_SECONDS = (3.0, 90.0)  # Meta Reels spec, read 2026-10-07 (burn_subtitles.TARGETS)


def cover_fails(out: Path, cover: dict) -> list[str]:
    """A Short with a cover opens on it: burn_subtitles notes it in the .ass header."""
    ass = out.with_suffix(".ass")
    if not ass.exists():
        return [f"{ass}: missing, cannot check the cover"]
    m = re.search(r"^; cover: (.+) 0-([\d.]+)$", ass.read_text(), re.M)
    if not m:
        return [f"{ass}: cards ask for a cover and the render has none"]
    want = float(cover.get("seconds", 1.2))
    if abs(float(m[2]) - want) > 0.001:
        return [f"{ass}: cover lasts {m[2]} s, cards say {want} s"]
    return []


def cold_open_fails(out: Path) -> list[str]:
    """ "burn": false (2026-11-24): the cover is only the thumbnail. Nothing may lie over the first
    second, and the video must still open on a card (the cold-open insert's quote, "@s00+shot")."""
    ass = out.with_suffix(".ass")
    if not ass.exists():
        return [f"{ass}: missing, cannot check the opening"]
    text = ass.read_text()
    if re.search(r"^; cover: ", text, re.M):
        return [f"{ass}: the cover is burned and cards say \"burn\": false"]
    starts = [int(h) * 3600 + int(m) * 60 + float(s)
              for h, m, s in re.findall(r"^Dialogue: 1,(\d+):(\d+):([\d.]+),[^,]*,Hook,", text, re.M)]
    if not starts:
        return [f"{ass}: no opening card"]
    if min(starts) >= HOOK_DEADLINE:
        return [f"{ass}: the first card starts at {min(starts)} s, after {HOOK_DEADLINE} s"]
    return []


def hook_fails(out: Path, spec: dict, target: str) -> list[str]:
    """The burned .ass must open on this target's hook (cards/<id>.json) before HOOK_DEADLINE."""
    cover = spec.get("cover")
    if cover and cover.get("burn", True):
        return cover_fails(out, cover)
    if cover:
        return cold_open_fails(out)
    hooks = spec.get("hook") or {}
    want = hooks.get(target) or hooks.get("tiktok")
    if not want:
        return []  # older videos carry their cards only in shell history
    text = want.rpartition("@")[0].strip()
    ass = out.with_suffix(".ass")
    if not ass.exists():
        return [f"{ass}: missing, cannot check the hook"]
    events = re.findall(r"^Dialogue: 1,(\d+):(\d+):([\d.]+),[^,]*,Hook,[^\n]*\}(.*)$",
                        ass.read_text(), re.M)
    first = min(events, key=lambda e: int(e[0]) * 3600 + int(e[1]) * 60 + float(e[2]), default=None)
    if not first:
        return [f"{ass}: no hook card"]
    start = int(first[0]) * 3600 + int(first[1]) * 60 + float(first[2])
    fails = []
    if first[3].strip() != text:
        fails.append(f"{ass}: opens on {first[3].strip()!r}, the {target} hook is {text!r}")
    if start >= HOOK_DEADLINE:
        fails.append(f"{ass}: hook starts at {start} s, after {HOOK_DEADLINE} s")
    return fails


def reel_fails(p: Path) -> list[str]:
    streams = {s["codec_type"]: s for s in json.loads(ffprobe(
        "-show_streams", "-show_format", "-of", "json", str(p)))["streams"]}
    v, a = streams.get("video", {}), streams.get("audio", {})
    fails = []
    got = (v.get("codec_name"), v.get("width"), v.get("height"), v.get("pix_fmt"), v.get("r_frame_rate"))
    if got != ("h264", 1080, 1920, "yuv420p", "30/1"):
        fails.append(f"{p}: video {got}, Reels wants h264 1080x1920 yuv420p 30/1")
    got = (a.get("codec_name"), a.get("profile"), a.get("sample_rate"), a.get("channels"))
    if got != ("aac", "LC", "48000", 2) or int(a.get("bit_rate", 0)) < 128_000:
        fails.append(f"{p}: audio {got} {a.get('bit_rate')} b/s, Reels wants AAC-LC 48 kHz stereo >= 128k")
    seconds = float(ffprobe("-show_entries", "format=duration", "-of", "csv=p=0", str(p)))
    if not REEL_SECONDS[0] <= seconds <= REEL_SECONDS[1]:
        fails.append(f"{p}: {seconds:.2f} s, Reels takes {REEL_SECONDS[0]}-{REEL_SECONDS[1]} s")
    keys = [float(t.strip(",")) for t in ffprobe("-select_streams", "v", "-skip_frame", "nokey",
                                                 "-show_entries", "frame=pts_time", "-of", "csv=p=0",
                                                 str(p)).split() if t.strip(",")]
    gaps = [b - a_ for a_, b in zip(keys, keys[1:])]
    if not gaps or not all(1.9 <= g <= 5.0 for g in gaps):
        fails.append(f"{p}: keyframe gaps {sorted(set(round(g, 2) for g in gaps))[:6]}, Reels wants 2-5 s")
    return fails


def youtube_fails(p: Path) -> list[str]:
    """YouTube's recommended upload encoding (support.google.com/youtube/answer/1722171, read
    2026-10-09): H.264 High 1920x1080 4:2:0, closed GOP of half the frame rate, AAC-LC 48 kHz
    stereo, the moov atom first."""
    streams = {s["codec_type"]: s for s in json.loads(ffprobe(
        "-show_streams", "-of", "json", str(p)))["streams"]}
    v, a = streams.get("video", {}), streams.get("audio", {})
    fails = []
    got = (v.get("codec_name"), v.get("profile"), v.get("width"), v.get("height"), v.get("pix_fmt"),
           v.get("r_frame_rate"))
    if got != ("h264", "High", 1920, 1080, "yuv420p", "30/1"):
        fails.append(f"{p}: video {got}, YouTube wants h264 High 1920x1080 yuv420p 30/1")
    got = (a.get("codec_name"), a.get("profile"), a.get("sample_rate"), a.get("channels"))
    if got != ("aac", "LC", "48000", 2):
        fails.append(f"{p}: audio {got}, YouTube wants AAC-LC 48 kHz stereo")
    keys = [float(t.strip(",")) for t in ffprobe("-select_streams", "v", "-skip_frame", "nokey",
                                                 "-show_entries", "frame=pts_time", "-of", "csv=p=0",
                                                 str(p)).split() if t.strip(",")]
    gaps = {round(b - a_, 2) for a_, b in zip(keys, keys[1:])}
    if gaps != {0.5}:
        fails.append(f"{p}: keyframe gaps {sorted(gaps)[:6]}, YouTube wants a GOP of half the frame rate")
    with p.open("rb") as f:
        if b"moov" not in f.read(64):
            fails.append(f"{p}: moov atom not at the front (faststart)")
    return fails


def ffprobe(*args: str) -> str:
    return subprocess.run(["ffprobe", "-v", "error", *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def frames(path: Path) -> int | None:
    out = ffprobe("-count_frames", "-select_streams", "v", "-show_entries",
                  "stream=nb_read_frames", "-of", "csv=p=0", str(path))
    return int(out) if out.isdigit() else None


MEME_BED_DB = -6.0  # stills_to_clips.MEME_BED_DB: the bed under a "meme": true insert


def bed_db(shot: dict) -> float | None:
    """The "bed_db" stills_to_clips writes to inserts.json for this insert shot (None: silent bed)."""
    if "bed_db" in shot:
        return float(shot["bed_db"])
    return MEME_BED_DB if shot.get("meme") else None


QA_ROW = re.compile(r"^\| (\d+) \|[^\n]*\| (\S[^|]*?) \|$", re.M)
QA_EXPECTED = re.compile(r"^## Phrase (\d+)\n(?:.*\n)*?\*\*Expected:\*\*\n> (.*)$", re.M)
QA_FIX = "uv run picturelock transcribe --voiceover {bundle} --qa-only"


def qa_check(bundle: Path) -> tuple[list[str], list[str]]:
    """(failures, warnings) for the bundle's qa-report.md.

    Fails when the report is missing or older than the audio it graded (a retempo with no
    `transcribe --qa-only` after it: the report still grades the 1.0x files), when it graded
    other text than the manifest's (a split or patch after it), on a RE-RECORD row, and on a
    "REVIEW (lost: ...)" row, the same rows `transcribe --qa-only` exits 1 on (cli.py). A regrid
    rewrites manifest.json after the QA without touching text or audio, so the manifest is
    compared by content, not by time. Any other REVIEW is a warning: a human listens. Only the
    manifest's phrases count (a pruned phrase may stay in the report); a Short keeps the long's
    ids (niebla-short-2: 13-16, 32), so "kept" is by id, never by count."""
    qa, man = bundle / "qa-report.md", bundle / "manifest.json"
    fix = QA_FIX.format(bundle=bundle)
    if not qa.exists():
        return [f"{qa}: missing — run `{fix}`"], []
    phrases = json.loads(man.read_text())["phrases"]
    text = qa.read_text()
    fails: list[str] = []
    when = qa.stat().st_mtime
    newer = [p["audioFile"] for p in phrases
             if (bundle / p["audioFile"]).exists() and (bundle / p["audioFile"]).stat().st_mtime > when]
    graded = {int(i): t for i, t in QA_EXPECTED.findall(text)}
    differ = [int(p["id"]) for p in phrases if graded.get(int(p["id"])) != p["text"]]
    if newer or (differ and man.stat().st_mtime > when):
        why = f"audio newer than it: {newer[:6]}" if newer else f"graded other text for phrase(s) {differ}"
        fails.append(f"{qa}: stale ({why}) — run `{fix}`")
    kept = {int(p["id"]) for p in phrases}
    rows = [(int(i), v) for i, v in QA_ROW.findall(text) if int(i) in kept]
    if bad := [i for i, v in rows if v.startswith("RE-RECORD")]:
        fails.append(f"{qa}: RE-RECORD on kept phrase(s) {bad}")
    if lost := [i for i, v in rows if v.startswith("REVIEW (lost")]:
        fails.append(f"{qa}: phrase(s) {lost} lost words (REVIEW (lost: ...)) — listen, then patch the take")
    warns = [f"{qa}: phrase {i:02d} {v}" for i, v in rows
             if v.startswith("REVIEW") and not v.startswith("REVIEW (lost")]
    return fails, warns


def stage_inputs(vid: str, platform: str, files: dict[str, Path], clips: list[Path], bundle: Path,
                 rec: Path) -> dict[str, list[Path]]:
    """Every file a stage reads: a stage older than any of them is stale. narrated is mix-audio
    (the bundle, its word timings, the bed, the SFX bus, the inserts and their audio); the final
    target is render_target (cards, the script SRT, the shot list for the mascot, the cover)."""
    man = bundle / "manifest.json"
    phrases = json.loads(man.read_text())["phrases"] if man.exists() else []
    transcripts = [bundle / f"phrase-{int(p['id']):02d}.transcript.json" for p in phrases]
    ins_path = rec / "inserts.json"
    inserts = [rec / i["audio"] for i in json.loads(ins_path.read_text())] if ins_path.exists() else []
    build = files["trimmed"].parent
    cards = Path(f"cards/{vid}.json")
    cover = []
    if cards.exists() and json.loads(cards.read_text()).get("cover"):
        cover = [build / f"{vid}-{platform}-cover.jpg"]
    return {
        "trimmed": clips,
        "narrated": [files["trimmed"], man, Path(f"music/{vid}.mp3"), Path(f"music/{vid}-sfx.mp3"),
                     ins_path, *inserts, *transcripts],
        "mastered": [files["narrated"]],
        "tiktok": [files["mastered"], cards, build / f"{vid}-narrated.srt", Path(f"shots/{vid}.json"),
                   *transcripts, *cover],
    }


def script_texts(script: Path) -> list[str]:
    return [json.loads(f'"{t}"') for t in
            re.findall(r'\btext:\s*"((?:[^"\\]|\\.)*)"', script.read_text())]


def main(vid: str, scratch: Path, upto: str, platform: str = "tiktok") -> int:
    fails: list[str] = []
    spec = json.loads(Path(f"shots/{vid}.json").read_text())
    shots = spec["shots"]
    fpb = FPS * 60 / spec["bpm"]
    if fpb != int(fpb):
        return print(f"FAIL {spec['bpm']} BPM is {fpb} frames/beat") or 1
    fpb = int(fpb)
    beats = sum(s["beats"] for s in shots)
    target = beats * fpb

    names = [s["name"] for s in shots]
    if names != sorted(names):
        fails.append(f"shots/{vid}.json is not in filename order {names}: the concat sorts by name")

    rec = Path(f"recordings_{vid}")
    want = {f"{n}.mp4" for n in names}
    clips = sorted(rec.glob("*.mp4"))
    have = {p.name for p in clips}
    if have != want:
        fails.append(f"recordings_{vid}: extra {sorted(have - want)} missing {sorted(want - have)}")
    tags = {ffprobe("-select_streams", "v", "-show_entries", "stream=color_range,color_space",
                    "-of", "csv=p=0", str(p)) for p in clips}
    if len(tags) > 1:
        fails.append(f"recordings_{vid}: mixed colour tags {sorted(tags)}")
    spec_mtime = Path(f"shots/{vid}.json").stat().st_mtime
    def checked(p: Path) -> float:
        """When the clip was last rendered OR found unchanged against the shot list
        (stills_to_clips touches the `.hash` sidecar of a clip it skips)."""
        side = p.with_name(p.name + ".hash")
        return max(p.stat().st_mtime, side.stat().st_mtime if side.exists() else 0.0)
    stale = [p.name for p in clips if checked(p) < spec_mtime]
    if stale:
        fails.append(f"recordings_{vid}: {stale} older than shots/{vid}.json — rerun stills_to_clips")

    # Inserts: recordings_<id>/inserts.json is what mix-audio --inserts reads; it must describe
    # THIS shot list (a regrid moves every insert after the changed phrase), and no phrase slot
    # may cover one (mix-audio refuses it; say so here, before a 2-minute render).
    fps = fpb * spec["bpm"] / 60
    expected, t = [], 0
    for s_ in shots:
        if "clip" in s_ and not s_.get("broll"):  # a b-roll clip is a shot, not an insert
            expected.append((f"{s_['name']}.wav", round(t / fps, 3), round((t + s_["beats"] * fpb) / fps, 3)))
        t += s_["beats"] * fpb
    ins_path = rec / "inserts.json"
    if expected:
        got = json.loads(ins_path.read_text()) if ins_path.exists() else []
        if [(i["audio"], i["start"], i["end"]) for i in got] != expected:
            fails.append(f"{ins_path}: does not match the shot list's inserts — rerun stills_to_clips")
        # A meme keeps the bed under it (stills_to_clips writes "bed_db"); a stale inserts.json
        # from before the flag would silence it again, and one from before the flag was dropped
        # would keep a politician's bed playing.
        beds = {f"{s_['name']}.wav": bed_db(s_) for s_ in shots if "clip" in s_ and not s_.get("broll")}
        wrong = sorted(i["audio"] for i in got if i["audio"] in beds and i.get("bed_db") != beds[i["audio"]])
        if wrong:
            fails.append(f"{ins_path}: bed_db of {wrong} does not match the shot list's meme/bed_db "
                         "— rerun stills_to_clips")
        missing = [a for a, _, _ in expected if not (rec / a).exists()]
        if missing:
            fails.append(f"recordings_{vid}: insert audio missing {missing}")
        man = Path(f"{VOICEOVER}/{vid}-demo/manifest.json")
        if man.exists():
            for p_ in json.loads(man.read_text())["phrases"]:
                for a, st, en in expected:
                    if p_["start"] < en - 0.01 and st < p_["end"] - 0.01:
                        fails.append(f"phrase {p_['id']} ({p_['start']}-{p_['end']}s) covers insert {a} ({st}-{en}s)")
    elif ins_path.exists():
        fails.append(f"{ins_path}: left over from a shot list that had inserts")

    # The footage under every card carries no letters (rule fondo-de-lamina-sin-letras, 2026-11-16):
    # bg_text_check OCRs 2 frames per card-carrying shot, rebuilt from the shot list before the card.
    if shutil.which("tesseract"):
        bg_fails, bg_warns = bg_text_check.check(vid, scratch or Path(f"build_{vid}/qa"))
        fails += bg_fails
        for w in bg_warns:
            print(f"  WARN {w} (\"bg_text_ok\": dimmed past reading, check it by eye)")
    else:
        fails.append("tesseract not installed: the OCR of the card backgrounds could not run (brew install tesseract)")

    for music_spec in (Path(f"music/{vid}.json"), Path(f"music/{vid}-sfx.json")):
        if not music_spec.exists():
            continue
        m = json.loads(music_spec.read_text())
        if m["bars"] * m.get("beats_per_bar", 4) != beats:
            fails.append(f"{music_spec}: {m['bars']} bars = {m['bars'] * m.get('beats_per_bar', 4)} "
                         f"beats, the shots span {beats}")

    bundle = Path(f"{VOICEOVER}/{vid}-demo")
    script = Path(f"script-{vid}.js")
    if (bundle / "manifest.json").exists() and script.exists():
        said = [p["text"] for p in json.loads((bundle / "manifest.json").read_text())["phrases"]]
        wanted = script_texts(script)
        if said != wanted:
            diff = [i + 1 for i in range(max(len(said), len(wanted)))
                    if i >= len(said) or i >= len(wanted) or said[i] != wanted[i]]
            fails.append(f"{bundle}: phrase text differs from script-{vid}.js at {diff} — "
                         "re-take, or split with the recorded script and prune")
        qa_fails, qa_warns = qa_check(bundle)
        fails += qa_fails
        for w in qa_warns:
            print(f"  WARN {w}")

    build = Path(f"build_{vid}")
    # The last stage is the platform render: <id>-tiktok.mp4 or <id>-reel.mp4, both from mastered.
    files = {"trimmed": build / "trimmed.mp4", "narrated": build / f"{vid}-narrated.mp4",
             "mastered": build / f"{vid}-mastered.mp4", "tiktok": build / f"{vid}-{platform}.mp4"}
    inputs = stage_inputs(vid, platform, files, clips, bundle, rec)
    for stage in STAGES[:STAGES.index(upto) + 1]:
        p = files[stage]
        if not p.exists():
            fails.append(f"{p}: not rendered")
            continue
        n = frames(p)
        print(f"  {p}: {n} video frames (target {target} = {beats} beats x {fpb})")
        if n != target:
            fails.append(f"{p}: {n} video frames, expected {target}")
        newer = [str(q) for q in inputs[stage] if q.exists() and q.stat().st_mtime > p.stat().st_mtime]
        if newer:
            fails.append(f"{p}: older than its input(s) {newer} — rerun this stage")

    tiktok = files["tiktok"]
    if upto == "tiktok" and tiktok.exists():
        overlays = Path(f"cards/{vid}.json")
        if overlays.exists():
            fails += hook_fails(tiktok, json.loads(overlays.read_text()), platform)
        elif platform != "tiktok":
            fails.append(f"{overlays}: missing; a {platform} render needs its hook there")
        if platform == "reel":
            fails += reel_fails(tiktok)
        if platform == "youtube":
            fails += youtube_fails(tiktok)
        tag = vid if platform == "tiktok" else f"{vid}-{platform}"
        scratch.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tiktok), "-vf",
                        f"fps=12/{target / FPS:.3f},scale=240:-1,tile=6x2", "-frames:v", "1",
                        str(scratch / f"{tag}-strip.png")], check=True)
        t, picks = 0.0, []
        for s in shots:
            length = s["beats"] * fpb / FPS
            picks.append(t + length - 0.1 if s.get("zoom", "in") == "in" else t + 0.05)
            t += length
        args = [a for p in picks for a in ("-ss", f"{p:.3f}", "-i", str(tiktok))]
        graph = "".join(f"[{i}:v]scale=240:-1[s{i}];" for i in range(len(picks)))
        graph += "".join(f"[s{i}]" for i in range(len(picks))) + f"hstack={len(picks)}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", graph,
                        "-frames:v", "1", str(scratch / f"{tag}-peaks.png")], check=True)
        print(f"  read {scratch / f'{tag}-strip.png'} and {scratch / f'{tag}-peaks.png'}")

    for f in fails:
        print(f"FAIL {f}")
    print("OK" if not fails else f"{len(fails)} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("id")
    ap.add_argument("--scratch", type=Path)
    ap.add_argument("--upto", choices=STAGES, default="tiktok")
    ap.add_argument("--target", choices=TARGETS, default="tiktok")
    a = ap.parse_args()
    sys.exit(main(a.id, a.scratch or Path(f"build_{a.id}/qa"), a.upto, a.target))
