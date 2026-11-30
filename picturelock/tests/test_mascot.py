from __future__ import annotations

import json
from pathlib import Path

import pytest

from picturelock.mascot import (
    appearances, build_sprites, registration_ok, viseme_track, word_visemes,
)

CAT = Path(__file__).resolve().parents[1] / "mascot" / "cat.json"
needs_cat = pytest.mark.skipif(not CAT.exists(), reason="mascot/cat.json not in this checkout")


@needs_cat
def test_mouths_never_touch_a_pixel_outside_the_mouth_box() -> None:
    """The cat must stay the drawing: only its mouth changes (B's lower lip once leaked 2 px)."""
    s = build_sprites(CAT)
    assert set(s.mouths) == {"X", "A", "B", "C", "D", "E", "F", "G",
                             "L1", "L2"}                             # + the laugh (no yawn)
    assert registration_ok(s) == []
    assert s.plate.shape == s.eyes_open.shape == s.eyes_closed.shape


def test_spanish_spelling_to_mouth_shapes() -> None:
    assert [v for v, _ in word_visemes("Hawái")] == ["D", "B", "D", "B"]   # h silent, w -> B
    assert [v for v, _ in word_visemes("bienvenidos")][:2] == ["A", "B"]  # b closes the lips
    assert [v for v, _ in word_visemes("uno")] == ["F", "B", "E"]
    assert [v for v, _ in word_visemes("fuego")][0] == "G"
    assert word_visemes("¿") == []


def test_track_follows_whisper_times_and_script_letters() -> None:
    words = [{"start": 0.0, "end": 0.5, "word": "Hola"}, {"start": 1.0, "end": 1.4, "word": "mamá"}]
    t = viseme_track(words, ["Hola", "mamá"], frames=60)
    # 2 frames ahead of the sound: "Hola" ends at frame 13, "mamá" starts at 28.
    assert t[13:15] == ["C", "C"]            # a long pause: relaxed (D -> C) for 2 frames...
    assert set(t[15:28]) == {"X"}            # ...then the rest mouth
    assert t[28] == "A" and "D" in t[28:40]  # the m closes the lips on time, not late
    assert set(t[45:]) == {"X"}
    # no single-frame flicker anywhere
    assert all(not (t[i] != t[i - 1] and t[i] != t[i + 1]) for i in range(1, len(t) - 1))


def test_short_pauses_hold_or_relax_the_mouth_instead_of_snapping_shut() -> None:
    """Closing between every word is what read as flapping (Rhubarb's pauseAnimation.cpp)."""
    def gap_after_ya(gap_s: float) -> list[str]:
        words = [{"start": 0.0, "end": 0.4, "word": "ya"},
                 {"start": 0.4 + gap_s, "end": 0.8 + gap_s, "word": "ya"}]
        t = viseme_track(words, ["ya", "ya"], frames=60, lead=0)
        return t[12:12 + round(gap_s * 30)]
    assert set(gap_after_ya(0.1)) == {"D"}   # 3 frames: keep the open mouth
    assert set(gap_after_ya(0.3)) == {"C"}   # 9 frames: relaxed, still not closed
    assert gap_after_ya(0.6)[-1] == "X"      # 18 frames: a real pause closes


def test_every_shape_holds_two_frames() -> None:
    words = [{"start": 0.0, "end": 0.12, "word": "pía"}, {"start": 0.12, "end": 0.5, "word": "uno"}]
    t = viseme_track(words, ["pía", "uno"], frames=30)
    runs = [len(list(g)) for _, g in __import__("itertools").groupby(t)]
    assert min(runs[1:-1]) >= 2


def test_count_mismatch_falls_back_to_whisper_words() -> None:
    words = [{"start": 0.0, "end": 0.3, "word": "mmm"}]
    t = viseme_track(words, ["dos", "palabras"], frames=12)
    assert t[0] == "A"


