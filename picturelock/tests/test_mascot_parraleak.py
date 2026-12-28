"""The budgie as the overlay mascot: same staging as the cat, its own beak, eye and cache.
Everything is synthetic (a drawn bird, a tone, hand-written word stamps)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from typer.testing import CliRunner

from picturelock import mascot
from picturelock.ffmpeg_runner import ffmpeg_bin, run
from picturelock.mascot import (
    BIRD_LID, Act, act, appearances, bird_beak, render_mascot, watch_spans,
)
from picturelock.mascot_motion import parse_faces
from picturelock.parrot import FPS, LEAD, compose_bird, load_rig, phrase_beak

WORDS = [{"start": 0.0, "end": 0.4, "word": "hola"}, {"start": 1.0, "end": 1.4, "word": "mundo"}]
SR = 48000


@pytest.fixture
def geometry(tmp_path: Path) -> Path:
    """A bird facing left in the real drawing's proportions: orange beak, black eye, green tail."""
    im = Image.new("RGBA", (316, 425), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(160, 200), (230, 200), (308, 418)], fill=(40, 160, 60, 255))
    d.ellipse([12, 8, 215, 225], fill=(200, 200, 200, 255))
    d.polygon([(20, 72), (44, 72), (28, 98)], fill=(230, 150, 60, 255))
    d.ellipse([49, 46, 66, 63], fill=(10, 10, 10, 255))
    d.rectangle([98, 118, 112, 132], fill=(120, 120, 120, 255))   # the lid's grey
    im.save(tmp_path / "bird.png")
    path = tmp_path / "bird.json"
    path.write_text(json.dumps({
        "sprite": "bird.png", "beak_top": 72, "beak_max_x": 45, "beak_max_y": 100, "hinge": [33, 75],
        "open_deg": [0, -10, -20], "eye": [57.5, 54.0], "eye_r": 8.5, "lid_sample": [120, 130, 100, 110],
        "mouth_rgb": [58, 20, 28], "scale": 2.4}))
    return path


def _bundle(tmp_path: Path, words: list[dict] = WORDS, slot: float = 3.2) -> Path:
    b = tmp_path / "vo"
    b.mkdir(exist_ok=True)
    (b / "manifest.json").write_text(json.dumps({"phrases": [
        {"id": 0, "start": 0.3, "end": slot, "recordedDurationSeconds": 1.4, "spoken": "hola mundo"}]}))
    (b / "phrase-00.transcript.json").write_text(json.dumps({"words": words}))
    return b


def _video(path: Path, size: str = "640x360", seconds: float = 2.4) -> Path:
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", f"color=c=0x3060a0:s={size}:r=30:d={seconds}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)])
    return path


def _frame(video: Path, t: float) -> np.ndarray:
    v = mascot.probe_video(video)
    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(int(v["height"]), int(v["width"]), 3).astype(int)


def _bird_px(frame: np.ndarray) -> np.ndarray:
    return np.abs(frame - np.array([0x30, 0x60, 0xA0])).sum(2) > 120


def _staged(tmp_path: Path, face: str | None = None) -> tuple[Act, list[int], float]:
    b = _bundle(tmp_path, slot=6.0)
    m = json.loads((b / "manifest.json").read_text())
    faces = parse_faces({"0": face} if face else None)
    show = appearances(m, [[0]], deadpan=frozenset({0} if face == "deadpan" else ()), until={0: 3.5})[0]
    a = act(show, m, b, faces, round((show.end - show.start) * FPS), "right", "y", 300, 400)
    return a, bird_beak(a, show, m, b), show.start


# ── the beak ──────────────────────────────────────────────────────────────────────────────

def test_the_beak_opens_on_the_heard_words_and_shuts_in_the_pause() -> None:
    loud = np.full(SR * 2, 0.5, np.float32)                    # noise through the pause too
    beak = phrase_beak(WORDS, loud, SR, n=80, start=10)
    assert all(beak[12:20]) and all(beak[42:50])               # 0.0-0.4 s and 1.0-1.4 s, from frame 10
    assert not any(beak[:10 - LEAD - 1]) and not any(beak[25:36]) and not any(beak[55:])


def test_a_phrase_cut_by_a_receipt_keeps_its_timing() -> None:
    loud = np.full(SR * 2, 0.5, np.float32)
    whole = phrase_beak(WORDS, loud, SR, n=80, start=10)
    assert phrase_beak(WORDS, loud, SR, n=40, start=-20) == whole[30:70]


