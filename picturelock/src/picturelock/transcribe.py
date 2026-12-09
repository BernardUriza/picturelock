"""Whisper-based transcription for the per-phrase voiceover bundle.

Reads a voiceover/ directory (manifest.json + one audio file per phrase),
sends each audio file to Whisper through the Susurro Gateway (via escucha's
`transcribir_archivo`, the one place that talks to it), and emits:

  - <voiceover_dir>/<phrase-NN>.transcript.json   per-phrase segments
  - <voiceover_dir>/subtitles.srt                  full clip subtitles
  - <voiceover_dir>/qa-report.md                   diff vs expected text

The QA report is the value-add: it highlights when the recording drifted from
the script (skipped words, added words, paraphrased a line) so you know
which phrase needs a re-record before mixing.
"""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class PhraseTranscript:
    phrase_id: int
    expected_text: str
    audio_path: Path
    duration: float
    segments: list[Segment]
    full_text: str
    similarity: float
    words: list[dict]
    language: str | None = None
    flag: str | None = None  # verdict override for a defect similarity cannot see (split-take edges)


def _load_manifest(voiceover_dir: Path) -> dict:
    manifest_path = voiceover_dir / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError(
            f"manifest.json not found in {voiceover_dir}. "
            f"Unzip the bundle from /voiceover/record here first."
        )
    return json.loads(manifest_path.read_text(encoding="utf-8"))


# This project's own gateway key (claimed 2026-06-19); $SUSURRO_KEY overrides it.
KEY_FILE = Path.home() / ".secrets/susurro-key-picturelock.txt"


def _detect_bundle_language(detections: list[tuple[str | None, float]]) -> str | None:
    """One language for the whole bundle: each phrase votes its detected
    language weighted by its duration; the heaviest wins.

    Per-phrase detection is unreliable on 2-3 s TTS clips (a Spanish phrase
    came back as Portuguese), and a pinned "en" turned Spanish into English
    gibberish — wrong words AND wrong word count, which skews the word-timing
    anchors mix-audio builds subtitles on. Phrases that disagree with the
    winner are re-transcribed with it pinned.
    """
    scores: dict[str, float] = {}
    for language, weight in detections:
        if language:
            scores[language] = scores.get(language, 0.0) + weight
    return max(scores, key=scores.__getitem__) if scores else None


# Whisper sometimes stops after a long pause and returns only the first sentence: Hawái part 1,
# phrase 00 (2026-10-08) heard 7 of 29 words after a 1.2 s pause, while the cut-off 7.3 s of
# speech transcribed perfectly on its own. Audio left unheard past the last word is sent again.
TAIL_GAP_S = 1.5
MAX_TAIL_PASSES = 3


def _whisper(audio_path: Path, language: str | None) -> dict:
    from escucha.archivo import TranscripcionError, transcribir_archivo

    try:
        return transcribir_archivo(audio_path, language, palabras=True, archivo_token=KEY_FILE)
    except TranscripcionError as e:
        raise RuntimeError(f"transcription failed for {audio_path.name}: {e}") from e


def _cut_tail(audio_path: Path, start: float, out: Path) -> None:
    import subprocess

    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(audio_path),
                    "-ac", "1", "-ar", "16000", str(out)], check=True)


def _transcribe_one(
    audio_path: Path, language: str | None = None,
) -> tuple[list[Segment], str, float, list[dict], str | None]:
    import tempfile

    r = _whisper(audio_path, language)
    duration = float(r["duration"])
    segments = [Segment(start=s["start"], end=s["end"], text=s["text"]) for s in r["segments"]]
    words, texts = list(r["words"]), [r["text"].strip()]
    lang = language or r["language"]
    with tempfile.TemporaryDirectory() as tmp:
        for k in range(MAX_TAIL_PASSES):
            heard_to = words[-1]["end"] if words else 0.0
            if not words or duration - heard_to <= TAIL_GAP_S:
                break
            tail = Path(tmp) / f"tail-{k}.wav"
            _cut_tail(audio_path, heard_to, tail)
            t = _whisper(tail, lang)
            if not t["words"]:
                break  # trailing silence, not a truncation
            words += [dict(w, start=w["start"] + heard_to, end=w["end"] + heard_to) for w in t["words"]]
            segments += [Segment(start=s["start"] + heard_to, end=s["end"] + heard_to, text=s["text"])
                         for s in t["segments"]]
            texts.append(t["text"].strip())
    return segments, " ".join(x for x in texts if x), duration, words, r["language"]


