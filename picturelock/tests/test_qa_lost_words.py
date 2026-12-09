"""A phrase that swallows words must not pass on similarity (IMSS, 2026-10-21).

Phrase 1 at 1.1×: "te atiende el parto" was heard as "y a fin del parto"; similarity 0.851
cleared the 0.85 PASS bar and the video was uploaded with the verb missing. The texts below are
the script and what Whisper heard in that file.
"""

from __future__ import annotations

from pathlib import Path

from picturelock.transcribe import PhraseTranscript, lost_runs, verdict

SCRIPT = "Capítulo 1: el casero. El Seguro Social nació en 1943. Te atiende el parto, te presta el teatro y, al final, te vela."
SWALLOWED = "CAPÍTULO 1 EL CASERO El Seguro Social nació en 1943, y a fin del parto, te presta el teatro y al final te vela."
PATCHED = "CAPÍTULO 1 EL CASERO El Seguro Social nació en 1943. Te atiende el parto, te presta el teatro y al final, te vela."


def _t(heard: str, similarity: float, flag: str | None = None) -> PhraseTranscript:
    return PhraseTranscript(phrase_id=1, expected_text=SCRIPT, audio_path=Path("phrase-01.t110.mp3"),
                            duration=7.0, segments=[], full_text=heard, similarity=similarity,
                            words=[], flag=flag)


def test_the_swallowed_verb_is_a_lost_run() -> None:
    assert lost_runs(SCRIPT, SWALLOWED) == ["te atiende el"]


def test_a_lost_run_turns_a_pass_into_review() -> None:
    assert verdict(_t(SWALLOWED, 0.851)) == "REVIEW (lost: «te atiende el»)"


def test_the_patched_phrase_passes() -> None:
    assert lost_runs(SCRIPT, PATCHED) == []
    assert verdict(_t(PATCHED, 1.0)) == "PASS"


def test_one_word_spelled_differently_is_not_a_loss() -> None:
    assert lost_runs("le dejaron un adeudo de agua", "le dejaron una adeudo de agua") == []


def test_a_split_take_flag_still_wins() -> None:
    assert verdict(_t(PATCHED, 1.0, flag="RE-RECORD (clipped start)")) == "RE-RECORD (clipped start)"
    assert verdict(_t(SWALLOWED, 0.851, flag="RE-RECORD (clipped start)")) == \
        "RE-RECORD (lost: «te atiende el» · clipped start)"


PATCH_FLAG = "REVIEW (patched from patch-03.mp3: listen to the seams with the phrases around it)"


def test_similarity_and_lost_words_win_over_a_softer_flag() -> None:
    """niebla, 2026-11-16: the flag was returned before similarity was looked at, so a patched
    phrase at 0.53 (a RE-RECORD) read REVIEW. The flag joins the verdict, never lowers it."""
    v = verdict(_t("el seguro social", 0.53, flag=PATCH_FLAG))
    assert v.startswith("RE-RECORD (") and "patched from patch-03.mp3" in v
    v = verdict(_t("el seguro social", 0.53, flag="REVIEW (heard 3 of 21 words: listen to the edges)"))
    assert v.startswith("RE-RECORD (") and "heard 3 of 21 words" in v
    # A lost run keeps its "REVIEW (lost" prefix, the one `transcribe --qa-only` exits 1 on.
    v = verdict(_t(SWALLOWED, 0.851, flag=PATCH_FLAG))
    assert v.startswith("REVIEW (lost: «te atiende el»") and "patched from" in v
    # A clean phrase with a flag is the flag, as before.
    assert verdict(_t(PATCHED, 1.0, flag=PATCH_FLAG)) == PATCH_FLAG
    assert verdict(_t(PATCHED, 0.70)) == "REVIEW"


def test_a_number_spelled_out_is_not_a_loss() -> None:
    assert lost_runs("pagué 4,779.24 pesos", "pagué cuatro mil setecientos setenta y nueve punto veinticuatro pesos") == []


def test_a_number_nobody_said_is_a_loss() -> None:
    assert lost_runs("acepté los 15,455 pesos que quedaban", "acepté los pesos que quedaban") == ["15 455"]


def test_words_joined_by_whisper_are_not_a_loss() -> None:
    """vidrios phrase 12, 2026-11-17: «con firma cada 15 días» came back «confirma cada 15 días».
    Same letters, same sound, one space fewer: spelling, not a swallowed word. A real loss still is."""
    expected = "Siguen el proceso en libertad, con firma cada 15 días durante 6 meses."
    assert lost_runs(expected, "Siguen el proceso en libertad, confirma cada 15 días durante seis meses.") == []
    assert lost_runs(expected, "Siguen el proceso en libertad, cada 15 días durante seis meses.") == ["con firma"]


def test_accent_and_plural_spellings_are_not_lost():
    # multas, 2026-11-29: both phrases were said in full; Whisper wrote them its own way.
    assert lost_runs("de estos oficios no sale por qué no multan", "de estos oficios no sale porque no multan") == []
    assert lost_runs("fíjate qué curioso, sí se respetan", "fíjate que curiosos, sí se respetan") == []
    assert lost_runs("que te atiende el doctor", "que y a fin del doctor") == ["te atiende el"]


def test_a_join_that_blurs_the_seam_is_not_lost():
    """niebla-short-5, 2026-12-03: «en Briones» came back «Embriones» (n -> m before b), twice.
    The run was said; a swallowed run joined into a different word still is a loss."""
    assert lost_runs("y en Briones sancionó la tala", "y Embriones sancionó la tala") == []
    assert lost_runs("En Briones, cuatro años después", "Embriones, cuatro años después") == []
    assert lost_runs("que te atiende el doctor", "que y a fin del doctor") == ["te atiende el"]
    assert lost_runs("y en Briones sancionó la tala", "y sancionó la tala") == ["en briones"]


def test_percent_and_mixed_numbers_are_not_lost():
    """imss-120, 2026-12-08: Arbor said «cuarenta y uno por ciento» and «mil noventa y dos»; Whisper
    wrote «41%» and «1,092». Same words. A percent or a number really dropped is still a loss."""
    assert lost_runs("381 reparaciones concluidas y 41 por ciento.", "381 reparaciones concluidas y 41%.") == []
    assert lost_runs("la lámina dice 45 por ciento y mil 92 acciones", "la lámina dice 45% y 1,092 acciones") == []
    assert lost_runs("la lámina dice 45 por ciento y mil 92 acciones", "la lámina dice y acciones") != []


EJIDO = "Un mes después, la asamblea del ejido votó 36 a favor."
EJIDO_SEGMENT = "Un mes después, la Asamblea de Elegido votó 36 a favor."


def _words(text: str) -> list[dict]:
    return [{"word": w, "start": 0.0, "end": 0.1} for w in text.split()]


def test_a_run_the_word_stamps_heard_is_not_lost() -> None:
    """gobekli-ixtepete 2026-12-09: the segment text read «de Elegido», the word stamps «del ejido»."""
    t = PhraseTranscript(phrase_id=12, expected_text=EJIDO, audio_path=Path("phrase-12.mp3"), duration=5.0,
                         segments=[], full_text=EJIDO_SEGMENT, similarity=0.9, words=_words(EJIDO))
    assert verdict(t) == "PASS"


def test_a_run_missing_from_the_word_stamps_too_stays_lost() -> None:
    t = PhraseTranscript(phrase_id=1, expected_text=SCRIPT, audio_path=Path("p.mp3"), duration=7.0,
                         segments=[], full_text=SWALLOWED, similarity=0.851, words=_words(SWALLOWED))
    assert verdict(t) == "REVIEW (lost: «te atiende el»)"
