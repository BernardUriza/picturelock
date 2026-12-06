"""disco-antes-de-trabajar: a video whose build_/recordings_ folders are symlinks into Archivo renders there."""

import importlib.util
import re
from pathlib import Path

HOOK = Path(__file__).resolve().parents[2] / ".claude/hooks/disco-antes-de-trabajar.py"
spec = importlib.util.spec_from_file_location("disco", HOOK)
disco = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disco)


def _layout(tmp_path: Path, target: Path) -> Path:
    work = tmp_path / "picturelock"
    work.mkdir()
    for kind in ("build", "recordings"):
        (target / kind).mkdir(parents=True)
        (work / f"{kind}_vid").symlink_to(target / kind)
    return work


def test_symlinked_folders_into_archivo_count(tmp_path, monkeypatch):
    work = _layout(tmp_path, tmp_path / "ext")
    monkeypatch.setattr(disco, "EXTERNAL", re.compile(re.escape(str((tmp_path / "ext").resolve()))))
    assert disco._writes_to_archive("python3 -I x/stills_to_clips.py shots/vid.json", work)
    assert disco._writes_to_archive("python3 -I x/render_target.py vid youtube", work)
    assert disco._writes_to_archive(f"cd {work} && python3 x/stills_to_clips.py shots/vid.json", tmp_path)


def test_local_folders_do_not_count(tmp_path, monkeypatch):
    work = _layout(tmp_path, tmp_path / "local")
    monkeypatch.setattr(disco, "EXTERNAL", re.compile(re.escape(str((tmp_path / "ext").resolve()))))
    assert not disco._writes_to_archive("python3 x/stills_to_clips.py shots/vid.json", work)


def test_no_video_named_does_not_count(tmp_path):
    assert not disco._writes_to_archive("ffmpeg -i a.mp4 b.mp4", tmp_path)