def test_without_an_audio_file_the_beak_still_follows_the_words() -> None:
    beak = phrase_beak(WORDS, None, SR, n=80, start=10)
    assert all(beak[12:20]) and all(beak[42:50]) and not any(beak[25:36])


# ── the faces ─────────────────────────────────────────────────────────────────────────────

def test_deadpan_is_a_still_shut_half_lidded_stare(tmp_path: Path) -> None:
    a, beak, _ = _staged(tmp_path, "deadpan")
    stare = [j for j, f in enumerate(a.face) if f == "deadpan"][8:-12]      # after the nod, before the exit
    assert len(stare) > 20
    assert not any(beak[j] for j in stare)
    assert {BIRD_LID[a.lid[j]] for j in stare} <= {0.5, 1.0} and "half" in {a.lid[j] for j in stare}
    assert len({(a.poses[j].dy, a.poses[j].rot) for j in stare}) <= 2       # motionless


def test_laugh_flaps_the_beak_with_the_eye_shut(tmp_path: Path) -> None:
    a, beak, _ = _staged(tmp_path, "laugh@1")
    laugh = [j for j, f in enumerate(a.face) if f == "laugh"]
    assert {beak[j] for j in laugh[:25]} == {1, 2}
    assert all(BIRD_LID[a.lid[j]] == 1.0 for j in laugh[:25])


def test_half_lid_and_wide_eye_are_drawn(geometry: Path) -> None:
    rig = load_rig(geometry)

    def black(**kw) -> int:
        eye = np.asarray(compose_bird(rig, 0, **kw))[36:74, 38:78, :3].astype(int)
        return int((eye.max(2) < 60).sum())

    assert black(lid=1.0) < black(lid=0.5) < black(lid=0.0) < black(lid=0.0, eye_scale=1.35)
    square, disc = (np.asarray(compose_bird(rig, 0, 1.0, round_lid=r)) for r in (False, True))
    assert (square[46, 49] != disc[46, 49]).any() and black(lid=1.0, round_lid=True) < black(lid=0.0)
    assert (np.asarray(compose_bird(rig, 2, 0.0)) != np.asarray(compose_bird(rig, 0, 0.0))).any()


def test_a_face_on_a_phrase_with_no_words_is_refused_by_id(tmp_path: Path, geometry: Path) -> None:
    with pytest.raises(ValueError, match=r"\[0\].*no words"):
        render_mascot(video=_video(tmp_path / "in.mp4"), voiceover=_bundle(tmp_path, words=[]), groups=[[0]],
                      geometry=geometry, output=tmp_path / "o.mp4", character="parraleak",
                      faces={"0": "deadpan"})


# ── the overlay ───────────────────────────────────────────────────────────────────────────

def test_the_budgie_stands_in_the_corner_facing_the_frame_and_is_cached(tmp_path: Path, geometry: Path) -> None:
    video, bundle = _video(tmp_path / "in.mp4"), _bundle(tmp_path)
    out = tmp_path / "o.mp4"
    kw = dict(video=video, voiceover=bundle, groups=[[0]], geometry=geometry, output=out, character="parraleak")
    render_mascot(**kw)
    assert not _bird_px(_frame(out, 0.0)).any()                # not on screen yet
    on = _bird_px(_frame(out, 1.0))
    ys, xs = np.nonzero(on)
    assert xs.min() > 640 * 0.6 and ys.min() > 360 * 0.5       # bottom right, about the cat's size
    assert on[-1].any()                                        # cut by the frame edge, not floating
    f = _frame(out, 1.0)
    beak_x = np.nonzero((f[..., 0] > 180) & (f[..., 2] < 110))[1]
    assert len(beak_x) and beak_x.mean() < xs.mean()           # looks left, into the frame

    stamp = out.stat().st_mtime_ns
    render_mascot(**kw)
    assert out.stat().st_mtime_ns == stamp                     # idempotent
    assert not list((tmp_path / ".mascot-o" / "frames").glob("*.png"))


def test_on_a_phone_it_enters_left_mirrored_above_the_captions(tmp_path: Path, geometry: Path) -> None:
    out = render_mascot(video=_video(tmp_path / "in.mp4", "360x640"), voiceover=_bundle(tmp_path), groups=[[0]],
                        geometry=geometry, output=tmp_path / "o.mp4", character="parraleak")
    f = _frame(out, 1.0)
    ys, xs = np.nonzero(_bird_px(f))
    captions_top = 640 * (1 - mascot.BOTTOM_UI - 0.015) - 2 * 360 * 0.055 * 1.3
    assert xs.min() == 0 and ys.max() < captions_top
    beak_x = np.nonzero((f[..., 0] > 180) & (f[..., 2] < 110))[1]
    assert len(beak_x) and beak_x.mean() > xs.mean()           # mirrored: looks right, into the frame


