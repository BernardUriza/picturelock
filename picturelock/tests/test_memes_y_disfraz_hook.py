"""memes-y-disfraz: a long's shot list repeats its meme, shows its game, leans on no single newscast,
and the hook fails closed when it cannot read the shot list stills_to_clips.py renders."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / ".claude/hooks/memes-y-disfraz.py"
SC = "../.claude/skills/satirical-tiktok/scripts/stills_to_clips.py"

_spec = importlib.util.spec_from_file_location("memes_y_disfraz", HOOK)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


def run(event) -> subprocess.CompletedProcess:
    raw = event if isinstance(event, str) else json.dumps(event)
    return subprocess.run([sys.executable, str(HOOK)], input=raw, capture_output=True, text=True)


def bash(command: str, cwd: Path) -> subprocess.CompletedProcess:
    return run({"tool_name": "Bash", "cwd": str(cwd), "tool_input": {"command": command}})


def meme(i: int) -> dict:
    return {"name": f"m{i}", "beats": 2, "meme": True, "clip": {"src": "/x/cafecito.mp4", "from": i}}


def broll(i: int, credit: str) -> dict:
    return {"name": f"b{i}", "beats": 2, "broll": True, "clip": {"src": "/x/v.mp4", "from": i}, "credit": credit}


def behind(i: int, credit: str) -> dict:
    return {"name": f"k{i}", "beats": 2, "file": "/x/card.png", "behind": {"src": "/x/v.mp4", "from": i, "credit": credit}}


GOOD = [meme(0), meme(1), meme(2), *(broll(i, "Dron Miguel · YouTube") for i in range(5))]


def write(tmp_path: Path, name: str, shots, **meta) -> Path:
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"id": name, "bpm": 72, **meta, "shots": shots}))
    return p


@pytest.fixture()
def lists(tmp_path: Path) -> Path:
    write(tmp_path, "good", GOOD)
    write(tmp_path, "bad", [meme(0), *GOOD[3:]])
    return tmp_path


@pytest.mark.parametrize("command", [
    "python3 -I {sc} {d}/bad.json",
    'python3 -I {sc} "{d}/bad.json"',
    "python3 -I {sc} '{d}/bad.json'",
    "I=bad; python3 -I {sc} {d}/$I.json",
    "export I=bad; python3 -I {sc} {d}/${{I}}.json",
    "PL={d}; cd $PL && python3 -I {sc} $PL/bad.json 2>&1 | tail -3",
    "cd {d} && python3 -I {sc} bad.json",
    "cd {d}\npython3 -I {sc} bad.json > log 2>&1",
    "cd {d}; caffeinate -dimsu -w $$ & I=bad; python3 -I {sc} $I.json",
    "cd {d} && uv run python {sc} bad.json",
    "cd {d} && uv run {sc} bad.json",
])
def test_every_command_shape_reaches_the_shot_list(lists: Path, command: str) -> None:
    p = bash(command.format(sc=SC, d=lists), Path("/"))
    assert p.returncode == 2, p.stderr
    assert "recurring meme appears 1 time" in p.stderr


@pytest.mark.parametrize("command", [
    "python3 -I {sc} {d}/good.json",
    "I=good; cd {d} && python3 -I {sc} $I.json",
    "grep -n foo {sc} {d}/bad.json",
    "git add {sc} {d}/bad.json",
    "sed -n 1,5p {sc}",
    "cd {d}; python3 -I - <<'E'\nimport x\nx.load('{sc}')\nprint(\"it's\")\nE\nls",
    "python3 -c \"print('{sc} {d}/bad.json')\"",
])
def test_good_lists_and_mere_mentions_pass(lists: Path, command: str) -> None:
    p = bash(command.format(sc=SC, d=lists), Path("/"))
    assert p.returncode == 0, p.stderr


@pytest.mark.parametrize("command", [
    "for I in a b; do python3 -I {sc} {d}/$I.json; done",
    "python3 -I {sc} $(ls {d}/*.json | head -1)",
    "python3 -I {sc} {d}/nope.json",
    "python3 -I {sc}",
    "echo 'unbalanced; python3 -I {sc} {d}/good.json",
])
def test_unreadable_shot_list_fails_closed(lists: Path, command: str) -> None:
    p = bash(command.format(sc=SC, d=lists), Path("/"))
    assert p.returncode == 2
    assert "could not read the shot list" in p.stderr and "literal path" in p.stderr


@pytest.mark.parametrize("raw", [
    "not json", "[1]", '"x"', '{"tool_name": "Bash", "tool_input": {"command": null}}',
    '{"tool_name": "Bash", "tool_input": "x"}', '{"tool_name": "Edit", "tool_input": {"command": "x"}}',
])
def test_odd_events_exit_quietly(raw: str) -> None:
    p = run(raw)
    assert p.returncode == 0 and not p.stderr


@pytest.mark.parametrize("body", ['{"id": "x", "shots": {"a": 1}}', "{not json", '{"id": "x", "shots": 3}'])
def test_malformed_shot_list_blocks(tmp_path: Path, body: str) -> None:
    (tmp_path / "x.json").write_text(body)
    p = bash(f"python3 -I {SC} {tmp_path}/x.json", tmp_path)
    assert p.returncode == 2 and "malformed shot list" in p.stderr


def test_a_long_without_memes_blocks_a_short_or_reel_does_not(tmp_path: Path) -> None:
    shots = GOOD[3:]
    assert any("no \"meme\": true" in x for x in hook.problems(write(tmp_path, "golf", shots)))
    assert hook.problems(write(tmp_path, "golf-short-2", shots)) == []
    assert hook.problems(write(tmp_path, "golf-reel", shots)) == []


def test_string_clip_on_a_meme_does_not_crash(tmp_path: Path) -> None:
    shots = [{"name": "m", "beats": 2, "meme": True, "clip": "str"} for _ in range(3)]  # falls back to the name
    assert hook.problems(write(tmp_path, "x", shots)) == []


def test_disguise_needs_three_credited_game_clips(tmp_path: Path) -> None:
    game = [broll(10 + i, "Fallout 3 · Bethesda · tráiler oficial, 2008") for i in range(2)]
    found = hook.problems(write(tmp_path, "x", [*GOOD, *game], disguise="Fallout 3"))
    assert any("disguise «Fallout 3» has 2 clip" in x for x in found)
    game.append(broll(20, "Fallout 3 · Bethesda · gameplay vía IGN, 2008"))
    assert hook.problems(write(tmp_path, "x", [*GOOD, *game], disguise="Fallout 3")) == []


def test_behind_footage_counts_toward_the_outlet_share(tmp_path: Path) -> None:
    # 5 independent b-roll + 4 N+ cards: 4 of 9 = 44 % > 40 %. Without the cards it was 0 of 5.
    shots = [*GOOD, *(behind(i, "Hacienda de las Flores · N+ · YouTube") for i in range(4))]
    found = hook.problems(write(tmp_path, "x", shots))
    assert any("4 of 9 footage shots" in x and "«N+»" in x for x in found)
    shots = [*GOOD, *(behind(i, "Hacienda de las Flores · N+ · YouTube") for i in range(3))]
    assert hook.problems(write(tmp_path, "x", shots)) == []   # 3 of 8 = 37.5 %


def test_disguise_footage_behind_cards_is_not_an_outlet(tmp_path: Path) -> None:
    game = [behind(i, "Fallout 3 · Bethesda · gameplay vía IGN, 2008") for i in range(9)]
    clips = [broll(10 + i, "Fallout 3 · Bethesda · tráiler oficial, 2008") for i in range(3)]
    news = [broll(20 + i, "N+ · YouTube") for i in range(2)]
    assert hook.problems(write(tmp_path, "x", [*GOOD, *game, *clips, *news], disguise="Fallout 3")) == []


@pytest.mark.parametrize("credit, outlet", [
    ("Imagen de dron · Juan Pérez · YouTube", ""),
    ("Estadio Azteca desde el aire · DronMX · YouTube 2024", ""),
    ("Imagen Noticias · 2024", "Imagen Noticias"),
    ("Imagen Televisión · YouTube", "Imagen Televisión"),
    ("TV Azteca · 2023", "TV Azteca"),
    ("Azteca Noticias · YouTube", "Azteca Noticias"),
    ("Azteca Uno", "Azteca Uno"),
    ("Hacienda de las Flores · N+ · YouTube", "N+"),
    ("Milenio · sep-2022", "Milenio"),
    ("Travesías Urbanas México · YouTube", ""),
])
def test_news_outlet_names_whole_outlets_only(credit: str, outlet: str) -> None:
    assert hook.news_outlet(credit) == outlet
