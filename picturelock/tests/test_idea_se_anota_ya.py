"""idea-se-anota-ya: an idea from Bernard is written before research, debate or closing the turn."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / ".claude/hooks/idea-se-anota-ya.py"


def user(text: str) -> dict:
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool(name: str, **args) -> dict:
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": args}]}}


def said(text: str) -> dict:
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def run(tmp_path: Path, entries: list[dict], **extra) -> subprocess.CompletedProcess:
    transcript = tmp_path / "t.jsonl"
    transcript.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries))
    payload = {"transcript_path": str(transcript), **extra}
    return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True)


OUTLAST = "outlast 2 es otro videojuego-video que quiero hacer, y ese va a ser critica a los inmuebles sacros"


@pytest.mark.parametrize("message", [
    OUTLAST,
    "el sig video quiero que sea sobre la farsa de los silicon valleys",
    "se me ocurrió una idea para el de camposanto",
    "Tengo una IDEA: los Warren",
])
def test_an_idea_blocks_research_until_written(tmp_path, message):
    result = run(tmp_path, [user(message), tool("WebSearch", query="outlast 2")])
    assert result.returncode == 2
    assert "idea-se-anota-ya" in result.stderr


@pytest.mark.parametrize("write", [
    tool("Edit", file_path="/repo/corpus/backlog.md", old_string="a", new_string="b"),
    tool("Write", file_path="/repo/editorial/drafts/outlast2.md", content="x"),
    tool("Bash", command="git add corpus/backlog.md && git commit -m x"),
])
def test_writing_it_releases_the_turn(tmp_path, write):
    assert run(tmp_path, [user(OUTLAST), write, tool("WebSearch", query="x")]).returncode == 0


def test_only_looking_at_the_backlog_does_not_count(tmp_path):
    entries = [user(OUTLAST), tool("Bash", command="grep -n outlast corpus/backlog.md 2>/dev/null")]
    assert run(tmp_path, entries).returncode == 2


def test_a_write_elsewhere_does_not_count(tmp_path):
    assert run(tmp_path, [user(OUTLAST), tool("Write", file_path="/repo/picturelock/x.md", content="x")]).returncode == 2


def test_a_write_before_his_message_does_not_count(tmp_path):
    entries = [user("hola"), tool("Edit", file_path="/repo/corpus/backlog.md"), user(OUTLAST)]
    assert run(tmp_path, entries).returncode == 2


def test_a_message_without_an_idea_passes(tmp_path):
    assert run(tmp_path, [user("a ver queretaro?"), tool("WebSearch", query="x")]).returncode == 0


def test_pasted_text_is_not_his_words(tmp_path):
    message = 'revisa esto <pasted_content id="1">una idea buenísima de Gemini</pasted_content id="1">'
    assert run(tmp_path, [user(message)]).returncode == 0


def test_a_background_notification_does_not_replace_his_message(tmp_path):
    entries = [user(OUTLAST), user("<task-notification>render listo</task-notification>")]
    assert run(tmp_path, entries).returncode == 2


def test_the_escape_word_releases_a_false_positive(tmp_path):
    entries = [user("¿qué idea tienes de por qué falló?"), said("NO_ES_IDEA: pregunta por un fallo.")]
    assert run(tmp_path, entries).returncode == 0


def test_a_blocked_stop_is_not_blocked_twice(tmp_path):
    assert run(tmp_path, [user(OUTLAST)], stop_hook_active=True).returncode == 0


def test_a_broken_payload_never_stops_the_work():
    result = subprocess.run([sys.executable, str(HOOK)], input="no es json", capture_output=True, text=True)
    assert result.returncode == 0