def test_it_watches_a_meme_with_the_beak_shut(tmp_path: Path, geometry: Path) -> None:
    src = _video(tmp_path / "meme.mp4", "320x180", 0.5)
    shots = {"bpm": 60, "shots": [{"name": "00-meme", "beats": 2, "cat": "watch",
                                   "clip": {"src": str(src), "from": 0}}]}
    out = render_mascot(video=_video(tmp_path / "in.mp4"), voiceover=_bundle(tmp_path), groups=[],
                        geometry=geometry, output=tmp_path / "o.mp4", character="parraleak",
                        watch=watch_spans(shots))
    on = _bird_px(_frame(out, 1.4))
    assert on[180:, :260].any() and not on[:, 320:].any()      # bottom-left corner


CAT = Path(__file__).resolve().parents[1] / "mascot" / "cat.json"


@pytest.mark.skipif(not CAT.exists(), reason="mascot/cat.json not in this checkout")
def test_a_cached_cat_is_not_served_for_the_budgie(tmp_path: Path, geometry: Path) -> None:
    video, bundle, out = _video(tmp_path / "in.mp4"), _bundle(tmp_path), tmp_path / "o.mp4"
    kw = dict(video=video, voiceover=bundle, groups=[[0]], output=out)
    render_mascot(**kw, geometry=CAT)
    cat = _frame(out, 1.0)
    render_mascot(**kw, geometry=geometry, character="parraleak")
    bird = _frame(out, 1.0)
    assert np.abs(cat - bird).max() > 100
    render_mascot(**kw, geometry=CAT, character="cat")
    assert np.abs(_frame(out, 1.0) - cat).max() < 3            # and back


def test_the_wrong_geometry_or_name_is_refused(tmp_path: Path, geometry: Path) -> None:
    kw = dict(video=tmp_path / "x.mp4", voiceover=_bundle(tmp_path), groups=[[0]], geometry=geometry,
              output=tmp_path / "o.mp4")
    with pytest.raises(ValueError, match="not the geometry of 'cat'"):
        render_mascot(**kw)
    with pytest.raises(ValueError, match="dog"):
        render_mascot(**kw, character="dog")


# ── choosing it ───────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("block, option, expected", [
    ({}, [], "cat"), ({"character": "parraleak"}, [], "parraleak"),
    ({}, ["--character", "parraleak"], "parraleak"), ({"character": "parraleak"}, ["--character", "cat"], "cat"),
    ({"character": "dog"}, [], None)])
def test_the_cards_file_or_the_option_chooses(tmp_path: Path, monkeypatch, block, option, expected) -> None:
    from picturelock.cli import app
    seen: dict = {}
    monkeypatch.setattr(mascot, "render_mascot", lambda **kw: seen.update(kw) or kw["output"])
    geo = {name: tmp_path / f"{name}.json" for name in mascot.CHARACTERS}
    for p in geo.values():
        p.write_text("{}")
    monkeypatch.setattr(mascot, "CHARACTERS", geo)
    (tmp_path / "in.mp4").write_bytes(b"")
    cards = tmp_path / "cards.json"
    cards.write_text(json.dumps({"mascot": {"phrases": [[0]], **block}}))
    r = CliRunner().invoke(app, ["mascot", "--video", str(tmp_path / "in.mp4"), "--voiceover", str(_bundle(tmp_path)),
                                 "--cards", str(cards), "-o", str(tmp_path / "o.mp4"), *option])
    if expected is None:
        assert r.exit_code != 0 and not seen
    else:
        assert r.exit_code == 0, r.output
        assert seen["character"] == expected and seen["geometry"] == geo[expected].resolve()


def test_render_target_hands_the_cards_file_with_the_character_to_the_mascot(tmp_path: Path, monkeypatch) -> None:
    script = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts/render_target.py"
    spec = importlib.util.spec_from_file_location("render_target", script)
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "cards").mkdir()
    (tmp_path / "cards/v.json").write_text(json.dumps({
        "hook": {"tiktok": "X@0+1"}, "mascot": {"character": "parraleak", "phrases": [[0]]}}))
    calls: list[list[str]] = []
    monkeypatch.setattr(rt.subprocess, "run",
                        lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0))
    assert rt.main("v", "youtube") == 0
    (cmd,) = [c for c in calls if "mascot" in c]
    assert cmd[cmd.index("--cards") + 1] == "cards/v.json"     # the CLI reads "character" from it
