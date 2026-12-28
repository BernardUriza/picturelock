#!/usr/bin/env python3
"""Burn captions + cards for ONE platform target, from the video's spec (not from shell history).

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/render_target.py <id> <target>
    # target: tiktok | reel | youtube  ->  build_<id>/<id>-<target>.mp4

cards/<id>.json carries the overlays, so a re-render is reproducible and a reel can open on a
different hook without touching the cut (not in shots/<id>.json: the clips depend on that file,
and an overlay edit must not make them look stale):
    {"id": "<id>",
     "hook":  {"tiktok": "TEXT@0+1.6", "reel": "TEXT@0+3"},   # the opening card, per target
     "cards": ["TEXT@START+SECONDS", ...]}                    # shared by every target
A target without its own hook uses the tiktok one. The hook must start before 3 s (the scroll
is decided there); verify_render checks it in the burned .ass.

A card may be anchored to a PHRASE instead of a second: "TEXT@p7+3" starts at phrase 7's slot,
"TEXT@p7+0.4+3" 0.4 s after it ("@p7-0.5+3" before it), resolved from the bundle's manifest
(voiceover/<id>-demo/manifest.json, the slots regrid fitted). Absolute cards had to be re-timed
by hand after every regrid; an anchored card follows its phrase.
A card may also be anchored to a SHOT by its number prefix: "«QUOTE»@s09+2.5" starts with shot
09 (shots/<id>.json, cumulative beats), and "+shot" as the duration lasts the shot minus 0.3 s.
That is how an insert's quote is captioned: Zapotillo's were first written as phrase offsets
with hand beat arithmetic ("@p8-17.50+8.33"), which a regrid would have silently shifted.

Input is build_<id>/<id>-mastered.mp4 + build_<id>/<id>-narrated.srt (mix-audio, loudnorm).
The reel target applies Meta's Reels spec (picturelock burn-subtitles --target reel); youtube is
1920x1080 with YouTube's recommended upload encode.

The cat: when cards/<id>.json has "mascot": {"phrases": [[0, 1], [5, 6], ...]}, the mastered
video first goes through `picturelock mascot` (build_<id>/<id>-mascot.mp4, cached) and the
captions are burned on that, so the cat sits under the cards and the captions. The budgie takes
its place with "mascot": {"character": "parraleak", "phrases": [...]}: `picturelock mascot` reads
the whole block from --cards, so there is nothing to pass on here.

An intro song: "intro_song": {"file", "from", "to", "gain_db", "fade_out_at", "bed_in": [a, b]}
mixes that span of a (private, never committed) audio file at the start, fading out from
fade_out_at, while the mastered track (bed + voice) is silent until a and back at full by b.
Writes build_<id>/<id>-song.mp4 (video copied), which then feeds the cat.

A cover (Shorts, 2026-10-20): "cover": {"title", "stat", "stat_caption", "kicker", "look",
"background" | "at", "seconds", "text_bottom", "keep_hook"} renders build_<id>/<id>-<target>-cover.jpg
with `picturelock cover` (cached) at the target's canvas and lays it over the first "seconds"
(default 1.2) of the render, on top of everything; the timeline does not move. The cover IS the
hook: the hook card is dropped, unless "keep_hook" (then it starts when the cover ends).
The same cover is also rendered as build_<id>/<id>-<target>-thumb.jpg, the image to upload as the
Short's thumbnail (Studio -> Detalles -> Miniatura -> Subir archivo): YouTube does NOT use the first
frame (2026-10-26, every Short on the grid showed a mid-video frame). The channel's Shorts grid shows
a centred 2:3 crop of it (15.4 % lost top and bottom on 1178x2556), so the thumb moves the type
column down by the same amount it would lose; same canvas as the video, so nothing else is cropped.
"burn": false (2026-11-24) keeps the thumbnail but does not lay the cover over the video: a Short that
opens on a politician's face and quote (a cold-open insert, captioned by its own "@s00+shot" card) must
show that face in the first second. The Shorts that held the feed opened that way (64-83 % stayed);
the ones that opened on a topic kept under half.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

# Where the voice bundles live. picturelock/voiceover is a symlink to the external disk; a video recorded
# while that disk is away keeps its bundle elsewhere and points here (2026-12-28, bahia-banderas).
VOICEOVER = os.environ.get("PICTURELOCK_VOICEOVER", "voiceover")

HOOK_DEADLINE = 3.0
ANCHOR = re.compile(r"^(?P<text>.*)@(?P<kind>[ps])(?P<id>\d+)(?P<offset>[+-]\d+(?:\.\d+)?)?"
                    r"\+(?P<dur>\d+(?:\.\d+)?|shot)$", re.S)
SHOT_TAIL = 0.3  # a "+shot" card clears this long before the cut
COVER_SECONDS = 1.2
COVER_TEXT = ("title", "stat", "stat_caption", "kicker", "look", "text_top", "text_bottom")
TEXT_TOP, TEXT_BOTTOM = 0.11, 0.64  # picturelock cover's defaults
GRID_TOP = 0.165  # a centred 2:3 window of a 1178x2556 frame starts at 15.4 % of its height


def cover_command(cover: dict, target: str, out: Path) -> list[str]:
    """`picturelock cover` for cards' "cover" block: the art ("background") or a frame ("at")."""
    cmd = ["uv", "run", "picturelock", "cover", "--target", target, "-o", str(out)]
    for key in COVER_TEXT:
        if cover.get(key) not in (None, ""):
            cmd += [f"--{key.replace('_', '-')}", str(cover[key])]
    if cover.get("background"):
        cmd += ["--background", cover["background"]]
    else:
        cmd += ["--video", cover["video"], "--at", str(cover.get("at", 3.0))]
    return cmd


