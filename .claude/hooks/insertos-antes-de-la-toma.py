#!/usr/bin/env python3
"""PreToolUse guard: no Arbor voice take without verified politician inserts and a diagram.

Every PlusvalíaLeaks video, long or Short, carries clips of the people in the story
saying it with their own voice (skill satirical-tiktok §2b; Bernard 2026-10-18:
"esas son vitales siempre") and at least one animated diagram (skill §2c; Bernard
2026-10-29: "así como cada video lleva clips también haz diagramas"). Blocks (exit 2) a
Bash call to `arbor_take.sh` when corpus/casos/<tema>/sources-<id>.md has no "## Inserts"
section with at least MIN_ROWS table rows, or when picturelock/shots/<id>.json references
no `build_diagrams/` clip. A Short (<id>-short), a chapter or patch take (<id>-c12, <id>-p07), a part (<id>-2)
or a split take (<id>-take-a) may use the long video's sources file and shot list: only those
known suffixes are stripped. A new id is never matched to a shorter, unrelated one (on 2026-12-04
`agua-nuevo-tema` passed on the inserts of sources-agua.md). The take may run inside a script
or a `bash -c` body (_shell.py). The one id that passes without an expediente is `prueba-voz`, a
voice sample that goes into no video.

Also blocks when the sources file has a "## Contraste" block with no line
"**Síntesis de Bernard:** <text>": the two sides are gathered for him, and the call is his
(Bernard 2026-11-04: «me vas a meter más en el loop»). An expediente without the block,
written before that rule, is not affected.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shell import pieces  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SOURCES = REPO / "corpus" / "casos"  # sources-<id>.md, one directory per theme (corpus/README.md)
SHOTS = REPO / "picturelock" / "shots"  # <id>.json, the shot list stills_to_clips.py renders
MIN_ROWS = 3
MIN_DIAGRAMS = 1
# Politician clips are a PlusvalíaLeaks rule; Bernard exempted the A.C. series on 2026-11-30.
NON_SATIRE = re.compile(r"^\*\*Serie:\*\*[ \t]*Ruta de la Niebla A\.C\.", re.M)
TAKE = re.compile(r"arbor_take\.sh\b(?P<args>[^|;&]*)")
# Suffixes that still belong to the video: a Short or Reel, a chapter, a patch, a part, a split take.
SUFFIX = re.compile(r"-(?:(?:short|reel)-?\d*|[cp]\d+|\d+|take(?:-[a-z0-9]+)?|arbor|demo)$")
TAKE_ID = re.compile(r"(?:take-|/)(?P<id>[a-z0-9][a-z0-9-]*?)(?:-arbor\.mp3|\.txt)\b")
# A voice sample is not a video: it has no expediente, no inserts and no shot list. Bernard, 2026-12-28,
# when Read Aloud legacy was a week from its end and the new voices had to be compared: only this exact id.
VOICE_TEST = "prueba-voz"


def _video_id(args: str) -> str | None:
    ids = [m.group("id").removeprefix("take-") for m in TAKE_ID.finditer(args)]
    return ids[-1] if ids else None


def _candidates(vid: str) -> list[str]:
    """The id, then the id with each known suffix stripped, in order: never an arbitrary shorter prefix."""
    out = [vid]
    while (shorter := SUFFIX.sub("", out[-1])) != out[-1] and shorter:
        out.append(shorter)
    return out


def _insert_rows(sources: Path) -> int:
    text = sources.read_text(encoding="utf-8")
    m = re.search(r"^## Inserts\b.*?(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return 0
    rows = [ln for ln in m.group(0).splitlines() if ln.startswith("|")]
    return max(0, len([r for r in rows if not re.fullmatch(r"\|[\s|:-]+\|?", r)]) - 1)


def _contrast_pending(sources: Path) -> bool:
    """True when a "## Contraste" block exists and Bernard has not written his synthesis in it."""
    m = re.search(r"^## Contraste\b.*?(?=^## |\Z)", sources.read_text(encoding="utf-8"), re.M | re.S)
    return bool(m) and not re.search(r"^\*\*Síntesis de Bernard:\*\*[ \t]*\S", m.group(0), re.M)


def _diagram_shots(shots: Path) -> int:
    try:
        data = json.loads(shots.read_text(encoding="utf-8"))
    except ValueError:
        return 0
    items = data.get("shots", []) if isinstance(data, dict) else data
    return sum(1 for s in items if isinstance(s, dict) and "build_diagrams/" in str(s.get("video", "")))


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if event.get("tool_name") != "Bash":
        return
    command = (event.get("tool_input") or {}).get("command", "")
    cwd = Path(event["cwd"]) if isinstance(event.get("cwd"), str) else None
    for text in pieces(command, cwd):
        for m in TAKE.finditer(text):
            if (vid := _video_id(m.group("args"))) and vid != VOICE_TEST:
                check(vid)


def check(vid: str) -> None:
    names = _candidates(vid)
    found = next((p for n in names for p in sorted(SOURCES.rglob(f"sources-{n}.md"))), None)
    rows = _insert_rows(found) if found else 0
    non_satire = bool(found) and bool(NON_SATIRE.search(found.read_text(encoding="utf-8")))
    if rows < MIN_ROWS and not non_satire:
        where = found.name if found else f"sources-{vid}.md (missing)"
        print(
            f"BLOCKED (insertos-antes-de-la-toma): {where} has {rows} verified insert row(s); "
            f"the take needs at least {MIN_ROWS}. Find clips of the people in the story saying it "
            "with their own voice, verify each one (Whisper word stamps + a frame for who speaks) "
            "and list them under '## Inserts' as a table. Skill satirical-tiktok §2b.",
            file=sys.stderr,
        )
        sys.exit(2)
    if _contrast_pending(found):
        print(
            f"BLOCKED (insertos-antes-de-la-toma): {found.name} has a '## Contraste' block without "
            "'**Síntesis de Bernard:** ...'. Show him both sides and write down what he decides; "
            "the synthesis is his, not Claude's. Skill satirical-tiktok, Bernard 2026-11-04.",
            file=sys.stderr,
        )
        sys.exit(2)
    shots = next((p for n in names if (p := SHOTS / f"{n}.json").exists()), None)
    diagrams = _diagram_shots(shots) if shots else 0
    if diagrams < MIN_DIAGRAMS:
        where = shots.name if shots else f"shots/{vid}.json (missing)"
        print(
            f"BLOCKED (insertos-antes-de-la-toma): {where} references {diagrams} animated diagram(s) "
            f"(a shot whose \"video\" is a build_diagrams/ clip); the take needs at least {MIN_DIAGRAMS}. "
            "Write diagrams/<id>-<idea>.json (flow · versus · bars · bandos · presa3d), render it with "
            "`uv run picturelock diagram`, LOOK at the still, and put it in the shot list. "
            "Skill satirical-tiktok §2c; Bernard 2026-10-29.",
            file=sys.stderr,
        )
        sys.exit(2)


if __name__ == "__main__":
    main()
