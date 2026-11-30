#!/usr/bin/env python3
"""Fit the beat grid to the RECORDED take: rewrite the script's phrase slots and the shot beats.

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/regrid.py script-<id>.js shots/<id>.json \
        voiceover/<id>-demo/manifest.json --shots-per-phrase 1,1,1,2,... [--margin 0.3] [--intro 2] [--outro 4]

Why: the slots are written before the voice exists, and a spelled-out take (numbers in words)
runs ~10 % longer than the digit estimate. El turismo del fracaso came back 242 s of voice for
222 s of slots (2026-10-07); atempo past 1.5x reads as panic and freeze-frames break the grid,
so the grid moves instead: every phrase gets ceil((recorded + margin) / beat) beats, whole
bars overall, and the shots under each phrase stretch proportionally.

--shots-per-phrase lists how many consecutive shots each phrase covers, in order (the sum must be
the shot count). The first phrase's shots also hold the --intro silent beats and the last
phrase's last shot holds the --outro beats plus the bar padding.
Rewrites both files in place (the .js by replacing each phrase's start/end numbers) and prints
the new totals; re-run stills_to_clips, music_from_shots --force, picturelock run, then mix.

Inserts (shots with a "clip", see stills_to_clips.py) and "hold": true shots are NOT counted in --shots-per-phrase: an
insert belongs to no phrase. It keeps its own beats (a quote is as long as it is) and sits in the
gap after the phrase whose shots precede it, so every later slot moves by its length and no
phrase ever covers it (mix-audio refuses one that does). Inserts listed BEFORE the first shot
are a cold open: they play from beat 0 and the first slot starts after them (plus --intro).

--keep-fitting (after a PATCH take, on a bundle that was already regridded): a phrase keeps the
slot it has in the manifest while its new audio still fits; it grows (whole beats) only when it
overflows, and shrinks only when it would leave >= 2 beats of slack. Everything before it stays
put and everything after it moves by the same whole beats, so a patch that fits rewrites
nothing at all (the clips, the music and the cards stay valid: only mix-audio onward re-runs).
"""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path


def write_if_changed(path: Path, text: str) -> None:
    """Re-running regrid on a fitted take must be a no-op: a rewrite with the same bytes still
    bumps the mtime, and verify_render then calls every clip stale (casas v2, 2026-10-08)."""
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


SHRINK_SLACK = 2  # beats of air a kept slot may carry before --keep-fitting gives them back


