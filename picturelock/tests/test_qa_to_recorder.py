"""qa-report.md -> the recorder's QA file (recorder/src/voiceover/qa/<clip>.json)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from picturelock.qa_to_recorder import (
    build_qa_file,
    parse_qa_report,
    parse_why,
    proposed_redo,
    write_qa_file,
)

REPORT = """# Voiceover QA Report

| Phrase | Similarity | Duration | Verdict |
|---|---|---|---|
| 01 | 87.50% | 6.4s | REVIEW (lost: «treinta videos») |
| 02 | 61.54% | 2.2s | RE-RECORD |
| 04 | 100.00% | 6.2s | PASS |
| 17 | 94.74% | 5.8s | REVIEW (lost: «esa es») |

## Phrase 02

**Similarity:** 61.54% · **Duration:** 2.20s

**Expected:**
> Este repo nació el veintiséis de mayo.

**Heard:**
> Tepo nació el 26 de mayo.

## Phrase 17

**Expected:**
> Esa es la prueba de que una regla sirve.

**Heard:**
> La prueba de que una regla sirve.
"""


def test_parse_reads_verdicts_and_texts() -> None:
    rows = parse_qa_report(REPORT)
    assert sorted(rows) == [1, 2, 4, 17]
    assert rows[2]["verdict"] == "RE-RECORD"
    assert rows[2]["heard"] == "Tepo nació el 26 de mayo."
    assert rows[2]["expected"] == "Este repo nació el veintiséis de mayo."
    assert rows[4]["similarity"] == 1.0


def test_proposal_is_rerecord_plus_lost_words() -> None:
    assert proposed_redo(parse_qa_report(REPORT)) == [1, 2, 17]


def test_manual_redo_wins_and_rest_is_archived() -> None:
    rows = parse_qa_report(REPORT)
    out = build_qa_file("pa-01", rows, [17, 2], parse_why(["17=falta «Esa es» al inicio"]))
    assert [r["id"] for r in out["redo"]] == [2, 17]
    assert out["redo"][1]["why"] == "falta «Esa es» al inicio"
    assert "Tepo nació" in out["redo"][0]["why"]
    assert out["archived"] == "rest"


def test_unknown_phrase_and_bad_why_are_rejected() -> None:
    with pytest.raises(ValueError):
        build_qa_file("x", parse_qa_report(REPORT), [99])
    with pytest.raises(ValueError):
        parse_why(["no-equals"])


def test_write_is_idempotent(tmp_path: Path) -> None:
    (tmp_path / "qa-report.md").write_text(REPORT, encoding="utf-8")
    out = tmp_path / "qa" / "pa-01.json"
    path, payload, changed = write_qa_file(tmp_path, "pa-01", [2], out=out)
    assert changed and json.loads(path.read_text(encoding="utf-8")) == payload
    _, _, changed_again = write_qa_file(tmp_path, "pa-01", [2], out=out)
    assert not changed_again
    assert "bundle" not in payload  # no manifest.json in the folder


def test_archived_phrases_keep_their_durations(tmp_path: Path) -> None:
    """The recorder's new bundle must carry the archived phrases' real durations, or mix-audio
    skips atempo/freeze for them (they came out as «unknown duration»)."""
    (tmp_path / "qa-report.md").write_text(REPORT, encoding="utf-8")
    (tmp_path / "manifest.json").write_text(json.dumps({"clip": "pa-01", "phrases": [
        {"id": 4, "audioFile": "phrase-04.mp3", "recordedDurationSeconds": 6.2, "mimeType": "audio/mpeg",
         "text": "x"},
        {"id": 1, "audioFile": "phrase-01.mp3", "recordedDurationSeconds": 6.4},
        {"id": 9, "text": "no audio yet"},
    ]}), encoding="utf-8")
    _, payload, _ = write_qa_file(tmp_path, "pa-01", [2], out=tmp_path / "qa.json")
    assert payload["bundle"] == [
        {"id": 1, "audioFile": "phrase-01.mp3", "recordedDurationSeconds": 6.4},
        {"id": 4, "audioFile": "phrase-04.mp3", "recordedDurationSeconds": 6.2, "mimeType": "audio/mpeg"},
    ]
