"""verify_render must fail a render that is stale or graded by a stale QA (2026-11-16).

- qa-report.md older than the audio it graded (a retempo with no `transcribe --qa-only`) or
  graded on other text, a RE-RECORD row, or a "REVIEW (lost: ...)" row fail; a plain REVIEW warns.
- narrated reads the inserts, their audio, the SFX stem and the transcripts; the final render
  reads cards, the script SRT, the shot list, the transcripts and the cover. Any of them newer
  than the stage means the stage is stale. The reviewer's case: "meme": true added to an insert,
  stills_to_clips skipped the clip, inserts.json gained "bed_db", narrated kept the bed silenced.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts"


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vr = _script("verify_render")
TEXT = "La declaratoria quedó parcialmente sin efectos."


def _qa(rows: list[tuple[int, str]], texts: dict[int, str]) -> str:
    out = ["# Voiceover QA Report", "", "| Phrase | Similarity | Duration | Verdict |", "|---|---|---|---|"]
    out += [f"| {pid:02d} | 95.00% | 2.0s | {v} |" for pid, v in rows]
    for pid, t in texts.items():
        out += ["", f"## Phrase {pid:02d}", "", "**Similarity:** 95.00% · **Duration:** 2.00s", "",
                "**Expected:**", f"> {t}", "", "**Heard:**", f"> {t}", ""]
    return "\n".join(out) + "\n"


def _bundle(root: Path, verdicts: list[str]) -> Path:
    bundle = root / "voiceover/x-demo"
    bundle.mkdir(parents=True)
    phrases = [{"id": i, "start": 2.0 * i, "end": 2.0 * i + 1.5, "text": f"{TEXT} {i}",
                "audioFile": f"phrase-{i:02d}.t110.mp3"} for i in range(len(verdicts))]
    (bundle / "manifest.json").write_text(json.dumps({"phrases": phrases}))
    for p in phrases:
        (bundle / p["audioFile"]).write_bytes(b"x")
        (bundle / f"phrase-{p['id']:02d}.transcript.json").write_text("{}")
    (bundle / "qa-report.md").write_text(
        _qa(list(enumerate(verdicts)), {p["id"]: p["text"] for p in phrases}))
    for f in bundle.iterdir():
        os.utime(f, (1000, 1000))
    os.utime(bundle / "qa-report.md", (1100, 1100))
    return bundle


def test_a_qa_report_older_than_the_retempo_audio_fails(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path, ["PASS", "PASS"])
    assert vr.qa_check(bundle) == ([], [])
    os.utime(bundle / "phrase-01.t110.mp3", (1200, 1200))   # retempo after the QA
    fails, _ = vr.qa_check(bundle)
    assert len(fails) == 1 and "stale" in fails[0] and "phrase-01.t110.mp3" in fails[0]
    assert f"uv run picturelock transcribe --voiceover {bundle} --qa-only" in fails[0]


def test_a_regrid_after_the_qa_is_not_stale_but_new_text_is(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path, ["PASS", "PASS"])
    man = bundle / "manifest.json"
    doc = json.loads(man.read_text())
    doc["phrases"][1]["start"] = 9.0                        # regrid: slots only
    man.write_text(json.dumps(doc))
    assert vr.qa_check(bundle) == ([], [])
    doc["phrases"][1]["text"] = "Otro texto."               # a patch the QA never graded
    man.write_text(json.dumps(doc))
    fails, _ = vr.qa_check(bundle)
    assert len(fails) == 1 and "graded other text for phrase(s) [1]" in fails[0]


def test_lost_words_fail_like_the_cli_and_plain_review_warns(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path, ["REVIEW (lost: «sin efectos»)", "REVIEW",
                                "REVIEW (last word heard «efecto», script «efectos»: the cut may clip the ending; listen)",
                                "RE-RECORD (heard 53% of the script · patched from p.mp3: listen)"])
    fails, warns = vr.qa_check(bundle)
    assert any("RE-RECORD on kept phrase(s) [3]" in f for f in fails)
    assert any("phrase(s) [0] lost words" in f for f in fails)
    assert len(fails) == 2
    # Kept is by id: a Short keeps the long's ids, and a pruned phrase's row does not count.
    man = bundle / "manifest.json"
    doc = json.loads(man.read_text())
    for p, new in zip(doc["phrases"], (13, 14, 15, 32)):
        p["id"] = new
    del doc["phrases"][3]
    man.write_text(json.dumps(doc))
    os.utime(man, (1000, 1000))
    qa = bundle / "qa-report.md"
    qa.write_text(_qa([(13, "REVIEW (lost: «en briones»)"), (14, "PASS"), (15, "PASS"), (32, "RE-RECORD")],
                      {p["id"]: p["text"] for p in doc["phrases"]}))
    os.utime(qa, (1100, 1100))
    fails, _ = vr.qa_check(bundle)
    assert len(fails) == 1 and "phrase(s) [13] lost words" in fails[0]
    assert [w.split(" phrase ")[1][:2] for w in warns] == ["01", "02"]
    (bundle / "qa-report.md").unlink()
    assert "missing" in vr.qa_check(bundle)[0][0]


# ---- stage freshness ---------------------------------------------------------------------------

def _build(root: Path, monkeypatch: pytest.MonkeyPatch, *, cover: bool = False) -> dict[str, Path]:
    """A video of two 2-beat shots at 72 BPM (a still, then a meme insert at 1.667-3.333 s) and
    one phrase, every file in pipeline order; ffprobe/ffmpeg are stubbed."""
    monkeypatch.chdir(root)
    for d in ("shots", "cards", "music", "build_x", "recordings_x"):
        (root / d).mkdir()
    shots = {"id": "x", "bpm": 72, "shots": [{"name": "01-a", "beats": 2, "gallery": "g"},
                                             {"name": "02-q", "beats": 2, "clip": {"src": "q.mp4", "from": 0},
                                              "meme": True}]}
    p = {"shots": root / "shots/x.json", "cards": root / "cards/x.json",
         "inserts": root / "recordings_x/inserts.json", "wav": root / "recordings_x/02-q.wav",
         "sfx": root / "music/x-sfx.mp3", "srt": root / "build_x/x-narrated.srt",
         "transcript": root / "voiceover/x-demo/phrase-00.transcript.json",
         "cover": root / "build_x/x-tiktok-cover.jpg"}
    p["shots"].write_text(json.dumps(shots))
    p["cards"].write_text(json.dumps({"cover": {"title": "X"}} if cover else {}))
    for f in ("01-a.mp4", "02-q.mp4", "02-q.wav"):
        (root / "recordings_x" / f).write_bytes(b"x")
    p["inserts"].write_text(json.dumps([{"audio": "02-q.wav", "start": 1.667, "end": 3.333, "bed_db": -6.0}]))
    bundle = _bundle(root, ["PASS"])
    doc = json.loads((bundle / "manifest.json").read_text())
    doc["phrases"][0]["text"] = TEXT
    (bundle / "manifest.json").write_text(json.dumps(doc))
    (bundle / "qa-report.md").write_text(_qa([(0, "PASS")], {0: TEXT}))
    (root / "script-x.js").write_text(f'export default {{ phrases: [{{ id: 0, text: "{TEXT}" }}] }}')
    for f in ("trimmed.mp4", "x-narrated.mp4", "x-mastered.mp4", "x-tiktok.mp4"):
        (root / "build_x" / f).write_bytes(b"x")
    (root / "build_x/x-tiktok.ass").write_text("[Script Info]\n; cover: x-tiktok-cover.jpg 0-1.200\n")
    p["sfx"].write_bytes(b"x")
    p["srt"].write_text("")
    p["cover"].write_bytes(b"x")
    order = [(p["shots"], 900), (root / "recordings_x/01-a.mp4", 950), (root / "recordings_x/02-q.mp4", 950),
             (p["wav"], 950), (p["inserts"], 950), (p["sfx"], 950), *((f, 1000) for f in bundle.iterdir()),
             (bundle / "qa-report.md", 1100), (root / "build_x/trimmed.mp4", 1200),
             (root / "build_x/x-narrated.mp4", 1300), (p["srt"], 1300), (root / "build_x/x-mastered.mp4", 1400),
             (p["cards"], 1400), (p["cover"], 1450), (root / "build_x/x-tiktok.mp4", 1500)]
    for f, t in order:
        os.utime(f, (t, t))
    monkeypatch.setattr(vr, "frames", lambda path: 100)
    monkeypatch.setattr(vr, "ffprobe", lambda *a: "tv,bt709")
    monkeypatch.setattr(vr.subprocess, "run", lambda *a, **k: None)
    return p


def _fails(capsys: pytest.CaptureFixture, tmp_path: Path) -> list[str]:
    code = vr.main("x", tmp_path / "qa", "tiktok")
    out = [line for line in capsys.readouterr().out.splitlines() if line.startswith("FAIL")]
    assert code == (1 if out else 0)
    return out


def test_a_fresh_build_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    _build(tmp_path, monkeypatch, cover=True)
    assert _fails(capsys, tmp_path) == []


@pytest.mark.parametrize("key, stale", [
    ("inserts", ["x-narrated.mp4"]),
    ("wav", ["x-narrated.mp4"]),
    ("sfx", ["x-narrated.mp4"]),
    ("transcript", ["x-narrated.mp4", "x-tiktok.mp4"]),
    ("cards", ["x-tiktok.mp4"]),
    ("srt", ["x-tiktok.mp4"]),
    ("shots", ["x-tiktok.mp4"]),
    ("cover", ["x-tiktok.mp4"]),
])
def test_an_input_newer_than_its_stage_fails_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
                                                key: str, stale: list[str]) -> None:
    p = _build(tmp_path, monkeypatch, cover=True)
    os.utime(p[key], (2000, 2000))
    if key == "shots":   # a newer shot list also makes every clip stale: mark them checked
        for f in ("01-a.mp4", "02-q.mp4"):
            (tmp_path / "recordings_x" / f"{f}.hash").write_text("k")
            os.utime(tmp_path / "recordings_x" / f"{f}.hash", (2100, 2100))
    fails = [f for f in _fails(capsys, tmp_path) if "older than its input" in f]
    assert sorted(Path(f.split(":")[0].removeprefix("FAIL ")).name for f in fails) == stale


def test_a_meme_flag_inserts_json_does_not_carry_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                       capsys) -> None:
    """The reviewer's case, both ways: the flag added (inserts.json still silences the bed) and
    the flag dropped (inserts.json still keeps a bed under a politician)."""
    p = _build(tmp_path, monkeypatch)
    p["inserts"].write_text(json.dumps([{"audio": "02-q.wav", "start": 1.667, "end": 3.333}]))
    os.utime(p["inserts"], (950, 950))
    assert any("bed_db of ['02-q.wav'] does not match" in f for f in _fails(capsys, tmp_path))
    doc = json.loads(p["shots"].read_text())
    del doc["shots"][1]["meme"]
    p["shots"].write_text(json.dumps(doc))
    p["inserts"].write_text(json.dumps([{"audio": "02-q.wav", "start": 1.667, "end": 3.333, "bed_db": -6.0}]))
    for f, t in ((p["shots"], 900), (p["inserts"], 950)):
        os.utime(f, (t, t))
    assert any("bed_db of ['02-q.wav'] does not match" in f for f in _fails(capsys, tmp_path))


def test_a_bed_change_rewrites_the_insert_sidecar_without_re_encoding(tmp_path: Path, monkeypatch) -> None:
    """stills_to_clips: "meme" changes no pixel, so the clip is not re-encoded, but the sidecar
    records the new bed and the run says so instead of "unchanged, skipped"."""
    stc = _script("stills_to_clips")
    calls: list[list[str]] = []
    monkeypatch.setattr(stc.subprocess, "run", lambda cmd, **k: calls.append(cmd) or
                        Path(cmd[-1]).write_bytes(b"x"))
    src = tmp_path / "q.mp4"
    src.write_bytes(b"src")
    shot = {"name": "02-q", "clip": {"src": str(src), "from": 0}}
    stc.render_insert(shot, 1, 3, 50, tmp_path, 1920, 1080, None)
    assert len(calls) == 2
    side = tmp_path / "02-q.mp4.hash"
    assert side.read_text().strip().endswith("bed=None")
    stc.render_insert(shot, 1, 3, 50, tmp_path, 1920, 1080, None)
    assert len(calls) == 2                                   # unchanged, skipped
    stc.render_insert({**shot, "meme": True}, 1, 3, 50, tmp_path, 1920, 1080, -6.0)
    assert len(calls) == 2 and side.read_text().strip().endswith("bed=-6.0")
    # A sidecar written before the bed was part of it is upgraded, not re-encoded.
    side.write_text(side.read_text().split(" bed=")[0] + "\n")
    stc.render_insert(shot, 1, 3, 50, tmp_path, 1920, 1080, None)
    assert len(calls) == 2 and side.read_text().strip().endswith("bed=None")


# ---- "burn": false: the cover is only the thumbnail --------------------------------------------

CARD = "Dialogue: 1,0:00:{start},0:00:09.00,Hook,,0,0,0,,{{\\pos(1,1)}}«QUOTE»\n"


@pytest.mark.parametrize("ass, want", [
    ("[Script Info]\n" + CARD.format(start="00.00"), []),
    ("[Script Info]\n; cover: x-tiktok-cover.jpg 0-1.200\n" + CARD.format(start="00.00"), ["cover is burned"]),
    ("[Script Info]\n" + CARD.format(start="04.00"), ["first card starts at 4.0 s"]),
    ("[Script Info]\n", ["no opening card"]),
])
def test_a_thumbnail_only_cover_must_leave_the_first_second_to_the_cold_open(tmp_path: Path, ass: str,
                                                                              want: list[str]) -> None:
    """agua-cdmx Shorts, 2026-11-24: the burned cover hid the politician for the first 1.2 s, the second
    that decides the swipe. With "burn": false nothing covers it and a card must still open the video."""
    out = tmp_path / "x-tiktok.mp4"
    out.with_suffix(".ass").write_text(ass)
    fails = vr.hook_fails(out, {"cover": {"title": "X", "burn": False}, "hook": {"tiktok": "H@0+1.6"}}, "tiktok")
    assert len(fails) == len(want) and all(w in f for w, f in zip(want, fails))