def test_appearances_alternate_sides_and_refuse_overlap() -> None:
    m = {"phrases": [
        {"id": 0, "start": 3.0, "end": 10.0, "recordedDurationSeconds": 6.0},
        {"id": 1, "start": 10.0, "end": 20.0, "recordedDurationSeconds": 8.0},
        {"id": 2, "start": 20.0, "end": 25.0, "recordedDurationSeconds": 4.0},
    ]}
    a = appearances(m, [[0, 1], [2]])
    assert [x.side for x in a] == ["right", "left"]
    assert a[0].start == pytest.approx(2.7) and a[0].end == pytest.approx(18.35)
    with pytest.raises(ValueError):
        appearances(m, [[0], [0, 1]])               # a shared phrase is a real mistake
    full = {"phrases": [{"id": i, "start": 3.0 + 5 * i, "end": 8.0 + 5 * i, "recordedDurationSeconds": 5.0}
                        for i in range(3)]}         # the voice fills each slot (vidrios 15 + 16)
    touching = appearances(full, [[0], [1], [2]])  # neighbours overlap only by the lead-in
    assert [x.phrases for x in touching] == [(0, 1, 2)]
    assert [x.side for x in touching] == ["right"]
    with pytest.raises(ValueError):
        appearances(m, [[7]])


def test_appearance_never_starts_before_the_video() -> None:
    """Phrase 0 slotted at 0.0 under a Short's cover (2026-10-21, marcha-short-infiltrados): the
    lead-in put the first show at -0.3 s, render_mascot emitted its 9 phantom frames from frame 0,
    and every later cat frame ran 0.3 s late: mouths behind the voice, exits onto the receipts."""
    m = {"phrases": [{"id": 0, "start": 0.0, "end": 5.0, "recordedDurationSeconds": 4.0}]}
    assert appearances(m, [[0]])[0].start == 0.0


@needs_cat
def test_render_puts_the_cat_on_and_keeps_the_frame_count(tmp_path: Path) -> None:
    from picturelock.ffmpeg_runner import ffmpeg_bin, run
    from picturelock.mascot import render_mascot
    import subprocess

    video = tmp_path / "in.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=0x3060a0:s=640x360:r=30:d=4",
         "-f", "lavfi", "-i", "sine=frequency=300:duration=4", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(video)])
    bundle = tmp_path / "vo"
    bundle.mkdir()
    (bundle / "manifest.json").write_text(json.dumps({"phrases": [
        {"id": 0, "start": 0.5, "end": 3.5, "recordedDurationSeconds": 2.0, "spoken": "Hola mamá"}]}))
    (bundle / "phrase-00.transcript.json").write_text(json.dumps({"words": [
        {"start": 0.0, "end": 0.6, "word": "Hola"}, {"start": 0.8, "end": 1.6, "word": "mamá"}]}))
    out = render_mascot(video=video, voiceover=bundle, groups=[[0]], geometry=CAT,
                        output=tmp_path / "cat.mp4")
    n = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v",
                        "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(out)],
                       capture_output=True, text=True, check=True).stdout.strip()
    assert n == "120"

    def corner(t: float) -> float:
        raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1",
                              "-vf", "crop=200:150:440:210,scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True, check=True).stdout
        return raw[0]

    assert corner(0.1) < 120            # blue background: no cat yet
    assert corner(1.5) > 140            # the white head is in the corner while it speaks

    # Idempotent and tidy: no frames left behind, and a re-run plans, finds the overlay cached
    # and renders nothing.
    assert not list((tmp_path / ".mascot-cat" / "frames").glob("*.png"))
    stamp = out.stat().st_mtime_ns
    render_mascot(video=video, voiceover=bundle, groups=[[0]], geometry=CAT, output=out)
    assert out.stat().st_mtime_ns == stamp
    assert not list((tmp_path / ".mascot-cat" / "frames").glob("*.png"))


def test_placement_landscape_corners_vs_portrait_side_peek() -> None:
    from picturelock.mascot import placement
    land = placement(1920, 1080, 500, 480, 0.16)
    assert land["sides"] == ("right", "left") and land["axis"] == "y"
    assert land["y"] == 1080 - round(480 * 0.84)            # a slice of the head past the bottom
    assert land["x_right"] + 500 > 1920 and land["x_left"] < 0
    port = placement(1178, 2556, 520, 500, 0.16, caption_px=170)
    assert port["sides"] == ("left",) and port["axis"] == "x"  # never under the Shorts rail
    ui = round(2556 * 0.25) + round(2556 * 0.015)
    assert port["y"] + 500 == 2556 - ui - 170                # bottom on top of the caption block
    assert port["y"] > 2556 * 0.4                            # and still in the lower half