def thumb_cover(cover: dict) -> dict:
    """The cover with its type column moved into the grid's centred 2:3 window."""
    top = float(cover.get("text_top", TEXT_TOP))
    shift = max(0.0, GRID_TOP - top)
    return {**cover, "text_top": top + shift,
            "text_bottom": float(cover.get("text_bottom", TEXT_BOTTOM)) + shift}


def place_hook(hook: str, cover: dict | None) -> str | None:
    """With a cover the hook card is dropped (the cover carries the accusation), unless
    "keep_hook": then it starts when the cover ends, keeping its end. A cover with "burn": false is
    only the thumbnail: nothing covers the opening, so the hook (the cold open's quote) stays as is."""
    if not cover or not cover.get("burn", True):
        return hook
    if not cover.get("keep_hook"):
        return None
    seconds = float(cover.get("seconds", COVER_SECONDS))
    text, _, when = hook.rpartition("@")
    start, _, dur = when.partition("+")
    end = float(start) + float(dur or 2.0)
    if end - seconds < 0.8:
        raise SystemExit(f"keep_hook: the hook ends at {end} s, too close to the cover's {seconds} s")
    return f"{text}@{seconds:.3f}+{end - seconds:.3f}"


def resolve_card(card: str, starts: dict[int, float],
                 shots: dict[int, tuple[float, float]] | None = None) -> str:
    """"TEXT@p<id>[+-offset]+SECONDS" (a phrase) or "TEXT@s<NN>[+-offset]+SECONDS|shot" (a shot)
    -> "TEXT@<start>+SECONDS"; any other card as given."""
    m = ANCHOR.match(card)
    if not m:
        return card
    n = int(m["id"])
    if m["kind"] == "p":
        if n not in starts:
            raise SystemExit(f"card {card!r}: phrase {n} is not in the voiceover manifest")
        t0, length = starts[n], None
    else:
        if not shots or n not in shots:
            raise SystemExit(f"card {card!r}: shot {n:02d} is not in the shot list")
        t0, length = shots[n]
    if m["dur"] == "shot":
        if length is None:
            raise SystemExit(f"card {card!r}: '+shot' needs a shot anchor (@sNN)")
        dur = f"{max(0.5, length - SHOT_TAIL - float(m['offset'] or 0)):.2f}"
    else:
        dur = m["dur"]
    t = t0 + float(m["offset"] or 0)
    return f"{m['text']}@{max(0.0, t):.3f}+{dur}"


def shot_spans(shots_path: Path) -> dict[int, tuple[float, float]]:
    """{NN: (start s, length s)} keyed by the shot name's number prefix ("09-german-2024")."""
    if not shots_path.exists():
        return {}
    doc = json.loads(shots_path.read_text())
    beat, t, spans = 60 / doc["bpm"], 0.0, {}
    for s in doc["shots"]:
        m = re.match(r"(\d+)-", s["name"])
        if m:
            spans[int(m[1])] = (round(t, 3), round(s["beats"] * beat, 3))
        t += s["beats"] * beat
    return spans