def _normalize(text: str) -> list[str]:
    """Tokenize for comparison: lowercase, strip punctuation, split on whitespace."""
    # \w is Unicode-aware: "grúas" stays one token instead of "gr as".
    # Whisper writes "41 por ciento" as "41%": the same words, so "%" reads as them (imss-120,
    # 2026-12-08: three phrases flagged "lost: «por ciento»" that Arbor had said in full).
    text = re.sub(r"(\d)\s*%", r"\1 por ciento ", text)
    cleaned = re.sub(r"[^\w\s']", " ", text.lower())
    return cleaned.split()


def _similarity_ratio(expected: str, actual: str) -> float:
    exp_tokens = _normalize(expected)
    act_tokens = _normalize(actual)
    if not exp_tokens:
        return 1.0 if not act_tokens else 0.0
    matcher = difflib.SequenceMatcher(a=exp_tokens, b=act_tokens, autojunk=False)
    return matcher.ratio()


# A run this long of script words the voice does not say is a lost word, not Whisper spelling one
# word its own way ("un"/"una", accents). IMSS phrase 1 at 1.1×, 2026-10-21: "te atiende el" came
# back as "y a fin del" and the phrase scored 0.851, a PASS, while the take had swallowed the verb.
LOST_RUN_MIN = 2
JOIN_NEAR = 0.85


def _no_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def _near_words(exp: list[str], act: list[str]) -> bool:
    """Word for word the same run, each word spelled almost alike ("qué curioso" heard as
    "que curiosos", multas 2026-11-29): Whisper's spelling, every word was said. A swallowed
    run ("te atiende el" -> "y a fin del") shares no word shapes and stays a loss."""
    return len(exp) == len(act) and all(
        difflib.SequenceMatcher(a=_no_accents(e), b=_no_accents(a), autojunk=False).ratio() >= 0.8
        for e, a in zip(exp, act))


# Number words a script mixes with digits ("mil 92") that Whisper writes as one figure ("1,092").
NUMBER_WORDS = {"mil", "millón", "millon", "millones", "cien", "ciento", "cientos"}


def _number_spelled(exp: list[str], act: list[str]) -> bool:
    """"mil 92" heard as "1,092" (normalized "1 092"): the same number, written as digits."""
    return bool(act) and all(a.isdigit() for a in act) and all(
        e.isdigit() or e in NUMBER_WORDS for e in exp)


def lost_runs(expected: str, actual: str) -> list[str]:
    """The runs of >= LOST_RUN_MIN script words that the transcript drops or replaces.

    A number the transcript spells out ("3,000" → "tres mil") is a replace of digit tokens by
    words: spelling, not a loss. The same number with nothing heard in its place is a loss."""
    exp_tokens, act_tokens = _normalize(expected), _normalize(actual)
    matcher = difflib.SequenceMatcher(a=exp_tokens, b=act_tokens, autojunk=False)
    # Words Whisper joins or splits ("con firma" -> "confirma", vidrios 2026-11-17) carry the same
    # letters: spelling, not a loss.
    # Compared without accents: "por qué" heard as "porque" is the same sound (multas 2026-11-29).
    same_letters = lambda i1, i2, j1, j2: (_no_accents("".join(exp_tokens[i1:i2]))
                                           == _no_accents("".join(act_tokens[j1:j2])))
    # A join that also blurs one sound at the seam ("en Briones" heard as "Embriones": n -> m
    # before b, niebla-short-5 2026-12-03) is still the run said: a join whose letters are
    # >= JOIN_NEAR alike. Only for a join or split (token counts differ) of >= 6 letters.
    def near_join(i1, i2, j1, j2):
        e, a = _no_accents("".join(exp_tokens[i1:i2])), _no_accents("".join(act_tokens[j1:j2]))
        return (i2 - i1 != j2 - j1 and min(len(e), len(a)) >= 6
                and difflib.SequenceMatcher(a=e, b=a, autojunk=False).ratio() >= JOIN_NEAR)
    return [" ".join(exp_tokens[i1:i2]) for op, i1, i2, j1, j2 in matcher.get_opcodes()
            if (op == "delete" or op == "replace" and not all(t.isdigit() for t in exp_tokens[i1:i2])
                and not _number_spelled(exp_tokens[i1:i2], act_tokens[j1:j2])
                and not same_letters(i1, i2, j1, j2) and not near_join(i1, i2, j1, j2)
                and not _near_words(exp_tokens[i1:i2], act_tokens[j1:j2]))
            and i2 - i1 >= LOST_RUN_MIN]


