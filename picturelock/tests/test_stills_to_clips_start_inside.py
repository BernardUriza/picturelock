"""start_inside refuses footage that starts at or past its end (the 9-dic-2026 81-minute hang)."""
import importlib.util
import subprocess
from pathlib import Path

import pytest

S2C = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts/stills_to_clips.py"
spec = importlib.util.spec_from_file_location("stills_to_clips", S2C)
s2c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s2c)


@pytest.fixture(scope="module")
def two_seconds(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("v") / "two.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=64x64:d=2",
                    "-c:v", "libx264", str(out)], check=True)
    return out


def test_start_inside_accepts_a_start_within(two_seconds):
    s2c.start_inside("shot", two_seconds, 1.0)


def test_start_inside_refuses_a_start_past_the_end(two_seconds):
    with pytest.raises(SystemExit, match="lasts 2.00s"):
        s2c.start_inside("shot", two_seconds, 13.5)
