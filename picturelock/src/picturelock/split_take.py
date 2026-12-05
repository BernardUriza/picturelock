"""Split ONE continuous voiceover take into the per-phrase bundle.

Why: a TTS voice reads with far better intonation when it gets the whole
script (or big chunks) at once — sentence-by-sentence synthesis resets the
prosody every line. So record one take, then cut it here into the exact
bundle shape `mix-audio` consumes: phrase-NN.mp3 + phrase-NN.transcript.json
(Whisper word timing, so captions need no second transcription) + manifest.json
+ qa-report.md.

How the cuts are placed (no word is ever split):
  1. Whisper word timestamps for the take.
  2. Each phrase boundary is estimated by WORD COUNT: the words Whisper heard RIGHT are
     anchors (difflib on accent/punctuation-stripped tokens, blocks of >= 2) and the
     estimate between two anchors is interpolated; with no anchors it is proportional
     (script words -> Whisper words). Text is never REQUIRED to match — Whisper mishears
     proper nouns and writes numbers its own way ("3,500" -> "3 500", "mil" -> "000", El
     turismo del fracaso 2026-10-07) — but when it does match, a split or merged token only
     shifts its own phrase, not every boundary after it (the proportional estimate drifted
     6 words on a 535-word take). The inter-word gaps within +-1 word of the estimate
     compete and the one holding the longest silence wins.
  3. The cut goes in the middle of that silence (silencedetect); a phrase's
     internal pauses far from any boundary estimate are never candidates.
  4. Each phrase's EDGES come from the audio, never from Whisper's word times:
     it ends where the boundary silence starts (+ a release pad) and the next
     one starts where that silence ends (- a small pad); the last phrase ends
     at the take's trailing silence (the one reaching the end of the file).
     Whisper puts a word's end too early — trimming on it clipped the fading
     last vowel ("termina-"), and a stop consonant's gap inside the last word
     ("públi|ca", 280 ms) must not be mistaken for the end of speech. A phrase whose last
     word ends in a fricative (s/z/x/ch) ends after the tail MEASURED above 4 kHz, since
     silencedetect can take a soft final /s/ for the pause (keep_fricative_tails).
  5. A boundary with no long silence (the voice ran one sentence into the next) is cut in the
     SHORT pause nearest the Whisper gap (silencedetect at SHORT_SILENCE_MIN): Whisper gave
     "dice" zero length 280 ms late and the old midpoint cut landed inside "Di|ce" (La
     denuncia, 2026-10-07). No pause at all -> cut on the Whisper midpoint and flag the span
     blind; the QA marks it RE-RECORD.
  6. The QA hears the CUT audio (one Whisper pass per phrase), never the take's words
     reassigned by index: that report could not notice a clipped word, and said 100 % PASS
     on the "Dice"-less phrase.

Patch takes (``keep_ids``): changing one phrase after the take no longer costs a whole new
take. Record the changed phrase with one phrase of context on each side (for intonation),
split that short take against THOSE phrases (the count rule needs the exact list that was
read), and keep only the changed ids: they land in the existing bundle as
``phrase-NN.<take>.mp3`` (the old audio stays on disk), keep the bundle's regridded slot,
are gained to their neighbours' loudness when they differ by more than 1 LU, and are REVIEW
in the QA report (a seam between two takes is only judged by ear). Every manifest phrase
records its provenance: the take it came from and the text that was spoken (``spoken``,
numbers spelled the way the take read them, from ``phrases.mjs json``) with its hash.
"""

from __future__ import annotations

import copy
import difflib
import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from picturelock.ffmpeg_runner import ffmpeg_bin, ffprobe_bin, probe_duration, run
from picturelock.loudnorm import measure_loudness
from picturelock.transcribe import (
    PhraseTranscript,
    Segment,
    _read_per_phrase_json,
    _similarity_ratio,
    _transcribe_one,
    _write_per_phrase_json,
    _write_qa_report,
)

