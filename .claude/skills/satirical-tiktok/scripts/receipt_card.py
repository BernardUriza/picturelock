#!/usr/bin/env python3
"""Document crops -> a "receipt" card PNG for stills_to_clips.py (phone 1178x2556 or YouTube 1920x1080).

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/receipt_card.py <out.png> \
        --panel "LABEL|#2fbf71|crop.png|203-275,290-330" [--panel "LABEL|#e5484d|crop2.png|14-90"] \
        [--format phone|youtube]
    # an existing phone card, re-laid out for 16:9 (when its source crops are gone):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/receipt_card.py <out.png> \
        --relayout <phone-card.png> --format youtube

- youtube: 1920x1080, panels up to 1300 px wide (a 1.2x zoom leaves 1600 visible), shrunk
  until the stack fits between the top band (9.4 %) and 74.5 % of the height, centred at 55 %
  when it can be. 74.5 % is where the burned captions start: the card zooms 1.2x about the
  centre (stills_to_clips), so 0.745 H lands at ~0.795 H, above two caption lines (~0.815 H).
  At 80 % the Saltillo/PPS/Máynez stacks ran under the captions (marcha, 2026-10-21).
- --relayout crops the drawn panels (everything that is not the card's background) out of a
  phone card and centres them, scaled, on the new canvas. No re-crop of the document.

- One panel sits mid-frame; two stack (the green/red diff). Each panel is the crop scaled to
  940 px wide, framed in its colour, with its LABEL above it. 940 + border fits the 982 px a
  1.2x Ken Burns zoom leaves visible (stills_to_clips), so no receipt loses its edges: at
  1080 the zoom ate the "1" of "12 DOCE MESES" (denuncia, 2026-10-07).
- The highlight bands are y ranges in the CROP's pixels (find them with `tesseract <page> stdout
  -l spa tsv`); they become a translucent yellow marker over those lines.
- The panels centre at 52 % of the height: burn-subtitles' cards sit at 30 % (fill layout) and
  the captions at the bottom, so the receipt stays clear of both.
- The crop is the receipt: cut it so no name, address or signature is in it, and look at it.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

FORMATS = {"phone": (1178, 2556, 940, 0.52), "youtube": (1920, 1080, 1300, 0.55)}  # W, H, PW, centre
TOP = 0.094                                          # the top band the cards use
BOTTOM = {"phone": None, "youtube": 0.745}           # lowest edge the stack may reach (captions)


def band(fmt: str, H: int) -> tuple[int, int]:
    """(top, max stack height) in px: what a receipt stack may occupy in this format."""
    bottom = BOTTOM[fmt]
    return round(H * TOP), round(H * (bottom - TOP) if bottom else H * 0.8)


def place(fmt: str, H: int, cy: float, total: int) -> int:
    """Top y of a stack `total` px tall: centred at cy, never above the top band, never below BOTTOM."""
    top = round(H * TOP)
    y = round(H * cy - total / 2)
    if BOTTOM[fmt]:
        y = min(y, round(H * BOTTOM[fmt]) - total)
    return max(top, y)
BORDER = 8
BG = "0x111111"
FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def size(path: str) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                          "stream=width,height", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    return s["width"], s["height"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--panel", action="append", default=[])
    ap.add_argument("--relayout", help="phone card to re-lay out (instead of --panel)")
    ap.add_argument("--format", choices=FORMATS, default="phone")
    a = ap.parse_args()
    W, H, PW, CY = FORMATS[a.format]
    if a.relayout:
        return relayout(a.relayout, a.out, W, H, CY, a.format)
    if not a.panel:
        ap.error("--panel or --relayout")
    panels = []
    for p in a.panel:
        label, color, img, bands = (p.split("|") + [""])[:4]
        w, h = size(img)
        ph = round(h * PW / w)
        panels.append(dict(label=label, color=color.replace("#", "0x"), img=img, w=w, h=h, ph=ph,
                           bands=[tuple(map(int, b.split("-"))) for b in bands.split(",") if b]))
    if len(panels) > 2:
        raise SystemExit("one or two panels")
    gap_label, gap_panels = 80, 110
    def stack() -> int:
        return sum(gap_label + p["ph"] + 2 * BORDER for p in panels) + gap_panels * (len(panels) - 1)
    _, max_h = band(a.format, H)
    while stack() > max_h and PW > 400:  # a landscape frame runs out of height first
        PW -= 20
        for p in panels:
            p["ph"] = round(p["h"] * PW / p["w"])
    total = stack()
    y = place(a.format, H, CY, total)
    inputs, chains, last = [], [], "[0:v]"
    for i, p in enumerate(panels):
        inputs += ["-i", p["img"]]
        hl = "".join(f",drawbox=x=0:y={y0}:w=iw:h={y1 - y0}:color=yellow@0.35:t=fill"
                     for y0, y1 in p["bands"])
        chains.append(f"[{i + 1}:v]format=rgb24{hl},scale={PW}:{p['ph']},"
                      f"pad=iw+{2 * BORDER}:ih+{2 * BORDER}:{BORDER}:{BORDER}:color={p['color']}[p{i}]")
        label = p["label"].replace(":", r"\:").replace("'", "")
        py = y + gap_label
        chains.append(f"{last}drawtext=fontfile='{FONT}':text='{label}':x=(w-tw)/2:y={y}:"
                      f"fontsize=46:fontcolor={p['color']}[t{i}]")
        chains.append(f"[t{i}][p{i}]overlay=x=(W-w)/2:y={py}[o{i}]")
        last = f"[o{i}]"
        y = py + p["ph"] + 2 * BORDER + gap_panels
    graph = ";".join(chains)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={BG}:s={W}x{H}",
                    *inputs, "-filter_complex", graph, "-map", last, "-frames:v", "1", a.out],
                   check=True)
    print(a.out)


def relayout(card: str, out: str, W: int, H: int, cy: float, fmt: str = "youtube") -> None:
    """The panels of an existing card (bbox of every pixel off the background), centred on WxH."""
    off = "'if(lt(abs(val-17)\\,13)\\,0\\,255)'"  # background (0x111111) -> black, ink -> white
    probe = subprocess.run(["ffmpeg", "-v", "info", "-loop", "1", "-i", card, "-frames:v", "3", "-vf",
                            f"format=rgb24,lutrgb=r={off}:g={off}:b={off},format=yuv420p,"
                            "cropdetect=limit=24:round=2:reset=0:skip=0", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
    if "crop=" not in probe:
        raise SystemExit(f"{card}: no panels found")
    cw, ch, cx, cy0 = (int(v) for v in probe.rsplit("crop=", 1)[1].split()[0].split(":"))
    m = 16  # cropdetect trims antialiased edges; keep a margin of background
    iw, ih = size(card)
    cx, cy0 = max(0, cx - m), max(0, cy0 - m)
    cw, ch = min(iw - cx, cw + 2 * m), min(ih - cy0, ch + 2 * m)
    crop = f"{cw}:{ch}:{cx}:{cy0}"
    scale = min(FORMATS[fmt][2] / cw, band(fmt, H)[1] / ch)  # the format's own panel width (phone 940, not 1300)
    sw, sh = round(cw * scale) // 2 * 2, round(ch * scale) // 2 * 2
    y = place(fmt, H, cy, sh)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={BG}:s={W}x{H}",
                    "-i", card, "-filter_complex",
                    f"[1:v]crop={crop},scale={sw}:{sh}:flags=lanczos[p];[0:v][p]overlay=(W-w)/2:{y}",
                    "-frames:v", "1", out], check=True)
    print(out, f"(panels {cw}x{ch} -> {sw}x{sh})")


if __name__ == "__main__":
    main()
