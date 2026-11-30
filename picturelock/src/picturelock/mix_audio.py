"""Audio-mix command: overlay per-phrase voiceover takes onto the silent
trimmed.mp4.

Reads a manifest.json (downloaded from the /voiceover/record web page) plus
one audio file per phrase, and produces a final MP4 whose audio track is
each phrase delayed to its start timestamp and summed via ffmpeg's amix.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import math

from picturelock.ffmpeg_runner import ffmpeg_bin, probe_duration, run
from picturelock.loudnorm import measure_loudness, parse_loudnorm_json


MAX_SPEED = 1.5  # cap for atempo; beyond this we freeze the video instead.
# The bed sits this many LU under the narration BEFORE ducking (which takes it
# lower still while the voice speaks). Relative to the voice, not to the bed's
# own master: a fixed dB offset left an unborn bed (-14 LUFS master) only
# 1.6 LU under onyx TTS — the music competed with the words.
DEFAULT_MUSIC_BELOW_VOICE = 20.0
# The SFX stem (cut hits, foley; unborn sculpture rendered on the same grid as the bed) on
# its OWN bus: never ducked, this many LU under the voice. Inside the bed a crash on a cut
# under speech landed near -30 dB and nobody heard it (Zapotillo, 2026-10-09).
DEFAULT_SFX_BELOW_VOICE = 8.0

# Voice bus: pre-gain -> compressor -> MEASURED gain to VOICE_TARGET_LUFS ->
# peak limiter at VOICE_CEILING (auto-level OFF: alimiter renormalizes by
# default) -> MEASURED trim. The limiter must see the voice at a KNOWN level:
# ChatGPT "Arbor" arrives with a 22 dB peak-to-loudness ratio, the compressor
# alone left it at 17, and a fixed -9 dBFS limiter fed a -24 LUFS signal barely
# touched it (PLR 15.4) — past the 12.5 dB that -14 LUFS / -1.5 dBTP allows,
# so the linear master stalled at -15 LUFS. Leveled first, the ceiling holds
# the ratio near 10. The trim keeps the bed's "20 LU under the voice" computed
# against the voice that actually plays.
VOICE_TARGET_LUFS = -18.0
VOICE_CEILING_DB = -8.0
VOICE_COMPRESSOR = "acompressor=threshold=-24dB:ratio=3:attack=5:release=120:makeup=3dB"
VOICE_LIMITER = (
    f"alimiter=limit={10 ** (VOICE_CEILING_DB / 20):.4f}:attack=3:release=60:level=disabled"
)


def voice_bus(gains: tuple[float, float, float]) -> str:
    pre, mid, trim = gains
    return (
        f"volume={pre:.2f}dB,{VOICE_COMPRESSOR},volume={mid:.2f}dB,"
        f"{VOICE_LIMITER},volume={trim:.2f}dB"
    )


def raw_voice_chain(entries: Sequence[PhraseEntry], ceiling_db: float | None = None) -> str:
    """--raw-voice: Arbor's take as it comes, one linear gain to VOICE_TARGET_LUFS and nothing
    else. The compressor + limiter bus put a «shshsh» on every word of queretaro-2; Bernard heard
    the untouched take over the same bed clean (2026-11-05)."""
    chain = f"volume={VOICE_TARGET_LUFS - voice_loudness(entries):.2f}dB"
    if ceiling_db is not None:
        # Peaks only (no compressor): lets the master reach -14 LUFS without lifting the floor.
        chain += f",alimiter=limit={10 ** (ceiling_db / 20):.4f}:attack=5:release=80:level=disabled"
    return chain


def insert_level_chain(gain_db: float, ceiling_db: float | None = None) -> str:
    """An insert is leveled by LUFS to the narration; with --voice-ceiling its peaks are held at
    the same ceiling as the voice. Regression (agua-cdmx v4, 2026-11-17): Taddei's «muy majadero»
    and Alavez's clip peaked at -0.4 dBFS after leveling, so the linear master could only add
    1.3 dB and came out at -18.2 LUFS instead of -14."""
    chain = f"volume={gain_db}dB"
    if ceiling_db is not None:
        chain += f",alimiter=limit={10 ** (ceiling_db / 20):.4f}:attack=5:release=80:level=disabled"
    return chain


def _processed_loudness(entries: Sequence[PhraseEntry], chain: str) -> float:
    args = [ffmpeg_bin(), "-hide_banner", "-nostats"]
    for entry in entries:
        args += ["-i", str(entry.audio_path)]
    joined = "".join(f"[{i}:a]" for i in range(len(entries)))
    args += [
        "-filter_complex",
        f"{joined}concat=n={len(entries)}:v=0:a=1,{chain},loudnorm=print_format=json[a]",
        "-map", "[a]", "-f", "null", "-",
    ]
    return float(parse_loudnorm_json(run(args).stderr)["input_i"])


def voice_bus_gains(entries: Sequence[PhraseEntry]) -> tuple[float, float, float]:
    """(pre, mid, trim) gains that land the processed narration on
    VOICE_TARGET_LUFS with its peaks held by the limiter."""
    pre = round(VOICE_TARGET_LUFS - voice_loudness(entries), 2)
    compressed = _processed_loudness(entries, f"volume={pre}dB,{VOICE_COMPRESSOR}")
    mid = round(VOICE_TARGET_LUFS - compressed, 2)
    limited = _processed_loudness(entries, voice_bus((pre, mid, 0.0)))
    return pre, mid, round(VOICE_TARGET_LUFS - limited, 2)
MUSIC_FADE_OUT = 0.8
INSERT_FADE = 0.12     # in/out on an insert's own audio: a cut mid-word clicks otherwise
INSERT_BED_RAMP = 0.25  # the bed dips to silence under an insert over this long
# A meme insert ("bed_db", Bernard 2026-11-16: «que la música no se detenga… solo se reduce un poco
# de volumen, pero que siga sonando para que la continuidad permanezca») ducks the bed by that many
# dB instead, over a longer S-curve: the bed is heard going down and coming back, never cut.
INSERT_DUCK_RAMP = 0.5
MIN_EXTRA_FOR_FREEZE = 0.05  # don't bother freezing for sub-frame extras.


@dataclass
class PhraseEntry:
    id: int
    start: float
    end: float
    audio_path: Path
    recorded_duration: float
    text: str = ""

    @property
    def budget(self) -> float:
        return max(0.0, self.end - self.start)

    @property
    def desired_speed(self) -> float:
        """Raw speed needed to fit recorded audio in the budget (uncapped)."""
        if self.budget <= 0 or self.recorded_duration <= 0:
            return 1.0
        if self.recorded_duration <= self.budget:
            return 1.0
        return self.recorded_duration / self.budget

    @property
    def capped_speed(self) -> float:
        return min(self.desired_speed, MAX_SPEED)

    @property
    def effective_duration(self) -> float:
        """How long the audio plays after capped atempo is applied."""
        if self.capped_speed <= 0:
            return self.recorded_duration
        return self.recorded_duration / self.capped_speed

    @property
    def extra_seconds(self) -> float:
        """How much MORE time than budget the slot needs after capped speedup.
        This is the freeze-frame duration to inject in the video at end-of-slot.
        """
        return max(0.0, self.effective_duration - self.budget)


@dataclass
class Insert:
    """A stretch of a real source clip (a politician on camera) placed between two phrases.

    ``start``/``end`` are in the INPUT video's timeline (trimmed.mp4), where the insert's
    picture already is; its original audio plays there, leveled to the narration, the bed
    goes silent under it (or, with ``bed_db``, only that many dB down: a meme) and no phrase
    may overlap it.
    """
    audio_path: Path
    start: float
    end: float
    speech_end: float | None = None  # where the quote's audio ends; the bed returns after it
    bed_db: float | None = None      # None: the bed is silent while it speaks; -6: ducked 6 dB

    @property
    def gate_end(self) -> float:
        return self.end if self.speech_end is None else min(self.end, self.speech_end)


def load_inserts(path: Path) -> list[Insert]:
    """``[{"audio": "<file>", "start": s, "end": e[, "speech_end": t][, "bed_db": d]}, ...]``;
    audio paths relative to the json. ``speech_end``: the quote is over (the picture runs on to
    ``end``). ``bed_db`` (< 0): the bed only ducks that many dB under it (a meme) instead of
    going silent."""
    items = json.loads(path.read_text(encoding="utf-8"))
    inserts = [Insert(audio_path=(path.parent / it["audio"]).resolve(),
                      start=float(it["start"]), end=float(it["end"]),
                      speech_end=float(it["speech_end"]) if "speech_end" in it else None,
                      bed_db=float(it["bed_db"]) if it.get("bed_db") is not None else None)
               for it in items]
    for ins in inserts:
        if not ins.audio_path.is_file():
            raise RuntimeError(f"insert audio not found: {ins.audio_path}")
        if ins.end <= ins.start:
            raise RuntimeError(f"insert {ins.audio_path.name}: end {ins.end} <= start {ins.start}")
        if ins.bed_db is not None and ins.bed_db >= 0:
            raise RuntimeError(f"insert {ins.audio_path.name}: bed_db {ins.bed_db} must be below 0 dB")
    return sorted(inserts, key=lambda i: i.start)


def _check_inserts(entries: Sequence[PhraseEntry], inserts: Sequence[Insert]) -> None:
    for ins in inserts:
        for e in entries:
            if e.start < ins.end - 0.01 and ins.start < e.end - 0.01:
                raise RuntimeError(
                    f"phrase {e.id} ({e.start:.2f}-{e.end:.2f}s) overlaps the insert "
                    f"{ins.audio_path.name} ({ins.start:.2f}-{ins.end:.2f}s): an insert plays in "
                    f"the gap BETWEEN two phrase slots")


def _bed_gate(windows: Sequence[tuple[float, float]] | Sequence[tuple[float, float, float | None]],
              ramp: float = INSERT_BED_RAMP) -> str:
    """volume expression: 1 everywhere, 0 inside each window, linear ramps of ``ramp`` s.
    A window ``(a, b, db)`` with a dB instead ducks to that gain (a meme: the bed keeps playing)
    with smoothstep ramps of INSERT_DUCK_RAMP s."""
    factors = []
    for w in windows:
        a, b = w[0], w[1]
        db = w[2] if len(w) > 2 else None
        if db is None:
            factors.append(f"(1-clip(min((t-{a - ramp:.3f})/{ramp},({b + ramp:.3f}-t)/{ramp}),0,1))")
            continue
        r, depth = INSERT_DUCK_RAMP, 1 - 10 ** (db / 20)
        x = f"clip(min((t-{a - r:.3f})/{r},({b + r:.3f}-t)/{r}),0,1)"
        factors.append(f"(1-{depth:.4f}*{x}*{x}*(3-2*{x}))")
    return "*".join(factors)


def _atempo_chain(factor: float) -> str:
    """ffmpeg atempo accepts [0.5, 2.0]. Chain filters for values outside.

    For factor > 2.0 we apply atempo=2.0 repeatedly until the remainder fits.
    Example: 2.4 → 'atempo=2.0,atempo=1.2'
    """
    if abs(factor - 1.0) < 0.005:
        return ""  # no-op
    if 0.5 <= factor <= 2.0:
        return f"atempo={factor:.4f}"

    parts: list[str] = []
    remaining = factor
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    parts.append(f"atempo={remaining:.4f}")
    return ",".join(parts)


def _load_manifest(voiceover_dir: Path) -> dict:
    manifest_path = voiceover_dir / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError(
            f"manifest.json not found in {voiceover_dir}. "
            f"Unzip the bundle downloaded from /voiceover/record here."
        )
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _resolve_phrases(
    voiceover_dir: Path,
    manifest: dict,
) -> list[PhraseEntry]:
    entries: list[PhraseEntry] = []
    for phrase in manifest.get("phrases", []):
        audio_name = phrase.get("audioFile")
        if not audio_name:
            continue
        audio_path = voiceover_dir / audio_name
        if not audio_path.is_file():
            raise RuntimeError(
                f"audio file missing: {audio_path} "
                f"(declared in manifest for phrase {phrase.get('id')})"
            )
        entries.append(PhraseEntry(
            id=int(phrase["id"]),
            start=float(phrase["start"]),
            end=float(phrase.get("end", phrase["start"])),
            audio_path=audio_path,
            recorded_duration=float(phrase.get("recordedDurationSeconds", 0.0)),
            text=str(phrase.get("text", "")).strip(),
        ))
    if not entries:
        raise RuntimeError("manifest has no usable phrases with audio files")
    return entries


def _format_srt_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    sec, ms = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{sec:02d},{ms:03d}"


WORDS_PER_CHUNK = 6  # subtitle entries are split into chunks of this many words


def _split_into_chunks(text: str, max_words: int = WORDS_PER_CHUNK) -> list[str]:
    """Break a phrase into reading-friendly subtitle chunks.

    Splits on whitespace, groups every `max_words` consecutive words, but
    respects sentence breaks (".", "!", "?", ";", ":") so a chunk never
    ends mid-thought. The intent: each chunk is one comfortable glance.
    """
    words = text.split()
    if not words:
        return []
    chunks: list[list[str]] = [[]]
    for w in words:
        chunks[-1].append(w)
        ends_sentence = w.endswith((".", "!", "?", ";", ":")) and len(w) > 1
        if len(chunks[-1]) >= max_words or ends_sentence:
            if len(chunks[-1]) >= min(3, max_words) or ends_sentence:
                chunks.append([])
    if chunks and not chunks[-1]:
        chunks.pop()
    if not chunks:
        return [text]
    return [" ".join(c) for c in chunks]


def _read_whisper_segments(
    audio_path: Path,
    phrase_id: int,
    speed_factor: float,
) -> list[tuple[float, float]]:
    """Return Whisper segment (start, end) pairs scaled to FINAL timeline."""
    transcript_path = (
        audio_path.parent / f"phrase-{phrase_id:02d}.transcript.json"
    )
    if not transcript_path.is_file():
        return []
    try:
        data = json.loads(transcript_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return []
    segments = data.get("segments", [])
    pairs: list[tuple[float, float]] = []
    for seg in segments:
        try:
            start = float(seg["start"]) / max(speed_factor, 0.001)
            end = float(seg["end"]) / max(speed_factor, 0.001)
        except (KeyError, TypeError, ValueError):
            continue
        if end <= start:
            continue
        pairs.append((start, end))
    return pairs


def _read_whisper_words(
    audio_path: Path,
    phrase_id: int,
    speed_factor: float,
) -> list[tuple[float, float, str]]:
    """Return Whisper word-level (start, end, word) tuples scaled to FINAL.

    Word-level timing is far more accurate than segment-level for subtitle
    chunking because we can map each script word 1:1 to a Whisper word
    timestamp and break chunks at any word boundary.
    """
    transcript_path = (
        audio_path.parent / f"phrase-{phrase_id:02d}.transcript.json"
    )
    if not transcript_path.is_file():
        return []
    try:
        data = json.loads(transcript_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return []
    words = data.get("words", [])
    out: list[tuple[float, float, str]] = []
    for w in words:
        try:
            s = float(w["start"]) / max(speed_factor, 0.001)
            e = float(w["end"]) / max(speed_factor, 0.001)
        except (KeyError, TypeError, ValueError):
            continue
        if e <= s:
            continue
        out.append((s, e, str(w.get("word", "")).strip()))
    return out


def _chunk_phrase_to_srt(
    entry: PhraseEntry,
    cumulative_offset: float,
    *,
    auto_speed: bool,
    words_per_chunk: int = WORDS_PER_CHUNK,
) -> list[tuple[float, float, str]]:
    """Return [(start, end, text), ...] subtitle entries for one phrase.

    Best path: Whisper word-level timestamps map each script word to a
    real speech timestamp. We group script words into ~WORDS_PER_CHUNK chunks
    and use the first/last word's timing as the chunk start/end.

    Fallback paths (when transcript missing):
      - Whisper segments (coarser, fewer anchors).
      - Even distribution across effective_duration.
    """
    chunks = _split_into_chunks(entry.text, words_per_chunk)
    if not chunks:
        return []

    speed = entry.capped_speed if auto_speed else 1.0
    if auto_speed:
        effective_duration = entry.effective_duration
    else:
        effective_duration = entry.recorded_duration or entry.budget

    whisper_words = _read_whisper_words(entry.audio_path, entry.id, speed)
    if whisper_words:
        anchors = _anchor_chunks_to_words(chunks, whisper_words, effective_duration)
    else:
        anchors = _anchor_chunks_via_segments(
            chunks,
            _read_whisper_segments(entry.audio_path, entry.id, speed),
            effective_duration,
        )

    out: list[tuple[float, float, str]] = []
    for chunk, (start, end) in zip(chunks, anchors, strict=False):
        out.append((cumulative_offset + start, cumulative_offset + end, chunk))
    return out


def _anchor_chunks_to_words(
    chunks: list[str],
    whisper_words: list[tuple[float, float, str]],
    effective_duration: float,
) -> list[tuple[float, float]]:
    """Map each chunk to a (start, end) using Whisper word-level timestamps.

    We DON'T try to align script words to Whisper words by string match
    (Whisper mishears proper nouns like "nginx" → "engine X"). Instead we count:
    if the script has W_script words and Whisper detected W_whisper words,
    chunk i (with K words ending at script index `end_i`) gets:
       start = whisper_words[floor(end_i_prev * scale)].start
       end   = whisper_words[ceil(end_i * scale) - 1].end
    where scale = W_whisper / W_script.

    This is robust to phonetic errors — what matters is the global pace
    of speech, not which specific word Whisper heard.
    """
    script_word_counts = [len(c.split()) for c in chunks]
    total_script_words = sum(script_word_counts)
    total_whisper_words = len(whisper_words)
    if total_whisper_words == 0 or total_script_words == 0:
        per = effective_duration / max(1, len(chunks))
        return [(i * per, (i + 1) * per) for i in range(len(chunks))]

    scale = total_whisper_words / total_script_words
    anchors: list[tuple[float, float]] = []
    script_idx_running = 0
    for cnt in script_word_counts:
        chunk_script_start = script_idx_running
        chunk_script_end = script_idx_running + cnt
        whisper_start_idx = min(
            int(round(chunk_script_start * scale)),
            total_whisper_words - 1,
        )
        whisper_end_idx = min(
            max(int(round(chunk_script_end * scale)) - 1, whisper_start_idx),
            total_whisper_words - 1,
        )
        start_time = whisper_words[whisper_start_idx][0]
        end_time = whisper_words[whisper_end_idx][1]
        if end_time <= start_time:
            end_time = start_time + 0.4
        anchors.append((start_time, end_time))
        script_idx_running = chunk_script_end

    # Stretch final chunk's end to cover up to effective_duration
    if anchors:
        last_start, last_end = anchors[-1]
        anchors[-1] = (last_start, max(last_end, min(effective_duration, last_end + 0.2)))
    return anchors


def _anchor_chunks_via_segments(
    chunks: list[str],
    whisper_pairs: list[tuple[float, float]],
    effective_duration: float,
) -> list[tuple[float, float]]:
    """Older path: anchor chunks to Whisper segment boundaries when word-level
    data isn't available. Less precise than word-level but better than even
    distribution because it respects detected speech pauses.
    """
    if not whisper_pairs:
        per = effective_duration / max(1, len(chunks))
        return [(i * per, (i + 1) * per) for i in range(len(chunks))]

    if len(whisper_pairs) >= len(chunks):
        out = list(whisper_pairs[: len(chunks)])
        last_s, last_e = out[-1]
        out[-1] = (last_s, max(last_e, effective_duration))
        return out

    anchors: list[tuple[float, float]] = []
    chunks_per_seg = len(chunks) / len(whisper_pairs)
    chunk_idx = 0
    for i, (s, e) in enumerate(whisper_pairs):
        n_here = round((i + 1) * chunks_per_seg) - round(i * chunks_per_seg)
        n_here = max(1, n_here)
        seg_duration = max(0.4, e - s)
        sub_dur = seg_duration / n_here
        for j in range(n_here):
            anchors.append((s + j * sub_dur, s + (j + 1) * sub_dur))
            chunk_idx += 1
            if chunk_idx >= len(chunks):
                break
        if chunk_idx >= len(chunks):
            break
    while len(anchors) < len(chunks):
        prev_end = anchors[-1][1] if anchors else 0.0
        anchors.append((prev_end, min(prev_end + 1.0, effective_duration)))
    return anchors


def _write_clean_srt(
    entries: Sequence[PhraseEntry],
    output_path: Path,
    *,
    auto_speed: bool = True,
    words_per_chunk: int = WORDS_PER_CHUNK,
) -> Path:
    """Emit a clean SRT with the script text broken into reading-friendly
    chunks, aligned to the FINAL timeline.

    Uses script text from manifest (truth) but Whisper segment timestamps
    (when available) to anchor chunk boundaries to actual speech pauses.
    """
    lines: list[str] = []
    counter = 1
    # The lead-in before the first phrase is kept in the mix, so captions
    # start from the first slot, not from 0.
    cumulative = entries[0].start if entries and entries[0].start > MIN_EXTRA_FOR_FREEZE else 0.0

    prev_end: float | None = None
    for entry in entries:
        if prev_end is not None and entry.start - prev_end > MIN_EXTRA_FOR_FREEZE:
            cumulative += entry.start - prev_end  # a gap between slots (an insert) is kept
        prev_end = entry.end
        if not entry.text:
            cumulative += entry.budget + (
                entry.extra_seconds if auto_speed else 0.0
            )
            continue

        chunk_entries = _chunk_phrase_to_srt(
            entry, cumulative, auto_speed=auto_speed, words_per_chunk=words_per_chunk,
        )
        for start_g, end_g, text in chunk_entries:
            lines.append(str(counter))
            lines.append(
                f"{_format_srt_timestamp(start_g)} --> "
                f"{_format_srt_timestamp(end_g)}"
            )
            lines.append(text)
            lines.append("")
            counter += 1

        slot_duration = entry.budget
        if auto_speed and entry.extra_seconds >= MIN_EXTRA_FOR_FREEZE:
            slot_duration += entry.extra_seconds
        cumulative += slot_duration

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def _build_filter_complex(
    entries: Sequence[PhraseEntry],
    *,
    auto_speed: bool = True,
    music_input: int | None = None,
    music_db: float = 0.0,
    video_duration: float | None = None,
    voice_gains: tuple[float, float, float] = (0.0, 0.0, 0.0),
    voice_chain: str | None = None,
    inserts: Sequence[Insert] = (),
    insert_inputs: Sequence[int] = (),
    insert_gains: Sequence[float] = (),
    sfx_input: int | None = None,
    sfx_db: float = 0.0,
    insert_ceiling: float | None = None,
) -> str:
    """Build full video+audio filter graph.

    Video: slice into one segment per phrase slot, optionally extend each
    slot with a freeze-frame so any audio that needs more than its budget
    (after MAX_SPEED cap) has visible time to land.

    Audio: each take is sped up by capped_speed (atempo) and delayed to its
    new start position in the rebuilt timeline.

    Lead-in and tail: footage before the first phrase and after the last one
    (an intro with music and no words, an outro where the music plays out) is
    KEPT as its own segment. It used to be dropped — the timeline was built
    from phrase slots only, so a video always ended on the last word.

    The voice bus is then leveled
    by the speech compressor HERE, before any bed joins it: compressing the
    full mix later squeezed only the loud part (the voice) and shrank the
    voice-to-bed gap by ~9 dB.

    Music (optional, ffmpeg input index ``music_input``): an unborn.app bed
    (see CLAUDE.md — music is never generated here). Gained by ``music_db``,
    ducked under the voice by a sidechain compressor keyed on the voice bus,
    trimmed to the timeline with a short fade-out; the voice is padded to the
    same length so the bed plays to the end. Its beat grid only lines up with
    the cuts while no freeze-frame stretches a slot — keep phrases in budget.

    Gaps BETWEEN slots are kept too (an insert lives in one): before inserts
    existed the slots were always contiguous and a gap would silently vanish.

    Inserts (ffmpeg inputs ``insert_inputs``): each clip's original audio,
    gained by ``insert_gains`` to the narration's level, faded at both ends,
    delayed to where its picture landed in the rebuilt timeline; the bed is
    gated to silence under it.
    """
    video_parts: list[str] = []
    video_labels: list[str] = []
    audio_parts: list[str] = []
    audio_labels: list[str] = []

    cumulative = 0.0  # running start time in the rebuilt timeline
    # (input start, input end, output start) of every kept stretch: maps an insert's place
    # in trimmed.mp4 to its place in the output once freeze-frames moved things.
    spans: list[tuple[float, float, float]] = []

    lead = entries[0].start if entries else 0.0
    if lead > MIN_EXTRA_FOR_FREEZE:
        video_parts.append(f"[0:v]trim=0:{lead:.3f},setpts=PTS-STARTPTS[vlead]")
        video_labels.append("[vlead]")
        spans.append((0.0, lead, 0.0))
        cumulative = lead

    for i, entry in enumerate(entries, start=1):
        v_label = f"v{i}"
        a_label = f"a{i}"

        gap_from = entries[i - 2].end if i > 1 else None
        if gap_from is not None and entry.start - gap_from > MIN_EXTRA_FOR_FREEZE:
            video_parts.append(
                f"[0:v]trim={gap_from:.3f}:{entry.start:.3f},setpts=PTS-STARTPTS[g{i}]")
            video_labels.append(f"[g{i}]")
            spans.append((gap_from, entry.start, cumulative))
            cumulative += entry.start - gap_from
        spans.append((entry.start, entry.end, cumulative))

        # ── Video segment for this slot ──
        slot_trim = (
            f"[0:v]trim={entry.start:.3f}:{entry.end:.3f},"
            f"setpts=PTS-STARTPTS"
        )
        if auto_speed and entry.extra_seconds >= MIN_EXTRA_FOR_FREEZE:
            slot_trim += (
                f",tpad=stop_mode=clone:stop_duration={entry.extra_seconds:.3f}"
            )
        video_parts.append(f"{slot_trim}[{v_label}]")
        video_labels.append(f"[{v_label}]")

        # ── Audio: speed-cap + delay to new cumulative start ──
        delay_ms = int(round(cumulative * 1000))
        audio_chain: list[str] = []
        if auto_speed:
            atempo = _atempo_chain(entry.capped_speed)
            if atempo:
                audio_chain.append(atempo)
        audio_chain.append(f"adelay={delay_ms}:all=1")
        audio_parts.append(f"[{i}:a]{','.join(audio_chain)}[{a_label}]")
        audio_labels.append(f"[{a_label}]")

        # advance cumulative by slot duration + freeze
        slot_duration = entry.budget
        if auto_speed and entry.extra_seconds >= MIN_EXTRA_FOR_FREEZE:
            slot_duration += entry.extra_seconds
        cumulative += slot_duration

    tail_from = entries[-1].end if entries else 0.0
    if video_duration is not None and video_duration - tail_from > MIN_EXTRA_FOR_FREEZE:
        video_parts.append(
            f"[0:v]trim={tail_from:.3f}:{video_duration:.3f},setpts=PTS-STARTPTS[vtail]"
        )
        video_labels.append("[vtail]")
        spans.append((tail_from, video_duration, cumulative))
        cumulative += video_duration - tail_from

    def placed(t: float) -> float:
        for a, b, out in spans:
            if a - 1e-6 <= t <= b + 1e-6:
                return out + (t - a)
        raise RuntimeError(f"insert at {t:.3f}s falls outside the video's timeline")

    windows = [(placed(ins.start), placed(ins.start) + (ins.end - ins.start)) for ins in inserts]
    # The bed is silent only while the clip SPEAKS: the reprise that closes a video holds the
    # picture for the outro, and gating its whole span killed the outro bells (Zapotillo, 2026-10-09).
    gates = [(a, a + (ins.gate_end - ins.start), ins.bed_db) for ins, (a, _) in zip(inserts, windows)]
    insert_parts, insert_labels = [], []
    for k, (ins, idx, gain, (a, _)) in enumerate(zip(inserts, insert_inputs, insert_gains, windows)):
        d = ins.end - ins.start
        insert_parts.append(
            f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{d:.3f},"
            f"asetpts=PTS-STARTPTS,{insert_level_chain(gain, insert_ceiling)},afade=t=in:d={INSERT_FADE},"
            f"afade=t=out:st={max(0.0, d - INSERT_FADE):.3f}:d={INSERT_FADE},"
            f"adelay={int(round(a * 1000))}:all=1[ins{k}]")
        insert_labels.append(f"[ins{k}]")
    if sfx_input is not None:
        insert_parts.append(f"[{sfx_input}:a]volume={sfx_db}dB,apad,atrim=0:{cumulative:.3f}[sfx]")
        insert_labels.append("[sfx]")
    with_inserts = "".join(insert_labels)
    n_final = 1 + len(insert_labels)

    n = len(entries)
    vchain = voice_chain or voice_bus(voice_gains)
    video_concat = f"{''.join(video_labels)}concat=n={len(video_labels)}:v=1:a=0[vout]"
    if music_input is None:
        total = cumulative
        audio_mix = [
            f"{''.join(audio_labels)}"
            f"amix=inputs={n}:duration=longest:normalize=0,{vchain},"
            f"apad=whole_dur={total:.3f}" + ("[voice]" if insert_labels else "[aout]")
        ]
        if insert_labels:
            audio_mix.append(f"[voice]{with_inserts}amix=inputs={n_final}:duration=first:normalize=0[aout]")
    else:
        total = cumulative
        fade_start = max(0.0, total - MUSIC_FADE_OUT)
        audio_mix = [
            f"{''.join(audio_labels)}amix=inputs={n}:duration=longest:normalize=0,"
            f"{vchain},apad=whole_dur={total:.3f},asplit=2[voice][key]",
            f"[{music_input}:a]volume={music_db}dB,apad,atrim=0:{total:.3f},"
            f"afade=t=out:st={fade_start:.3f}:d={MUSIC_FADE_OUT}"
            + (f",volume='{_bed_gate(gates)}':eval=frame" if gates else "") + "[bed]",
            "[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked]",
            f"[voice][ducked]{with_inserts}amix=inputs={n_final + 1}:duration=first:normalize=0[aout]",
        ]

    return ";".join([*video_parts, video_concat, *audio_parts, *insert_parts, *audio_mix])


def voice_loudness(entries: Sequence[PhraseEntry]) -> float:
    """Integrated loudness of the narration: the phrases' LUFS combined by
    energy, weighted by duration (silences between phrases don't count)."""
    energy, total = 0.0, 0.0
    for entry in entries:
        lufs, _ = measure_loudness(entry.audio_path)
        if lufs == float("-inf"):
            continue
        dur = probe_duration(entry.audio_path)
        energy += dur * 10 ** (lufs / 10)
        total += dur
    if total == 0:
        raise RuntimeError("music bed: the voiceover is silent — nothing to sit the bed under")
    return 10 * math.log10(energy / total)


def music_gain_db(music_path: Path, below_voice: float) -> float:
    """Gain that puts the bed ``below_voice`` LU under the LEVELED narration
    (the voice bus brings any voice to VOICE_TARGET_LUFS)."""
    bed, _ = measure_loudness(music_path)
    if bed == float("-inf"):
        raise RuntimeError(f"music bed is silent: {music_path}")
    return round(VOICE_TARGET_LUFS - below_voice - bed, 2)


def insert_gain_db(audio_path: Path) -> float:
    """Gain that brings an insert's speech to the leveled narration (VOICE_TARGET_LUFS):
    a newscast clip and a mañanera arrive 10 dB apart, the narrator never moves."""
    lufs, _ = measure_loudness(audio_path)
    if lufs == float("-inf"):
        raise RuntimeError(f"insert audio is silent: {audio_path}")
    return round(VOICE_TARGET_LUFS - lufs, 2)


def mix_audio(
    *,
    video_path: Path,
    voiceover_dir: Path,
    output_path: Path,
    auto_speed: bool = True,
    words_per_chunk: int = WORDS_PER_CHUNK,
    music_path: Path | None = None,
    music_below_voice: float = DEFAULT_MUSIC_BELOW_VOICE,
    inserts: Sequence[Insert] = (),
    sfx_path: Path | None = None,
    sfx_below_voice: float = DEFAULT_SFX_BELOW_VOICE,
    raw_voice: bool = False,
    voice_ceiling: float | None = None,
) -> Path:
    if not video_path.is_file():
        raise RuntimeError(f"video not found: {video_path}")
    if not voiceover_dir.is_dir():
        raise RuntimeError(f"voiceover dir not found: {voiceover_dir}")

    manifest = _load_manifest(voiceover_dir)
    entries = _resolve_phrases(voiceover_dir, manifest)
    _check_inserts(entries, inserts)
    voice_gains = (0.0, 0.0, 0.0) if raw_voice else voice_bus_gains(entries)
    voice_chain = raw_voice_chain(entries, voice_ceiling) if raw_voice else None
    music_db = 0.0
    if music_path is not None:
        if not music_path.is_file():
            raise RuntimeError(f"music not found: {music_path}")
        music_db = music_gain_db(music_path, music_below_voice)
    first_insert = len(entries) + 1 + (1 if music_path else 0)
    sfx_db = 0.0
    if sfx_path is not None:
        if not sfx_path.is_file():
            raise RuntimeError(f"sfx stem not found: {sfx_path}")
        sfx_db = music_gain_db(sfx_path, sfx_below_voice)
    filter_complex = _build_filter_complex(
        entries,
        auto_speed=auto_speed,
        music_input=len(entries) + 1 if music_path else None,
        music_db=music_db,
        video_duration=probe_duration(video_path),
        voice_gains=voice_gains,
        voice_chain=voice_chain,
        inserts=inserts,
        insert_inputs=[first_insert + k for k in range(len(inserts))],
        insert_gains=[insert_gain_db(ins.audio_path) for ins in inserts],
        sfx_input=first_insert + len(inserts) if sfx_path else None,
        sfx_db=sfx_db,
        insert_ceiling=voice_ceiling,
    )

    # -reinit_filter 0: a concat'd video whose clips carry different colour tags
    # (color_range unknown vs tv) made ffmpeg 8 re-initialise the graph mid-stream;
    # the trims broke and the video stopped at 19.1 s of 63.3 s, or the mix hung
    # (El cambiazo, 2026-10-07). stills_to_clips.py now tags every clip alike.
    args: list[str] = [
        ffmpeg_bin(),
        "-nostdin",
        "-y",
        "-reinit_filter", "0",
        "-i", str(video_path),
    ]
    for entry in entries:
        args.extend(["-i", str(entry.audio_path)])
    if music_path is not None:
        args.extend(["-i", str(music_path)])
    for ins in inserts:
        args.extend(["-i", str(ins.audio_path)])
    if sfx_path is not None:
        args.extend(["-i", str(sfx_path)])
    args.extend([
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        str(output_path),
    ])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    run(args)

    # Emit a clean subtitle file alongside the video.
    srt_path = output_path.with_suffix(".srt")
    _write_clean_srt(entries, srt_path, auto_speed=auto_speed, words_per_chunk=words_per_chunk)

    return output_path


def emit_srt_for_voiceover(
    *,
    voiceover_dir: Path,
    output_path: Path,
    auto_speed: bool = True,
    words_per_chunk: int = WORDS_PER_CHUNK,
) -> Path:
    """Emit a clean SRT for a voiceover bundle WITHOUT re-mixing audio.

    Useful when a clip's final-with-voiceover.mp4 was produced before SRT
    emission was wired in. Reads manifest + applies the same timeline math
    mix-audio uses, then writes the SRT to output_path.
    """
    manifest = _load_manifest(voiceover_dir)
    entries = _resolve_phrases(voiceover_dir, manifest)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return _write_clean_srt(
        entries, output_path, auto_speed=auto_speed, words_per_chunk=words_per_chunk,
    )
