#!/usr/bin/env python3
"""Everything the TikTok APP needs, in one iCloud folder: the phone does only what the web can't.

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/phone_kit.py <id> \
        [--sound "LO QUE LE PASÓ A HAWAii"] [--sound-hint "Contains: … · 00:37"] \
        [--verse "que no quiero que hagan contigo lo que le pasó a Hawaii"] [--intro 6.7]

Writes ~/Library/Mobile Documents/com~apple~CloudDocs/PlusvaliaLeaks/<id>/ with
    1-<id>-tiktok.mp4   the render (no song inside — the app adds it)
    2-<id>-cover.jpg    the cover: set it in the app BEFORE posting (Edit cover → photo)
    3-caption.txt       caption + hashtags (≤ 5), to copy-paste in the app
    4-PASOS.txt         the checklist, central step first

Why (Hawái, 2026-10-09): the song from a user sound ("Contains: …") and an image cover can
only be set in the app; after posting, Studio web edits captions but its cover editor only
takes a frame of the video, and the web sound search returns label catalog only. Bernard lost
two hours of app editing because the cover was not on the phone: "tienes que ponerme en el
celular todo lo que solo se puede poner en el celular".
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ICLOUD = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs/PlusvaliaLeaks"
MAX_TAGS = 5  # TikTok app: "Maximum 5 hashtags" (2026-10-08)


def caption_of(desc: Path) -> str:
    body = desc.read_text().split("\n---\n")[1].strip()
    lines = body.split("\n")
    if lines[-1].startswith("#"):
        tags = lines[-1].split()
        if len(tags) > MAX_TAGS:
            raise SystemExit(f"{desc}: {len(tags)} hashtags, the app takes {MAX_TAGS}")
    return body


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--sound", default="")
    ap.add_argument("--sound-hint", default="")
    ap.add_argument("--verse", default="")
    ap.add_argument("--intro", type=float, default=0.0, help="seconds of song-only intro")
    a = ap.parse_args()
    build = Path(f"build_{a.id}")
    video, cover, desc = build / f"{a.id}-tiktok.mp4", build / f"{a.id}-cover.jpg", Path(f"description-{a.id}.md")
    for f in (video, cover, desc):
        if not f.is_file():
            raise SystemExit(f"missing {f}")
    privacy = next((l.split(":", 1)[1].strip() for l in desc.read_text().splitlines()
                    if l.startswith("privacy:")), "Everyone")
    out = ICLOUD / a.id
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(video, out / f"1-{a.id}-tiktok.mp4")
    shutil.copy2(cover, out / f"2-{a.id}-cover.jpg")
    (out / "3-caption.txt").write_text(caption_of(desc) + "\n")
    steps = [f"PASOS — {a.id} (en este orden; NO publicar hasta el paso 6)", ""]
    if a.sound:
        steps += [
            "1. LA CANCIÓN (lo central):",
            f"   + → Upload → 1-{a.id}-tiktok.mp4 → Add sound → busca «{a.sound}».",
            f"   Usa uno de los que dicen «Contains: {a.sound}…»{' (' + a.sound_hint + ')' if a.sound_hint else ''}"
            " — esos sí traen el tramo; el oficial de Bad Bunny solo trae el primer minuto.",
            f"   Tijeras: que «{a.verse}» caiga en los primeros {a.intro:g} s." if a.verse else "   Tijeras: elige el tramo.",
            "   Volume: la canción fuerte en la intro. Si la línea de tiempo deja recortar el sonido,"
            f" córtalo a ~{a.intro + 1.5:g} s para que no tape la voz; si no, bájalo lo justo.",
        ]
    else:
        steps += ["1. (sin canción) + → Upload → " + f"1-{a.id}-tiktok.mp4"]
    steps += [
        "2. Antes: en Files, mantén apretada 2-…-cover.jpg → Save Image (para que la app la vea).",
        "3. PORTADA: Edit cover → ícono de foto → 2-…-cover.jpg. ANTES de publicar: después solo deja"
        " escoger un cuadro.",
        "4. CAPTION: abre 3-caption.txt en Files → copiar todo → pégalo en la descripción.",
        "5. More options → AI-generated content: ON.",
        f"6. Privacidad: {privacy} → Post.",
    ]
    (out / "4-PASOS.txt").write_text("\n".join(steps) + "\n")
    print(out)
    for f in sorted(out.iterdir()):
        print(" ", f.name)


if __name__ == "__main__":
    main()
