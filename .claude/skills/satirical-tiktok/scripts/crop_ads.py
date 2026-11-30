#!/usr/bin/env python3
"""Ad screenshots -> clean stills: crop out the phone (status bar, feed, other people's accounts) and blur
private data (agents' faces and phones). Idempotent. Coordinates are in the source screenshot's pixels.

    uv run python ../.claude/skills/satirical-tiktok/scripts/crop_ads.py ads/<id>.json   # from picturelock/

ads/<id>.json: {"src": "<private dir>", "out": "build_<id>/stills",
                "ads": [{"f": "t04-01", "as": "<out name>", "box": [x0,y0,x1,y1],
                         "blur": [[x0,y0,x1,y1]], "scale": 2}]}
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageFilter


def render(ad: dict, src: Path, out: Path) -> Path:
    im = Image.open(src / f"{ad['f']}.jpg").convert("RGB")
    for x0, y0, x1, y1 in ad.get("blur", []):
        w, h = x1 - x0, y1 - y0
        mosaic = im.crop((x0, y0, x1, y1)).resize((max(1, w // 14), max(1, h // 14))).resize((w, h), Image.NEAREST)
        im.paste(mosaic.filter(ImageFilter.GaussianBlur(4)), (x0, y0))
    im = im.crop(tuple(ad["box"]))
    if (k := ad.get("scale")):
        im = im.resize((im.width * k, im.height * k), Image.LANCZOS)
    path = out / f"ad-{ad.get('as', ad['f'])}.png"
    im.save(path)
    return path


def main() -> None:
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    src, out = Path(spec["src"]).expanduser(), Path(spec["out"])
    out.mkdir(parents=True, exist_ok=True)
    for ad in spec["ads"]:
        print(render(ad, src, out))


if __name__ == "__main__":
    main()
