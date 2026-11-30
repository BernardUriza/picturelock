"""Hand the Whisper QA to the recorder as a file: which phrases to re-record, and why.

picturelock and the recorder only talk through files (CLAUDE.md). After ``transcribe``
(or ``transcribe --qa-only``) writes ``<voiceover>/qa-report.md``, this module reads it
and writes ``recorder/src/voiceover/qa/<clip>.json``, which the recorder imports at
build/dev time to show a «Por grabar» tab (the redo phrases) and an «Archivadas» tab
(everything else).

The file::

    {
      "clip": "pa-01",
      "source": "picturelock/voiceover/pa-01/qa-report.md",
      "redo": [{"id": 2, "why": "...", "verdict": "RE-RECORD",
                "expected": "...", "heard": "..."}],
      "archived": "rest"
    }

Not every REVIEW is a redo: «30» for «treinta» is Whisper spelling, not a lost word. So
the redo list is a human/Claude decision (``--redo``); without it, the RE-RECORD rows and
the «REVIEW (lost …)» rows are proposed, to be checked by ear.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_QA_DIR = REPO_ROOT / "recorder" / "src" / "voiceover" / "qa"

_ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*([\d.]+)%\s*\|\s*[\d.]+s\s*\|\s*(.+?)\s*\|\s*$")
_SECTION = re.compile(r"^## Phrase (\d+)\s*$")


def parse_qa_report(text: str) -> dict[int, dict]:
    """qa-report.md -> {id: {"verdict", "similarity", "expected", "heard"}}."""
    rows: dict[int, dict] = {}
    for line in text.splitlines():
        if m := _ROW.match(line):
            rows[int(m[1])] = {"verdict": m[3], "similarity": float(m[2]) / 100,
                               "expected": "", "heard": ""}
    current: int | None = None
    pending: str | None = None
    for line in text.splitlines():
        if m := _SECTION.match(line):
            current, pending = int(m[1]), None
            rows.setdefault(current, {"verdict": "", "similarity": 0.0, "expected": "", "heard": ""})
        elif current is None:
            continue
        elif line.startswith("**Expected:**"):
            pending = "expected"
        elif line.startswith("**Heard:**"):
            pending = "heard"
        elif pending and line.startswith("> "):
            rows[current][pending] = line[2:].strip()
            pending = None
    return rows


def proposed_redo(rows: dict[int, dict]) -> list[int]:
    """The rows Whisper says lost words. A proposal only: spelling-only losses are not redos."""
    return sorted(pid for pid, r in rows.items()
                  if r["verdict"].startswith(("RE-RECORD", "REVIEW (lost")))


def default_why(row: dict) -> str:
    return f"Whisper oyó «{row['heard']}»; el guion dice «{row['expected']}»"


_BUNDLE_KEYS = ("audioFile", "recordedDurationSeconds", "mimeType")


def bundle_from_manifest(manifest: dict | list) -> list[dict]:
    """The voiceover folder's manifest -> the QA file's ``bundle`` (id, audioFile, duration, mime).

    The recorder keeps archived phrases pointing at these files; without the duration,
    mix-audio cannot atempo or freeze-frame them when the new bundle is mixed.
    """
    phrases = manifest.get("phrases", []) if isinstance(manifest, dict) else manifest
    out = []
    for p in phrases if isinstance(phrases, list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("id"), int) or not p.get("audioFile"):
            continue
        out.append({"id": p["id"], **{k: p[k] for k in _BUNDLE_KEYS if p.get(k) is not None}})
    return sorted(out, key=lambda e: e["id"])


def build_qa_file(clip: str, rows: dict[int, dict], redo_ids: list[int],
                  why: dict[int, str] | None = None, source: str | None = None,
                  bundle: list[dict] | None = None) -> dict:
    why = why or {}
    unknown = [pid for pid in redo_ids if pid not in rows]
    if unknown:
        raise ValueError(f"phrase(s) {unknown} are not in the QA report")
    redo = []
    for pid in sorted(set(redo_ids)):
        r = rows[pid]
        redo.append({"id": pid, "why": why.get(pid) or default_why(r), "verdict": r["verdict"],
                     "expected": r["expected"], "heard": r["heard"]})
    out: dict = {"clip": clip}
    if source:
        out["source"] = source
    out["redo"] = redo
    out["archived"] = "rest"
    if bundle:
        out["bundle"] = bundle
    return out


def parse_why(items: list[str]) -> dict[int, str]:
    """["17=falta «Esa es»"] -> {17: "falta «Esa es»"}."""
    out: dict[int, str] = {}
    for item in items:
        pid, sep, reason = item.partition("=")
        if not sep or not pid.strip().isdigit() or not reason.strip():
            raise ValueError(f"--why expects ID=reason, got {item!r}")
        out[int(pid)] = reason.strip()
    return out


def write_qa_file(voiceover_dir: Path, clip: str, redo_ids: list[int] | None,
                  why: dict[int, str] | None = None, out: Path | None = None) -> tuple[Path, dict, bool]:
    """Write the recorder's QA file. Returns (path, payload, changed); unchanged content is not rewritten."""
    report = voiceover_dir / "qa-report.md"
    if not report.is_file():
        raise FileNotFoundError(f"{report} not found: run `picturelock transcribe` first")
    rows = parse_qa_report(report.read_text(encoding="utf-8"))
    ids = proposed_redo(rows) if redo_ids is None else redo_ids
    try:
        source = str(report.resolve().relative_to(REPO_ROOT))
    except ValueError:
        source = str(report)
    manifest = voiceover_dir / "manifest.json"
    bundle = (bundle_from_manifest(json.loads(manifest.read_text(encoding="utf-8")))
              if manifest.is_file() else None)
    payload = build_qa_file(clip, rows, ids, why, source, bundle)
    path = out or DEFAULT_QA_DIR / f"{clip}.json"
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return path, payload, False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path, payload, True
