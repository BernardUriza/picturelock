#!/usr/bin/env python3
"""Events of a recorded tutorial clip -> two unborn sculpture specs on one grid: a calm bed and the SFX.

Usage (from picturelock/):
    python3 -I tutorial_music.py <clip>.events.json --seconds 50.97 --out music/<id>.json --sfx-out music/<id>-sfx.json

The events come from autorecorder (`<clip>.events.json`, seconds from the first frame): every
"click" gets a rim click, "success" a rising celesta third and "reveal" a harp run. The bed is
warm and major (pad, soft bass, marimba in 7 against kalimba in 11) at 100 BPM, whose beat is
18 frames at 30 fps. Render each spec with unborn's CLI and hand both to
`picturelock mix-audio --music <bed>.mp3 --sfx <sfx>.mp3`.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

TEMPO = 100
TICKS_PER_BEAT = 24
BEATS_PER_BAR = 4
SFX_QUANT = 3  # an eighth of a beat: 75 ms, finer than a viewer can tell a click is late


def bed(name: str, bars: int) -> dict:
    last = bars - 1
    ending = [0] * (bars * BEATS_PER_BAR)
    ending[last * BEATS_PER_BAR] = 58
    return {
        "name": name, "tempo": TEMPO, "ticks_per_beat": TICKS_PER_BEAT, "bars": bars, "beats_per_bar": BEATS_PER_BAR,
        "reverb": {"amount": 0.28, "decay": 2.2}, "master": {"lufs": -14, "ceiling_db": -1},
        "tracks": [
            {"name": "pad-root", "voice": "pad_warm", "note": 48, "quant": 96, "length": 2, "enter": 0, "exit": bars, "steps": [44, 38]},
            {"name": "pad-fifth", "voice": "pad_warm", "note": 55, "quant": 96, "length": 3, "enter": 1, "exit": bars, "steps": [0, 30, 26]},
            {"name": "bass", "voice": "pluck_bass_finger", "note": 36, "quant": 24, "length": 8, "enter": 2, "exit": last, "steps": [66, 0, 0, 0, 50, 0, 0, 38]},
            {"name": "marimba-7", "voice": "marimba", "note": 64, "quant": 12, "length": 7, "enter": 1, "exit": last, "euclid": {"pulses": 3, "length": 7, "velocity": 44}},
            {"name": "kalimba-11", "voice": "kalimba", "note": 67, "quant": 12, "length": 11, "enter": 3, "exit": last, "euclid": {"pulses": 4, "length": 11, "velocity": 36}},
            {"name": "vibes-5", "voice": "vibraphone", "note": 69, "quant": 24, "length": 5, "enter": 5, "exit": last, "euclid": {"pulses": 2, "length": 5, "velocity": 28}},
            {"name": "shaker", "voice": "perc_shaker", "quant": 6, "length": 4, "enter": 4, "exit": last, "steps": [26, 10, 18, 10]},
            {"name": "ending-root", "voice": "ep_rhodes", "note": 60, "quant": 24, "length": bars * BEATS_PER_BAR, "enter": 0, "exit": bars, "steps": ending},
            {"name": "ending-third", "voice": "ep_rhodes", "note": 64, "quant": 24, "length": bars * BEATS_PER_BAR, "enter": 0, "exit": bars, "steps": [round(v * 0.8) for v in ending]},
        ],
    }


def sfx(name: str, bars: int, events: list[dict]) -> dict:
    total = bars * BEATS_PER_BAR * TICKS_PER_BEAT // SFX_QUANT
    step_seconds = 60 / TEMPO / TICKS_PER_BEAT * SFX_QUANT

    def hits(kind: str, velocity: int, delay_steps: int = 0) -> list[int]:
        steps = [0] * total
        for event in events:
            at = round(event["t"] / step_seconds) + delay_steps
            if event["kind"] == kind and 0 <= at < total:
                steps[at] = velocity
        return steps

    def track(label: str, voice: str, kind: str, velocity: int, note: int | None = None, delay_steps: int = 0) -> dict:
        made = {"name": label, "voice": voice, "quant": SFX_QUANT, "length": total, "enter": 0, "exit": bars, "steps": hits(kind, velocity, delay_steps)}
        return made if note is None else {**made, "note": note}

    return {
        "name": name, "tempo": TEMPO, "ticks_per_beat": TICKS_PER_BEAT, "bars": bars, "beats_per_bar": BEATS_PER_BAR,
        "reverb": {"amount": 0.12, "decay": 1.0}, "master": {"lufs": -14, "ceiling_db": -1},
        "tracks": [
            track("click", "rim_click", "click", 92),
            track("success-1", "celesta", "success", 84, 72),
            track("success-2", "celesta", "success", 84, 76, 2),
            track("success-3", "celesta", "success", 88, 79, 4),
            track("reveal-1", "harp_pluck", "reveal", 70, 60),
            track("reveal-2", "harp_pluck", "reveal", 70, 64, 1),
            track("reveal-3", "harp_pluck", "reveal", 72, 67, 2),
            track("reveal-4", "harp_pluck", "reveal", 76, 72, 3),
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("events", type=Path)
    parser.add_argument("--seconds", type=float, required=True, help="Length of the video.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sfx-out", type=Path, required=True)
    args = parser.parse_args()
    events = json.loads(args.events.read_text())
    bars = math.ceil(args.seconds / (60 / TEMPO * BEATS_PER_BAR))
    args.out.write_text(json.dumps(bed(args.out.stem, bars), indent=1) + "\n")
    args.sfx_out.write_text(json.dumps(sfx(args.sfx_out.stem, bars, events), indent=1) + "\n")
    print(f"{bars} bars at {TEMPO} BPM -> {args.out}, {args.sfx_out}")


if __name__ == "__main__":
    main()
