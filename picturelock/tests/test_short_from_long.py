"""short_from_long.py: a cold-open insert (--open) plays from beat 0 and its quote card becomes the hook."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts/short_from_long.py"
BEAT = 60 / 72


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node to import the script module")
def test_cold_open_insert_opens_the_short(tmp_path: Path) -> None:
    (tmp_path / "script-x.js").write_text(
        "export const X = { id: 'x-demo', phrases: [\n"
        "  { id: 1, start: 5.0, end: 10.0, cue: '', text: 'uno dos tres cuatro' },\n"
        "  { id: 2, start: 20.0, end: 25.0, cue: '', text: 'cinco seis siete' },\n"
        "]};\n")
    bundle = tmp_path / "voiceover/x-demo"
    bundle.mkdir(parents=True)
    (bundle / "manifest.json").write_text(json.dumps({"tempo": 1.0, "phrases": [
        {"id": 1, "start": 5.0, "end": 10.0, "recordedDurationSeconds": 3.0},
        {"id": 2, "start": 20.0, "end": 25.0, "recordedDurationSeconds": 3.0}]}))
    (tmp_path / "shots").mkdir()
    clip = {"src": "c.mp4", "from": 1.0, "to": 5.0}
    (tmp_path / "shots/x.json").write_text(json.dumps({"shots": [
        {"name": "000-d0-open", "clip": clip, "beats": 5, "credit": "C"},
        {"name": "001-p01", "beats": 6},
        {"name": "012-d1-quote", "clip": clip, "beats": 12, "credit": "C"},
        {"name": "013-p02", "beats": 6}]}))
    (tmp_path / "cards").mkdir()
    (tmp_path / "cards/x.json").write_text(json.dumps({
        "hook": {"youtube": "«THE LINE»@s000+shot"}, "cards": ["«THE LINE»@s012+shot"]}))

    subprocess.run([sys.executable, "-I", str(SCRIPT), "x", "--phrases", "1,2", "--open", "000-d0-open",
                    "--closing", "cierre del video"], cwd=tmp_path, check=True, capture_output=True)

    shots = json.loads((tmp_path / "shots/x-short.json").read_text())["shots"]
    assert shots[0]["name"] == "00-d0-open" and shots[0]["clip"] == clip
    assert all("_long" not in s for s in shots)
    cards = json.loads((tmp_path / "cards/x-short.json").read_text())
    assert cards["hook"]["youtube"] == "«THE LINE»@s00+shot"
    assert not any(c.endswith("@s00+shot") for c in cards["cards"])
    js = (tmp_path / "script-x-short.js").read_text()
    assert f"start: {(5 + 2) * BEAT:.3f}" in js  # the first phrase starts after the cold open (+2 intro beats)