def fit_slot(current: int, needed: int) -> int:
    """--keep-fitting: the slot a phrase gets, in beats, given the one it has."""
    if current <= 0 or needed > current or current - needed >= SHRINK_SLACK:
        return needed
    return current


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("shots")
    ap.add_argument("manifest")
    ap.add_argument("--shots-per-phrase", required=True)
    # 0.3 s glued the phrases: the next one stepped on the last and the narrator sounded cut off
    # (Bernard on Casas v2, 2026-10-08). A chapter change gets a longer breath.
    ap.add_argument("--margin", type=float, default=0.7, help="seconds of air after each phrase")
    ap.add_argument("--chapter-margin", type=float, default=1.2,
                    help="seconds of air after a phrase whose NEXT phrase opens on an \"accent\" shot")
    ap.add_argument("--intro", type=int, default=2, help="silent beats before the first phrase")
    ap.add_argument("--outro", type=int, default=4, help="voiceless beats after the last phrase")
    ap.add_argument("--keep-fitting", action="store_true",
                    help="keep each phrase's current slot while its audio fits (patch takes)")
    a = ap.parse_args()

    shots_doc = json.loads(Path(a.shots).read_text())
    beat = 60 / shots_doc["bpm"]
    # Play order is the script's array order, not the ids: a revision adds phrases with new ids in
    # the middle so the recorded ones keep theirs (agua-mananera r3, 2026-10-30: ids 35-47 between
    # 2 and 30, sorted by id the remate landed before them and every shot went to the wrong phrase).
    order = {int(i): k for k, i in enumerate(re.findall(r"\{\s*id:\s*(\d+)\s*,\s*start:", Path(a.script).read_text()))}
    by_play = lambda ps: sorted(ps, key=lambda p: order.get(int(p["id"]), len(order) + int(p["id"])))
    phrases = by_play(json.loads(Path(a.manifest).read_text())["phrases"])
    per = [int(x) for x in a.shots_per_phrase.split(",")]
    all_shots = shots_doc["shots"]
    # A b-roll clip ("broll": true, stills_to_clips.py) is a shot under its phrase, not an insert.
    # A shot with "hold": true (a silent diagram, a title beat) behaves like an insert for the grid:
    # it keeps its own beats, belongs to no phrase and sits in the gap after the phrase whose shots
    # precede it (sanmiguel-2-short, 2026-10-29: stretched under phrase 40, the 4-beat versus
    # diagram got 2 beats and the cat's line ran over its count-up).
    is_insert = lambda s: ("clip" in s and not s.get("broll")) or bool(s.get("hold"))
    shots = [s for s in all_shots if not is_insert(s)]
    if len(per) != len(phrases) or sum(per) != len(shots):
        raise SystemExit(f"--shots-per-phrase: {len(per)} entries / {sum(per)} shots, "
                         f"need {len(phrases)} phrases / {len(shots)} shots (inserts not counted)")

    # Insert beats in the gap after each phrase: walk the full list, counting regular shots.
    # An insert BEFORE the first phrase's shots is a cold open (marcha, 2026-10-21: the megaphone at
    # beat 0): it plays first, at its own length, and every slot starts after it (+ --intro).
    after, cold = [0] * len(per), 0
    seen, group_end = 0, [sum(per[:i + 1]) for i in range(len(per))]
    for sh in all_shots:
        if not is_insert(sh):
            seen += 1
            continue
        if seen == 0:
            cold += sh["beats"]
            continue
        after[next(i for i, e in enumerate(group_end) if seen <= e)] += sh["beats"]
        if seen not in group_end:
            raise SystemExit(f"insert {sh['name']} splits a phrase's shots: move it after "
                             f"the phrase's last shot")

    first_shot = [sum(per[:i]) for i in range(len(per))]
    opens_chapter = [bool(shots[k].get("accent")) for k in first_shot]
    air = [a.chapter_margin if i + 1 < len(phrases) and opens_chapter[i + 1] else a.margin
           for i in range(len(phrases))]
    need = [math.ceil((p["recordedDurationSeconds"] + m) / beat) for p, m in zip(phrases, air)]
    if a.keep_fitting:
        need = [fit_slot(round((p["end"] - p["start"]) / beat), n) for p, n in zip(phrases, need)]
    total = cold + a.intro + sum(need) + sum(after) + a.outro
    pad = (-total) % 4
    total += pad
    bars = total // 4

    # Phrase slots.
    t = cold + a.intro
    slots = []
    for n, gap in zip(need, after):
        slots.append((t, t + n))
        t += n + gap

    # Shots: stretch each phrase's shots proportionally to the new budget.
    k = 0
    for i, (n_shots, n_beats) in enumerate(zip(per, need)):
        group = shots[k:k + n_shots]
        budget = n_beats + (a.intro if i == 0 else 0) + (a.outro + pad if i == len(per) - 1 else 0)
        if i == 0 and a.intro:
            # Shots that ARE the intro (they sum to exactly --intro) keep it: the cut to the first
            # voiced shot is where the voice starts. Stretched with it, Hawái's 8-beat song intro
            # would have drifted off the voice's entry (2026-10-08).
            acc, lead = 0, 0
            while lead < len(group) - 1 and acc < a.intro:
                acc += group[lead]["beats"]; lead += 1
            if acc == a.intro:
                group, budget = group[lead:], budget - a.intro
        # A diagram ("video") is a fixed-length animation: it keeps its beats and the phrase's other
        # shots absorb the change (tlajomulco-short, 2026-10-30: the 9-beat bars diagram got 8 and
        # stills_to_clips refused to cut it mid-animation).
        fixed = [s for s in group if "video" in s]
        free = [s for s in group if "video" not in s]
        room = budget - sum(s["beats"] for s in fixed)
        if fixed and free and room >= 2 * len(free):
            group, budget = free, room
        old = sum(s["beats"] for s in group)
        new = [max(2, round(s["beats"] * budget / old)) for s in group]
        new[-1] += budget - sum(new)
        for s, b in zip(group, new):
            s["beats"] = b
        k += n_shots
    assert sum(s["beats"] for s in all_shots) == total, (sum(s["beats"] for s in all_shots), total)
    write_if_changed(Path(a.shots), json.dumps(shots_doc, indent=1, ensure_ascii=False) + "\n")

    # Script: replace start/end per phrase id (keeps everything else byte-identical).
    js = Path(a.script).read_text()
    for p, (s, e) in zip(phrases, slots):
        pat = re.compile(r"(\{\s*id:\s*%d\s*,\s*start:\s*)([0-9.]+)(\s*,\s*end:\s*)([0-9.]+)" % int(p["id"]))
        js, n = pat.subn(lambda m: f"{m.group(1)}{s * beat:.3f}{m.group(3)}{e * beat:.3f}", js, count=1)
        if n != 1:
            raise SystemExit(f"phrase id {p['id']} not found in {a.script}")
    js = re.sub(r"videoDuration:\s*[0-9.]+", f"videoDuration: {total * beat:.3f}", js, count=1)
    write_if_changed(Path(a.script), js)

    # Manifest: mix-audio reads the slots from HERE, not from the script. Left at the split-take
    # slots, every phrase that grew got a freeze-frame and the picture fell behind the voice
    # (casas v2, 2026-10-08: 7848 frames for 7800, receipts under the next phrase's captions).
    man_doc = json.loads(Path(a.manifest).read_text())
    man_doc["phrases"] = by_play(man_doc["phrases"])
    for p, (s, e) in zip(man_doc["phrases"], slots):
        p["start"], p["end"] = round(s * beat, 3), round(e * beat, 3)
    if "videoDuration" in man_doc:
        man_doc["videoDuration"] = round(total * beat, 3)
    write_if_changed(Path(a.manifest), json.dumps(man_doc, indent=2, ensure_ascii=False) + "\n")

    print(f"{total} beats = {bars} bars = {total * beat:.3f} s (voice {sum(need)} beats, "
          f"inserts {sum(after) + cold}, pad {pad}); "
          f"frames at 30 fps: {total * 30 * 60 // shots_doc['bpm']}")
    for p, (s, e), n in zip(phrases, slots, need):
        print(f"  {int(p['id']):2}  {s:3}-{e:3}  {n:2} beats  rec {p['recordedDurationSeconds']:.2f}s")


if __name__ == "__main__":
    main()