def heard_in_words(lost: list[str], words: list[dict]) -> list[str]:
    """Drop the runs that Whisper's own word-level pass did hear. The segment text and the word
    stamps are two readings of the same audio; when the words carry the run in order, it was said
    and the segment text misspelled it (gobekli-ixtepete 2026-12-09: «del ejido» stamped at
    1.98–2.29 s while the segment text read «de Elegido»)."""
    heard = " " + " ".join(_normalize(" ".join(w.get("word", "") for w in words or []))) + " "
    return [run for run in lost if f" {run} " not in heard]


_SEVERITY = {"PASS": 0, "REVIEW": 1, "RE-RECORD": 2}


def _split_verdict(v: str) -> tuple[str, list[str]]:
    """'REVIEW (a · b)' -> ('REVIEW', ['a', 'b'])."""
    head, _, rest = v.partition(" (")
    return head, [d for d in rest.removesuffix(")").split(" · ") if d] if rest else []


def verdict(t: PhraseTranscript) -> str:
    """What the audio says (similarity, lost runs) is graded first; a split-take flag (a blind
    cut, a patched seam, a clipped edge) joins it but never downgrades it. niebla, 2026-11-16: a
    PATCH_REVIEW flag returned as is hid a phrase at 0.53 similarity, a RE-RECORD, as REVIEW."""
    detail: list[str] = []
    if t.similarity < 0.65:
        head = "RE-RECORD"
        if t.flag:
            detail = [f"heard {t.similarity:.0%} of the script"]
    elif lost := heard_in_words(lost_runs(t.expected_text, t.full_text), t.words):
        head, detail = "REVIEW", ["lost: " + " · ".join(f"«{run}»" for run in lost)]
    else:
        head = "PASS" if t.similarity >= 0.85 else "REVIEW"
    if not t.flag:
        return head + (f" ({' · '.join(detail)})" if detail else "")
    flag_head, flag_detail = _split_verdict(t.flag)
    if _SEVERITY.get(flag_head, 1) > _SEVERITY[head]:
        head = flag_head
    detail += [d for d in flag_detail if d not in detail]
    return head + (f" ({' · '.join(detail)})" if detail else "")


def _format_srt_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    sec, ms = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{sec:02d},{ms:03d}"


def _write_per_phrase_json(
    voiceover_dir: Path,
    phrase_id: int,
    transcript: PhraseTranscript,
) -> Path:
    out = voiceover_dir / f"phrase-{phrase_id:02d}.transcript.json"
    payload = {
        "phraseId": transcript.phrase_id,
        "expectedText": transcript.expected_text,
        "audioFile": transcript.audio_path.name,
        "audioDurationSeconds": round(transcript.duration, 3),
        "language": transcript.language,
        "fullText": transcript.full_text,
        "similarity": round(transcript.similarity, 4),
        "segments": [
            {
                "start": round(s.start, 3),
                "end": round(s.end, 3),
                "text": s.text,
            }
            for s in transcript.segments
        ],
        "words": transcript.words,
        # The split's verdict override (a blind cut, a patched seam): without it a QA report
        # rebuilt from these files after a patch merge would call a RE-RECORD row PASS.
        "flag": transcript.flag,
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out


def _read_per_phrase_json(voiceover_dir: Path, phrase_id: int) -> PhraseTranscript:
    """The inverse of ``_write_per_phrase_json``: rebuild a phrase's QA row from its file."""
    path = voiceover_dir / f"phrase-{phrase_id:02d}.transcript.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    return PhraseTranscript(
        phrase_id=int(d["phraseId"]),
        expected_text=d["expectedText"],
        audio_path=voiceover_dir / d["audioFile"],
        duration=float(d["audioDurationSeconds"]),
        segments=[Segment(s["start"], s["end"], s["text"]) for s in d.get("segments", [])],
        full_text=d.get("fullText", ""),
        similarity=float(d.get("similarity", 0.0)),
        words=d.get("words", []),
        language=d.get("language"),
        flag=d.get("flag"),
    )


def _write_srt(
    voiceover_dir: Path,
    manifest: dict,
    transcripts: dict[int, PhraseTranscript],
) -> Path:
    """Build subtitles.srt for the full clip by offsetting each phrase's
    segments by its manifest start time, then re-numbering across phrases.
    """
    out = voiceover_dir / "subtitles.srt"
    lines: list[str] = []
    counter = 1
    for phrase in manifest.get("phrases", []):
        pid = int(phrase["id"])
        if pid not in transcripts:
            continue
        offset = float(phrase["start"])
        for seg in transcripts[pid].segments:
            start_global = offset + seg.start
            end_global = offset + seg.end
            lines.append(str(counter))
            lines.append(
                f"{_format_srt_timestamp(start_global)} --> "
                f"{_format_srt_timestamp(end_global)}"
            )
            lines.append(seg.text)
            lines.append("")
            counter += 1
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def _diff_words(expected: str, actual: str) -> str:
    """Pretty word-level diff. Returns a multiline string."""
    exp_tokens = _normalize(expected)
    act_tokens = _normalize(actual)
    diff = difflib.ndiff(exp_tokens, act_tokens)
    out: list[str] = []
    for token in diff:
        if token.startswith("  "):
            continue
        if token.startswith("- "):
            out.append(f"  - removed: {token[2:]}")
        elif token.startswith("+ "):
            out.append(f"  + added:   {token[2:]}")
    return "\n".join(out) if out else "  (no word-level differences)"


