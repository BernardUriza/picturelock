"""Parraleak's beak: levels, hold, lead, and the Whisper word gate (pure functions, no pixels)."""
import numpy as np

from picturelock.parrot import FPS, LEAD, beak_track, gated_beak, word_gate


def test_beak_opens_wide_on_loud_and_leads_the_sound():
    env = np.array([0.0] * 10 + [0.9] * 10 + [0.0] * 10)
    track = beak_track(env)
    assert max(track) == 2
    assert track.index(2) == 10 - LEAD  # opens LEAD frames before the sound (the hold already ran in the silence)


def test_beak_holds_and_does_not_chatter():
    env = np.array([0.0] * 5 + [0.9, 0.0] * 10 + [0.0] * 5)  # flickering loudness
    track = beak_track(env)
    runs, cur = [], 1
    for a, b in zip(track, track[1:]):
        if a == b:
            cur += 1
        else:
            runs.append(cur)
            cur = 1
    assert min(runs) >= 2


def test_half_open_on_mid_level():
    assert set(beak_track(np.array([0.0] * 5 + [0.35] * 10 + [0.0] * 5))) == {0, 1}


def test_word_gate_marks_only_the_words_with_margin():
    gate = word_gate([{"start": 1.0, "end": 1.5}], n=120, pad=0)
    on = np.flatnonzero(gate)
    assert on[0] == FPS - 1 and on[-1] == int(np.ceil(1.5 * FPS))


def test_beak_shut_in_a_pause_even_when_loud():
    n = 90
    env = np.full(n, 0.9)  # loud the whole time (a breath, a noise)
    beaks = gated_beak(env, word_gate([{"start": 0.0, "end": 1.0}], n, pad=0))
    assert any(beaks[:FPS]) and not any(beaks[FPS + 5:])