def test_spring_entrance_overshoots_settles_and_the_exit_dips_first() -> None:
    from picturelock.mascot_motion import presence, spring
    assert spring(0) == 0
    peak = max(spring(t / 100) for t in range(100))
    assert 1.08 < peak < 1.2                  # a visible overshoot, not a wobble
    assert abs(spring(1.0) - 1) < 0.02        # settled
    p = presence(90, 30)
    assert p[0] == 0 and abs(p[-1]) < 1e-9     # out of the edge and back in
    assert max(p[-10:]) > p[-11]              # the dip back in before it leaves


def test_squash_keeps_the_area() -> None:
    from picturelock.mascot_motion import presence, squash_stretch
    sq = squash_stretch(presence(60, 30), 30)
    assert (abs(sq.along * sq.across - 1) < 1e-9).all()
    assert sq.along.max() > 1.05 and sq.along.min() < 0.97   # stretched in flight, squashed on top


def test_nods_land_on_the_loudest_words() -> None:
    import numpy as np
    from picturelock.mascot_motion import NOD_LEAD, nod_track, stress_peaks
    sr = 16000
    t = np.arange(sr * 2) / sr
    audio = 0.05 * np.sin(2 * np.pi * 200 * t)
    audio[(t > 1.2) & (t < 1.4)] *= 8                      # the stressed word
    words = [{"start": 0.1, "end": 0.5}, {"start": 0.6, "end": 1.0}, {"start": 1.1, "end": 1.6}]
    peaks = stress_peaks(audio.astype(np.float32), sr, words, keep=0.3)
    assert len(peaks) == 1 and 1.2 <= peaks[0][0] <= 1.4
    track = nod_track(60, [(30, 1.0)])
    assert track[: 30 - NOD_LEAD].max() == 0               # starts ~130 ms before the stress
    assert 30 <= int(track.argmax()) <= 34                 # apex ~100 ms after it


def test_blinks_close_fast_open_slow_and_use_the_pauses() -> None:
    import random
    from picturelock.mascot_motion import BLINK, blink_track
    lids = blink_track(300, [100], 30, random.Random(1))
    assert lids[100:105] == list(BLINK)
    starts = [i for i in range(1, 300) if lids[i] == "half" and lids[i - 1] == "open"]
    assert all(b - a >= 36 for a, b in zip(starts, starts[1:]))       # >= 1.2 s apart
    assert all(b - a <= 4.0 * 30 + 5 for a, b in zip([0] + starts, starts))  # never a 4 s stare


def test_gaze_leaves_the_viewer_only_while_talking() -> None:
    import random
    from picturelock.mascot_motion import gaze_track
    words = [(s, s + 8) for s in range(0, 300, 10)] + [(400, 410)]
    g = gaze_track(450, words, 30, random.Random(2))
    assert any(g[:300])                           # glances mid-sentence
    assert not any(g[300:400])                    # the pause is back on the viewer


def test_faces_spec_is_checked() -> None:
    from picturelock.mascot_motion import parse_faces
    assert parse_faces({"_doc": "x", "7": "wide@3", "9": "deadpan"}) == {7: ("wide", 3), 9: ("deadpan", None)}
    with pytest.raises(ValueError):
        parse_faces({"3": "angry"})


@needs_cat
def test_eye_parts_add_up_to_the_drawing_and_the_pupil_moves() -> None:
    import numpy as np
    from picturelock.mascot import face, _over
    s = build_sprites(CAT)
    neutral = _over(_over(s.plate, s.eyes_open), s.mouths["X"])
    assert np.abs(face(s, "X").astype(int) - neutral).max() <= 1     # same cat at rest
    look = face(s, "X", gaze=-22)
    x0, y0, x1, y1 = s.mouth_box
    assert (look[y0:y1, x0:x1] == neutral[y0:y1, x0:x1]).all()       # only the eyes moved
    assert (look != neutral).any()
    for lid in ("half", "closed"):
        assert face(s, "D", lid=lid).shape == neutral.shape
    wide = face(s, "X", pupil="round", eye_scale=1.14)
    assert wide[..., :3].astype(int).sum() < neutral[..., :3].astype(int).sum()   # more ink: big pupils


