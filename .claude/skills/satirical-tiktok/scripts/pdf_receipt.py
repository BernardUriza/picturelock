#!/usr/bin/env python3
"""Text-layer PDF (an audit, a ruling, an official report) -> line crops for receipt_card.py.

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/pdf_receipt.py <report.pdf> \
        build_<id>/stills/<src-dir> <spec.json>  > bands.tsv

spec.json:
    [{"name": "r-equipos", "first": "<text on the first line>", "last": "<text on the last line>",
      "mark": ["<text of a line to highlight>", ...]}, ...]

For each entry it finds the page whose text layer has `first` and then `last` (same page, in
order), renders it at 200 dpi, crops the full text width from the first to the last line and
prints one TSV row: name, page, crop path, highlight bands (y ranges in the crop's pixels, for
receipt_card.py's "LABEL|colour|crop|bands"). A name it cannot find goes to stderr and the exit
code is 1: a receipt that is not in the document is not a receipt.

Why: the ASF reports (El Zapotillo, 2026-10-09) have a text layer, so pdftotext -bbox gives every
line's box exactly; tesseract (the skill's way for SCANS) is for documents without one. The
vertical margin is 1.5 pt: 5 pt let the neighbouring lines' ascenders and descenders into the
crop, which then read as a cut-off sentence.
Then: python3 -I receipt_card.py build_<id>/stills/c-<name>.png \
          --panel "<SOURCE · DOC>|#e5484d|<crop>|<bands>" --format youtube
and LOOK at every crop (names, addresses, signatures) before it becomes a shot.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from pathlib import Path

DPI = 200
MARGIN_X, MARGIN_Y = 6.0, 1.5  # points


def lines_of(page: str) -> list[tuple[float, float, float, float, str]]:
    """(xMin, yMin, xMax, yMax, text) of every line in one <page> of pdftotext -bbox-layout."""
    out = []
    for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>',
                         page, re.S):
        words = re.findall(r">([^<]*)</word>", m.group(5))
        out.append((float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4)),
                    html.unescape(" ".join(words))))
    return out


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def locate(pages: list[str], first: str, last: str):
    """(page number, selected lines) of the first page holding `first` then `last`, or None."""
    for pno, page in enumerate(pages, 1):
        lines = lines_of(page)
        i = next((k for k, ln in enumerate(lines) if first in norm(ln[4])), None)
        if i is None:
            continue
        j = next((k for k in range(i, len(lines)) if last in norm(lines[k][4])), None)
        if j is not None:
            return pno, lines[i:j + 1]
    return None


def bands(sel, marks: list[str], y0: float, scale: float) -> str:
    return ",".join(f"{round((ln[1] - y0 - 1) * scale)}-{round((ln[3] - y0 + 1) * scale)}"
                    for ln in sel if any(m in norm(ln[4]) for m in marks))


def main(pdf: Path, out: Path, spec: list[dict]) -> int:
    out.mkdir(parents=True, exist_ok=True)
    bbox = subprocess.run(["pdftotext", "-bbox-layout", str(pdf), "-"],
                          capture_output=True, text=True, check=True).stdout
    pages = bbox.split("<page ")[1:]
    scale, missing = DPI / 72, 0
    for r in spec:
        found = locate(pages, r["first"], r["last"])
        if not found:
            print(f"{r['name']}: not found ({r['first']!r} … {r['last']!r})", file=sys.stderr)
            missing += 1
            continue
        pno, sel = found
        x0 = min(ln[0] for ln in sel) - MARGIN_X
        x1 = max(ln[2] for ln in sel) + MARGIN_X
        y0, y1 = sel[0][1] - MARGIN_Y, sel[-1][3] + MARGIN_Y
        png = out / f"{pdf.stem}-page{pno}.png"  # keyed by document: several PDFs share one out dir
        if not png.exists():
            subprocess.run(["pdftoppm", "-r", str(DPI), "-f", str(pno), "-l", str(pno), "-png",
                            "-singlefile", str(pdf), str(png.with_suffix(""))], check=True)
        crop = out / f"{r['name']}.png"
        w, h = round((x1 - x0) * scale), round((y1 - y0) * scale)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png), "-vf",
                        f"crop={w}:{h}:{round(x0 * scale)}:{round(y0 * scale)}", str(crop)], check=True)
        print(f"{r['name']}\t{pno}\t{crop}\t{bands(sel, r.get('mark', []), y0, scale)}")
    return 1 if missing else 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text())))
