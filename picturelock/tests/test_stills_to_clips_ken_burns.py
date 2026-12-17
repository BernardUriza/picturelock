"""stills_to_clips: a still zooms slowly and without stepping back (osorio's first minute, 2026-12-17)."""

import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts/stills_to_clips.py"
spec = importlib.util.spec_from_file_location("stills_to_clips", SCRIPT)
stc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stc)

ENCODER = "ffmpeg"


def test_short_still_zooms_less_than_a_long_one():
    two_beats, sixteen_beats = 2 * 25, 16 * 25
    assert stc.zoom_amount(two_beats) == pytest.approx(0.02 * two_beats / 30)
    assert stc.zoom_amount(two_beats) < 0.04          # it was 0.2 in 1.7 s
    assert stc.zoom_amount(sixteen_beats) == pytest.approx(0.2)
    assert stc.zoom_amount(10_000) == pytest.approx(0.2)


def test_zoom_speed_is_the_same_on_every_shot_under_the_cap():
    assert stc.zoom_amount(50) / 50 == pytest.approx(stc.zoom_amount(200) / 200)


def test_filter_supersamples_at_least_four_times_and_ends_at_the_amount():
    vf = stc.ken_burns(100, "in", 1920, 1080, "crop=4032:2268:0:378")
    assert stc.SUPERSAMPLE >= 4
    assert f"scale={1920 * stc.SUPERSAMPLE}:{1080 * stc.SUPERSAMPLE}" in vf
    top = float(re.search(r"min\(1\+[\d.]+\*on,([\d.]+)\)", vf).group(1))
    assert top == pytest.approx(1 + stc.zoom_amount(100), abs=1e-3)
    out = stc.ken_burns(100, "out", 1920, 1080, None)
    assert "overlay=(W-w)/2:(H-h)/2" in out and re.search(r"max\([\d.]+-[\d.]+\*on,1\)", out)


@pytest.mark.skipif(shutil.which(ENCODER) is None, reason="encoder not installed")
def test_fit_still_edge_never_steps_back(tmp_path):
    """Render a white portrait still over black for 2 s of zoom-in and follow its left edge frame by frame."""
    src = tmp_path / "white.png"
    subprocess.run([ENCODER, "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=600x800", "-frames:v", "1",
                    str(src)], check=True)
    n = 60
    raw = subprocess.run(
        [ENCODER, "-v", "error", "-loop", "1", "-i", str(src), "-vf",
         stc.ken_burns(n, "in", 640, 360, None) + ",crop=640:2:0:180,format=gray", "-frames:v", str(n),
         "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
    assert len(raw) == n * 640 * 2   # two rows per frame: a 1-pixel-high crop of 4:2:0 video rounds to nothing
    edges = []
    for k in range(n):
        row = raw[k * 1280:k * 1280 + 640]
        edges.append(next(x for x in range(640) if row[x] > 128))   # first bright pixel = the still's left edge
    steps = [b - a for a, b in zip(edges, edges[1:])]
    assert edges[-1] <= edges[0]                      # zooming in moves the edge outwards (left)
    assert all(step <= 0 for step in steps), steps    # ...and never back
