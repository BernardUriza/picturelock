#!/usr/bin/env python3
"""Guard: measure the internal disk before heavy work, and say it at session start.

On 2026-11-04 the internal disk filled up mid-session, with renders and a 2.9 GB download,
and Claude Code lost every command, because each one writes a temp file there first.
Bernard: «no puedes pinche revisar el puto volumen antes de trabajar».

PreToolUse (Bash): blocks (exit 2) a download, render or voice take when `/` has less than
MIN_FREE_GIB free. SessionStart: prints the free space, and the way out if it is low.
It fails open: a bug here must never be what stops the session.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shell import pieces  # noqa: E402

MIN_FREE_GIB = 20
# Bernard, 2026-12-04 («esta el volumen conectado!», then OK to render to Archivo): a heavy command whose
# output goes to the external Archivo disk needs only a floor on the internal one, where temp files and the
# shell still live. Respaldo is Time Machine and never counts.
EXTERNAL_FLOOR_GIB = 12
EXTERNAL = re.compile(r"/Volumes/Archivo\b")
ARCHIVE = "/Volumes/Archivo/videopipe-archivo"
RECIPE = (
    f"Mueve lo ya público a {ARCHIVE} (build_<id>, recordings_<id>, $VIDEOPIPE_PRIVATE/<id>): "
    "copia con rsync, compara por SHA-256 y solo entonces borra lo local. Regla: .claude/rules/private/disco.md. "
    "No se lo pidas a Bernard."
)

# Commands that write gigabytes to the internal disk. Quoted text is stripped first, so a
# commit message or a grep pattern that merely names one does not count.
HEAVY = re.compile(
    r"""(?x)
    \b(?:yt-dlp|ffmpeg|arbor_take\.sh|stills_to_clips\.py|render_target\.py|music_from_shots\.py)\b
    | \bpicturelock\s+(?:run|concat|mix-audio|loudnorm|burn-subtitles|assemble|diagram|mascot|split-take|thumbnail)\b
    | \bgallery\s+(?:fetch-commons|add-commons)\b
    | \bcli\.py\s+(?:sculpture|cue)\b
    | \b(?:bash|sh|zsh)\s+[^|;&]*-render\.sh\b
    """
)
# A video's working folders (build_<id>, recordings_<id>) are often symlinks into Archivo (garrafones,
# 6-dic-2026, fix OK'd by Bernard): the command never spells /Volumes/Archivo, but everything it writes lands there.
VIDEO_ID = re.compile(
    r"(?:\b(?:shots/|build_|recordings_)|render_target\.py\s+)(?P<id>[a-z0-9][a-z0-9-]*?)(?:\.json|/|\s|$|\b)"
)
CD = re.compile(r"(?:^|&&|;)\s*cd\s+(?P<dir>[^\s;&|]+)")


def _writes_to_archive(command: str, cwd: Path | None) -> bool:
    """True when every video the command names keeps its existing build_/recordings_ folders in Archivo."""
    base = cwd
    for m in CD.finditer(command):
        d = Path(m.group("dir").replace("~", str(Path.home()), 1))
        base = d if d.is_absolute() else (base / d if base else None)
    ids = {m.group("id") for m in VIDEO_ID.finditer(command)}
    if not ids or base is None:
        return False
    folders = [base / f"{kind}_{vid}" for vid in ids for kind in ("build", "recordings")]
    present = [f for f in folders if f.exists()]
    return bool(present) and all(EXTERNAL.match(str(f.resolve())) for f in present)


QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")


# The image gallery keeps its files in Archivo behind a symlink (gallery/images, since 2026-11-30), so
# `gallery fetch-commons` never spells /Volumes/Archivo either (Bernard, 2026-12-17, OK to count it).
GALLERY = re.compile(r"\bgallery\s+(?:fetch-commons|add-commons)\b")


def _gallery_in_archive(command: str, cwd: Path | None) -> bool:
    """True when the command's only heavy work is a gallery fetch and gallery/images already lives in Archivo."""
    base = cwd
    for m in CD.finditer(command):
        d = Path(m.group("dir").replace("~", str(Path.home()), 1))
        base = d if d.is_absolute() else (base / d if base else None)
    bare = QUOTED.sub(" ", command)
    if base is None or not GALLERY.search(bare) or HEAVY.search(GALLERY.sub(" ", bare)):
        return False
    images = base / "gallery" / "images"
    return images.exists() and bool(EXTERNAL.match(str(images.resolve())))


def free_gib() -> float:
    return shutil.disk_usage("/").free / 2**30


def is_heavy(command: str, cwd: Path | None = None) -> bool:
    """True when the command, a `bash -c` body or a script it runs writes gigabytes (see _shell.py)."""
    return any(HEAVY.search(QUOTED.sub(" ", text)) for text in pieces(command, cwd))


def main() -> int:
    event = json.load(sys.stdin)
    free = free_gib()
    if event.get("hook_event_name") == "SessionStart":
        print(f"Disco interno: {free:.1f} GiB libres (mínimo para trabajar: {MIN_FREE_GIB}).")
        if free < MIN_FREE_GIB:
            print(f"POR DEBAJO DEL MÍNIMO. Libera antes de cualquier otra cosa. {RECIPE}")
        return 0
    if event.get("tool_name") != "Bash" or free >= MIN_FREE_GIB:
        return 0
    cwd = Path(event["cwd"]) if isinstance(event.get("cwd"), str) else None
    command = event.get("tool_input", {}).get("command", "")
    if free >= EXTERNAL_FLOOR_GIB and (
        EXTERNAL.search(command) or _writes_to_archive(command, cwd) or _gallery_in_archive(command, cwd)
    ):
        return 0
    if is_heavy(command, cwd):
        print(
            f"BLOQUEADO: el disco interno tiene {free:.1f} GiB libres y este comando descarga o "
            f"renderiza (mínimo {MIN_FREE_GIB} GiB). Lleno, Claude pierde todos sus comandos. {RECIPE}",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # fail open, on purpose: see the docstring
        print(f"disco-antes-de-trabajar: {error}", file=sys.stderr)
        sys.exit(0)