def test_deadpan_keeps_the_cat_for_the_stare() -> None:
    m = {"phrases": [{"id": 0, "start": 1.0, "end": 9.0, "recordedDurationSeconds": 4.0}]}
    plain = appearances(m, [[0]])[0]
    stare = appearances(m, [[0]], deadpan=frozenset({0}))[0]
    assert stare.end - plain.end == pytest.approx(50 / 30)


def test_the_laugh_takes_a_word_index_like_wide_and_the_yawn_is_gone() -> None:
    from picturelock.mascot import gesture_start
    from picturelock.mascot_motion import gesture, parse_faces
    assert parse_faces({"4": "laugh@5", "5": "laugh", "6": "wide@3"}) == {
        4: ("laugh", 5), 5: ("laugh", None), 6: ("wide", 3)}
    # Bernard 2026-10-21: the yawn is not a natural expression; it no longer exists.
    for bad in ("yawn", "yawn@2", "laugh@1.5", "laugh@soon", "laugh@-1"):
        with pytest.raises(ValueError):
            parse_faces({"4": bad})
    with pytest.raises(ValueError):
        gesture("yawn")
    words = [{"start": 0.1, "end": 0.4}, {"start": 0.6, "end": 0.9}, {"start": 1.3, "end": 1.7}]
    assert gesture_start(words, None) == 0.0              # no @: the phrase start
    assert gesture_start(words, 1) == 0.6                 # Whisper's start of word 1
    assert gesture_start(words, 9) == 1.3                 # clamped to the last word


def test_laugh_hops_at_six_to_eight_hertz() -> None:
    import numpy as np
    from picturelock.mascot_motion import gesture
    g = gesture("laugh")
    assert 1.5 <= len(g) / 30 <= 2.0
    landings = [i for i in range(1, len(g) - 1) if g.lift[i] < g.lift[i - 1] and g.lift[i] <= g.lift[i + 1]]
    hops = [i for i in range(1, len(g) - 1) if g.lift[i] > g.lift[i - 1] and g.lift[i] >= g.lift[i + 1]
            and g.lift[i] > 0.5 * g.lift.max()]
    assert 3 <= len(hops) <= 5
    gaps = np.diff(hops) / 30
    assert all(1 / 8 <= d <= 1 / 6 for d in gaps)
    assert landings and g.sy.min() < 1                              # squashed on a landing
    assert set(g.lid[:len(hops) * 4]) == {"laugh"} and {"L1", "L2"} <= set(g.mouth)
    assert g.mouth[-1] == "X" and g.lid[-1] == "open"


def _gesture_scene(tmp_path: Path, face: str):
    from picturelock.mascot import act, gesture_start
    m = {"phrases": [{"id": 0, "start": 1.0, "end": 9.0, "recordedDurationSeconds": 3.0,
                      "spoken": "a a a a a a a a"}]}
    (tmp_path / "phrase-00.transcript.json").write_text(json.dumps({"words": [
        {"start": 0.25 * i, "end": 0.25 * i + 0.2, "word": "a"} for i in range(8)]}))
    from picturelock.mascot_motion import parse_faces
    faces = parse_faces({"0": face})
    words = json.loads((tmp_path / "phrase-00.transcript.json").read_text())["words"]
    show = appearances(m, [[0]], until={0: gesture_start(words, faces[0][1]) + 2.5})[0]
    n = round((show.end - show.start) * 30)
    return show, act(show, m, tmp_path, faces, n, "right", "y", 300, 400)


def test_laugh_overrides_the_voice_mouth_and_the_eyes(tmp_path: Path) -> None:
    show, a = _gesture_scene(tmp_path, "laugh@2")
    f0 = round((1.0 - show.start + 0.5) * 30)                     # word 2 starts 0.5 s in
    assert a.vis[f0 - 1] in "ABCDEFG" and a.vis[f0 - 1] != "X"     # talking ("a" -> D) before
    assert a.vis[f0:f0 + 20] and set(a.vis[f0:f0 + 20]) <= {"L1", "L2"}   # the laugh owns the mouth
    assert set(a.lid[f0:f0 + 20]) == {"laugh"} and not any(a.gaze[f0:f0 + 20])
    assert a.face[f0] == "laugh" and a.face[f0 - 1] is None
    rest = [p.dy for p in a.poses[f0 - 10:f0]]
    assert min(p.dy for p in a.poses[f0:f0 + 20]) < min(rest)      # the head hops up


