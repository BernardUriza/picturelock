"""stills_to_clips.credit_text: a credit wider than its frame wraps instead of running off the left edge.

drawtext anchors every credit at x=w-tw-40; a credit wider than the frame lost its first words
(amorr 2026-10-31: 140-char credits on 1920 px; a 59-char credit on a Short, 2026-10-29).
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts"


def _load():
    spec = importlib.util.spec_from_file_location("stills_to_clips", SCRIPTS / "stills_to_clips.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HC2 = ("José Alfredo Hernández Casillas · contratista del INE · audio difundido por La Saga · "
       "29-oct-2026 · vía Imagen Noticias · YouTube · 30-oct-2026")


def test_short_credit_is_one_line_with_no_extra_options():
    m = _load()
    text, opts = m.credit_text("Claudio Ochoa Huerta · Latinus Diario · YouTube · 28-jul-2025", 1920, 32)
    assert "\n" not in text
    assert opts == ""


def test_wide_credit_breaks_at_separators_and_right_aligns():
    m = _load()
    text, opts = m.credit_text(HC2, 1920, 32)
    lines = text.split("\n")
    assert len(lines) == 2
    max_chars = int((1920 - 80) / (0.5 * 32))
    assert all(len(line) <= max_chars for line in lines)
    # Broken only at « · »: joining the lines back gives the credit.
    assert " · ".join(lines) == HC2
    assert not any(line.startswith("· ") or line.endswith(" ·") for line in lines)
    assert "text_align=R" in opts and "line_spacing" in opts


def test_narrow_frame_wraps_a_credit_a_wide_frame_keeps():
    m = _load()
    credit = "Lilly Téllez · Senadora · Comisión Permanente · El Universal · 31-may-2022"
    assert "\n" not in m.credit_text(credit, 1920, 32)[0]
    text, _ = m.credit_text(credit, 1080, 32)
    assert text.count("\n") == 1
    assert " · ".join(text.split("\n")) == credit


def test_drawtext_escaping_survives_the_wrap():
    m = _load()
    text, _ = m.credit_text("Rocha: «No hay nada» · it's · " + HC2, 1920, 32)
    assert r"\:" in text and "'" not in text


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_ffmpeg_accepts_the_two_line_credit(tmp_path: Path):
    m = _load()
    text, opts = m.credit_text(HC2, 1920, 32)
    out = tmp_path / "credit.png"
    vf = (f"drawtext=fontfile={m.FONT}:text='{text}':x=w-tw-40:y=h-th-40:fontsize=32:"
          f"fontcolor=white@0.85:box=1:boxcolor=black@0.55:boxborderw=12{opts}")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1920x1080:d=1",
                    "-vf", vf, "-frames:v", "1", str(out)], check=True)
    assert out.exists() and out.stat().st_size > 0


def test_carded_shots_reads_the_shot_anchor():
    mod = _load()
    cards = ["«A»@s013+shot", "«B»@s16+2.5", "C@p46+0.2+4", "«D»@s020-1+shot", {"x": 1}]
    assert mod.carded_shots(cards) == {13, 16, 20}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_a_carded_insert_leaves_the_top_band_to_the_card(tmp_path):
    """White source: with a card the top band is its blurred, darkened self, without one it stays white."""
    mod = _load()
    src = tmp_path / "white.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=1280x720:d=1:r=30",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1", "-shortest", str(src)], check=True)

    def top_luma(carded: bool, name: str) -> float:
        s = {"name": name, "clip": {"src": str(src), "from": 0.0}, "carded": carded, "quiet": True}
        mod.render_insert(s, 1, 3, 25, tmp_path, 1920, 1080)
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / f"{name}.mp4"), "-frames:v", "1",
                              "-vf", "crop=1920:200:0:0,format=gray", "-f", "rawvideo", "-"],
                             check=True, capture_output=True).stdout
        return sum(out) / len(out)

    assert top_luma(False, "plain") > 200
    assert top_luma(True, "carded") < 200


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_broll_crop_bottom_removes_the_source_lower_third(tmp_path):
    """White over a black band at the bottom: crop_bottom takes the band out of the frame."""
    mod = _load()
    src = tmp_path / "band.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=1280x720:d=1:r=30",
                    "-vf", "drawbox=x=0:y=600:w=1280:h=120:color=black:t=fill", str(src)], check=True)

    def bottom_luma(name: str, **extra) -> float:
        s = {"name": name, "clip": {"src": str(src), "from": 0.0}, "broll": True, **extra}
        mod.render_broll(s, 1, 3, 10, tmp_path, 1920, 1080)
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / f"{name}.mp4"), "-frames:v", "1",
                              "-vf", "crop=1920:60:0:1000,format=gray", "-f", "rawvideo", "-"],
                             check=True, capture_output=True).stdout
        return sum(out) / len(out)

    assert bottom_luma("plain") < 60
    assert bottom_luma("cropped", crop_bottom=0.2) > 200


def test_any_card_over_a_shot_marks_it_whatever_its_anchor():
    """Bernard, 2026-11-04: name cards anchored to a phrase were covering faces. 72 BPM: 6 beats = 5 s."""
    mod = _load()
    shots = [{"name": f"{i:02d}-x", "beats": 6} for i in range(5)]
    doc = {"hook": {"youtube": "HOOK@0+3.0"},
           "cards": ["NOMBRE@p7+1.0+3.0",   # phrase 7 starts at 10 s: shot 02
                     "«CITA»@s03+shot",
                     "ROZA@4.8+0.4"]}       # 0.2 s of shot 01, under the threshold
    assert mod.cards_over_shots(doc, shots, 72, {7: 10.0}) == {"00-x", "02-x", "03-x"}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_a_carded_broll_leaves_the_top_band_to_the_card(tmp_path):
    mod = _load()
    src = tmp_path / "white.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=1280x720:d=1:r=30", str(src)], check=True)
    s = {"name": "b", "clip": {"src": str(src), "from": 0.0}, "broll": True, "carded": True}
    mod.render_broll(s, 1, 3, 10, tmp_path, 1920, 1080)
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "b.mp4"), "-frames:v", "1",
                          "-vf", "crop=1920:200:0:0,format=gray", "-f", "rawvideo", "-"],
                         check=True, capture_output=True).stdout
    assert sum(out) / len(out) < 200


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_a_card_over_footage_keeps_its_text_and_shows_the_footage(tmp_path):
    """Bernard, 2026-11-04: black cards are boring, footage goes behind them and the text stays legible."""
    mod = _load()
    card = tmp_path / "card.png"
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=0x111111:s=1920x1080", "-vf",
                    "drawbox=x=400:y=500:w=1000:h=80:color=0xe5484d:t=fill", "-frames:v", "1", str(card)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=1920x1080:r=30:d=2",
                    str(src)], check=True)
    assert mod.text_band(card, 1080) == (500 - 43, 80 + 86)
    shot = {"name": "c", "behind": {"src": str(src), "from": 0, "credit": "x"}}
    mod.render_behind(shot, card, 5, 10, 30, tmp_path, 1920, 1080)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", str(tmp_path / "c.mp4"), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    px = lambda x, y: tuple(raw[(y * 1920 + x) * 3:(y * 1920 + x) * 3 + 3])
    assert all(abs(a - b) < 14 for a, b in zip(px(900, 540), (0xe5, 0x48, 0x4d))), "the text keeps its colour"
    assert 130 < px(100, 900)[0] < 180, "the footage shows outside the band"
    assert 40 < px(100, 480)[0] < 90, "the band darkens the footage behind the text"


def test_footage_behind_a_card_needs_its_credit(tmp_path):
    mod = _load()
    with pytest.raises(SystemExit):
        mod.render_behind({"name": "c", "behind": {"src": "x.mp4", "from": 0}}, tmp_path / "c.png", 0, 1, 30,
                          tmp_path, 1920, 1080)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_card_over_keeps_a_carded_broll_full_frame(tmp_path):
    """White source: card_over leaves the top band white, plain carded blurs and darkens it."""
    mod = _load()
    src = tmp_path / "white.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=1280x720:d=1:r=30", str(src)],
                   check=True)

    def top_luma(name: str, **extra) -> float:
        s = {"name": name, "clip": {"src": str(src), "from": 0.0}, "broll": True, "carded": True, **extra}
        mod.render_broll(s, 1, 3, 10, tmp_path, 1920, 1080)
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / f"{name}.mp4"), "-frames:v", "1",
                              "-vf", "crop=1920:200:0:0,format=gray", "-f", "rawvideo", "-"],
                             check=True, capture_output=True).stdout
        return sum(out) / len(out)

    assert top_luma("below") < 200
    assert top_luma("full", card_over=True) > 200
