#!/usr/bin/env python3
"""Speed the recorded voice up (pitch kept) across a whole bundle, and keep its timings honest.

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/retempo.py voiceover/<id>-demo [--tempo 1.1]

Why (Bernard, 2026-10-15, "un feedback fuerte"): Arbor reads at ~3 words/s, but the viewers heard
the narration as slow. Part of it is the take, part is dead air (slots that were never fitted to
the take: cambiazo carried 2 s of silence after 4 s phrases). This script handles the voice; the
air is regrid.py's job, run right after it (the slots are refitted to the new durations).

What it does, per phrase of manifest.json:
- renders ``phrase-NN.t<tempo*100>.mp3`` from the ORIGINAL recording with ffmpeg ``rubberband`` (the
  original stays; ``sourceAudioFile`` remembers it), points ``audioFile`` at it and probes
  ``recordedDurationSeconds``;
- rewrites ``phrase-NN.transcript.json`` with every word/segment time divided by the tempo, so the
  captions (mix-audio) and the cat's mouth (mascot) stay on the words. The untouched transcript is
  kept once as ``phrase-NN.transcript.t100.json`` and is always the scaling source;
- writes ``"tempo"`` at the manifest root. Re-running with the same tempo only speeds the phrases a
  patch take added since (no ``sourceAudioFile``); ``--tempo 1.0`` puts the originals back. Never above 1.5 (CLAUDE.md hard rule 1: faster reads as panic).
Then: ``uv run picturelock transcribe --voiceover <bundle> --qa-only`` (exit 1 when a sped-up phrase
lost words: IMSS phrase 1 swallowed "te atiende" at 1.1× and split-take's QA, run at 1.0×, never
heard it) → regrid.py → stills_to_clips.py → music_from_shots.py → unborn → picturelock run → mix-audio →
loudnorm → render_target.py → verify_render.py.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

MAX_TEMPO = 1.5
# rubberband, not atempo: atempo's WSOLA put a «shshsh» on every word of queretaro-2 at 1.1×
# (Bernard heard it on an A/B, 2026-11-05: split-only clean, atempo hissing, rubberband clean).
# asetnsamples: rubberband can hand libmp3lame a frame it rejects («inadequate AVFrame plane padding»,
# golf phrase 20, 2026-11-10); regrouping into 1152-sample MP3 frames fixes it.
STRETCH = ("rubberband=tempo={tempo:.4f}:formant=preserved:pitchq=quality:window=standard:transients=mixed,"
           "asetnsamples=n=1152:p=0")
# 48 kHz always: a 24 kHz phrase at -q:a 2 is a ~60 kbps MPEG-2 layer III.
MP3_OUT = ("-ar", "48000", "-c:a", "libmp3lame", "-q:a", "2")


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def scale_transcript(doc: dict, factor: float) -> dict:
    """Divide every time in a split-take transcript by ``factor`` (words, segments, duration)."""
    out = json.loads(json.dumps(doc))
    for w in out.get("words", []):
        w["start"] = round(w["start"] / factor, 3)
        w["end"] = round(w["end"] / factor, 3)
    for s in out.get("segments", []):
        s["start"] = round(s["start"] / factor, 3)
        s["end"] = round(s["end"] / factor, 3)
    if "audioDurationSeconds" in out:
        out["audioDurationSeconds"] = round(out["audioDurationSeconds"] / factor, 3)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle", type=Path)
    ap.add_argument("--tempo", type=float, default=1.1)
    ap.add_argument("--keep-natural", default="", help="comma list of phrase ids left at 1.0 (a joke "
                    "the QA heard swallowed at the bundle tempo; zacatecas-short 30-oct: «se da» at 1.1)")
    a = ap.parse_args()
    natural = {int(x) for x in a.keep_natural.split(",") if x.strip()}
    if not 0.5 <= a.tempo <= MAX_TEMPO:
        sys.exit(f"--tempo {a.tempo} is outside [0.5, {MAX_TEMPO}] (past 1.5 the voice reads as panic)")
    bundle = a.bundle
    man_path = bundle / "manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8"))
    current = float(man.get("tempo", 1.0))
    todo = man["phrases"]
    if abs(current - a.tempo) < 1e-6 and not natural:
        # A patch take (split-take --keep) lands at 1.0 in a sped-up bundle: its entry is the only
        # one without ``sourceAudioFile``. Speed just those; the rest is already done.
        todo = [p for p in todo if "sourceAudioFile" not in p]
        if not todo:
            print(f"{bundle}: already at tempo {a.tempo}; nothing to do")
            return 0
    tag = f"t{round(a.tempo * 100):03d}"
    for p in todo:
        n = int(p["id"])
        tempo = 1.0 if n in natural else a.tempo
        src_name = p.get("sourceAudioFile") or p["audioFile"]
        src = bundle / src_name
        if not src.is_file():
            sys.exit(f"phrase {n}: source audio {src} is missing")
        if abs(tempo - 1.0) < 1e-6:
            p["audioFile"] = src_name
        else:
            out = bundle / f"{Path(src_name).stem}.{tag}.mp3"
            if not out.is_file() or out.stat().st_mtime < src.stat().st_mtime:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src),
                                "-filter:a", STRETCH.format(tempo=tempo), *MP3_OUT,
                                str(out)], check=True)
            p["audioFile"] = out.name
        p["sourceAudioFile"] = src_name
        p["recordedDurationSeconds"] = round(probe_duration(bundle / p["audioFile"]), 3)
        # Transcript: always from the untouched original (kept once as .t100.json).
        tr = bundle / f"phrase-{n:02d}.transcript.json"
        orig = bundle / f"phrase-{n:02d}.transcript.t100.json"
        if tr.is_file():
            if not orig.is_file():
                shutil.copyfile(tr, orig)
            doc = json.loads(orig.read_text(encoding="utf-8"))
            scaled = scale_transcript(doc, tempo) if abs(tempo - 1.0) >= 1e-6 else doc
            scaled["audioFile"] = p["audioFile"]
            tr.write_text(json.dumps(scaled, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  {n:2}  {src_name} -> {p['audioFile']}  {p['recordedDurationSeconds']:.2f}s")
    man["tempo"] = a.tempo
    man_path.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    total = sum(p["recordedDurationSeconds"] for p in man["phrases"])
    print(f"{bundle}: tempo {current} -> {a.tempo}; voice now {total:.1f}s. Next: regrid.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
