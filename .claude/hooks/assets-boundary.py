#!/usr/bin/env python3
"""PreToolUse guard for videopipe's asset boundaries.

Music, beats and SFX belong to unborn.app (CLAUDE.md -> "Music, beats and
sound effects come from unborn.app"). Blocks (exit 2):
  - adding a beat-tracking / music-analysis library to videopipe code or deps
    (Edit/Write/MultiEdit on code or manifests, or `uv add` / `pip install`);
  - fetching stock music or SFX (curl/wget to Pixabay / Freesound / FMA).

Images go into the private gallery (CLAUDE.md -> "Images: research wide, keep
everything in the gallery"). Blocks (exit 2):
  - curl/wget of an image from Wikimedia's file hosts to anywhere but
    picturelock/gallery/ — use `picturelock gallery fetch-commons|add-commons`,
    which also records licence and author. (Every demo on 2026-10-06 was built
    from downloads into a throwaway scratchpad: the surplus was lost.)

Docs (*.md) and this repo's .claude/ tree may name libraries freely.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LIBS = r"librosa|madmom|aubio|essentia|beat[-_]this|beatnet"
LIB_IN_CODE = re.compile(rf"\b(import|from)\s+({LIBS})\b|[\"'\s]({LIBS})\s*[\"'>=<~\[]", re.I)
INSTALL = re.compile(rf"\b(uv\s+(pip\s+install|add)|pip3?\s+install|poetry\s+add)\b[^|;&]*\b({LIBS})\b", re.I)
STOCK_AUDIO = re.compile(
    r"\b(curl|wget)\b[^|;&]*(freesound\.org|pixabay\.com/(music|sound-effects|audio)|"
    r"cdn\.pixabay\.com/(download/)?audio|freemusicarchive\.org)",
    re.I,
)
IMAGE_HOSTS = re.compile(r"\b(curl|wget)\b[^|;&]*\b(upload|thumb)\.wikimedia\.org", re.I)
CODE_SUFFIXES = {".py", ".js", ".mjs", ".ts", ".jsx", ".tsx", ".toml", ".json", ".txt", ".cfg"}

IMAGE_REASON = (
    "BLOCKED (assets-boundary): images are fetched INTO the private gallery so the "
    "surplus becomes a reusable library — `uv run picturelock gallery fetch-commons "
    "\"<query>\" --limit 20` (or `add-commons \"<File title>\"`), then `gallery search`. "
    "See CLAUDE.md -> 'Images: research wide, keep everything in the gallery'."
)

REASON = (
    "BLOCKED (musica-va-por-unborn): music, beats and SFX for videopipe come from the "
    "unborn.app pipeline (~/Documents/unborn-songmaker: `cli.py sculpture` for music, "
    "`cli.py cue` for SFX). The beat grid is read from the sculpture spec, never "
    "detected; no stock audio. See CLAUDE.md -> 'Music, beats and sound effects come "
    "from unborn.app'."
)


def _block(detail: str) -> None:
    print(f"{REASON}\nDetected: {detail}", file=sys.stderr)
    sys.exit(2)


def _guarded_file(file_path: str) -> bool:
    try:
        rel = Path(file_path).resolve().relative_to(REPO)
    except ValueError:
        return False  # outside videopipe: not this repo's boundary
    if rel.parts and rel.parts[0] == ".claude":
        return False
    return rel.suffix.lower() in CODE_SUFFIXES


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    tool = event.get("tool_name", "")
    data = event.get("tool_input") or {}

    if tool == "Bash":
        cmd = data.get("command", "")
        if m := INSTALL.search(cmd):
            _block(f"install of `{m.group(3)}`")
        if m := STOCK_AUDIO.search(cmd):
            _block(f"stock audio fetch from {m.group(2)}")
        if IMAGE_HOSTS.search(cmd) and "picturelock/gallery/" not in cmd:
            print(f"{IMAGE_REASON}\nDetected: image download outside the gallery", file=sys.stderr)
            sys.exit(2)
        return

    if tool in {"Edit", "Write", "MultiEdit"} and _guarded_file(data.get("file_path", "")):
        texts = [data.get("content", ""), data.get("new_string", "")]
        texts += [e.get("new_string", "") for e in data.get("edits") or []]
        for text in texts:
            if text and (m := LIB_IN_CODE.search(text)):
                _block(f"`{m.group(0).strip()}` in {data['file_path']}")


if __name__ == "__main__":
    main()