SILENCE_DB = -38
SILENCE_MIN = 0.12
SHORT_SILENCE_MIN = 0.04  # a breath between two sentences read in one run
BOUNDARY_SLACK = 1    # words either side of the count estimate
PAD_BEFORE = 0.06
PAD_AFTER = 0.15
WORD_ONSET_SLACK = 0.10  # a pause this soon after Whisper's word start is before the word, not in it
EDGE_TOLERANCE = 0.05  # a silence ending this close to the file end is "trailing"
SENTENCE_PAUSE_LOOKAHEAD = 0.6  # a sentence's own pause starts this soon after a stop inside its last word
SENTENCE_PAUSE_RATIO = 2.0      # ...and is at least this many times longer than that stop
LOUDNESS_TOLERANCE_LU = 1.0  # a patched phrase further than this from its neighbours is gained
PATCH_REVIEW = "REVIEW (patched from {take}: listen to the seams with the phrases around it)"

_SILENCE_RE = re.compile(r"silence_(start|end): ([0-9.]+)")


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Span:
    start: float
    end: float
    first_word: int   # index into the take's words, inclusive
    last_word: int    # exclusive
    blind_start: bool = False  # cut on Whisper times: no pause found at the boundary
    end_pause: tuple[float, float] | None = None  # the silence this phrase's end was placed in


