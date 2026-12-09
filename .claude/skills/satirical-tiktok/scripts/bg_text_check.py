#!/usr/bin/env python3
"""OCR the footage UNDER every card: a card's background carries no letters.

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/bg_text_check.py <id> [--scratch DIR]

Rule `.claude/rules/private/fondo-de-lamina-sin-letras.md` (Bernard, 2026-11-16): under a card (lámina) goes
clean picture. agua-cdmx v2 laid «LA-LISTA · 4-DIC-2023» over an N+ newscast with its lower third,
«VIVO», clock and ticker, and our subtitle on top of all that.

Which shots: every "file" shot with "behind" footage (the receipt cards), plus every shot any
card of cards/<id>.json sits on (stills_to_clips.cards_over_shots, the same windows it uses to move
a picture under a card). Inserts and memes are exempt (a politician keeps the outlet's lower third),
so are "video" shots (our own diagrams).

What is read: the background BEFORE the card and our credit are laid on, rebuilt from the shot list
with the same crop ("crop_top"/"crop_bottom", on the shot for b-roll, inside "behind" for a card),
SAMPLES frames per shot (a quarter and three quarters in). Each frame is OCR'd whole and in its top
and bottom bands, where lower thirds, tickers, bugs and clocks live.

Verdict: FAIL when a frame shows >= 2 distinct words, or one long word read with high confidence.
A shot marked "bg_text_ok": true (the last resort: footage dimmed so far its letters cannot be
read) is reported as WARN, never FAIL. Calibrated 2026-11-16 on the agua-cdmx sources: the N+
«VOZ · Vecina» lower third fails, Fallout 3's HUD (HP/AP/CND) and Milenio's «M» bug pass, so a
logo without words still needs the contact sheet this writes: <scratch>/<id>-backgrounds.jpg.
Exit 1 on any FAIL. verify_render.py calls it.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stills_to_clips import FORMATS, cards_over_shots, source_crop  # noqa: E402

SAMPLES = (0.25, 0.75)  # where in each shot to read: 2 frames keep the check under a minute
BANDS = {"full": None, "top": (0.0, 0.25), "bottom": (0.6, 0.4)}  # (top, height) fractions
LETTERS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")


def card_shots(spec: dict, cards: dict, starts: dict[int, float]) -> list[dict]:
    """The shots whose picture a card covers, minus inserts, memes and our own diagrams."""
    shots = spec["shots"]
    over = cards_over_shots(cards, shots, spec["bpm"], starts) if cards else set()
    out = []
    for s in shots:
        if not (s.get("behind") or s["name"] in over):
            continue
        if ("clip" in s and not s.get("broll")) or s.get("meme") or "video" in s:
            continue
        out.append(s)
    return out


def background(s: dict) -> tuple[Path, float | None, dict]:
    """(source, start seconds or None for a still, the dict that carries its crop) of a shot's picture."""
    if s.get("behind"):
        b = s["behind"]
        return Path(b["src"]).expanduser(), float(b["from"]), b
    if "clip" in s:
        return Path(s["clip"]["src"]).expanduser(), float(s["clip"]["from"]), s
    if "file" in s:
        return Path(s["file"]).expanduser(), None, {}
    index = {}
    for line in Path("gallery/index.jsonl").read_text().splitlines():
        o = json.loads(line)
        index[o["id"]] = o
    return Path("gallery") / index[s["gallery"]]["file"], None, {}


def extract(s: dict, bpm: float, W: int, H: int, out_dir: Path) -> list[Path]:
    src, t0, crop = background(s)
    vf = f"{source_crop(crop)},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    length = s["beats"] * 60 / bpm
    if t0 is not None:  # footage shorter than its shot holds its last frame (tpad): sample within the source
        dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                             capture_output=True, text=True, check=True).stdout.strip()
        if dur:
            length = min(length, max(float(dur) - t0 - 0.2, 0.0))
    frames = []
    for k, at in enumerate(SAMPLES if t0 is not None else (None,)):
        png = out_dir / f"{s['name']}-{k}.png"
        seek = ["-ss", f"{t0 + at * length:.3f}"] if at is not None else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", *seek, "-i", str(src), "-frames:v", "1", "-vf", vf, str(png)],
                       check=True)
        frames.append(png)
    return frames


def words_in(png: Path) -> dict[str, float]:
    """Distinct words tesseract reads with confidence anywhere in the frame or its bands -> best conf."""
    found: dict[str, float] = {}
    for name, band in BANDS.items():
        img = png
        if band:
            img = png.with_name(f"{png.stem}.{name}.png")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png), "-vf",
                            f"crop=iw:ih*{band[1]}:0:ih*{band[0]},format=gray", str(img)], check=True)
        tsv = subprocess.run(["tesseract", str(img), "-", "--psm", "11", "-l", "spa", "tsv"],
                             capture_output=True, text=True).stdout
        for row in tsv.splitlines()[1:]:
            cols = row.split("\t")
            if len(cols) < 12 or not cols[11].strip():
                continue
            conf, token = float(cols[10]), cols[11].strip()
            letters = len(LETTERS.findall(token))
            if letters < 3 or letters / len(token) < 0.75:
                continue
            if conf >= (75 if letters == 3 else 60):
                w = token.lower().strip(".,;:!?¡¿()«»\"'")
                found[w] = max(conf, found.get(w, 0.0))
    return found


def frame_has_text(png: Path) -> tuple[bool, set[str]]:
    """>= 2 distinct words, or one word of >= 6 letters read at >= 85 %."""
    words = words_in(png)
    strong = any(len(LETTERS.findall(w)) >= 6 and c >= 85 for w, c in words.items())
    return len(words) >= 2 or strong, set(words)


def check(vid: str, scratch: Path) -> tuple[list[str], list[str]]:
    spec = json.loads(Path(f"shots/{vid}.json").read_text())
    W, H = FORMATS[spec.get("format", "phone")]
    cards_path = Path(f"cards/{vid}.json")
    cards = json.loads(cards_path.read_text()) if cards_path.exists() else {}
    man = Path(f"voiceover/{vid}-demo/manifest.json")
    starts = {int(p["id"]): float(p["start"]) for p in json.loads(man.read_text())["phrases"]} if man.exists() else {}
    shots = card_shots(spec, cards, starts)
    out_dir = scratch / f"{vid}-bg"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()
    with ThreadPoolExecutor(8) as pool:
        frames = list(pool.map(lambda s: extract(s, spec["bpm"], W, H, out_dir), shots))
        flat = [p for fs in frames for p in fs]
        reads = dict(zip(flat, pool.map(frame_has_text, flat)))
    fails, warns = [], []
    for s, fs in zip(shots, frames):
        hits = [(p.name, sorted(reads[p][1])) for p in fs if reads[p][0]]
        if not hits:
            continue
        msg = f"{s['name']}: text on the background under a card {hits}"
        (warns if s.get("bg_text_ok") else fails).append(msg)
    if flat:
        tiles = flat[:120]
        cols = 8
        args = [a for p in tiles for a in ("-i", str(p))]
        graph = "".join(f"[{i}:v]scale=320:180,drawtext=fontfile=/System/Library/Fonts/Supplemental/Arial.ttf:"
                        f"text='{p.stem}':x=4:y=4:fontsize=14:fontcolor=yellow:box=1:boxcolor=black@0.6[t{i}];"
                        for i, p in enumerate(tiles))
        rows = -(-len(tiles) // cols)
        pad = rows * cols - len(tiles)
        graph += "".join(f"color=black:s=320x180:d=1[p{j}];" for j in range(pad))
        layout = "|".join(f"{(i % cols) * 320}_{(i // cols) * 180}" for i in range(rows * cols))
        graph += "".join(f"[t{i}]" for i in range(len(tiles))) + "".join(f"[p{j}]" for j in range(pad))
        graph += f"xstack=inputs={rows * cols}:layout={layout}"
        sheet = scratch / f"{vid}-backgrounds.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", graph, "-frames:v", "1",
                        str(sheet)], check=True)
        print(f"  {len(shots)} card shots, {len(flat)} background frames; read {sheet}")
    return fails, warns


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("id")
    ap.add_argument("--scratch", type=Path)
    a = ap.parse_args()
    f, w = check(a.id, a.scratch or Path(f"build_{a.id}/qa"))
    for x in w:
        print(f"  WARN {x}")
    for x in f:
        print(f"FAIL {x}")
    print("OK" if not f else f"{len(f)} failure(s)")
    sys.exit(1 if f else 0)
