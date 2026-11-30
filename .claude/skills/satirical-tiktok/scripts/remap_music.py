#!/usr/bin/env python3
"""Carry a music spec's HAND edits onto a regridded shot list instead of losing them.

Usage (from picturelock/):
    python3 -I $S/music_from_shots.py shots/<id>.json <scratch>/gen-<id>.json      # fresh, on the NEW grid
    python3 -I $S/remap_music.py <old music/<id>.json> <old shots> shots/<id>.json <scratch>/gen-<id>.json \
        -o music/<id>.json

Why: music_from_shots.py --force rebuilds the spec from the shot list and drops everything a
session tuned by hand (a root note, a bell voicing) or added (a WhatsApp blip on shot 1, a clock
tick under "prisa", footsteps under "invadir"). After a regrid (retempo.py, a patch take) those
hand tracks still point at the OLD beats. This script takes the fresh spec and puts the hand work
back, moved to the new grid:

- a track that exists in both: its SOUND comes from the old spec (note, voice, quant, euclid...),
  its GRID from the new one (steps, length, enter, exit) — the same split music_from_shots.hand_tunes
  uses to decide what counts as a tune;
- a hand-added track: every hit is located in its OLD shot (beat offset inside the shot) and
  re-placed at the same relative position inside that shot's NEW span; length follows the new
  total; enter/exit that ran to the old end run to the new end;
- top-level reverb / master / modulations: from the old spec.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _mfs():
    spec = importlib.util.spec_from_file_location("music_from_shots", HERE / "music_from_shots.py")
    assert spec is not None and spec.loader is not None, "music_from_shots.py is not next to this script"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def spans(shots_doc: dict) -> list[tuple[str, int, int]]:
    out, t = [], 0
    for s in shots_doc["shots"]:
        out.append((s["name"], t, t + s["beats"]))
        t += s["beats"]
    return out


def remap_steps(steps: list[int], quant: int, old: list[tuple[str, int, int]],
                new: list[tuple[str, int, int]]) -> list[int]:
    spb = 24 / quant                       # steps per beat (quant 24 -> 1, 12 -> 2, 6 -> 4)
    new_total = new[-1][2]
    by_name = {n: (a, b) for n, a, b in new}
    out = [0] * round(new_total * spb)
    for i, vel in enumerate(steps):
        if not vel:
            continue
        beat = i / spb
        shot = next(((n, a, b) for n, a, b in old if a <= beat < b), old[-1])
        name, a, b = shot
        if name not in by_name:
            continue                        # the shot is gone: so is its sound
        na, nb = by_name[name]
        nbeat = na + (beat - a) * (nb - na) / (b - a)
        j = min(len(out) - 1, round(nbeat * spb))
        out[j] = max(out[j], vel)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("old_music", type=Path)
    ap.add_argument("old_shots", type=Path)
    ap.add_argument("new_shots", type=Path)
    ap.add_argument("generated", type=Path, help="music_from_shots output on the NEW shot list")
    ap.add_argument("-o", "--output", type=Path, required=True)
    a = ap.parse_args()
    mfs = _mfs()
    old = json.loads(a.old_music.read_text())
    gen = json.loads(a.generated.read_text())
    old_sp, new_sp = spans(json.loads(a.old_shots.read_text())), spans(json.loads(a.new_shots.read_text()))
    old_total, new_total = old_sp[-1][2], new_sp[-1][2]
    old_bars, new_bars = old_total // 4, new_total // 4

    gen_by = {t["name"]: t for t in gen["tracks"]}
    tracks, carried, moved = [], [], []
    for t in gen["tracks"]:
        o = next((x for x in old["tracks"] if x["name"] == t["name"]), None)
        if o is None:
            tracks.append(t)
            continue
        grid = mfs.HARMONIC_GRID_KEYS if t["name"] in mfs.HARMONIC else mfs.GRID_KEYS
        merged = {k: v for k, v in o.items() if k not in grid}
        merged.update({k: t[k] for k in t if k in grid})
        if "stem" in t:
            merged["stem"] = t["stem"]
        if merged != t:
            carried.append(t["name"])
        tracks.append(merged)
    for o in old["tracks"]:
        if o["name"] in gen_by:
            continue
        t = dict(o)
        spb = 24 / t["quant"]
        if len(t.get("steps", [])) == round(old_total * spb):      # a timeline track, not a loop
            t["steps"] = remap_steps(t["steps"], t["quant"], old_sp, new_sp)
            t["length"] = len(t["steps"])
        if t.get("exit") == old_bars:
            t["exit"] = new_bars
        t["enter"] = min(t.get("enter", 0), max(0, new_bars - 1))
        t["exit"] = min(t.get("exit", new_bars), new_bars)
        moved.append(t["name"])
        tracks.append(t)

    out = dict(gen)
    for k in ("reverb", "master", "modulations"):
        if k in old:
            out[k] = old[k]
    out["tracks"] = tracks
    a.output.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"{a.output}: {old_total} -> {new_total} beats; sound kept on {len(carried)} generated track(s) "
          f"({', '.join(carried)}); {len(moved)} hand track(s) moved to the new grid ({', '.join(moved)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