def _norm(token: str) -> str:
    t = unicodedata.normalize("NFD", token.lower())
    return re.sub(r"[^\w]", "", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def text_anchor_map(script_words: list[str], heard_words: list[str]) -> Callable[[int], float] | None:
    """Script word index -> Whisper word index, anchored on the tokens Whisper heard right.

    Matching blocks (>= 2 tokens) are exact; between two blocks the index is interpolated;
    before the first / after the last it follows the global proportion. None when nothing
    matched (a take in the wrong language): the caller falls back to proportional."""
    a = [_norm(w) for w in script_words]
    b = [_norm(w) for w in heard_words]
    blocks = [m for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
              if m.size >= 2]
    if not blocks:
        return None
    points = sorted({(m.a, m.b) for m in blocks} | {(m.a + m.size, m.b + m.size) for m in blocks})
    scale = len(b) / max(1, len(a))

    def estimate(k: int) -> float:
        for m in blocks:
            if m.a <= k <= m.a + m.size:
                return m.b + (k - m.a)
        before = [p for p in points if p[0] < k]
        after = [p for p in points if p[0] > k]
        if before and after:
            (a0, b0), (a1, b1) = before[-1], after[0]
            return b0 + (k - a0) * (b1 - b0) / (a1 - a0)
        if before:
            a0, b0 = before[-1]
            return b0 + (k - a0) * scale
        a1, b1 = after[0]
        return b1 - (a1 - k) * scale

    # A boundary strictly inside a matching block was heard word for word on both sides: the
    # estimate IS the boundary, not a guess to search around.
    estimate.exact = lambda k: any(m.a < k < m.a + m.size for m in blocks)  # type: ignore[attr-defined]
    return estimate


def spoken_hash(spoken: str) -> str:
    """Hash of what the voice SAID (case and punctuation do not change the audio)."""
    norm = " ".join(re.sub(r"[^\w\s]|_", " ", spoken.lower()).split())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


def loudness_gain(new_lufs: float, neighbour_lufs: Sequence[float],
                  tolerance: float = LOUDNESS_TOLERANCE_LU) -> float:
    """dB that bring a patched phrase to its neighbours' loudness (energy mean), or 0.0 when
    it is already within ``tolerance`` LU or there is nothing to compare against. The voice
    bus (compressor + limiter in mix-audio) evens out what is left."""
    usable = [x for x in neighbour_lufs if math.isfinite(x)]
    if not usable or not math.isfinite(new_lufs):
        return 0.0
    target = 10 * math.log10(sum(10 ** (x / 10) for x in usable) / len(usable))
    delta = target - new_lufs
    return round(delta, 2) if abs(delta) > tolerance else 0.0


def merge_manifest(old: dict, patch: Sequence[dict], keep_ids: Collection[int]) -> dict:
    """Pure: the bundle manifest with the ``keep_ids`` entries replaced by ``patch``'s.

    Every other phrase is left exactly as it was. A replaced phrase keeps the bundle's slot
    (start/end: regrid owns those, and the bundle's are the fitted ones); a kept id the bundle
    does not have (a phrase added after the take) is inserted in id order with its script slot
    until regrid fits it."""
    keep = {int(i) for i in keep_ids}
    by_id = {int(p["id"]): p for p in patch}
    if missing := keep - by_id.keys():
        raise ValueError(f"patch has no entry for kept phrase(s) {sorted(missing)}")
    out = copy.deepcopy(old)
    phrases = out["phrases"]
    present = set()
    for i, p in enumerate(phrases):
        pid = int(p["id"])
        if pid in keep:
            new = copy.deepcopy(by_id[pid])
            new["start"], new["end"] = p["start"], p["end"]
            phrases[i] = new
            present.add(pid)
    added = sorted(keep - present)
    for pid in added:
        phrases.append(copy.deepcopy(by_id[pid]))
    if added:
        phrases.sort(key=lambda p: int(p["id"]))
    return out


def _flag_verdicts(qa_report: Path) -> dict[int, str]:
    """Flag-shaped verdicts ("RE-RECORD (...)", "REVIEW (...)") of an existing QA report: the
    per-phrase files of bundles split before 2026-10-09 do not carry their flag."""
    if not qa_report.is_file():
        return {}
    rows = re.findall(r"^\| (\d+) \|[^\n]*\| ((?:RE-RECORD|REVIEW) \([^|]*?) \|$",
                      qa_report.read_text(encoding="utf-8"), re.M)
    return {int(pid): verdict for pid, verdict in rows}


def _neighbour_lufs(manifest: dict, pid: int, keep: set[int], bundle: Path) -> list[float]:
    """Loudness of the nearest un-patched phrase on each side of ``pid``."""
    others = sorted((int(p["id"]), p) for p in manifest["phrases"] if int(p["id"]) not in keep)
    before = [p for i, p in others if i < pid][-1:]
    after = [p for i, p in others if i > pid][:1]
    out = []
    for p in before + after:
        audio = bundle / p["audioFile"]
        if audio.is_file():
            out.append(measure_loudness(audio)[0])
    return out


# Phrase MP3s are always 48 kHz: a 24 kHz take (Arbor's native rate) at -q:a 2 encodes as a
# ~60 kbps MPEG-2 layer III that hisses on every word (queretaro-2, 2026-11-05).
MP3_OUT = ("-ar", "48000", "-c:a", "libmp3lame", "-q:a", "2")


def _apply_gain(audio: Path, gain_db: float) -> None:
    tmp = audio.with_name(audio.stem + ".gain.mp3")
    run([ffmpeg_bin(), "-y", "-i", str(audio), "-af", f"volume={gain_db:.2f}dB",
         *MP3_OUT, str(tmp)])
    tmp.replace(audio)


def plan_cuts(
    words: list[Word],
    phrase_word_counts: list[int],
    silences: list[tuple[float, float]],
    duration: float,
    short_silences: list[tuple[float, float]] = (),
    phrase_texts: list[str] | None = None,
) -> list[Span]:
    """Pure planning: where each phrase starts and ends inside the take."""
    if not words:
        raise ValueError("no words detected in the take")
    total = sum(phrase_word_counts)
    scale = len(words) / total
    anchor = None
    if phrase_texts:
        anchor = text_anchor_map([w for t in phrase_texts for w in t.split()], [w.text for w in words])
    def gap_silence(idx: int) -> tuple[float, float] | None:
        """Longest silence sitting between word idx-1 and word idx. Whisper's word times run
        LATE: it started "tercero" at 5.32 s while the pause after it began at 5.13 s, and the
        old test (silence starts after word idx-1 starts) threw that pause away, cutting "Total"
        to "Tal" on Whisper times (Zapotillo patch, 2026-10-09). A silence counts when it ENDS
        inside word idx-1 or after it, and before word idx is over.
        Whisper can also run word idx EARLY, across the pause: it gave "El" 26.06-26.54 over a
        pause at 26.10-26.44, so the pause was thrown away and the cut fell in the stop of
        "asesina|to" (Outlast 2, 2026-11-05). WORD_ONSET_SLACK lets a pause start just after
        the word's onset, too soon for it to be a stop inside the word."""
        inside = [
            (s, e) for s, e in silences
            if e > words[idx - 1].start and s < words[idx].start + WORD_ONSET_SLACK and e <= words[idx].end
        ]
        return max(inside, key=lambda se: se[1] - se[0]) if inside else None

    def short_pause(idx: int) -> tuple[float, float] | None:
        """The short pause nearest the Whisper gap between word idx-1 and word idx (a stop
        consonant inside a word is a short pause too, so nearest wins, not longest)."""
        inside = [
            (s, e) for s, e in short_silences
            if s >= words[idx - 1].start and e <= words[idx].end
        ]
        mid = (words[idx - 1].end + words[idx].start) / 2
        return min(inside, key=lambda se: abs((se[0] + se[1]) / 2 - mid)) if inside else None

    def score(idx: int) -> float:
        sil = gap_silence(idx)
        return (sil[1] - sil[0]) if sil else max(0.0, words[idx].start - words[idx - 1].end)

    bounds = [0]
    # Per boundary: (where the previous phrase may end, where the next starts).
    edges: list[tuple[float, float]] = []
    blind = [False]
    pauses: list[tuple[float, float] | None] = []
    running = 0
    remaining = len(phrase_word_counts) - 1
    for count in phrase_word_counts[:-1]:
        running += count
        remaining -= 1
        estimate = round(anchor(running)) if anchor else round(running * scale)
        # Searching ±SLACK for the longest pause moves an anchored boundary onto the wrong one
        # when the voice runs straight across it (marcha, 2026-10-20: Arbor read "en su canal:
        # Ejemplar." with no pause at the colon, and the pause after "Ejemplar." won).
        slack = 0 if anchor and anchor.exact(running) else BOUNDARY_SLACK  # type: ignore[attr-defined]
        lo = max(bounds[-1] + 1, estimate - slack)
        hi = min(len(words) - 1 - remaining, estimate + slack)
        idx = max(range(lo, max(lo, hi) + 1), key=score)
        bounds.append(idx)
        sil = gap_silence(idx) or short_pause(idx)
        if sil and phrase_texts and phrase_texts[len(bounds) - 2].rstrip().endswith(SENTENCE_END):
            sil = sentence_pause(sil, silences)
        if sil:
            s, e = sil
            edges.append((min(e, s + PAD_AFTER), max(s, e - PAD_BEFORE)))
        else:
            cut = (words[idx - 1].end + words[idx].start) / 2
            edges.append((cut, cut))
        blind.append(sil is None)
        pauses.append(sil)
    bounds.append(len(words))

    leading = [e for s, e in silences if s <= EDGE_TOLERANCE]
    trailing = [s for s, e in silences if e >= duration - EDGE_TOLERANCE]
    take_start = max(0.0, leading[0] - PAD_BEFORE) if leading else 0.0
    take_end = min(duration, trailing[-1] + PAD_AFTER) if trailing else duration
    pauses.append((trailing[-1], duration) if trailing else None)

    starts = [take_start] + [nxt for _, nxt in edges]
    ends = [prev for prev, _ in edges] + [take_end]
    return [
        Span(start=starts[k], end=ends[k], first_word=bounds[k], last_word=bounds[k + 1],
             blind_start=blind[k], end_pause=pauses[k])
        for k in range(len(phrase_word_counts))
    ]


SENTENCE_END = (".", "?", "!", "…", "»", '"', "”")


def sentence_pause(chosen: tuple[float, float], silences: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """A phrase that ends a sentence ends on the sentence's pause, not on a stop consonant
    inside its last word. Regression (vidrios, 2026-11-17): the cut fell on a 0.135 s closure
    in «de oc|tubre» (219.81-219.94) with the real pause (220.26-220.73) right after it;
    «oct» closed phrase 31 and «tubre» opened phrase 32 a beat later. Whisper filled in the
    word on both sides, so the edge QA passed. A silence that starts within
    SENTENCE_PAUSE_LOOKAHEAD of the chosen one and is SENTENCE_PAUSE_RATIO times longer wins."""
    s0, e0 = chosen
    later = [(s, e) for s, e in silences
             if e0 <= s <= e0 + SENTENCE_PAUSE_LOOKAHEAD and e - s >= SENTENCE_PAUSE_RATIO * (e0 - s0)]
    return min(later, key=lambda se: se[0]) if later else chosen


def _same_edge_word(heard: str, expected: str, *, first: bool) -> bool:
    """Whisper's spelling of a proper noun is not a clipped word: "Hawaiianos" for "Hawaianos"
    (Hawái part 2, 2026-10-08) made a whole phrase RE-RECORD. A clip eats the OUTER end of the
    edge word ("waianos"), so that end must match exactly; the rest only has to be close."""
    h, e = _norm(heard), _norm(expected)
    if h == e:
        return True
    outer = (h[:2] == e[:2]) if first else (h[-2:] == e[-2:])
    return outer and len(e) >= 4 and difflib.SequenceMatcher(None, h, e).ratio() >= 0.8


def edge_flag(blind_start: bool, expected: str, heard: str) -> str | None:
    """The QA verdict's flag for one cut phrase, from what Whisper heard in the CUT audio.

    A blind cut (no pause at the boundary, cut on Whisper times) is RE-RECORD unless the cut
    audio was heard whole at both edges: its first and last words are the script's first and
    last words (the count may differ: "Burj Al" -> "Burjal"). Then the cut did not clip
    anything and the row is REVIEW (listen):
    El turismo del fracaso had two blind boundaries whose phrases came back complete
    ("Parada 2, Turquía. Burjal Babas…"), and a RE-RECORD there blocks verify_render for
    nothing. Fewer words than the script is REVIEW: Whisper also merges words
    ("ESG, bebé" -> "SGBB"), so a human listens to the edges."""
    expected_words, heard_words = expected.split(), heard.split()
    expected_n, heard_n = len(expected_words), len(heard_words)
    first_ok = bool(heard_words) and _same_edge_word(heard_words[0], expected_words[0], first=True)
    last_ok = bool(heard_words) and _same_edge_word(heard_words[-1], expected_words[-1], first=False)
    if blind_start and not (first_ok and last_ok):
        return "RE-RECORD (no pause before this phrase: the cut is on Whisper times)"
    if blind_start:
        return "REVIEW (no pause before this phrase, but the cut was heard whole: listen to the edges)"
    # A cut in a detected pause can still clip an edge: silencedetect at SILENCE_DB takes a soft
    # final /s/ for silence, and niebla phrase 26 (2026-11-16) came back «…sin efecto» for «…sin
    # efectos» at 0.957 similarity, a PASS. A number Whisper spells its own way is not a clip.
    if heard_words and not last_ok and not _has_digit(expected_words[-1]):
        return (f"REVIEW (last word heard «{_bare(heard_words[-1])}», script «{_bare(expected_words[-1])}»: "
                "the cut may clip the ending; listen)")
    if heard_words and not first_ok and not _has_digit(expected_words[0]):
        return (f"REVIEW (first word heard «{_bare(heard_words[0])}», script «{_bare(expected_words[0])}»: "
                "the cut may clip the start; listen)")
    if heard_n < expected_n:
        return f"REVIEW (heard {heard_n} of {expected_n} words: listen to the edges)"
    return None


def _has_digit(word: str) -> bool:
    return any(c.isdigit() for c in word)


def _bare(word: str) -> str:
    """The word without the punctuation around it (the verdict sits in a markdown table)."""
    return word.strip(".,;:!?¡¿«»\"'()|")


# A final fricative (/s/, /θ/, /x/, /tʃ/) is mostly energy above 4 kHz and quiet overall: at
# SILENCE_DB silencedetect can start the pause in the middle of it, and the end pad then clips it.
FRICATIVE_ENDINGS = ("s", "z", "x", "ch")
FRICATIVE_HIGHPASS_HZ = 4000
FRICATIVE_FLOOR_DB = -60.0   # highpassed RMS; a TTS take's pause sits at -77 to -90 dB here
FRICATIVE_FRAME_S = 0.01
FRICATIVE_QUIET_FRAMES = 3   # 30 ms under the floor ends the tail
FRICATIVE_GATE_S = 0.25      # the pause starts this close to Whisper's end of the word


def ends_in_fricative(word: str) -> bool:
    return _norm(word).endswith(FRICATIVE_ENDINGS)


def fricative_tail_end(frame_db: Sequence[float], start: float, frame_s: float = FRICATIVE_FRAME_S,
                       floor_db: float = FRICATIVE_FLOOR_DB, quiet: int = FRICATIVE_QUIET_FRAMES) -> float:
    """Pure: where the high-band energy measured from ``start`` (one value per frame) falls
    under ``floor_db`` for ``quiet`` frames in a row; ``start`` itself when it already is."""
    run_ = 0
    for i, db in enumerate(frame_db):
        if db < floor_db:
            run_ += 1
            if run_ >= quiet:
                return start + (i + 1 - run_) * frame_s
        else:
            run_ = 0
    return start + len(frame_db) * frame_s


def highband_db(path: Path, start: float, length: float) -> list[float]:
    """RMS dBFS per FRICATIVE_FRAME_S frame of ``path`` above FRICATIVE_HIGHPASS_HZ."""
    import numpy as np

    rate = 48000
    import subprocess

    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-ss", f"{start:.3f}", "-t", f"{length:.3f}",
                          "-i", str(path),
                          "-af", f"highpass=f={FRICATIVE_HIGHPASS_HZ},highpass=f={FRICATIVE_HIGHPASS_HZ}",
                          "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768
    n = int(rate * FRICATIVE_FRAME_S)
    frames = pcm[: len(pcm) // n * n].reshape(-1, n)
    return [float(x) for x in 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)]


def keep_fricative_tails(take: Path, spans: list[Span], words: list[Word],
                         phrase_texts: list[str]) -> list[Span]:
    """Move a phrase's end past its final fricative when the pause it was cut in starts within
    FRICATIVE_GATE_S of Whisper's end of that word: the tail is measured (energy above
    FRICATIVE_HIGHPASS_HZ), never assumed, and the end never passes the pause's own end."""
    from dataclasses import replace

    out = []
    for span, text in zip(spans, phrase_texts, strict=True):
        last = text.split()[-1] if text.split() else ""
        pause = span.end_pause
        if (pause and last and ends_in_fricative(last) and span.last_word > span.first_word
                and pause[0] - words[span.last_word - 1].end <= FRICATIVE_GATE_S):
            s, e = pause
            tail = fricative_tail_end(highband_db(take, s, max(0.0, e - s)), s)
            end = min(e, tail + PAD_AFTER)
            if end > span.end:
                span = replace(span, end=round(end, 3))
        out.append(span)
    return out


def detect_silences(path: Path, min_duration: float = SILENCE_MIN) -> list[tuple[float, float]]:
    result = run([
        ffmpeg_bin(), "-hide_banner", "-nostats", "-i", str(path),
        "-af", f"silencedetect=noise={SILENCE_DB}dB:d={min_duration}",
        "-f", "null", "-",
    ])
    marks = _SILENCE_RE.findall(result.stderr)
    out, start = [], None
    for kind, value in marks:
        if kind == "start":
            start = float(value)
        elif start is not None:
            out.append((start, float(value)))
            start = None
    return out


# Arbor hands over 160 kbps MP3. On 2026-12-04 a two-part take (la-penal) was joined with a bare ffmpeg
# concat that re-encoded it to ~61 kbps; the hiss rode through split-take into the render and Bernard heard
# «ruido en la grabación de Arbor… úsala tal cual». A take is cut from what Arbor gave, or from a lossless join.
MIN_LOSSY_TAKE_KBPS = 128
LOSSLESS_CODECS = {"pcm_s16le", "pcm_s24le", "pcm_f32le", "flac"}


def take_quality_problem(codec: str, bit_rate: int | None) -> str | None:
    """Why this take must not be cut, or None. Lossless is always fine; a lossy take under the floor was re-encoded."""
    if codec in LOSSLESS_CODECS or bit_rate is None:
        return None
    if bit_rate < MIN_LOSSY_TAKE_KBPS * 1000:
        return (f"take is {codec} at {bit_rate // 1000} kbps (< {MIN_LOSSY_TAKE_KBPS}): it was re-encoded and carries "
                "artifacts. Cut Arbor's own file, or join parts to WAV (-c:a pcm_s16le), never to a new MP3.")
    return None


def _probe_take(path: Path) -> tuple[str, int | None]:
    out = run([ffprobe_bin(), "-v", "error", "-select_streams", "a:0", "-show_entries",
               "stream=codec_name,bit_rate:format=bit_rate", "-of", "json", str(path)]).stdout
    data = json.loads(out)
    stream = (data.get("streams") or [{}])[0]
    rate = stream.get("bit_rate") or data.get("format", {}).get("bit_rate")
    return stream.get("codec_name", ""), int(rate) if rate else None


def load_phrases(path: Path) -> list[dict]:
    """Accept a manifest-shaped {"phrases": [...]} or a bare list; each phrase
    needs id, start, end (its slot on the video timeline) and text."""
    data = json.loads(path.read_text(encoding="utf-8"))
    phrases = data["phrases"] if isinstance(data, dict) else data
    for p in phrases:
        missing = {"id", "start", "end", "text"} - p.keys()
        if missing:
            raise ValueError(f"phrase {p.get('id')} lacks {sorted(missing)}")
    return phrases


def split_take(
    *,
    take_path: Path,
    phrases: list[dict],
    output_dir: Path,
    language: str | None = None,
    keep_ids: Collection[int] | None = None,
) -> Path:
    """Cut ``take_path`` into the per-phrase bundle in ``output_dir``;
    returns the manifest path.

    With ``keep_ids`` it is a PATCH: ``output_dir`` is an existing bundle, ``phrases`` is
    exactly what the patch take read (the changed phrases plus their context), and only the
    kept ids are cut, merged into the bundle's manifest and re-graded; the QA report is
    rebuilt for every phrase."""
    if not take_path.is_file():
        raise RuntimeError(f"take not found: {take_path}")
    keep = None if keep_ids is None else {int(i) for i in keep_ids}
    old_manifest = None
    if keep is not None:
        manifest_path = output_dir / "manifest.json"
        if not manifest_path.is_file():
            raise RuntimeError(f"a patch goes INTO an existing bundle: {manifest_path} not found")
        if not keep:
            raise RuntimeError("--keep names no phrase")
        if unknown := keep - {int(p["id"]) for p in phrases}:
            raise RuntimeError(f"--keep {sorted(unknown)}: not in the patch take's phrase list")
        old_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        old_flags = _flag_verdicts(output_dir / "qa-report.md")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Before Whisper: arguments first, then the audio itself.
    if problem := take_quality_problem(*_probe_take(take_path)):
        raise RuntimeError(problem)
    _, _, _, records, detected = _transcribe_one(take_path, language)
    language = language or detected
    words = [Word(w["start"], w["end"], w["word"]) for w in records]
    counts = [len(p["text"].split()) for p in phrases]
    duration = probe_duration(take_path)
    spans = plan_cuts(words, counts, detect_silences(take_path), duration,
                      short_silences=detect_silences(take_path, SHORT_SILENCE_MIN),
                      phrase_texts=[p["text"] for p in phrases])
    spans = keep_fricative_tails(take_path, spans, words, [p["text"] for p in phrases])

    transcripts: dict[int, PhraseTranscript] = {}
    manifest_phrases = []
    for phrase, span in zip(phrases, spans, strict=True):
        pid = int(phrase["id"])
        if keep is not None and pid not in keep:
            continue  # context: read for intonation, the bundle keeps its own audio
        name = f"phrase-{pid:02d}.mp3" if keep is None else f"phrase-{pid:02d}.{take_path.stem}.mp3"
        audio = output_dir / name
        run([
            ffmpeg_bin(), "-y", "-ss", f"{span.start:.3f}", "-to", f"{span.end:.3f}",
            "-i", str(take_path), *MP3_OUT, str(audio),
        ])
        gain = 0.0
        if old_manifest is not None:
            gain = loudness_gain(measure_loudness(audio)[0],
                                 _neighbour_lufs(old_manifest, pid, keep, output_dir))
            if gain:
                _apply_gain(audio, gain)
        own = words[span.first_word:span.last_word]
        shifted = [
            {"start": round(w.start - span.start, 3), "end": round(w.end - span.start, 3), "word": w.text}
            for w in own
        ]
        length = probe_duration(audio)
        # Hear the CUT, not the take's words by index: only this notices a clipped edge.
        _, heard, _, _, _ = _transcribe_one(audio, language)
        heard = heard.strip()
        flag = edge_flag(span.blind_start, phrase["text"], heard)
        if keep is not None and flag is None:
            flag = PATCH_REVIEW.format(take=take_path.name)
        transcripts[pid] = PhraseTranscript(
            phrase_id=pid,
            expected_text=phrase["text"],
            audio_path=audio,
            duration=length,
            segments=[Segment(start=0.0, end=length, text=heard)],
            full_text=heard,
            similarity=_similarity_ratio(phrase["text"], heard),
            words=shifted,  # caption timing still comes from the take's words
            language=language,
            flag=flag,
        )
        _write_per_phrase_json(output_dir, pid, transcripts[pid])
        # retempo.py scales from this copy of the 1.0x transcript; the old take's would win.
        (output_dir / f"phrase-{pid:02d}.transcript.t100.json").unlink(missing_ok=True)
        spoken = phrase.get("spoken") or phrase["text"]
        entry = {
            "id": pid,
            "start": phrase["start"],
            "end": phrase["end"],
            "text": phrase["text"],
            "audioFile": audio.name,
            "recordedDurationSeconds": round(length, 2),
            "mimeType": "audio/mpeg",
            "take": take_path.name,
            "spoken": spoken,
            "spokenHash": spoken_hash(spoken),
        }
        if gain:
            entry["gainDb"] = gain
        manifest_phrases.append(entry)

    manifest = output_dir / "manifest.json"
    if old_manifest is None:
        doc = {"clip": output_dir.name, "source": f"split-take:{take_path.name}",
               "phrases": manifest_phrases}
    else:
        doc = merge_manifest(old_manifest, manifest_phrases, keep)
        for p in doc["phrases"]:
            pid = int(p["id"])
            if pid in transcripts:
                continue
            json_path = output_dir / f"phrase-{pid:02d}.transcript.json"
            if json_path.is_file():
                t = _read_per_phrase_json(output_dir, pid)
                if t.flag is None:
                    t.flag = old_flags.get(pid)
                transcripts[pid] = t
    _write_qa_report(output_dir, transcripts)
    manifest.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest
