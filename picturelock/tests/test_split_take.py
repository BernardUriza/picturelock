from __future__ import annotations

from pathlib import Path

from picturelock.split_take import Word, edge_flag, plan_cuts
from picturelock.transcribe import PhraseTranscript, _write_qa_report


def _words(spec: list[tuple[float, float]]) -> list[Word]:
    return [Word(s, e, f"w{i}") for i, (s, e) in enumerate(spec)]


def test_cuts_land_in_the_boundary_silence_never_inside_a_phrase() -> None:
    # phrase A = 3 words, phrase B = 4 words; B has a LONGER internal pause
    # (2.9-3.6) than the A|B boundary pause (1.2-1.6).
    words = _words([(0.0, 0.3), (0.3, 0.7), (0.7, 1.2),
                    (1.6, 2.0), (2.0, 2.9), (3.6, 4.0), (4.0, 4.5)])
    silences = [(1.2, 1.6), (2.9, 3.6)]
    a, b = plan_cuts(words, [3, 4], silences, duration=5.0)
    assert (a.first_word, a.last_word, b.first_word, b.last_word) == (0, 3, 3, 7)
    assert 1.2 < a.end <= 1.6 and 1.2 <= b.start < 1.6  # both edges inside the boundary silence
    assert b.end == 5.0  # no trailing silence: the take's end


def test_whisper_word_count_mismatch_is_mapped_proportionally() -> None:
    # Script says 2 + 2 words; Whisper split one word, hearing 5.
    words = _words([(0.0, 0.4), (0.4, 0.8), (0.8, 1.0), (1.5, 1.9), (1.9, 2.3)])
    a, b = plan_cuts(words, [2, 2], [(1.0, 1.5)], duration=2.5)
    assert a.last_word == b.first_word
    assert a.end <= 1.25 <= b.start


def test_no_silence_falls_back_to_the_gap_centre() -> None:
    words = _words([(0.0, 0.5), (0.6, 1.0)])
    a, b = plan_cuts(words, [1, 1], [], duration=1.2)
    assert a.end <= 0.55 <= b.start


def test_edges_come_from_the_audio_not_from_whisper_word_ends() -> None:
    """Regression: Whisper ended 'terminar' at 11.04 s while the voice ran to
    11.25 s; trimming on the word end clipped the last vowel."""
    words = _words([(10.0, 10.5), (10.5, 11.04), (11.56, 12.0), (12.0, 12.5)])
    a, b = plan_cuts(words, [2, 2], [(11.25, 11.56)], duration=13.0)
    assert a.end >= 11.25 + 0.1  # past the real end of speech
    assert b.start <= 11.56     # before the next onset


def test_a_short_pause_beats_whisper_times_when_the_boundary_has_no_long_silence() -> None:
    """Regression (La denuncia, 2026-10-07): Arbor ran "educarnos." into "Dice," with a 69 ms
    pause (16.009-16.078), under SILENCE_MIN, and Whisper gave "dice" zero length at 16.28.
    The midpoint fallback cut at 16.14, inside "Di|ce": the phrase aired as "…textual"."""
    words = [Word(15.42, 15.54, "a"), Word(15.54, 16.0, "educarnos"),
             Word(16.28, 16.28, "dice"), Word(16.28, 16.64, "textual")]
    short = [(15.6145, 15.668), (16.009, 16.078)]  # a /k/ gap inside "educarnos", then the real pause
    a, b = plan_cuts(words, [2, 2], [], duration=17.0, short_silences=short)
    assert a.end >= 16.009 and b.start <= 16.078  # the cut sits in the real pause
    assert not b.blind_start


def test_a_boundary_with_no_pause_at_all_is_flagged_blind() -> None:
    words = _words([(0.0, 0.5), (0.6, 1.0)])
    a, b = plan_cuts(words, [1, 1], [], duration=1.2)
    assert b.blind_start and not a.blind_start


def test_last_phrase_ends_at_the_trailing_silence_not_an_internal_gap() -> None:
    """Regression: a 280 ms stop-consonant gap inside 'públi|ca' (17.37-17.65)
    was read as the end of speech; the voice really ran to 18.09."""
    words = _words([(16.0, 16.4), (16.86, 16.94), (16.94, 17.28), (17.28, 17.84)])
    silences = [(16.45, 16.85), (17.37, 17.65), (18.09, 18.456)]
    (only,) = plan_cuts(words, [4], silences, duration=18.456)
    assert only.end >= 18.09 + 0.1


def test_qa_verdict_carries_the_split_flag_over_similarity(tmp_path: Path) -> None:
    """A clipped edge loses one word: similarity stays >= 85 % (PASS) while the phrase is
    broken. The split's flag must win the verdict column."""
    def t(pid: int, flag: str | None) -> PhraseTranscript:
        return PhraseTranscript(phrase_id=pid, expected_text="Dice, textual: al ser",
                                audio_path=tmp_path / "x.mp3", duration=1.0, segments=[],
                                full_text="textual al ser", similarity=0.9, words=[], flag=flag)
    _write_qa_report(tmp_path, {1: t(1, None), 2: t(2, "RE-RECORD (no pause before this phrase)")})
    rows = (tmp_path / "qa-report.md").read_text()
    assert "| 01 | 90.00% | 1.0s | PASS |" in rows
    assert "| 02 | 90.00% | 1.0s | RE-RECORD (no pause before this phrase) |" in rows


def test_text_anchors_beat_the_proportional_estimate_when_whisper_splits_numbers() -> None:
    """Regression (El turismo del fracaso, 2026-10-07): the Susurro Whisper writes "3,500" as
    "3 500" and "7.7" as "7 7"; eight such splits in a 535-word take pushed the proportional
    estimate up to 6 words past the real boundary, beyond BOUNDARY_SLACK, and the cuts clipped
    the first word of phrase after phrase ("Calía pide…"). The words Whisper did hear right are
    anchors: the estimate between them is interpolated, so a split number only shifts its own
    phrase, never the ones after it."""
    phrases = ["parada uno costó 3,500 de 1,556", "parada dos costó 6,570 de 118,796",
               "parada tres costó 2,400 de 36,500", "parada cuatro vale cien pesos fin"]
    heard = []
    for text in phrases:
        for tok in text.split():
            heard += tok.split(",") if "," in tok else [tok]   # Whisper splits the number
    assert len(heard) == 30  # 8 + 8 + 8 + 6: the proportional estimate for boundary 3 is 22
    # 0.2 s words with 0.05 s gaps; 0.5 s of silence at the three TRUE boundaries (8, 16, 24).
    words, silences, t = [], [], 0.0
    for i, tok in enumerate(heard):
        if i in (8, 16, 24):
            silences.append((t, t + 0.5))
            t += 0.5
        words.append(Word(t, t + 0.2, tok))
        t += 0.25
    counts = [len(p.split()) for p in phrases]
    spans = plan_cuts(words, counts, silences, duration=t + 0.2, phrase_texts=phrases)
    assert [s.first_word for s in spans] == [0, 8, 16, 24]
    assert not any(s.blind_start for s in spans)


def test_a_blind_cut_heard_whole_is_review_not_re_record() -> None:
    """A boundary with no pause is a sure defect only if the cut clipped something: when the
    per-phrase Whisper pass hears every word and the first word is the script's, the cut was
    clean and the row must not block verify_render (El turismo del fracaso, 2026-10-07)."""
    assert edge_flag(True, "Parada 2, Turquía. 732 castillos.", "Parada 2, Turquía. 732 castillos.").startswith("REVIEW")
    assert edge_flag(True, "Parada 2, Turquía. 732 castillos.", "2, Turquía. 732 castillos.").startswith("RE-RECORD")
    assert edge_flag(True, "Parada 2, Turquía. 732 castillos.", "Parada 2, Turquía. 732").startswith("RE-RECORD")
    assert edge_flag(True, "Parada 2, Turquía. Burj Al Babas: 732 castillos.",
                     "Parada 2, Turquía. Burjal Babas, 732 castillos.").startswith("REVIEW")  # merged token, edges whole
    # Whisper's spelling of a proper noun at an edge is not a clip (Hawái part 2, 2026-10-08)...
    assert edge_flag(True, "Hawaianos e isleños, sin casa.", "Hawaiianos e isleños, sin casa.").startswith("REVIEW")
    # ...but an eaten onset or ending still is.
    assert edge_flag(True, "Hawaianos e isleños, sin casa.", "waianos e isleños, sin casa.").startswith("RE-RECORD")
    assert edge_flag(True, "Hawaianos e isleños, sin casa.", "Hawaianos e isleños, sin ca.").startswith("RE-RECORD")
    assert edge_flag(False, "a b c", "a c").startswith("REVIEW (heard 2 of 3")
    assert edge_flag(False, "a b c", "a b").startswith("REVIEW (last word heard «b», script «c»")
    assert edge_flag(False, "a b c", "a b c") is None


# ---- Patch takes: re-record one phrase without a new full take (2026-10-09) -----------------

import json  # noqa: E402

import pytest  # noqa: E402

from picturelock import split_take as st  # noqa: E402
from picturelock.ffmpeg_runner import ffmpeg_bin, run  # noqa: E402
from picturelock.loudnorm import measure_loudness  # noqa: E402
from picturelock.transcribe import _read_per_phrase_json, _write_per_phrase_json  # noqa: E402

OLD = {"clip": "x-demo", "source": "split-take:x-arbor.mp3", "phrases": [
    {"id": 0, "start": 1.667, "end": 5.0, "text": "uno dos", "audioFile": "phrase-00.mp3",
     "recordedDurationSeconds": 1.0, "mimeType": "audio/mpeg"},
    {"id": 1, "start": 5.0, "end": 9.167, "text": "tres cuatro", "audioFile": "phrase-01.mp3",
     "recordedDurationSeconds": 1.0, "mimeType": "audio/mpeg"},
    {"id": 2, "start": 9.167, "end": 12.5, "text": "cinco seis", "audioFile": "phrase-02.mp3",
     "recordedDurationSeconds": 1.0, "mimeType": "audio/mpeg"},
]}


def test_merge_keeps_unpatched_phrases_and_the_regridded_slot() -> None:
    patch = [{"id": 1, "start": 99.0, "end": 100.0, "text": "tres y cuatro", "audioFile": "phrase-01.p.mp3",
              "recordedDurationSeconds": 1.4, "mimeType": "audio/mpeg", "take": "p.mp3"}]
    merged = st.merge_manifest(OLD, patch, [1])
    assert merged["phrases"][0] == OLD["phrases"][0] and merged["phrases"][2] == OLD["phrases"][2]
    one = merged["phrases"][1]
    assert (one["start"], one["end"]) == (5.0, 9.167)  # the bundle's fitted slot, not the script's
    assert one["text"] == "tres y cuatro" and one["audioFile"] == "phrase-01.p.mp3" and one["take"] == "p.mp3"
    assert OLD["phrases"][1]["text"] == "tres cuatro"  # pure: the input is untouched


def test_merge_inserts_a_phrase_added_after_the_take_in_id_order() -> None:
    old = {**OLD, "phrases": [OLD["phrases"][0], OLD["phrases"][2]]}
    merged = st.merge_manifest(old, [dict(OLD["phrases"][1])], [1])
    assert [p["id"] for p in merged["phrases"]] == [0, 1, 2]
    with pytest.raises(ValueError):
        st.merge_manifest(OLD, [], [1])


def test_loudness_gain_only_past_one_lu() -> None:
    assert st.loudness_gain(-20.0, [-20.5, -19.6]) == 0.0
    assert st.loudness_gain(-26.0, [-20.0, -20.0]) == 6.0
    assert st.loudness_gain(-20.0, []) == 0.0
    assert st.loudness_gain(-20.0, [float("-inf")]) == 0.0


def test_spoken_hash_ignores_case_and_punctuation_only() -> None:
    assert st.spoken_hash("Lección dos: ni admitir.") == st.spoken_hash("lección dos ni admitir")
    assert st.spoken_hash("Lección dos") != st.spoken_hash("Lección tres")


def test_per_phrase_json_keeps_the_split_flag(tmp_path: Path) -> None:
    """A QA report rebuilt from these files after a patch must not turn RE-RECORD into PASS."""
    t = PhraseTranscript(phrase_id=3, expected_text="a b", audio_path=tmp_path / "phrase-03.mp3",
                         duration=1.0, segments=[], full_text="a b", similarity=1.0, words=[],
                         flag="RE-RECORD (no pause before this phrase)")
    _write_per_phrase_json(tmp_path, 3, t)
    assert json.loads((tmp_path / "phrase-03.transcript.json").read_text())["flag"] == t.flag
    assert _read_per_phrase_json(tmp_path, 3).flag == t.flag


def _tone(out: Path, seconds: float, db: float) -> None:
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}",
         "-af", f"volume={db}dB", "-c:a", "libmp3lame", "-q:a", "2", str(out)])


def _take(out: Path, db: float) -> None:
    """Three 1 s 'phrases' with 0.5 s of silence between them (and around them)."""
    graph = (f"sine=frequency=220:duration=1,volume={db}dB[a];anullsrc=r=44100:cl=mono,atrim=0:0.5[s0];"
             f"sine=frequency=220:duration=1,volume={db}dB[b];anullsrc=r=44100:cl=mono,atrim=0:0.5[s1];"
             f"sine=frequency=220:duration=1,volume={db}dB[c];anullsrc=r=44100:cl=mono,atrim=0:0.5[s2];"
             "anullsrc=r=44100:cl=mono,atrim=0:0.3[s3];"
             "[s3][a][s0][b][s1][c][s2]concat=n=7:v=0:a=1[o]")
    run([ffmpeg_bin(), "-y", "-filter_complex", graph, "-map", "[o]", "-ar", "44100",
         "-c:a", "libmp3lame", "-b:a", "160k", str(out)])


def test_a_patch_take_replaces_only_the_kept_phrase(tmp_path: Path, monkeypatch) -> None:
    """Phrase 1 re-read with phrases 0 and 2 as context: only phrase 1 lands in the bundle, in
    its own file, at the bundle's slot, gained to its neighbours, REVIEW; the old flags stay."""
    bundle = tmp_path / "x-demo"
    bundle.mkdir()
    for p in OLD["phrases"]:
        _tone(bundle / p["audioFile"], 1.0, -6.0)
        _write_per_phrase_json(bundle, p["id"], PhraseTranscript(
            phrase_id=p["id"], expected_text=p["text"], audio_path=bundle / p["audioFile"], duration=1.0,
            segments=[], full_text=p["text"], similarity=1.0, words=[]))
        # Bundles split before this change carry no "flag" in their per-phrase files.
        path = bundle / f"phrase-{p['id']:02d}.transcript.json"
        d = json.loads(path.read_text())
        d.pop("flag", None)
        path.write_text(json.dumps(d))
    (bundle / "manifest.json").write_text(json.dumps(OLD))
    (bundle / "qa-report.md").write_text(
        "| Phrase | Similarity | Duration | Verdict |\n|---|---|---|---|\n"
        "| 00 | 100.00% | 1.0s | PASS |\n| 01 | 100.00% | 1.0s | PASS |\n"
        "| 02 | 100.00% | 1.0s | RE-RECORD (no pause before this phrase: the cut is on Whisper times) |\n")
    take = tmp_path / "patch-01.mp3"
    _take(take, -16.0)  # 10 dB quieter than the bundle

    texts = {0: "uno dos", 1: "tres y cuatro", 2: "cinco seis"}
    # Tones at 0.3-1.3, 1.8-2.8 and 3.3-4.3 s: the words Whisper "hears" sit inside them.
    take_words = [{"start": s, "end": e, "word": w} for s, e, w in [
        (0.3, 0.8, "uno"), (0.8, 1.3, "dos"),
        (1.8, 2.2, "tres"), (2.2, 2.4, "y"), (2.4, 2.8, "cuatro"),
        (3.3, 3.8, "cinco"), (3.8, 4.3, "seis")]]

    def fake_transcribe(path, language=None):
        if Path(path) == take:
            return [], " ".join(texts.values()), 4.8, take_words, "es"
        return [], texts[1], 1.0, [], "es"

    monkeypatch.setattr(st, "_transcribe_one", fake_transcribe)
    phrases = [{"id": i, "start": 0.0, "end": 1.0, "text": t, "spoken": t} for i, t in texts.items()]
    st.split_take(take_path=take, phrases=phrases, output_dir=bundle, language="es", keep_ids=[1])

    merged = json.loads((bundle / "manifest.json").read_text())
    assert merged["phrases"][0] == OLD["phrases"][0] and merged["phrases"][2] == OLD["phrases"][2]
    one = merged["phrases"][1]
    assert (one["start"], one["end"]) == (5.0, 9.167)
    assert one["audioFile"] == "phrase-01.patch-01.mp3" and one["take"] == "patch-01.mp3"
    assert one["text"] == "tres y cuatro" and one["spokenHash"] == st.spoken_hash("tres y cuatro")
    assert 9.0 <= one["gainDb"] <= 11.0
    assert abs(measure_loudness(bundle / one["audioFile"])[0] - measure_loudness(bundle / "phrase-00.mp3")[0]) <= 1.0
    assert (bundle / "phrase-01.mp3").is_file()  # the old audio stays on disk
    assert not (bundle / "phrase-00.patch-01.mp3").exists()  # context phrases are not cut
    qa = (bundle / "qa-report.md").read_text()
    assert "| 00 | 100.00% | 1.0s | PASS |" in qa
    assert "| 01 |" in qa and "REVIEW (patched from patch-01.mp3" in qa
    assert "| 02 | 100.00% | 1.0s | RE-RECORD (no pause before this phrase" in qa


def test_a_patch_needs_an_existing_bundle(tmp_path: Path) -> None:
    take = tmp_path / "t.mp3"
    _tone(take, 0.5, -6.0)
    with pytest.raises(RuntimeError, match="existing bundle"):
        st.split_take(take_path=take, phrases=[{"id": 1, "start": 0, "end": 1, "text": "a"}],
                      output_dir=tmp_path / "nope", keep_ids=[1])


def test_a_pause_that_starts_before_whispers_late_word_still_marks_the_boundary() -> None:
    """Regression (Zapotillo patch, 2026-10-09): Whisper put "tercero" at 5.32-5.88 and "Total"
    at 6.42, but the pause between them ran 5.13-6.06. It was discarded for starting before
    5.32; the cut fell on Whisper times and clipped "Total" to "Tal"."""
    words = [Word(4.76, 5.32, "al"), Word(5.32, 5.88, "tercero."), Word(6.42, 6.46, "Total"),
             Word(7.06, 7.16, "11")]
    a, b = plan_cuts(words, [2, 2], [(5.13, 6.06)], duration=8.0)
    assert not b.blind_start
    assert b.start <= 6.06          # before the real onset of "Total", not at Whisper's 6.42
    assert a.end >= 5.13            # the previous phrase keeps its last syllable


def test_a_pause_whisper_gave_to_the_next_word_is_not_lost_to_a_stop_consonant() -> None:
    """Regression (Outlast 2, 2026-11-05): Whisper ran "El" 26.06-26.54 across the pause at
    26.097-26.436. Discarded, the cut fell in the stop of "asesina|to" (25.921-25.974), and
    "to" aired a second later at the head of the next phrase."""
    words = [Word(25.42, 25.58, "un"), Word(25.58, 26.06, "asesinato."), Word(26.06, 26.54, "El"),
             Word(26.54, 27.06, "helicóptero")]
    a, b = plan_cuts(words, [2, 2], [(26.097, 26.436)], duration=28.0,
                     short_silences=[(25.921, 25.974), (26.097, 26.436)])
    assert a.end >= 26.097           # the phrase keeps "-to"
    assert b.start >= 26.097         # the next one opens on "El", not on "-to"


def test_a_stop_inside_the_next_word_is_not_taken_for_the_boundary() -> None:
    """The slack is short on purpose: a gap well inside the next word stays out of the search."""
    words = [Word(0.0, 1.0, "uno"), Word(1.2, 2.0, "pública"), Word(2.1, 2.5, "fin")]
    a, b = plan_cuts(words, [1, 2], [(1.6, 1.8)], duration=3.0)
    assert not 1.6 <= b.start <= 1.8


def test_a_boundary_heard_word_for_word_is_not_moved_to_a_longer_pause() -> None:
    """Regression (marcha, 2026-10-20): Arbor read "en su canal: Ejemplar. Cerca de" with no
    pause at the colon and a long one after "Ejemplar."; the ±1-word search took the longer
    pause and "Ejemplar" aired at the end of the previous phrase. Both sides of the boundary
    were heard exactly, so the cut stays on it (blind, flagged for a listen)."""
    phrases = ["el gobernador en su canal", "ejemplar cerca de diez mil"]
    heard = "el gobernador en su canal ejemplar cerca de diez mil".split()
    spec = [(0.0, 0.2), (0.25, 0.6), (0.65, 0.75), (0.8, 0.9), (0.95, 1.3),
            (1.32, 1.8),                       # "ejemplar" runs straight on from "canal"
            (2.4, 2.7), (2.75, 2.85), (2.9, 3.1), (3.15, 3.4)]
    words = [Word(s, e, w) for (s, e), w in zip(spec, heard)]
    a, b = plan_cuts(words, [5, 5], [(1.8, 2.4)], duration=3.6, phrase_texts=phrases)
    assert (a.last_word, b.first_word) == (5, 5)
    assert b.blind_start


def test_phrase_mp3s_are_encoded_at_48k_whatever_the_take_rate() -> None:
    # A 24 kHz take at -q:a 2 became ~60 kbps MPEG-2 layer III and hissed on every word
    # (queretaro-2, 2026-11-05).
    from picturelock.split_take import MP3_OUT
    assert MP3_OUT[MP3_OUT.index("-ar") + 1] == "48000"


# niebla phrase 26, 2026-11-16: the script ends «…quedó parcialmente sin efectos.», the cut audio
# was heard «…sin efecto.» at 0.957 similarity and the row said PASS.
NIEBLA_26 = ("El Archipiélago también perdió protección en los juzgados. En marzo de 2024, unos "
             "particulares ganaron amparos y la declaratoria quedó parcialmente sin efectos.")
NIEBLA_26_HEARD = ("El archipiélago también perdió protección en los juzgados. En marzo de 2024 unos "
                   "particulares ganaron amparos y la declaratoria quedó parcialmente sin efecto.")


def test_a_clipped_final_sibilant_is_review_even_when_the_cut_had_a_pause() -> None:
    flag = edge_flag(False, NIEBLA_26, NIEBLA_26_HEARD)
    assert flag == ("REVIEW (last word heard «efecto», script «efectos»: the cut may clip the ending; listen)")
    assert edge_flag(False, NIEBLA_26, NIEBLA_26_HEARD.replace("efecto.", "efectos.")) is None
    assert edge_flag(False, "Llegaron los turistas.", "Ron los turistas.").startswith("REVIEW (first word heard «Ron»")
    # A number Whisper spells out is not a clipped edge.
    assert edge_flag(False, "En marzo de 2024", "En marzo de dos mil veinticuatro") is None


def _sibilant_take(out: Path) -> None:
    """0.3 s silence, 1 s voiced tone, a 0.15 s /s/ (white noise above 4 kHz, peaks under -38 dB,
    so silencedetect calls it silence), 0.6 s silence, 1 s tone, 0.3 s silence."""
    graph = ("anullsrc=r=48000:cl=mono,atrim=0:0.3[s0];"
             "sine=frequency=220:duration=1:sample_rate=48000,volume=-6dB[a];"
             "anoisesrc=d=0.15:c=white:a=0.008:r=48000,highpass=f=4500,highpass=f=4500[f];"
             "anullsrc=r=48000:cl=mono,atrim=0:0.6[s1];"
             "sine=frequency=220:duration=1:sample_rate=48000,volume=-6dB[b];"
             "anullsrc=r=48000:cl=mono,atrim=0:0.3[s2];"
             "[s0][a][f][s1][b][s2]concat=n=6:v=0:a=1[o]")
    run([ffmpeg_bin(), "-y", "-filter_complex", graph, "-map", "[o]", "-c:a", "pcm_s16le", str(out)])


def test_the_end_pad_goes_after_a_measured_fricative_tail(tmp_path: Path) -> None:
    """The same case at the cut: the pause silencedetect finds starts at the /s/, so PAD_AFTER
    alone ends the phrase 150 ms in, at the tail of the /s/. The tail is measured and kept."""
    take = tmp_path / "take.wav"
    _sibilant_take(take)
    silences = st.detect_silences(take)
    assert any(abs(s - 1.3) < 0.03 for s, _ in silences)  # the /s/ counts as silence
    words = [Word(0.3, 0.8, "sin"), Word(0.8, 1.3, "efectos."), Word(2.05, 2.55, "Uno"), Word(2.55, 3.05, "dos")]
    texts = ["sin efectos.", "Uno dos"]
    spans = plan_cuts(words, [2, 2], silences, duration=3.35,
                      short_silences=st.detect_silences(take, st.SHORT_SILENCE_MIN), phrase_texts=texts)
    assert spans[0].end == pytest.approx(1.3 + st.PAD_AFTER, abs=0.03)
    kept = st.keep_fricative_tails(take, spans, words, texts)
    assert kept[0].end >= 1.45 + st.PAD_AFTER - 0.03     # after the /s/ ends at 1.45 s
    assert kept[0].end <= kept[1].start + st.PAD_BEFORE  # never past the pause
    assert kept[1] == spans[1]                            # «dos» ends in s but no tail: unchanged
    # A word without a fricative ending is never moved.
    plain = st.keep_fricative_tails(take, spans, words, ["sin efecto.", "Uno dos"])
    assert plain[0] == spans[0]


def test_fricative_tail_end_needs_a_run_of_quiet_frames() -> None:
    assert st.fricative_tail_end([-40, -42, -70, -45, -70, -70, -70], 1.0) == pytest.approx(1.04)
    assert st.fricative_tail_end([-80, -80, -80], 2.0) == 2.0
    assert st.ends_in_fricative("efectos.") and st.ends_in_fricative("Ruiz") and st.ends_in_fricative("sandwich")
    assert not st.ends_in_fricative("efecto")


def test_a_sentence_ends_on_its_pause_not_on_a_stop_inside_its_last_word() -> None:
    """Regression (vidrios, 2026-11-17): Whisper times shifted a word and the boundary took the
    0.135 s closure in «oc|tubre» over the 0.47 s pause after it; «tubre» aired at the head of
    the next phrase. A phrase ending a sentence ends on the longer pause right after."""
    phrases = ["la marcha del 11 de octubre.", "Sobre el 18"]
    heard = "la marcha del 11 de octubre Sobre el 18".split()
    spec = [(218.8, 219.06), (219.06, 219.24), (219.24, 219.34), (219.34, 219.68),
            (219.68, 219.8), (219.8, 219.95),   # Whisper ends «octubre» inside the word
            (219.95, 220.9), (220.94, 221.1), (221.1, 221.56)]
    words = [Word(s, e, w) for (s, e), w in zip(spec, heard)]
    sil = [(219.806, 219.942), (220.257, 220.731)]
    a, b = plan_cuts(words, [6, 3], sil, duration=222.0, phrase_texts=phrases)
    assert a.end >= 220.257          # «octubre» whole in its phrase
    assert b.start >= 220.6          # the next one opens on «Sobre»


def test_a_phrase_without_a_full_stop_keeps_its_chosen_pause() -> None:
    phrases = ["la marcha del 11 de octubre", "sobre el 18"]
    heard = "la marcha del 11 de octubre sobre el 18".split()
    spec = [(218.8, 219.06), (219.06, 219.24), (219.24, 219.34), (219.34, 219.68),
            (219.68, 219.8), (219.8, 219.95), (219.95, 220.9), (220.94, 221.1), (221.1, 221.56)]
    words = [Word(s, e, w) for (s, e), w in zip(spec, heard)]
    a, _ = plan_cuts(words, [6, 3], [(219.806, 219.942), (220.257, 220.731)], duration=222.0,
                     phrase_texts=phrases)
    assert a.end < 220.257


def test_a_reencoded_take_is_refused():
    from picturelock.split_take import take_quality_problem
    assert take_quality_problem("mp3", 61_451) is not None  # la-penal, 2026-12-04: joined to a 61 kbps MP3
    assert take_quality_problem("mp3", 160_000) is None     # Arbor's own file
    assert take_quality_problem("pcm_s16le", None) is None  # lossless join