def _write_qa_report(
    voiceover_dir: Path,
    transcripts: dict[int, PhraseTranscript],
) -> Path:
    out = voiceover_dir / "qa-report.md"
    lines: list[str] = []
    lines.append("# Voiceover QA Report")
    lines.append("")
    lines.append(
        "Compares each phrase's Whisper transcript against the expected "
        "script text. Similarity is a 0.0–1.0 score (1.0 = identical "
        "after lowercasing and stripping punctuation)."
    )
    lines.append("")
    lines.append("| Phrase | Similarity | Duration | Verdict |")
    lines.append("|---|---|---|---|")
    for pid in sorted(transcripts.keys()):
        t = transcripts[pid]
        lines.append(
            f"| {pid:02d} | {t.similarity:.2%} | {t.duration:.1f}s | {verdict(t)} |"
        )
    lines.append("")

    for pid in sorted(transcripts.keys()):
        t = transcripts[pid]
        lines.append(f"## Phrase {pid:02d}")
        lines.append("")
        lines.append(f"**Similarity:** {t.similarity:.2%} · **Duration:** {t.duration:.2f}s")
        lines.append("")
        lines.append("**Expected:**")
        lines.append(f"> {t.expected_text}")
        lines.append("")
        lines.append("**Heard:**")
        lines.append(f"> {t.full_text or '(no speech detected)'}")
        lines.append("")
        lines.append("**Word-level diff:**")
        lines.append("```")
        lines.append(_diff_words(t.expected_text, t.full_text))
        lines.append("```")
        lines.append("")

    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def transcribe_voiceover(
    *,
    voiceover_dir: Path,
    language: str | None = None,
    qa_only: bool = False,
) -> dict[str, Path]:
    """Transcribe every phrase in the bundle and emit JSON + SRT + QA report.

    ``qa_only`` hears the bundle's CURRENT audio (after retempo: the .t110 files) and writes only
    qa-report.md: the per-phrase transcripts keep the take's word times and split-take's flags.
    Returns a dict mapping output type -> path written (plus the transcripts under "phrases").
    """
    manifest = _load_manifest(voiceover_dir)
    phrases = manifest.get("phrases", [])
    if not phrases:
        raise RuntimeError("manifest has no phrases")

    heard: dict[int, tuple] = {}
    for phrase in phrases:
        audio_name = phrase.get("audioFile")
        if audio_name and (voiceover_dir / audio_name).is_file():
            heard[int(phrase["id"])] = _transcribe_one(voiceover_dir / audio_name, language)
    if language is None:
        language = _detect_bundle_language([(h[4], h[2]) for h in heard.values()])
        for phrase in phrases:
            pid = int(phrase["id"])
            if pid in heard and heard[pid][4] != language:
                heard[pid] = _transcribe_one(voiceover_dir / phrase["audioFile"], language)

    transcripts: dict[int, PhraseTranscript] = {}
    written_json: list[Path] = []

    for phrase in phrases:
        pid = int(phrase["id"])
        audio_name = phrase.get("audioFile")
        if not audio_name:
            continue
        if pid not in heard:
            continue
        audio_path = voiceover_dir / audio_name

        segments, full_text, duration, words, _ = heard[pid]
        expected = phrase.get("text", "")
        similarity = _similarity_ratio(expected, full_text)

        t = PhraseTranscript(
            phrase_id=pid,
            expected_text=expected,
            audio_path=audio_path,
            duration=duration,
            segments=segments,
            full_text=full_text,
            similarity=similarity,
            words=words,
            language=language,
        )
        transcripts[pid] = t
        if not qa_only:
            written_json.append(_write_per_phrase_json(voiceover_dir, pid, t))

    srt_path = None if qa_only else _write_srt(voiceover_dir, manifest, transcripts)
    qa_path = _write_qa_report(voiceover_dir, transcripts)

    return {
        "phrases": transcripts,
        "srt": srt_path,
        "qa_report": qa_path,
        "json_count": len(written_json),
        "language": language,
    }
