"""Whisper truncating after a pause must not read as a missing phrase (2026-10-08).

Hawái part 1, phrase 00: an 11.8 s phrase came back as its first sentence only (7 of 29 words)
after a 1.2 s pause, and split-take flagged it REVIEW; the rest transcribed fine on its own.
_transcribe_one now sends the unheard tail again and stitches the words back on the timeline.
"""

from __future__ import annotations

from pathlib import Path

import picturelock.transcribe as tr


def _r(words: list[tuple[str, float, float]], duration: float) -> dict:
    ws = [{"word": w, "start": a, "end": b} for w, a, b in words]
    text = " ".join(w for w, _, _ in words)
    segs = [{"start": ws[0]["start"], "end": ws[-1]["end"], "text": text}] if ws else []
    return {"words": ws, "text": text, "segments": segs, "duration": duration, "language": "es"}


def test_a_truncated_transcript_gets_its_tail_transcribed(monkeypatch, tmp_path: Path) -> None:
    calls: list[tuple[str, str | None]] = []
    cuts: list[float] = []

    def fake_whisper(path: Path, language):
        calls.append((path.name, language))
        if path.name == "phrase-00.mp3":
            return _r([("¿Y", 0.1, 0.3), ("qué", 0.3, 0.5), ("pasó?", 0.5, 1.8)], 11.8)
        return _r([("Bienvenidos", 0.0, 1.0), ("a", 1.0, 1.2), ("recibo.", 8.7, 9.2)], 9.3)

    monkeypatch.setattr(tr, "_whisper", fake_whisper)
    monkeypatch.setattr(tr, "_cut_tail", lambda audio, start, out: cuts.append(start))

    segments, text, duration, words, lang = tr._transcribe_one(tmp_path / "phrase-00.mp3")

    assert cuts == [1.8]
    assert calls[1][1] == "es"  # the tail is read in the language the head was heard in
    assert text == "¿Y qué pasó? Bienvenidos a recibo."
    assert [w["word"] for w in words] == ["¿Y", "qué", "pasó?", "Bienvenidos", "a", "recibo."]
    assert words[3]["start"] == 1.8 and words[-1]["end"] == 11.0  # back on the phrase timeline
    assert duration == 11.8 and lang == "es" and len(segments) == 2


def test_trailing_silence_costs_one_call_and_changes_nothing(monkeypatch, tmp_path: Path) -> None:
    calls: list[str] = []

    def fake_whisper(path: Path, language):
        calls.append(path.name)
        if path.name == "p.mp3":
            return _r([("hola", 0.2, 0.6)], 4.0)
        return _r([], 3.4)

    monkeypatch.setattr(tr, "_whisper", fake_whisper)
    monkeypatch.setattr(tr, "_cut_tail", lambda audio, start, out: None)

    _, text, _, words, _ = tr._transcribe_one(tmp_path / "p.mp3", "es")
    assert text == "hola" and len(words) == 1 and len(calls) == 2


def test_a_fully_heard_phrase_is_one_call(monkeypatch, tmp_path: Path) -> None:
    calls: list[str] = []
    monkeypatch.setattr(tr, "_whisper", lambda p, l: calls.append(p.name) or _r([("hola", 0.2, 3.0)], 3.4))
    monkeypatch.setattr(tr, "_cut_tail", lambda *a: (_ for _ in ()).throw(AssertionError("no tail")))
    tr._transcribe_one(tmp_path / "p.mp3", "es")
    assert calls == ["p.mp3"]