def test_a_laugh_keeps_the_cat_on_screen_until_it_ends(tmp_path: Path) -> None:
    m = {"phrases": [{"id": 0, "start": 1.0, "end": 9.0, "recordedDurationSeconds": 3.0}]}
    plain = appearances(m, [[0]])[0]
    laugh = appearances(m, [[0]], until={0: 3.2 + 1.8})[0]
    assert laugh.end == pytest.approx(1.0 + 5.0 + 0.35) and laugh.end > plain.end
    capped = appearances(m, [[0]], until={0: 20.0})[0]
    assert capped.end == 9.0                                        # never past the phrase slot
    show, a = _gesture_scene(tmp_path, "laugh@7")
    f0 = round((1.0 - show.start + 1.75) * 30)                    # word 7 starts 1.75 s in
    assert a.vis[f0] in ("L1", "L2") and a.face[f0] == "laugh"


@needs_cat
def test_new_eyes_replace_the_rings() -> None:
    import numpy as np
    from picturelock.mascot import face
    s = build_sprites(CAT)
    neutral = face(s, "X")
    f = face(s, "L1", lid="laugh")
    assert f.shape == neutral.shape and (f != neutral).any()
    assert np.abs(face(s, "X", lid="laugh").astype(int) - face(s, "X", lid="closed")).max() > 0


# ── the cat stays off the evidence (marcha Shorts, 2026-10-20) ────────────────────────────

def test_receipt_shots_become_spans_on_the_beat_grid() -> None:
    from picturelock.mascot import receipt_spans
    shots = {"bpm": 72, "shots": [
        {"name": "00", "beats": 6},
        {"name": "01", "beats": 3, "receipt": True},
        {"name": "02", "beats": 3, "receipt": True},     # back to back: one span
        {"name": "03", "beats": 6},
        {"name": "04", "beats": 6, "receipt": True},
    ]}
    spans = receipt_spans(shots)
    assert [(round(a, 3), round(b, 3)) for a, b in spans] == [(5.0, 10.0), (15.0, 20.0)]


def test_an_insert_blocks_the_cat_like_a_receipt() -> None:
    from picturelock.mascot import receipt_spans
    shots = {"bpm": 72, "shots": [
        {"name": "00", "beats": 6},
        {"name": "01-trejo", "beats": 6, "clip": {"src": "x.mp4", "from": 1.0}},
        {"name": "02", "beats": 6},
    ]}
    assert [(round(a, 3), round(b, 3)) for a, b in receipt_spans(shots)] == [(5.0, 10.0)]


def test_broll_does_not_block_the_cat() -> None:
    from picturelock.mascot import receipt_spans
    shots = {"bpm": 72, "shots": [
        {"name": "00", "beats": 6, "clip": {"src": "news.mp4", "from": 3.0}, "broll": True},
        {"name": "01", "beats": 6, "clip": {"src": "x.mp4", "from": 1.0}},
    ]}
    assert [(round(a, 3), round(b, 3)) for a, b in receipt_spans(shots)] == [(5.0, 10.0)]


def test_a_diagram_blocks_the_cat() -> None:
    from picturelock.mascot import receipt_spans
    shots = {"bpm": 72, "shots": [
        {"name": "00", "beats": 6},
        {"name": "01", "beats": 6, "video": "build_diagrams/x-short.mp4"},
    ]}
    assert [(round(a, 3), round(b, 3)) for a, b in receipt_spans(shots)] == [(5.0, 10.0)]


def test_appearances_are_cut_around_receipts_and_short_pieces_dropped() -> None:
    from picturelock.mascot import Appearance, clear_of
    shows = [Appearance(0.0, 12.0, "left", (0, 1)), Appearance(14.0, 16.0, "left", (2,))]
    out = clear_of(shows, [(3.0, 6.0), (11.5, 15.5)])
    assert [(a.start, a.end, a.phrases) for a in out] == [(0.0, 3.0, (0, 1)), (6.0, 11.5, (0, 1))]
    # 15.5-16.0 is shorter than a second: no flash of a cat


