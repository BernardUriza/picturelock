#!/usr/bin/env python3
"""burn_subtitles.py - burn an SRT into a video inside an added BLACK CAPTION BAND.

Bernard's default subtitling style for demo videos. Instead of overlaying subs
on the content (which fights the browser chrome / Windows taskbar in screen
captures), this EXTENDS the canvas with a black band BELOW the video and places
the subtitles there -> zero overlap with content or taskbar.

Correctness detail this script bakes in: ffmpeg's `subtitles=` filter reads
Fontsize/MarginV in the subtitle script's PlayRes units (an SRT defaults to
384x288), so raw px values get wildly mis-scaled (huge text, centered over the
content). This script emits an ASS whose PlayResX/PlayResY equal the FINAL
canvas size, so Fontsize and margins are REAL pixels. It probes the input video
size, so it works for any resolution (not just 2560x1600).

Reusable in the audio+subtitle stage, after `picturelock mix-audio`:
  recordings -> trimmed.mp4 -> (TTS) -> mix-audio -> final.mp4
                                                  -> burn_subtitles.py -> final_subbed.mp4

Usage:
  uv run python burn_subtitles.py <video> <srt> <out.mp4> [options]

Options (defaults = Bernard's validated look, 2026-06-16):
  --band-height N   black band height in px            (default 240)
  --font-size N     subtitle font size in px           (default 46)
  --margin-lr N     left/right margin in px            (default 200)
  --margin-v N      bottom margin in px                (default: centered in band)
  --font NAME       font family                        (default Arial)
  --keep-ass        keep the generated .ass next to the output
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def ffprobe_dims(video):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "json", str(video),
    ])
    s = json.loads(out)["streams"][0]
    return int(s["width"]), int(s["height"])


def srt_time_to_ass(t):
    # "HH:MM:SS,mmm" -> "H:MM:SS.cc"
    hh, mm, rest = t.strip().split(":")
    ss, ms = rest.split(",")
    return f"{int(hh)}:{mm}:{ss}.{int(ms) // 10:02d}"


def parse_srt(srt_text):
    cues = []
    for block in re.split(r"\r?\n\r?\n", srt_text.strip()):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        ti = 0 if "-->" in lines[0] else (1 if len(lines) > 1 and "-->" in lines[1] else None)
        if ti is None:
            continue
        start, end = (x.strip() for x in lines[ti].split("-->"))
        text = " ".join(lines[ti + 1:]).strip()
        cues.append((srt_time_to_ass(start), srt_time_to_ass(end), text))
    return cues


def build_ass(cues, play_w, play_h, font, font_size, margin_lr, margin_v):
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_w}\n"
        f"PlayResY: {play_h}\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font},{font_size},&Hffffff,&Hffffff,&H0,&H0,0,0,0,0,100,100,0,0,1,0,0,2,"
        f"{margin_lr},{margin_lr},{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    body = "".join(f"Dialogue: 0,{s},{e},Default,,0,0,0,,{txt}\n" for s, e, txt in cues)
    return header + body


def main():
    ap = argparse.ArgumentParser(description="Burn SRT into a video inside a black caption band.")
    ap.add_argument("video")
    ap.add_argument("srt")
    ap.add_argument("out")
    ap.add_argument("--band-height", type=int, default=240)
    ap.add_argument("--font-size", type=int, default=46)
    ap.add_argument("--margin-lr", type=int, default=200)
    ap.add_argument("--margin-v", type=int, default=None)
    ap.add_argument("--font", default="Arial")
    ap.add_argument("--keep-ass", action="store_true")
    a = ap.parse_args()

    w, h = ffprobe_dims(a.video)
    canvas_h = h + a.band_height
    margin_v = a.margin_v if a.margin_v is not None else max(20, (a.band_height - a.font_size) // 2)

    cues = parse_srt(Path(a.srt).read_text(encoding="utf-8"))
    if not cues:
        sys.exit(f"no cues parsed from {a.srt}")
    ass_text = build_ass(cues, w, canvas_h, a.font, a.font_size, a.margin_lr, margin_v)

    out_path = Path(a.out).resolve()
    if a.keep_ass:
        ass_path = out_path.with_suffix(".ass")
    else:
        fd, tmp = tempfile.mkstemp(suffix=".ass")
        os.close(fd)  # close the dangling handle so Windows lets us unlink later
        ass_path = Path(tmp)
    ass_path.write_text(ass_text, encoding="utf-8")

    # The ass= filter path is colon-sensitive on Windows (C:\...). Run ffmpeg
    # from the ass file's dir and reference it RELATIVELY to dodge escaping.
    # Input/output stay absolute (they are -i / output args, not inside -vf).
    vf = f"pad={w}:{canvas_h}:0:0:black,ass={ass_path.name}"
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(Path(a.video).resolve()),
        "-vf", vf, "-c:v", "libx264", "-crf", "20", "-preset", "medium",
        "-c:a", "copy", str(out_path),
    ]
    subprocess.run(cmd, cwd=str(ass_path.parent), check=True)
    print(f"OK -> {out_path}  (canvas {w}x{canvas_h}, band {a.band_height}px, "
          f"font {a.font_size}, marginV {margin_v}, marginLR {a.margin_lr})")
    if not a.keep_ass:
        ass_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
