"""Editing a script after the take must cost only what the edit touches (2026-10-09).

Covers the satirical-tiktok skill scripts (run on tmp files, the way the skill runs them) and
the content-hash cache they rely on: regrid --keep-fitting, stills_to_clips skipping unchanged
clips, @p<id> card anchors, music_from_shots naming the hand edits --force drops, and
phrases.mjs stale/--ids.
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

from picturelock.ffmpeg_runner import cached_run, ffmpeg_bin, ffprobe_bin, probe_duration, run

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts"
BEAT = 60 / 72


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- ffmpeg_runner: the cache key is the content ---------------------------------------------

def _copy_cmd(src: Path, out: Path) -> list[str]:
    return [sys.executable, "-c",
            f"import shutil; shutil.copy({str(src)!r}, {str(out)!r})"]


def test_touching_an_input_is_a_cache_hit_and_same_size_edits_are_not(tmp_path: Path) -> None:
    src, out, cache = tmp_path / "clip.bin", tmp_path / "out.bin", tmp_path / "cache"
    src.write_bytes(b"AAAA")
    kw = dict(inputs=[src], output=out, cache_dir=cache, cache_key="k")
    assert cached_run(_copy_cmd(src, out), **kw) is True
    st = src.stat()
    os.utime(src, (st.st_atime + 100, st.st_mtime + 100))  # re-rendered byte-identical
    assert cached_run(_copy_cmd(src, out), **kw) is False
    st = src.stat()
    src.write_bytes(b"BBBB")  # same size, same second: the old key could not see it
    os.utime(src, (st.st_atime, st.st_mtime))
    assert cached_run(_copy_cmd(src, out), **kw) is True
    assert out.read_bytes() == b"BBBB"


def test_a_run_that_dies_mid_write_is_never_a_cache_hit(tmp_path: Path) -> None:
    """vidrios, 2026-10-26: a good render, its output deleted by hand, the re-run killed mid-write
    (ENOSPC). The partial file plus the still-matching sentinel used to be served as cached."""
    src, out, cache = tmp_path / "clip.bin", tmp_path / "out.bin", tmp_path / "cache"
    src.write_bytes(b"AAAA")
    kw = dict(inputs=[src], output=out, cache_dir=cache, cache_key="k")
    assert cached_run(_copy_cmd(src, out), **kw) is True
    out.unlink()
    dies = [sys.executable, "-c", f"open({str(out)!r}, 'wb').write(b'AA'); raise SystemExit(1)"]
    with pytest.raises(RuntimeError):
        cached_run(dies, inputs=[src], output=out, cache_dir=cache, cache_key="k")
    assert not out.exists()                       # the partial output is removed
    assert cached_run(_copy_cmd(src, out), **kw) is True
    assert out.read_bytes() == b"AAAA"


# ---- regrid --keep-fitting ------------------------------------------------------------------

def _regrid_fixture(tmp: Path, recorded: list[float]) -> tuple[Path, Path, Path]:
    script = tmp / "script-x.js"
    script.write_text("export const x = {\n  id: \"x-demo\",\n  videoDuration: 20,\n  phrases: [\n"
                      + "".join(f"    {{ id: {i}, start: {1.667 + i * 5:.3f}, end: {6.667 + i * 5:.3f}, "
                                f"text: \"frase {i}\" }},\n" for i in range(len(recorded)))
                      + "  ],\n};\n")
    shots = tmp / "shots.json"
    shots.write_text(json.dumps({"id": "x", "bpm": 72, "shots": [
        {"name": f"0{k}-s", "gallery": "g", "beats": 4} for k in range(4)]}))
    manifest = tmp / "manifest.json"
    manifest.write_text(json.dumps({"phrases": [
        {"id": i, "start": 1.667 + i * 5, "end": 6.667 + i * 5, "text": f"frase {i}",
         "recordedDurationSeconds": r} for i, r in enumerate(recorded)]}))
    return script, shots, manifest


def _regrid(script: Path, shots: Path, manifest: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(SCRIPTS / "regrid.py"), str(script), str(shots),
                           str(manifest), "--shots-per-phrase", "1,2,1", *extra],
                          capture_output=True, text=True)


def _set_recorded(manifest: Path, pid: int, seconds: float) -> None:
    doc = json.loads(manifest.read_text())
    doc["phrases"][pid]["recordedDurationSeconds"] = seconds
    manifest.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


def _slots(manifest: Path) -> list[tuple[int, int]]:
    return [(round(p["start"] / BEAT), round(p["end"] / BEAT))
            for p in json.loads(manifest.read_text())["phrases"]]


@pytest.fixture
def fitted(tmp_path: Path) -> tuple[Path, Path, Path]:
    files = _regrid_fixture(tmp_path, [3.0, 3.0, 3.0])  # 3.0 + 0.7 air -> 5 beats each
    assert _regrid(*files).returncode == 0
    return files


def test_keep_fitting_leaves_a_patch_that_fits_byte_identical(fitted) -> None:
    script, shots, manifest = fitted
    _set_recorded(manifest, 1, 2.4)  # needs 4 beats: 1 beat of slack is kept
    before = [p.read_bytes() for p in (script, shots, manifest)]
    r = _regrid(script, shots, manifest, "--keep-fitting")
    assert r.returncode == 0, r.stderr
    assert [p.read_bytes() for p in (script, shots, manifest)] == before


def test_keep_fitting_grows_an_overflow_and_shifts_only_later_slots(fitted) -> None:
    script, shots, manifest = fitted
    old = _slots(manifest)
    old_shots = json.loads(shots.read_text())["shots"]
    _set_recorded(manifest, 1, 4.8)  # needs 7 beats: +2
    assert _regrid(script, shots, manifest, "--keep-fitting").returncode == 0
    new = _slots(manifest)
    assert new[0] == old[0]
    assert new[1] == (old[1][0], old[1][1] + 2)
    assert new[2] == (old[2][0] + 2, old[2][1] + 2)
    assert json.loads(shots.read_text())["shots"][0] == old_shots[0]  # earlier shots untouched


def test_keep_fitting_shrinks_only_with_two_beats_of_slack(fitted) -> None:
    script, shots, manifest = fitted
    _set_recorded(manifest, 1, 1.0)  # needs 3 beats of the 5 it has
    assert _regrid(script, shots, manifest, "--keep-fitting").returncode == 0
    s, e = _slots(manifest)[1]
    assert e - s == 3


def test_an_insert_before_the_first_shot_is_a_cold_open(tmp_path: Path) -> None:
    """marcha, 2026-10-21: the megaphone opens the video at beat 0. regrid used to refuse it."""
    script, shots, manifest = _regrid_fixture(tmp_path, [3.0, 3.0, 3.0])
    doc = json.loads(shots.read_text())
    doc["shots"].insert(0, {"name": "00-open", "clip": {"src": "x.mp4", "from": 0, "to": 9}, "beats": 11})
    shots.write_text(json.dumps(doc))
    r = _regrid(script, shots, manifest, "--intro", "0")
    assert r.returncode == 0, r.stderr
    slots = _slots(manifest)
    assert slots[0] == (11, 16)  # the first phrase starts right after the 11-beat insert
    assert [s["beats"] for s in json.loads(shots.read_text())["shots"]][0] == 11


# ---- stills_to_clips re-renders a stale diagram before cutting it ---------------------------

def _fake_run(calls: list, frames: int):
    class Done:
        stdout = f"{frames}\n"
    def run(cmd, **kw):
        calls.append(cmd)
        return Done()
    return run


def test_a_diagram_shot_asks_picturelock_to_refresh_its_mp4(tmp_path: Path, monkeypatch) -> None:
    mod = _script("stills_to_clips")
    calls: list[list[str]] = []
    monkeypatch.setattr(mod.subprocess, "run", _fake_run(calls, 275))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "diagrams").mkdir()
    (tmp_path / "diagrams/agua-k027.json").write_text("{}")
    mod.refresh_diagram(Path("build_diagrams/agua-k027-youtube.mp4"), 275)
    mod.refresh_diagram(Path("build_diagrams/sin-spec-youtube.mp4"), 275)   # no spec: left as is
    mod.refresh_diagram(Path("recordings/agua-k027-youtube.mp4"), 275)      # not a diagram
    assert [c[:4] for c in calls if c[0] == "uv"] == [["uv", "run", "picturelock", "diagram"]]
    assert calls[0][4:] == ["diagrams/agua-k027.json", "-f", "youtube"]


def test_a_diagram_longer_than_its_shot_is_refused(tmp_path: Path, monkeypatch) -> None:
    mod = _script("stills_to_clips")
    monkeypatch.setattr(mod.subprocess, "run", _fake_run([], 350))   # 14 beats in an 11-beat slot
    monkeypatch.chdir(tmp_path)
    (tmp_path / "diagrams").mkdir()
    (tmp_path / "diagrams/agua-k027.json").write_text("{}")
    with pytest.raises(SystemExit, match="mid-animation"):
        mod.refresh_diagram(Path("build_diagrams/agua-k027-youtube.mp4"), 275)


# ---- stills_to_clips renders only the clips that changed -------------------------------------

def test_stills_to_clips_skips_unchanged_clips(tmp_path: Path) -> None:
    still = tmp_path / "card.png"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=gray:s=240x520", "-frames:v", "1", str(still)])
    (tmp_path / "gallery").mkdir()
    (tmp_path / "gallery/index.jsonl").write_text("")
    spec = {"id": "t", "bpm": 72, "shots": [
        {"name": "01-a", "file": str(still), "beats": 2, "zoom": "in"},
        {"name": "02-b", "file": str(still), "beats": 3, "zoom": "out"}]}
    shots = tmp_path / "shots.json"

    def render() -> str:
        shots.write_text(json.dumps(spec))
        r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "stills_to_clips.py"), str(shots)],
                           cwd=tmp_path, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout

    render()
    a, b = tmp_path / "recordings_t/01-a.mp4", tmp_path / "recordings_t/02-b.mp4"
    a_ns, b_ns = a.stat().st_mtime_ns, b.stat().st_mtime_ns
    spec["shots"][0]["beats"] = 3
    out = render()
    assert a.stat().st_mtime_ns != a_ns  # its beats changed: rendered again
    assert b.stat().st_mtime_ns == b_ns  # unchanged: skipped
    assert "02-b.mp4  75 frames  unchanged, skipped" in out
    side = b.with_name(b.name + ".hash")
    assert side.stat().st_mtime >= shots.stat().st_mtime  # verify_render reads it as checked


# ---- @p<id> card anchors -----------------------------------------------------------------------

def test_cards_anchored_to_a_phrase_follow_its_slot() -> None:
    rt = _script("render_target")
    starts = {0: 1.667, 7: 62.5}
    assert rt.resolve_card("LECCIÓN 2 · NI ADMITIR@p7+3.5", starts) == "LECCIÓN 2 · NI ADMITIR@62.500+3.5"
    assert rt.resolve_card("«WITHOUT ADMITTING» · SEC@p7+0.4+3", starts) == "«WITHOUT ADMITTING» · SEC@62.900+3"
    assert rt.resolve_card("X@p0-5+2", starts) == "X@0.000+2"  # never before the video
    assert rt.resolve_card("ABSOLUTO@10.8+3.5", starts) == "ABSOLUTO@10.8+3.5"
    with pytest.raises(SystemExit):
        rt.resolve_card("X@p9+3", starts)


def test_cards_anchored_to_a_shot_follow_the_insert(tmp_path: Path) -> None:
    rt = _script("render_target")
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"id": "t", "bpm": 72, "shots": [
        {"name": "00-a", "gallery": "g", "beats": 6}, {"name": "01-quote", "clip": {"src": "x"}, "beats": 12}]}))
    spans = rt.shot_spans(shots)
    assert spans == {0: (0.0, 5.0), 1: (5.0, 10.0)}
    assert rt.resolve_card("«Q»@s01+shot", {}, spans) == "«Q»@5.000+9.70"       # the shot, minus 0.3 s
    assert rt.resolve_card("«Q»@s01+2+shot", {}, spans) == "«Q»@7.000+7.70"     # starts later, ends the same
    assert rt.resolve_card("«Q»@s01+0.5+3", {}, spans) == "«Q»@5.500+3"
    with pytest.raises(SystemExit):
        rt.resolve_card("«Q»@s07+3", {}, spans)
    with pytest.raises(SystemExit):
        rt.resolve_card("«Q»@p1+shot", {1: 4.0}, spans)


def test_music_from_shots_moving_hits_to_the_sfx_stem_is_not_a_hand_edit(tmp_path: Path) -> None:
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"id": "t", "bpm": 72, "shots": [
        {"name": "01-a", "gallery": "g", "beats": 4, "foley": "water_drip"}, {"name": "02-b", "gallery": "g", "beats": 8}]}))
    music, sfx = tmp_path / "music.json", tmp_path / "sfx.json"
    cmd = [sys.executable, "-I", str(SCRIPTS / "music_from_shots.py"), str(shots), str(music)]
    assert subprocess.run(cmd, capture_output=True, text=True).returncode == 0   # one stem first
    r = subprocess.run([*cmd, "--force", "--sfx-out", str(sfx)], capture_output=True, text=True)
    assert r.returncode == 0 and "WARNING" not in r.stderr, r.stderr
    bed = {t["name"] for t in json.loads(music.read_text())["tracks"]}
    hits = {t["name"] for t in json.loads(sfx.read_text())["tracks"]}
    assert "crash-on-cuts" in hits and "01-a-water_drip" in hits and "pad-root" in bed
    assert not bed & hits and "stem" not in json.dumps(json.loads(sfx.read_text()))


def test_music_from_shots_an_accent_sounds_even_when_marked_quiet(tmp_path: Path) -> None:
    """cyberpunk and queretaro lost every chapter hit: all their shots were quiet, accents too."""
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"id": "t", "bpm": 72, "shots": [
        {"name": "01-a", "gallery": "g", "beats": 4, "quiet": True},
        {"name": "02-b", "gallery": "g", "beats": 4, "quiet": True, "accent": True}]}))
    music, sfx = tmp_path / "music.json", tmp_path / "sfx.json"
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "music_from_shots.py"), str(shots), str(music),
                        "--sfx-out", str(sfx)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    tracks = {t["name"]: t["steps"] for t in json.loads(sfx.read_text())["tracks"]}
    assert tracks["crash-on-cuts"][4] == 100 and tracks["stop-bell"][4]
    assert not tracks["crash-on-cuts"][0]


# ---- music_from_shots names what --force drops -----------------------------------------------

def test_music_from_shots_lists_the_hand_edits_before_force_drops_them(tmp_path: Path) -> None:
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"id": "t", "bpm": 72, "shots": [
        {"name": "01-a", "gallery": "g", "beats": 4}, {"name": "02-b", "gallery": "g", "beats": 8}]}))
    music = tmp_path / "music.json"
    cmd = [sys.executable, "-I", str(SCRIPTS / "music_from_shots.py"), str(shots), str(music)]
    assert subprocess.run(cmd, capture_output=True, text=True).returncode == 0
    doc = json.loads(music.read_text())
    doc["tracks"][0]["note"] += 2                       # pad-root re-voiced by hand
    doc["tracks"].append({"name": "my-riser", "voice": "bell", "quant": 24, "length": 12,
                          "enter": 0, "exit": 3, "steps": [0] * 12})
    music.write_text(json.dumps(doc))
    shots.write_text(json.dumps({"id": "t", "bpm": 72, "shots": [   # a regrid moved the cut
        {"name": "01-a", "gallery": "g", "beats": 8}, {"name": "02-b", "gallery": "g", "beats": 8}]}))
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode != 0 and "pad-root" in r.stderr and "my-riser" in r.stderr
    assert "crash-on-cuts" not in r.stderr  # grid-derived steps are expected to move
    r = subprocess.run([*cmd, "--force"], capture_output=True, text=True)
    assert r.returncode == 0 and "my-riser" in r.stderr


# ---- phrases.mjs stale / --ids -----------------------------------------------------------------

NODE = shutil.which("node")


def _phrases(tmp: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([NODE, str(SCRIPTS / "phrases.mjs"), *args], cwd=tmp,
                          capture_output=True, text=True)


@pytest.fixture
def edited(tmp_path: Path) -> Path:
    (tmp_path / "script-x.js").write_text("export const x = { id: \"x-demo\", videoDuration: 10, phrases: [\n"
        "  { id: 0, start: 1.667, end: 3.333, text: \"Hola barrio.\" },\n"
        "  { id: 1, start: 3.333, end: 5, text: \"Pagó 868 mil pesos.\" },\n"
        "  { id: 2, start: 5, end: 6.667, text: \"Y nadie dijo nada.\" },\n"
        "  { id: 3, start: 6.667, end: 8.333, text: \"Fin.\" },\n] };\n")
    (tmp_path / "manifest.json").write_text(json.dumps({"phrases": [
        {"id": 0, "text": "Hola barrio."},
        {"id": 1, "text": "Pagó 868,000 pesos", "spoken": "Pagó ochocientos sesenta y ocho mil pesos"},
        {"id": 2, "text": "Y nadie vio nada."},
        {"id": 3, "text": "Fin."},
        {"id": 4, "text": "Un consejo."}]}))
    return tmp_path


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_stale_tells_caption_only_edits_from_patches(edited: Path) -> None:
    r = _phrases(edited, "script-x.js", "stale", "manifest.json")
    rows = dict(line.split(None, 1) for line in r.stdout.splitlines() if line.strip()[:1].isdigit())
    assert r.returncode == 1
    assert rows["0"] == "ok" and rows["3"] == "ok"
    assert rows["1"] == "CAPTION"  # digits vs spelled, punctuation: the voice said the same
    assert rows["2"].startswith("PATCH") and "take --ids 1,2,3, keep 1,2,3" in rows["2"]
    assert rows["4"] == "PRUNE"


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_write_captions_fixes_only_the_caption_rows(edited: Path) -> None:
    _phrases(edited, "script-x.js", "stale", "manifest.json", "--write-captions")
    texts = [p["text"] for p in json.loads((edited / "manifest.json").read_text())["phrases"]]
    assert texts == ["Hola barrio.", "Pagó 868 mil pesos.", "Y nadie vio nada.", "Fin.", "Un consejo."]


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_ids_select_a_patch_take_and_its_phrase_list(edited: Path) -> None:
    take = _phrases(edited, "script-x.js", "take", "--ids", "0,1,2").stdout.strip()
    assert take == "Hola barrio.\n\nPagó ochocientos sesenta y ocho mil pesos.\n\nY nadie dijo nada."
    doc = json.loads(_phrases(edited, "script-x.js", "json", "--ids", "1").stdout)
    assert [p["id"] for p in doc["phrases"]] == [1]
    assert doc["phrases"][0]["spoken"] == "Pagó ochocientos sesenta y ocho mil pesos."
    assert _phrases(edited, "script-x.js", "take", "--ids", "9").returncode == 2


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_ids_with_a_trailing_comma_never_pull_in_phrase_0(edited: Path) -> None:
    # `seq -s, 1 2` on macOS prints "1,2,": Number("") was 0, so phrase 0 opened every chapter take.
    take = _phrases(edited, "script-x.js", "take", "--ids", "1,2,").stdout.strip()
    assert take == "Pagó ochocientos sesenta y ocho mil pesos.\n\nY nadie dijo nada."
    doc = json.loads(_phrases(edited, "script-x.js", "json", "--ids", "1,2,").stdout)
    assert [p["id"] for p in doc["phrases"]] == [1, 2]
    assert _phrases(edited, "script-x.js", "take", "--ids", "1,x").returncode == 2
    assert _phrases(edited, "script-x.js", "take", "--ids", ",").returncode == 2


# ---- phrases.mjs: numbers in the take are spelled the way people say them --------------------

@pytest.mark.parametrize("digits,spoken", [
    ("1.24 millones de dólares", "uno punto veinticuatro millones de dólares"),
    ("1.8 millones de acres", "uno punto ocho millones de acres"),
    ("46.7% vive", "cuarenta y seis punto siete por ciento vive"),
    # A space before % is the Spanish norm; the take read «El uno % tiene…» (ley-aguas, 2026-12-04)
    ("El 1 % tiene", "El uno por ciento tiene"),
    ("El 80 % sale", "El ochenta por ciento sale"),
    ("1.05 metros", "uno punto cero cinco metros"),
    ("7.7 grados", "siete punto siete grados"),
    ("21 años", "veintiún años"),
    ("En 2021 le abrieron", "En dos mil veintiuno le abrieron"),   # no apocope before a pronoun
    ("2021 personas", "dos mil veintiuna personas"),
    ("en abril de 2021 dijo esto", "en abril de dos mil veintiuno dijo esto"),   # a year counts nothing
    ("Desde 2021 cuesta", "Desde dos mil veintiuno cuesta"),
    # Gender from the noun's ending, not a closed list (agua, 2026-10-17: "unas seiscientos colonias")
    ("unas 600 colonias", "unas seiscientas colonias"),
    ("627 colonias", "seiscientas veintisiete colonias"),
    ("21 descargas", "veintiuna descargas"),
    ("1 casa", "una casa"),
    ("200 instituciones", "doscientas instituciones"),
    ("300 días", "trescientos días"),            # masculine despite the -a
    ("200 sistemas", "doscientos sistemas"),
    ("21 a 30", "veintiuno a treinta"),          # a preposition is not a feminine noun
])
def test_take_spells_decimals_as_spoken(digits: str, spoken: str) -> None:
    js = (f"import {{ spellNumbers }} from {json.dumps(str(SCRIPTS / 'phrases.mjs'))};"
          f"console.log(spellNumbers({json.dumps(digits)}))")
    out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == spoken


def test_regrid_keeps_a_song_intro_shot_at_its_beats(tmp_path: Path) -> None:
    """The first phrase's group may start with shots that ARE the intro (Hawái: 8 beats of the
    song over a still before the voice). They keep --intro; only the voiced shot stretches."""
    script = tmp_path / "script-x.js"
    script.write_text("export const x = {\n  id: \"x-demo\",\n  videoDuration: 25,\n  phrases: [\n"
                      "    { id: 0, start: 6.667, end: 15.000, text: \"uno\" },\n"
                      "    { id: 1, start: 15.000, end: 20.000, text: \"dos\" },\n  ],\n};\n")
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"id": "x", "bpm": 72, "shots": [
        {"name": "00-intro", "gallery": "g", "beats": 8}, {"name": "01-a", "gallery": "g", "beats": 10},
        {"name": "02-b", "gallery": "g", "beats": 12}]}))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"phrases": [
        {"id": 0, "start": 6.667, "end": 15.0, "text": "uno", "recordedDurationSeconds": 11.0},
        {"id": 1, "start": 15.0, "end": 20.0, "text": "dos", "recordedDurationSeconds": 3.0}]}))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "regrid.py"), str(script), str(shots),
                        str(manifest), "--shots-per-phrase", "2,1", "--intro", "8"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    beats = [s["beats"] for s in json.loads(shots.read_text())["shots"]]
    assert beats[0] == 8
    assert _slots(manifest)[0][0] == 8  # the voice starts on the cut out of the intro shot


# ---- inserts: real source clips between two phrases (El Zapotillo, 2026-10-09) ---------------

def test_regrid_keeps_an_insert_at_its_length_and_moves_later_slots(tmp_path: Path) -> None:
    script, shots, manifest = _regrid_fixture(tmp_path, [3.0, 3.0, 3.0])
    doc = json.loads(shots.read_text())
    doc["shots"].insert(1, {"name": "01b-amlo", "clip": {"src": "x.mp4", "from": 73.8}, "beats": 7})
    shots.write_text(json.dumps(doc))
    r = _regrid(script, shots, manifest)   # --shots-per-phrase 1,2,1: the insert is not counted
    assert r.returncode == 0, r.stderr
    after = json.loads(shots.read_text())["shots"]
    assert after[1]["beats"] == 7                       # a quote is as long as it is
    assert _slots(manifest) == [(2, 7), (14, 19), (19, 24)]  # phrase 1 waits out the insert
    starts = [0]
    for s in after:
        starts.append(starts[-1] + s["beats"])
    assert starts[1:3] == [7, 14]                       # the insert fills exactly the gap


def test_regrid_follows_the_script_order_not_the_ids(tmp_path: Path) -> None:
    # A revision slots a new phrase (id 9) between 0 and 1 so the recorded ones keep their ids.
    script, shots, manifest = _regrid_fixture(tmp_path, [3.0, 3.0, 3.0])
    script.write_text(script.read_text().replace("{ id: 2,", "{ id: 9,").replace("frase 2", "frase 9"))
    js = script.read_text()
    a, b = js.index("    { id: 1,"), js.index("    { id: 9,")
    line1, line9 = js[a:b], js[b:js.index("  ],")]
    script.write_text(js[:a] + line9 + line1 + js[js.index("  ],"):])
    doc = json.loads(manifest.read_text())
    doc["phrases"][2]["id"] = 9
    doc["phrases"][2]["recordedDurationSeconds"] = 7.0      # the new phrase is the long one
    manifest.write_text(json.dumps(doc))
    r = _regrid(script, shots, manifest)
    assert r.returncode == 0, r.stderr
    man = json.loads(manifest.read_text())["phrases"]
    assert [p["id"] for p in man] == [0, 9, 1]              # the manifest is rewritten in play order
    assert _slots(manifest) == [(2, 7), (7, 17), (17, 22)]  # 9 plays second, with its 10 beats


def test_regrid_keeps_a_diagrams_beats_and_stretches_the_phrases_other_shots(tmp_path: Path) -> None:
    """tlajomulco-short 2026-10-30: the 9-beat diagram got 8 and stills_to_clips refused the cut."""
    script, shots, manifest = _regrid_fixture(tmp_path, [3.0, 8.0, 3.0])
    doc = json.loads(shots.read_text())
    doc["shots"][1] = {"name": "01-diagram", "video": "build_diagrams/x-short.mp4", "beats": 4}
    shots.write_text(json.dumps(doc))
    r = _regrid(script, shots, manifest)
    assert r.returncode == 0, r.stderr
    beats = [s["beats"] for s in json.loads(shots.read_text())["shots"]]
    assert beats[1] == 4 and beats[2] == 7              # phrase 1 needs 11 beats: the still takes 7


def test_regrid_refuses_an_insert_inside_a_phrase(tmp_path: Path) -> None:
    script, shots, manifest = _regrid_fixture(tmp_path, [3.0, 3.0, 3.0])
    doc = json.loads(shots.read_text())
    doc["shots"].insert(2, {"name": "02b-amlo", "clip": {"src": "x.mp4", "from": 0}, "beats": 7})
    shots.write_text(json.dumps(doc))   # between the two shots of phrase 1
    r = _regrid(script, shots, manifest)
    assert r.returncode != 0 and "splits a phrase" in r.stderr


def test_stills_to_clips_cuts_an_insert_with_its_audio(tmp_path: Path) -> None:
    src = tmp_path / "noticiero.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "testsrc=duration=8:size=640x360:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=700:duration=8", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(src)])
    still = tmp_path / "card.png"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=gray:s=640x360", "-frames:v", "1", str(still)])
    (tmp_path / "gallery").mkdir()
    (tmp_path / "gallery/index.jsonl").write_text("")
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"id": "t", "bpm": 72, "format": "youtube", "shots": [
        {"name": "01-a", "file": str(still), "beats": 2, "zoom": "in"},
        {"name": "02-quote", "clip": {"src": str(src), "from": 2.5, "to": 4.0}, "beats": 3, "credit": "Milenio · 2022"},
        {"name": "03-b", "file": str(still), "beats": 4, "zoom": "out"}]}))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "stills_to_clips.py"), str(shots)],
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rec = tmp_path / "recordings_t"
    assert json.loads((rec / "inserts.json").read_text()) == [
        {"audio": "02-quote.wav", "start": 1.667, "end": 4.167, "speech_end": 3.167}]
    assert abs(probe_duration(rec / "02-quote.wav") - 2.5) < 0.03   # padded to the shot
    tail = run([ffmpeg_bin(), "-hide_banner", "-ss", "1.7", "-i", str(rec / "02-quote.wav"),
                "-af", "astats=metadata=0", "-f", "null", "-"]).stderr
    assert "RMS level dB: -inf" in tail    # nothing after "to": the next word never leaks in
    frames = run([ffprobe_bin(), "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                  "stream=nb_read_frames,width,height", "-of", "csv=p=0", str(rec / "02-quote.mp4")]).stdout.strip()
    assert frames == "1920,1080,75"


def test_an_insert_with_a_vertical_clip_beside_keeps_its_length_and_mixes_the_side_low(tmp_path: Path) -> None:
    speaker = tmp_path / "mananera.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "testsrc=duration=6:size=640x360:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=700:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(speaker)])
    march = tmp_path / "marcha.mp4"      # vertical and shorter than the shot: it loops
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "testsrc=duration=1.5:size=360x640:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=300:duration=1.5", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(march)])
    mod = _script("stills_to_clips")
    s = {"name": "q", "clip": {"src": str(speaker), "from": 1.0, "to": 2.0}, "credit": "Presidencia",
         "beside": {"src": str(march), "gain": 0.2, "credit": "Marcha"}}
    wav = mod.render_insert(s, 1, 3, 75, tmp_path, 1920, 1080)
    frames = run([ffprobe_bin(), "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                  "stream=nb_read_frames,width,height", "-of", "csv=p=0", str(tmp_path / "q.mp4")]).stdout.strip()
    assert frames == "1920,1080,75"
    assert abs(probe_duration(wav) - 2.5) < 0.03
    tail = run([ffmpeg_bin(), "-hide_banner", "-ss", "1.3", "-t", "0.8", "-i", str(wav),
                "-af", "astats=metadata=0", "-f", "null", "-"]).stderr
    assert "RMS level dB: -inf" not in tail      # after the speaker stops, the march is still heard


def test_a_blur_backdrop_fills_the_pillarbox_of_a_vertical_insert(tmp_path: Path) -> None:
    march = tmp_path / "marcha.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=red:s=360x640:rate=30:d=2",
         "-f", "lavfi", "-i", "sine=frequency=300:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(march)])
    mod = _script("stills_to_clips")
    mod.render_insert({"name": "c", "clip": {"src": str(march), "from": 0}, "backdrop": "blur"},
                      1, 3, 25, tmp_path, 1920, 1080)
    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", str(tmp_path / "c.mp4"), "-frames:v", "1",
                          "-vf", "crop=40:40:0:0,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    assert raw[0] > 100          # the corner is the clip blurred (red), not black


def test_an_insert_shorter_than_its_slot_holds_its_last_frame(tmp_path: Path) -> None:
    """agua-mananera 2026-10-30: a 3.37 s chant in a 5-beat slot came out 24 frames short."""
    chant = tmp_path / "chant.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=red:s=360x640:rate=30:d=1",
         "-f", "lavfi", "-i", "sine=frequency=300:duration=1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(chant)])
    mod = _script("stills_to_clips")
    for name, extra in (("plain", {}), ("blur", {"backdrop": "blur"})):
        mod.render_insert({"name": name, "clip": {"src": str(chant), "from": 0}, **extra},
                          1, 3, 60, tmp_path, 1920, 1080)
        frames = run([ffprobe_bin(), "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                      "stream=nb_read_frames", "-of", "csv=p=0", str(tmp_path / f"{name}.mp4")]).stdout.strip()
        assert frames == "60", name


def test_a_youtube_receipt_stack_ends_above_the_captions():
    """marcha 2026-10-21: an 80 %-tall stack centred at 55 % ran under the burned captions."""
    rc = _script("receipt_card")
    H = 1080
    top, max_h = rc.band("youtube", H)
    assert top == round(H * 0.094) and top + max_h <= round(H * 0.745)
    for total in (200, 500, max_h):
        y = rc.place("youtube", H, 0.55, total)
        bottom_zoomed = H / 2 + (y + total - H / 2) * 1.2  # stills_to_clips' widest zoom
        assert y >= top and bottom_zoomed < H * 0.815        # two caption lines start there
    assert rc.place("youtube", H, 0.55, 200) == round(H * 0.55 - 100)  # short stacks stay centred
    # the phone layout is unchanged
    assert rc.band("phone", 2556)[1] == round(2556 * 0.8)
    assert rc.place("phone", 2556, 0.52, 1000) == round(2556 * 0.52 - 500)


def test_retempo_on_a_sped_bundle_speeds_only_the_patched_phrase(tmp_path: Path) -> None:
    """A patch take lands at 1.0 in a 1.1 bundle; retempo used to answer "already at 1.1"."""
    bundle = tmp_path / "b"
    bundle.mkdir()
    for name in ("phrase-00.mp3", "phrase-01.p.mp3"):
        run([ffmpeg_bin(), "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=2.2",
             "-c:a", "libmp3lame", str(bundle / name)])
    shutil.copy(bundle / "phrase-00.mp3", bundle / "phrase-00.t110.mp3")
    (bundle / "phrase-01.transcript.json").write_text(json.dumps(
        {"words": [{"start": 1.1, "end": 2.2, "word": "x"}]}))
    man = {"tempo": 1.1, "phrases": [
        {"id": 0, "audioFile": "phrase-00.t110.mp3", "sourceAudioFile": "phrase-00.mp3",
         "recordedDurationSeconds": 2.0},
        {"id": 1, "audioFile": "phrase-01.p.mp3", "recordedDurationSeconds": 2.2}]}
    (bundle / "manifest.json").write_text(json.dumps(man))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "retempo.py"), str(bundle), "--tempo", "1.1"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads((bundle / "manifest.json").read_text())["phrases"]
    assert out[0] == man["phrases"][0]
    assert out[1]["audioFile"] == "phrase-01.p.t110.mp3"
    assert out[1]["recordedDurationSeconds"] == pytest.approx(2.0, abs=0.06)
    words = json.loads((bundle / "phrase-01.transcript.json").read_text())["words"]
    assert words[0]["start"] == pytest.approx(1.0)


def test_retempo_keep_natural_leaves_the_listed_phrase_at_1_0(tmp_path: Path) -> None:
    """zacatecas-short (2026-10-30): at 1.1 Arbor swallowed «se da» of the cat's pun; the rest of the
    bundle still had to be sped up to fit 60 s."""
    bundle = tmp_path / "b"
    bundle.mkdir()
    for n in (0, 1):
        run([ffmpeg_bin(), "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=2.2",
             "-c:a", "libmp3lame", str(bundle / f"phrase-{n:02d}.mp3")])
        (bundle / f"phrase-{n:02d}.transcript.json").write_text(json.dumps(
            {"words": [{"start": 1.1, "end": 2.2, "word": "x"}]}))
    man = {"phrases": [{"id": n, "audioFile": f"phrase-{n:02d}.mp3", "recordedDurationSeconds": 2.2}
                       for n in (0, 1)]}
    (bundle / "manifest.json").write_text(json.dumps(man))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "retempo.py"), str(bundle), "--tempo", "1.1",
                        "--keep-natural", "1"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads((bundle / "manifest.json").read_text())["phrases"]
    assert out[0]["audioFile"] == "phrase-00.t110.mp3"
    assert out[0]["recordedDurationSeconds"] == pytest.approx(2.0, abs=0.06)
    assert out[1]["audioFile"] == "phrase-01.mp3"
    assert out[1]["recordedDurationSeconds"] == pytest.approx(2.2, abs=0.06)
    words = json.loads((bundle / "phrase-01.transcript.json").read_text())["words"]
    assert words[0]["start"] == pytest.approx(1.1)


# ---- a receipt built for the other format is refused, not cropped --------------------------------

def test_stills_to_clips_refuses_a_wide_receipt_in_a_phone_frame(tmp_path: Path) -> None:
    """torrepatria-short (2026-10-29) and imss-short (2026-10-28) shipped a 1920x1080 receipt card
    in a 1178x2556 shot list: the crop kept 498 of 1920 px and the text was cut at both edges."""
    card = tmp_path / "c-wide.png"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=gray:s=1920x1080", "-frames:v", "1", str(card)])
    (tmp_path / "gallery").mkdir()
    (tmp_path / "gallery/index.jsonl").write_text("")
    spec = {"id": "t", "bpm": 72, "format": "phone", "shots": [
        {"name": "01-r", "file": str(card), "beats": 4, "zoom": "out", "receipt": True}]}
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps(spec))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "stills_to_clips.py"), str(shots)],
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode != 0
    assert "--format phone" in r.stderr and "01-r" in r.stderr
    spec["shots"][0]["fit"] = True  # the whole card over its blur is legible: allowed
    shots.write_text(json.dumps(spec))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "stills_to_clips.py"), str(shots)],
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_fit_keeps_the_whole_width_of_a_wide_still(tmp_path: Path) -> None:
    """halloween-short-2 (2026-10-31): the long video's 1920x1080 cover closed the Short with
    "fit": true, but fit scaled the still to the frame's HEIGHT, so a wide still overflowed the
    1178 px frame and was cropped anyway («NE TERROR N»). Both edges must land inside the frame."""
    card = tmp_path / "cover.png"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=gray:s=1920x1080", "-vf",
         "drawbox=x=0:y=0:w=120:h=1080:color=red:t=fill,drawbox=x=1800:y=0:w=120:h=1080:color=blue:t=fill",
         "-frames:v", "1", str(card)])
    (tmp_path / "gallery").mkdir()
    (tmp_path / "gallery/index.jsonl").write_text("")
    spec = {"id": "t", "bpm": 72, "format": "phone", "shots": [
        {"name": "01-c", "file": str(card), "beats": 4, "zoom": "in", "fit": True}]}
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps(spec))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "stills_to_clips.py"), str(shots)],
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    frame = tmp_path / "f0.png"
    run([ffmpeg_bin(), "-y", "-ss", "1", "-i", str(tmp_path / "recordings_t/01-c.mp4"), "-frames:v", "1",
         str(frame)])  # after the 0.5 s fade-in (frame 0 is black)
    from PIL import Image
    im = Image.open(frame).convert("RGB")
    W, H = im.size
    row = [im.getpixel((x, H // 2)) for x in range(W)]
    reds = [x for x, (r_, g, b) in enumerate(row) if r_ > 150 and g < 90 and b < 90]
    blues = [x for x, (r_, g, b) in enumerate(row) if b > 150 and r_ < 90 and g < 90]
    assert reds and blues, "the card's coloured edges are not in the frame: it was cropped, not fitted"
    assert min(reds) > 0 and max(blues) < W - 1  # air on both sides: the whole card is inside


def test_a_meme_insert_carries_its_bed_duck_and_a_politician_insert_does_not() -> None:
    mod = _script("stills_to_clips")
    clip = {"src": "x.mp4", "from": 1.0}
    assert mod.bed_db({"name": "a", "clip": clip}) is None              # the quote: bed silent
    assert mod.bed_db({"name": "b", "clip": clip, "meme": True}) == mod.MEME_BED_DB == -6.0
    assert mod.bed_db({"name": "c", "clip": clip, "bed_db": -6}) == -6.0
    with pytest.raises(SystemExit):
        mod.bed_db({"name": "d", "clip": clip, "bed_db": 2})
    with pytest.raises(SystemExit):
        mod.bed_db({"name": "e", "clip": clip, "cat": "watch", "cat_pos": "left"})