def test_a_face_that_lands_on_a_receipt_is_refused() -> None:
    from picturelock.mascot import faces_on_receipts
    m = {"phrases": [{"id": 2, "start": 10.0, "end": 16.0, "recordedDurationSeconds": 5.0}]}
    words = [{"start": 0.2, "end": 0.6, "word": "diez"}, {"start": 0.6, "end": 1.0, "word": "mil"},
             {"start": 2.5, "end": 3.0, "word": "cuatro"}, {"start": 4.0, "end": 4.6, "word": "dos"}]
    spans = [(12.0, 14.0)]
    assert faces_on_receipts(m, {2: ("wide", 2)}, lambda k: words, spans) == ["phrase 2 wide at 12.50s"]
    assert faces_on_receipts(m, {2: ("wide", 0)}, lambda k: words, spans) == []
    assert faces_on_receipts(m, {2: ("deadpan", None)}, lambda k: words, spans) == []   # at 14.6 s


def test_a_face_on_the_first_word_after_an_insert_is_not_on_it() -> None:
    # The slot is rounded to the millisecond (38.333) but the insert ends on the exact beat
    # (46 x 5/6 = 38.33333): the first word of the phrase that follows is AFTER the insert.
    from picturelock.mascot import faces_on_receipts
    m = {"phrases": [{"id": 35, "start": 38.333, "end": 45.0, "recordedDurationSeconds": 5.5}]}
    words = [{"start": 0.0, "end": 0.4, "word": "Tercer"}, {"start": 0.4, "end": 0.9, "word": "equipo"}]
    spans = [(30.8333333, 46 * 5 / 6)]
    assert faces_on_receipts(m, {35: ("wide", 0)}, lambda k: words, spans) == []
    assert faces_on_receipts(m, {35: ("wide", 0)}, lambda k: words, [(30.8333333, 38.5)]) == ["phrase 35 wide at 38.33s"]


@needs_cat
def test_render_keeps_the_cat_off_a_receipt_shot(tmp_path: Path) -> None:
    from picturelock.ffmpeg_runner import ffmpeg_bin, run
    from picturelock.mascot import render_mascot
    import subprocess

    video = tmp_path / "in.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=0x3060a0:s=640x360:r=30:d=6",
         "-f", "lavfi", "-i", "sine=frequency=300:duration=6", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(video)])
    bundle = tmp_path / "vo"
    bundle.mkdir()
    (bundle / "manifest.json").write_text(json.dumps({"phrases": [
        {"id": 0, "start": 0.5, "end": 5.8, "recordedDurationSeconds": 5.0, "spoken": "Hola mamá ya llegué"}]}))
    (bundle / "phrase-00.transcript.json").write_text(json.dumps({"words": [
        {"start": 0.0, "end": 0.6, "word": "Hola"}, {"start": 0.8, "end": 1.6, "word": "mamá"},
        {"start": 3.0, "end": 3.5, "word": "ya"}, {"start": 3.6, "end": 4.6, "word": "llegué"}]}))
    out = render_mascot(video=video, voiceover=bundle, groups=[[0]], geometry=CAT,
                        output=tmp_path / "cat.mp4", blocked=[(2.5, 4.0)])

    def corner(t: float) -> float:
        raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1",
                              "-vf", "crop=200:150:440:210,scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True, check=True).stdout
        return raw[0]

    assert corner(1.5) > 140            # on while the first words play
    assert corner(3.2) < 120            # off during the receipt
    assert corner(4.8) > 140            # back after it
    with pytest.raises(ValueError, match="receipt"):
        render_mascot(video=video, voiceover=bundle, groups=[[0]], geometry=CAT,
                      output=tmp_path / "cat2.mp4", faces={"0": "wide@2"}, blocked=[(2.5, 4.0)])


def test_gaze_track_ignores_words_outside_a_cut_piece() -> None:
    # A receipt cuts an appearance in two (clear_of): the second piece starts mid-phrase, so the
    # phrase's first words sit at negative frames, far more than the piece is long (morelia-short-2,
    # 2026-10-21: g[-225] on a 150-frame piece raised IndexError). Only frames inside the piece count.
    import random

    from picturelock.mascot_motion import gaze_track

    words = [(-300 + 12 * k, -292 + 12 * k) for k in range(40)]   # -300 .. +176, piece is 0..150
    g = gaze_track(150, words, 30, random.Random(3))
    assert len(g) == 150


