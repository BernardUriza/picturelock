#!/usr/bin/env python3
"""Text card PNG (ficha, ID card, sanctions, «sin sentencia») in the receipt-card look, for stills_to_clips.py.

    python3 text_card.py out.png --title "PROYECTOS 9" --line "..." [--line "..."] \
        [--footer "Telediario · 15-abr-2026"] [--format youtube|phone] [--color "#e5484d"] [--scale 1.6]

- youtube: 1920x1080, phone: 1178x2556. Background 0x111111 like receipt_card.py.
- The block (title, lines, footer) is centred at 55 % of the height, lines wrapped to 78 % of the width.
- Title in the accent colour (red by default; use #2fbf71 for a law / green card), lines in white,
  footer in grey. No person's name on a card unless the expediente carries the receipt.
"""
from __future__ import annotations
import argparse
from PIL import Image, ImageDraw, ImageFont

FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FONT_R = "/System/Library/Fonts/Supplemental/Arial.ttf"
SIZES = {"youtube": (1920, 1080), "phone": (1178, 2556)}
BG = (17, 17, 17)


def wrap(draw, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--title", required=True)
    ap.add_argument("--line", action="append", default=[])
    ap.add_argument("--footer", default="")
    ap.add_argument("--format", default="youtube", choices=SIZES)
    ap.add_argument("--color", default="#e5484d")
    ap.add_argument("--cy", type=float, default=0.55, help="vertical centre of the block (fraction of H)")
    ap.add_argument("--scale", type=float, default=1.0,
                    help="type size multiplier (phone: 1.6 reads on a handset; the default 1.0 is ~4 %% of the width)")
    a = ap.parse_args()
    W, H = SIZES[a.format]
    k = (W / 1920 if a.format == "youtube" else W / 1178 * 0.9) * a.scale
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    f_t = ImageFont.truetype(FONT, int(68 * k))
    f_l = ImageFont.truetype(FONT, int(50 * k))
    f_f = ImageFont.truetype(FONT_R, int(36 * k))
    maxw = int(W * (0.86 if a.scale > 1 else 0.78))
    blocks = []  # (text, font, colour, gap_after)
    for t in wrap(d, a.title, f_t, maxw):
        blocks.append((t, f_t, a.color, int(10 * k)))
    blocks[-1] = (*blocks[-1][:3], int(44 * k))
    for ln in a.line:
        ls = wrap(d, ln, f_l, maxw)
        for i, t in enumerate(ls):
            blocks.append((t, f_l, (255, 255, 255), int(8 * k) if i < len(ls) - 1 else int(30 * k)))
    if a.footer:
        blocks[-1] = (*blocks[-1][:3], int(54 * k))
        for t in wrap(d, a.footer, f_f, maxw):
            blocks.append((t, f_f, (160, 160, 160), int(8 * k)))
    total = sum(f.getbbox("Ag")[3] + g for _, f, _, g in blocks)
    y = int(H * a.cy - total / 2)
    for t, f, c, g in blocks:
        w = d.textlength(t, font=f)
        d.text(((W - w) / 2, y), t, font=f, fill=c)
        y += f.getbbox("Ag")[3] + g
    im.save(a.out)
    print(a.out, im.size, len(blocks), "lines")


if __name__ == "__main__":
    main()
