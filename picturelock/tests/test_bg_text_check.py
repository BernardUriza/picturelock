"""bg_text_check: the footage under a card carries no letters (rule fondo-de-lamina-sin-letras, 2026-11-16).

agua-cdmx v2 put «LA-LISTA · 4-DIC-2023» over an N+ newscast with its lower third, «VIVO», clock and
ticker. The fixture is that: a picture with a fake newscast lower third FAILS, the same picture clean
passes, and a shot marked "bg_text_ok" (dimmed past reading, the last resort) only WARNs.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts"
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
pytestmark = pytest.mark.skipif(not (shutil.which("tesseract") and shutil.which("ffmpeg") and Path(FONT).exists()),
                                reason="needs tesseract, ffmpeg and Arial")


def _script(name: str):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bg = _script("bg_text_check")
# A picture with no letters in it: soft colour gradients, like sky over a street.
CLEAN = "gradients=s=1920x1080:c0=0x3a6ea5:c1=0x9cc3d5:c2=0x6b4f2a:speed=0.01:duration=6"
LOWER_THIRD = (
    "drawbox=x=0:y=ih*0.78:w=iw:h=ih*0.12:color=0x0a2a6a:t=fill,"
    f"drawtext=fontfile={FONT}:text='VECINOS DE HACIENDA DE LAS FLORES DENUNCIAN AGUA CONTAMINADA':"
    "x=60:y=h*0.80:fontsize=46:fontcolor=white,"
    "drawbox=x=0:y=ih*0.92:w=iw:h=ih*0.06:color=0xffffff:t=fill,"
    f"drawtext=fontfile={FONT}:text='EN VIVO  12\\:55  Desalojan escuelas por falsas amenazas':"
    "x=60:y=h*0.93:fontsize=34:fontcolor=black"
)


def _video(path: Path, text: bool) -> Path:
    vf = "format=yuv420p" + ("," + LOWER_THIRD if text else "")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", CLEAN, "-vf", vf, "-r", "30",
                    "-c:v", "libx264", "-crf", "18", str(path)], check=True)
    return path


def _frame(tmp: Path, text: bool) -> Path:
    png = tmp / ("lower-third.png" if text else "clean.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(_video(tmp / f"{png.stem}.mp4", text)),
                    "-ss", "2", "-frames:v", "1", str(png)], check=True)
    return png


def test_lower_third_fails_clean_passes(tmp_path: Path) -> None:
    has, words = bg.frame_has_text(_frame(tmp_path, True))
    assert has, words
    assert {"vecinos", "contaminada"} & words
    has, words = bg.frame_has_text(_frame(tmp_path, False))
    assert not has, words


def _project(tmp: Path, text: bool, ok: bool = False) -> None:
    """picturelock/-shaped dir: one card shot (a "file" card with "behind" footage)."""
    (tmp / "shots").mkdir()
    card = tmp / "card.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=1920x1080", "-frames:v", "1",
                    str(card)], check=True)
    shot = {"name": "001-card", "file": str(card), "beats": 5,
            "behind": {"src": str(_video(tmp / "src.mp4", text)), "from": 0.5, "credit": "fixture"}}
    if ok:
        shot["bg_text_ok"] = True
    (tmp / "shots" / "fx.json").write_text(json.dumps({"id": "fx", "bpm": 72, "format": "youtube", "shots": [shot]}))


def test_check_fails_text_and_whitelists_bg_text_ok(tmp_path: Path, monkeypatch) -> None:
    for name, text, ok, want_fail, want_warn in (("dirty", True, False, 1, 0), ("clean", False, False, 0, 0),
                                                 ("dimmed", True, True, 0, 1)):
        d = tmp_path / name
        d.mkdir()
        _project(d, text, ok)
        monkeypatch.chdir(d)
        fails, warns = bg.check("fx", d / "qa")
        assert (len(fails), len(warns)) == (want_fail, want_warn), (name, fails, warns)
        assert (d / "qa" / "fx-backgrounds.jpg").exists()
    monkeypatch.chdir(os.path.dirname(__file__))


def test_inserts_and_memes_are_not_card_shots() -> None:
    spec = {"bpm": 72, "shots": [
        {"name": "001-i-politico", "clip": {"src": "x.mp4", "from": 0}, "beats": 5},
        {"name": "002-meme", "clip": {"src": "x.mp4", "from": 0}, "beats": 3, "meme": True},
        {"name": "003-broll", "clip": {"src": "x.mp4", "from": 0}, "beats": 5, "broll": True},
        {"name": "004-card", "file": "k.png", "beats": 5, "behind": {"src": "x.mp4", "from": 0, "credit": "c"}},
    ]}
    cards = {"cards": ["«CITA»@s001+shot", "MEME@s002+shot", "DATO@s003+shot"]}
    assert [s["name"] for s in bg.card_shots(spec, cards, {})] == ["003-broll", "004-card"]


def test_extract_samples_inside_footage_shorter_than_its_shot(tmp_path: Path) -> None:
    """A 2 s clip under a 10 s card (the shot holds its last frame): every sample is a real frame (9-dic-2026)."""
    bg = _script("bg_text_check")
    src = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=gray:s=320x180:d=2",
                    "-c:v", "libx264", str(src)], check=True)
    shot = {"name": "x", "beats": 12, "file": "card.png", "behind": {"src": str(src), "from": 0.5, "credit": "c"}}
    frames = bg.extract(shot, 72, 320, 180, tmp_path)
    assert frames and all(p.exists() for p in frames)