@pytest.mark.parametrize("number, first", [("19,500", "B"), ("2,107,232", "B"), ("88%", "E"), ("10.46", "B"), ("100", "B")])
def test_the_cat_moves_its_mouth_on_a_number(number, first):
    seq = word_visemes(number)
    assert len(seq) >= 2, "a number with no shapes leaves the mouth shut while the voice says it"
    assert seq[0][0] == first


def test_a_number_fills_its_whole_word_in_the_track():
    track = viseme_track([{"word": "19,500", "start": 0.0, "end": 1.0}], ["19,500"], 30, lead=0)
    assert track[:30].count("X") <= 2



# ── the cat watching a meme aimed at it (Bernard, 2026-11-16) ─────────────────────────────

def test_watch_spans_come_from_the_meme_insert_and_only_from_one() -> None:
    from picturelock.mascot import WATCH_LEAD, watch_spans
    shots = {"bpm": 72, "shots": [
        {"name": "00", "beats": 6},
        {"name": "01-taddei", "beats": 6, "clip": {"src": "t.mp4", "from": 0}, "meme": True, "cat": "watch"},
        {"name": "02-amlo", "beats": 3, "clip": {"src": "a.mp4", "from": 0}, "meme": True},   # speaks for us
    ]}
    (w,) = watch_spans(shots)
    assert (round(w.start, 3), round(w.end, 3), w.pos) == (round(5.0 + WATCH_LEAD, 3), 10.0, "below")
    with pytest.raises(ValueError, match="insert"):
        watch_spans({"bpm": 72, "shots": [{"name": "00", "beats": 6, "gallery": "x", "cat": "watch"}]})
    with pytest.raises(ValueError, match="cat_pos"):
        watch_spans({"bpm": 72, "shots": [{"name": "00", "beats": 6, "clip": {"src": "t.mp4", "from": 0},
                                           "cat": "watch", "cat_pos": "left"}]})


def test_the_watching_cat_sits_in_the_band_under_the_clip_not_on_the_speaker() -> None:
    from picturelock.burn_subtitles import BOTTOM_UI
    from picturelock.mascot import watch_placement
    vw, vh, pw, ph = 1178, 2556, 560, 620
    below = watch_placement(vw, vh, pw, ph, "below", 1280, 720, 0.16)
    clip_bottom = (vh + vw * 720 / 1280) / 2
    assert below["y"] > clip_bottom                                   # under the speaker
    assert below["y"] + ph * below["scale"] <= vh * (1 - BOTTOM_UI / 2) + 1
    assert below["axis"] == "x" and below["x"] + pw * below["scale"] - below["travel"] * below["scale"] <= 0
    above = watch_placement(vw, vh, pw, ph, "above", 1280, 720, 0.16)
    assert above["y"] + ph * above["scale"] < (vh - vw * 720 / 1280) / 2   # over it
    with pytest.raises(ValueError, match="no free band"):
        watch_placement(vw, vh, pw, ph, "below", 1080, 1920, 0.16)    # a vertical clip fills the frame
    corner = watch_placement(1920, 1080, pw, ph, "below", 1280, 720, 0.16)
    assert corner["axis"] == "y" and corner["x"] < 0                   # bottom-left corner, rising
    with pytest.raises(ValueError, match="16:9"):
        watch_placement(1920, 1080, pw, ph, "above", 1280, 720, 0.16)


def test_the_watching_cat_slides_in_quiet_half_lidded_blinks_once_and_slides_out() -> None:
    from picturelock.mascot import watch_act
    n = 140
    a = watch_act(n, "x", 700, seed=31.5)
    assert set(a.vis) == {"X"}                                        # mouth shut: it does not answer
    assert a.lid.count("closed") == 2 and set(a.lid) == {"half", "closed"}   # one blink, lids half down
    assert all(g == 1 for g in a.gaze)                                # eyes on the speaker
    assert not a.visible[0] and not a.visible[-1]                     # enters and leaves with motion
    assert a.poses[0].dx < -600 and abs(a.poses[n // 2].dx) < 20      # from off the left edge to rest
    xs = [p.dx for p in a.poses[:20]]
    assert max(xs) > 0                                                # the spring overshoots (resorte)
