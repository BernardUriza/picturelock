#!/usr/bin/env python3
"""Shot list -> unborn sculpture spec on the same beat grid (music/<id>.json).

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/music_from_shots.py shots/<id>.json music/<id>.json \
        [--root 35] [--force] [--sfx-out music/<id>-sfx.json]

Hand-editing `steps` arrays stopped scaling past 19 bars (El turismo del fracaso: 60+ bars,
15 stops). The spec is derived from the shot list, so cuts and foley stay on the grid by
construction; the harmonic bed is the vidanta/tulum vocabulary (pad root + minor third, sub
pulse, heartbeat kick, uneasy bell in 11, hat in 13 for the middle act).

Per shot, optional keys read here (ignored by stills_to_clips.py):
    "foley":  "helicopter" | ["ocean_wave", "wind_gust"]   soundbank voice(s) for this shot
    "accent": true        a stop/chapter starts here: louder crash + low bell (title-card beat)
    "quiet":  true        no crash/tom on this cut (e.g. a receipt that follows its photo)

--sfx-out splits the spec in two stems on the same grid: the cut hits (crash, tom, chapter
bell) and the foley go to their own sculpture, the bed keeps the harmony and the outro bells.
Render both and mix with `picturelock mix-audio --music <bed>.mp3 --sfx <sfx>.mp3`: the bed is
ducked 20 LU under the voice, so SFX inside it were never heard (a crash on a cut under speech
landed near -30 dB; Zapotillo, 2026-10-09); the sfx stem gets its own, un-ducked bus.

Grid: total beats must be whole bars (beats_per_bar 4); the outro bells land on the last
8 beats like vidanta (high bell at -8/-6, third at -7/-5), so leave >= 4 voiceless beats at
the end. Render: PYTHONPATH=~/Documents/unborn-songmaker python3 ~/Documents/unborn-songmaker/cli.py sculpture "$PWD/music/<id>.json"
Refuses to overwrite an existing music/<id>.json without --force (hand edits live there), and
lists the hand edits a regeneration would drop BEFORE dropping them: tracks it does not
generate, generated tracks whose sound (voice, note, quant, steps...) was tuned by hand, and
top-level settings (reverb, master, modulations). Shot-derived timing (cut/foley/outro steps,
enter/exit, bars) is expected to change after a regrid and is not reported.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BEATS_PER_BAR = 4
# Voices that read as ambience: hit at the cut and again mid-shot, softer.
AMBIENT = {"ocean_wave", "wind_gust", "wind_howl", "forest_air", "traffic_hum", "crowd_murmur",
           "rain_soft", "water_stream", "subway_rumble", "leaves_rustle", "steam_hiss", "fire_crackle"}


def steps(total: int, hits: dict[int, int]) -> list[int]:
    s = [0] * total
    for beat, vel in hits.items():
        if 0 <= beat < total:
            s[beat] = max(s[beat], vel)
    return s


def build(spec: dict, root: int) -> dict:
    """The whole sculpture (bed + hits + foley) in one spec."""
    shots = spec["shots"]
    total = sum(s["beats"] for s in shots)
    if total % BEATS_PER_BAR:
        sys.exit(f"{total} beats is not whole bars (x{BEATS_PER_BAR}); pad the last shot")
    bars = total // BEATS_PER_BAR
    starts, t = [], 0
    for s in shots:
        starts.append(t)
        t += s["beats"]

    tracks: list[dict] = [
        {"name": "pad-root", "voice": "pad", "note": root, "quant": 96, "length": 2,
         "enter": 0, "exit": bars, "steps": [40, 34]},
        {"name": "pad-minor-third", "voice": "pad", "note": root + 3, "quant": 96, "length": 3,
         "enter": 1, "exit": bars, "steps": [0, 28, 24]},
        {"name": "sub-pulse", "voice": "subbass", "note": root - 12, "quant": 24, "length": 4,
         "enter": 0, "exit": bars - 1, "steps": [82, 0, 0, 56]},
        {"name": "kick-heartbeat", "voice": "house_kick_deep", "quant": 12, "length": 8,
         "enter": 1, "exit": bars - 1, "steps": [94, 0, 64, 0, 0, 0, 0, 0]},
        {"name": "bell-11-unease", "voice": "bell", "note": root + 24, "quant": 24, "length": 11,
         "enter": 1, "exit": max(2, bars // 2), "euclid": {"pulses": 3, "length": 11, "velocity": 26}},
        {"name": "hat-13-act2", "voice": "hat_closed_tight", "quant": 6, "length": 13,
         "enter": max(1, bars // 3), "exit": max(2, (bars * 5) // 6),
         "euclid": {"pulses": 5, "length": 13, "velocity": 28}},
    ]

    # Cuts: crash + tom on every shot start, rising through the piece; accents louder.
    crash, tom, lowbell = {}, {}, {}
    n = len(shots)
    for i, (s, b) in enumerate(zip(shots, starts)):
        if s.get("quiet") and not s.get("accent"):  # an accent opens a chapter: it always sounds
            continue
        vel = 84 + round(12 * i / max(1, n - 1))
        if i == 0:
            vel = 56
        if s.get("accent"):
            vel = 100
            lowbell[b] = 54
        crash[b] = vel
        tom[b] = vel if i else 76
    tracks += [
        {"name": "crash-on-cuts", "voice": "crash_short", "quant": 24, "length": total,
         "enter": 0, "exit": bars, "steps": steps(total, crash)},
        {"name": "tom-on-cuts", "voice": "perc_tom_low", "quant": 24, "length": total,
         "enter": 0, "exit": bars, "steps": steps(total, tom)},
    ]
    if lowbell:
        tracks.append({"name": "stop-bell", "voice": "bell_church", "note": root + 12, "quant": 24,
                       "length": total, "enter": 0, "exit": bars, "steps": steps(total, lowbell)})

    # Foley: one track per (shot, voice).
    for s, b in zip(shots, starts):
        voices = s.get("foley") or []
        if isinstance(voices, str):
            voices = [voices]
        for v in voices:
            hits = {b + 1: 62}
            if v in AMBIENT:
                hits = {b: 50, b + s["beats"] // 2: 42}
            tracks.append({"name": f"{s['name']}-{v}", "voice": v, "note": 48, "quant": 24,
                           "length": total, "enter": 0, "exit": bars, "steps": steps(total, hits)})

    # Outro: the bed plays one register more and dies.
    tracks += [
        {"name": "outro-bell-high", "voice": "bell", "note": root + 24, "quant": 24, "length": total,
         "enter": 0, "exit": bars, "steps": steps(total, {total - 8: 56, total - 6: 52})},
        {"name": "outro-bell-third", "voice": "bell", "note": root + 27, "quant": 24, "length": total,
         "enter": 0, "exit": bars, "steps": steps(total, {total - 7: 50, total - 5: 48})},
    ]

    for t in tracks:
        if t["name"] in ("crash-on-cuts", "tom-on-cuts", "stop-bell") or t["name"] not in HARMONIC | OUTRO:
            t["stem"] = "sfx"
    return {
        "name": f"videopipe-{spec['id']}",
        "tempo": spec["bpm"],
        "ticks_per_beat": 24,
        "bars": bars,
        "beats_per_bar": BEATS_PER_BAR,
        "reverb": {"amount": 0.34, "decay": 2.6},
        "master": {"lufs": -14, "ceiling_db": -1},
        "tracks": tracks,
        "modulations": [],
    }


# Tracks whose STEPS follow the shot grid: after a regrid only their sound counts as a tune.
GRID_KEYS = {"steps", "length", "enter", "exit"}
HARMONIC_GRID_KEYS = {"enter", "exit"}
HARMONIC = {"pad-root", "pad-minor-third", "sub-pulse", "kick-heartbeat", "bell-11-unease", "hat-13-act2"}
OUTRO = {"outro-bell-high", "outro-bell-third"}


def split_stems(full: dict) -> tuple[dict, dict]:
    """(bed, sfx): the same grid, each with its own tracks; the "stem" mark is dropped."""
    def strip(t: dict) -> dict:
        return {k: v for k, v in t.items() if k != "stem"}
    bed = dict(full, tracks=[strip(t) for t in full["tracks"] if t.get("stem") != "sfx"])
    sfx = dict(full, name=full["name"] + "-sfx", reverb={"amount": 0.18, "decay": 1.4},
               tracks=[strip(t) for t in full["tracks"] if t.get("stem") == "sfx"])
    return bed, sfx


def hand_tunes(existing: dict, generated: dict, shot_names: list[str]) -> list[str]:
    """What regenerating ``existing`` into ``generated`` would throw away."""
    lost = []
    for key in ("reverb", "master", "modulations", "ticks_per_beat", "beats_per_bar"):
        if key in existing and existing.get(key) != generated.get(key):
            lost.append(f"top-level {key}: {json.dumps(existing[key])}")
    gen = {t["name"]: t for t in generated["tracks"]}
    for t in existing.get("tracks", []):
        name = t.get("name", "?")
        if name not in gen:
            # A foley track of a shot that is gone or lost that voice is the shot list's call.
            if not any(name.startswith(f"{n}-") for n in shot_names):
                lost.append(f"track {name!r} (not generated: hand-added)")
            continue
        ignore = HARMONIC_GRID_KEYS if name in HARMONIC else GRID_KEYS
        diff = sorted(k for k in set(t) | set(gen[name])
                      if k not in ignore and t.get(k) != gen[name].get(k))
        if diff:
            lost.append(f"track {name!r} tuned by hand: {', '.join(diff)}")
    return lost


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("shots")
    ap.add_argument("out")
    ap.add_argument("--root", type=int, default=35, help="MIDI root of the pad (vidanta: 35)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--sfx-out", help="write the cut hits + foley as a separate sculpture here")
    a = ap.parse_args()
    out = Path(a.out)
    shots = json.loads(Path(a.shots).read_text())
    full = build(shots, a.root)
    if a.sfx_out:
        spec, sfx = split_stems(full)
        Path(a.sfx_out).write_text(json.dumps(sfx, indent=1) + "\n")   # derived only: no hand edits live here
        print(f"{a.sfx_out}: {len(sfx['tracks'])} sfx tracks")
    else:
        spec, _ = split_stems(dict(full, tracks=[dict(t, stem=None) for t in full["tracks"]]))
    if out.exists():
        # Against the FULL generated set: a track that moved to the sfx stem is not lost (the
        # first --sfx-out run would otherwise call crash/tom/foley "hand-added").
        everything, _ = split_stems(dict(full, tracks=[dict(t, stem=None) for t in full["tracks"]]))
        lost = hand_tunes(json.loads(out.read_text()), everything, [s["name"] for s in shots["shots"]])
        if lost:
            print(f"WARNING: regenerating {out} drops {len(lost)} hand edit(s):", file=sys.stderr)
            for line in lost:
                print(f"  - {line}", file=sys.stderr)
        if not a.force:
            sys.exit(f"{out} exists; pass --force to regenerate"
                     + (" (the hand edits above are lost)" if lost else ""))
    out.write_text(json.dumps(spec, indent=1) + "\n")
    beats = spec["bars"] * BEATS_PER_BAR
    print(f"{out}: {spec['bars']} bars = {beats} beats = {beats * 60 / spec['tempo']:.3f} s, "
          f"{len(spec['tracks'])} tracks")


if __name__ == "__main__":
    main()
