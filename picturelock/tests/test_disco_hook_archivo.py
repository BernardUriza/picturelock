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


def _gallery(tmp_path: Path, target: Path) -> Path:
    work = tmp_path / "picturelock"
    (work / "gallery").mkdir(parents=True)
    (target / "images").mkdir(parents=True)
    (work / "gallery" / "images").symlink_to(target / "images")
    return work


def test_gallery_fetch_counts_when_images_live_in_archivo(tmp_path, monkeypatch):
    work = _gallery(tmp_path, tmp_path / "ext")
    monkeypatch.setattr(disco, "EXTERNAL", re.compile(re.escape(str((tmp_path / "ext").resolve()))))
    assert disco._gallery_in_archive('uv run picturelock gallery fetch-commons "locust swarm" --limit 20', work)
    assert disco._gallery_in_archive(f'cd {work} && uv run picturelock gallery add-commons "File:X.jpg"', tmp_path)


def test_gallery_fetch_does_not_count_when_images_are_local(tmp_path, monkeypatch):
    work = _gallery(tmp_path, tmp_path / "local")
    monkeypatch.setattr(disco, "EXTERNAL", re.compile(re.escape(str((tmp_path / "ext").resolve()))))
    assert not disco._gallery_in_archive('uv run picturelock gallery fetch-commons "locust swarm"', work)


def test_gallery_fetch_does_not_cover_another_heavy_command(tmp_path, monkeypatch):
    work = _gallery(tmp_path, tmp_path / "ext")
    monkeypatch.setattr(disco, "EXTERNAL", re.compile(re.escape(str((tmp_path / "ext").resolve()))))
    assert not disco._gallery_in_archive('uv run picturelock gallery fetch-commons "x" && ffmpeg -i a.mp4 b.mp4', work)
    assert not disco._gallery_in_archive("uv run picturelock gallery search locust", work)