def phrase_starts(manifest: Path) -> dict[int, float]:
    if not manifest.exists():
        return {}
    return {int(p["id"]): float(p["start"]) for p in json.loads(manifest.read_text())["phrases"]}


def main(vid: str, target: str) -> int:
    spec = json.loads(Path(f"cards/{vid}.json").read_text())
    hooks = spec.get("hook") or {}
    hook = hooks.get(target) or hooks.get("tiktok")
    if not hook:
        print(f"cards/{vid}.json has no hook for {target} (nor a tiktok one)")
        return 1
    starts = phrase_starts(Path(f"{VOICEOVER}/{vid}-demo/manifest.json"))
    shots = shot_spans(Path(f"shots/{vid}.json"))
    hook = resolve_card(hook, starts, shots)
    start = float(hook.rpartition("@")[2].partition("+")[0])
    if start >= HOOK_DEADLINE:
        print(f"hook starts at {start} s; it must start before {HOOK_DEADLINE} s")
        return 1
    build = Path(f"build_{vid}")
    video = build / f"{vid}-mastered.mp4"
    song = spec.get("intro_song")
    if song:
        out = build / f"{vid}-song.mp4"
        src = Path(song["file"]).expanduser()
        a, b = song["bed_in"]
        span = song["to"] - song["from"]
        graph = (f"[1:a]atrim={song['from']}:{song['to']},asetpts=PTS-STARTPTS,volume={song['gain_db']}dB,"
                 f"afade=t=out:st={song['fade_out_at']}:d={span - song['fade_out_at']:.3f},"
                 "aformat=sample_rates=48000:channel_layouts=stereo[s];"
                 f"[0:a]volume='if(lt(t,{a}),0,if(lt(t,{b}),(t-{a})/{b - a},1))':eval=frame,"
                 "aformat=sample_rates=48000:channel_layouts=stereo[m];"
                 "[m][s]amix=inputs=2:duration=first:normalize=0[a]")
        mix = ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(src), "-filter_complex", graph,
               "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", str(out)]
        print(" ".join(mix))
        if subprocess.run(mix).returncode:
            return 1
        video = out
    cover = spec.get("cover")
    hook = place_hook(hook, cover)
    cover_arg = []
    if cover:
        if target == "youtube":
            print("a cover is a Shorts (vertical) frame; the youtube target is 16:9")
            return 1
        cover.setdefault("video", str(build / f"{vid}-mastered.mp4"))
        still = build / f"{vid}-{target}-cover.jpg"
        cmd = cover_command(cover, target, still)
        print(" ".join(cmd))
        if subprocess.run(cmd).returncode:
            return 1
        thumb = cover_command(thumb_cover(cover), target, build / f"{vid}-{target}-thumb.jpg")
        print(" ".join(thumb))
        if subprocess.run(thumb).returncode:
            return 1
        if cover.get("burn", True):   # "burn": false = thumbnail only, the video opens on its own frame
            cover_arg = ["--cover", f"{still}@{float(cover.get('seconds', COVER_SECONDS)):.3f}"]
    shot_doc = json.loads(Path(f"shots/{vid}.json").read_text()) if Path(f"shots/{vid}.json").exists() else {}
    watched = any(s_.get("cat") for s_ in shot_doc.get("shots", []))   # a meme the cat watches
    if spec.get("mascot") or watched:
        cat = build / f"{vid}-mascot.mp4"
        mascot = ["uv", "run", "picturelock", "mascot", "--video", str(video),
                  "--voiceover", f"{VOICEOVER}/{vid}-demo", "--cards", f"cards/{vid}.json", "-o", str(cat)]
        if Path(f"shots/{vid}.json").exists():      # the cat stays off "receipt": true shots
            mascot += ["--shots", f"shots/{vid}.json"]
        print(" ".join(mascot))
        if subprocess.run(mascot).returncode:
            return 1
        video = cat
    cmd = ["uv", "run", "picturelock", "burn-subtitles",
           "--video", str(video),
           "-s", str(build / f"{vid}-narrated.srt"),
           "-o", str(build / f"{vid}-{target}.mp4"),
           "--target", target, *cover_arg]
    for card in [*([hook] if hook else []), *(resolve_card(c, starts, shots) for c in spec.get("cards", []))]:
        cmd += ["--card", card]
    print(" ".join(cmd))
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
