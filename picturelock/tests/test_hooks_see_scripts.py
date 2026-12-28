"""The hooks see what a command really runs (2026-12-04 review: `bash take2.sh` ran Arbor and ffmpeg unseen),
and insertos-antes-de-la-toma never lends one video's inserts to another id."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[2] / ".claude/hooks"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HOOKS / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


shell = load("_shell")
disco = load("disco-antes-de-trabajar")
insertos = load("insertos-antes-de-la-toma")


def test_pieces_reads_c_bodies_and_scripts(tmp_path):
    (tmp_path / "r.sh").write_text("ffmpeg -i a b\n")
    got = shell.pieces(f"cd {tmp_path} && bash r.sh; bash -c 'yt-dlp x'", Path("/"))
    assert "ffmpeg -i a b\n" in got and "yt-dlp x" in got


def test_pieces_ignores_missing_scripts(tmp_path):
    assert shell.pieces("bash nope.sh", tmp_path) == ["bash nope.sh"]


def test_disco_sees_inside_a_script(tmp_path):
    (tmp_path / "r.sh").write_text("#!/bin/bash\nffmpeg -i a.mp4 b.mp4\n")
    assert disco.is_heavy("bash r.sh", tmp_path)
    assert disco.is_heavy("bash -c 'ffmpeg -i a.mp4 b.mp4'", tmp_path)
    assert not disco.is_heavy("git status", tmp_path)


def test_candidates_strip_only_known_suffixes():
    assert insertos._candidates("agua-nuevo-tema") == ["agua-nuevo-tema"]
    assert insertos._candidates("niebla-short-5") == ["niebla-short-5", "niebla"]
    assert insertos._candidates("la-penal-take-a") == ["la-penal-take-a", "la-penal"]
    assert insertos._candidates("morelia-c12") == ["morelia-c12", "morelia"]
    assert insertos._candidates("torrepatria-2-short") == ["torrepatria-2-short", "torrepatria-2", "torrepatria"]


def _run_insertos(command: str, cwd: Path) -> int:
    event = {"tool_name": "Bash", "cwd": str(cwd), "tool_input": {"command": command}}
    return subprocess.run([sys.executable, str(HOOKS / "insertos-antes-de-la-toma.py")],
                          input=json.dumps(event), capture_output=True, text=True).returncode


def test_insertos_blocks_a_new_id_without_its_own_sources(tmp_path):
    assert _run_insertos("arbor_take.sh voiceover/takes/agua-nuevo-tema.txt o.mp3", tmp_path) == 2


def test_insertos_lets_only_the_voice_sample_through(tmp_path):
    assert _run_insertos("arbor_take.sh /tmp/take-prueba-voz.txt voiceover/takes/prueba-voz/1.mp3", tmp_path) == 0
    assert _run_insertos("arbor_take.sh /tmp/take-prueba-voz-agua.txt o.mp3", tmp_path) == 2
    assert _run_insertos("arbor_take.sh /tmp/take-prueba.txt o.mp3", tmp_path) == 2


def test_insertos_sees_a_take_inside_a_script(tmp_path):
    (tmp_path / "t.sh").write_text("A=x/arbor_take.sh\n$A voiceover/takes/nuevo-sin-expediente.txt o.mp3\n")
    assert _run_insertos("bash t.sh", tmp_path) == 2


def test_disco_lets_a_render_to_archivo_through_above_the_floor(monkeypatch):
    def event(command):
        return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}}

    import io
    for free, command, expected in [
        (15, "ffmpeg -i a.mp4 /Volumes/Archivo/x/b.mp4", 0),
        (15, "ffmpeg -i a.mp4 b.mp4", 2),
        (15, "ffmpeg -i a.mp4 /Volumes/Respaldo/b.mp4", 2),
        (10, "ffmpeg -i a.mp4 /Volumes/Archivo/x/b.mp4", 2),
    ]:
        monkeypatch.setattr(disco, "free_gib", lambda f=free: f)
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(event(command))))
        assert disco.main() == expected, (free, command)
