from __future__ import annotations

from pathlib import Path

import pytest

from picturelock.context import PipelineContext
from picturelock.ffmpeg_runner import ffmpeg_bin, probe_duration, probe_video, run
from picturelock.pipeline import Pipeline


def _make_dummy_clip(out: Path, duration: int, color: str, size: str = "320x240") -> None:
    args = [
        ffmpeg_bin(),
        "-y",
        "-f", "lavfi",
        "-i", f"testsrc=duration={duration}:size={size}:rate=30",
        "-f", "lavfi",
        "-i", f"sine=frequency=1000:duration={duration}",
        "-vf", f"drawbox=color={color}@0.4:t=fill",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-shortest",
        str(out),
    ]
    run(args)


@pytest.fixture
def workspace(tmp_path: Path) -> tuple[Path, Path]:
    input_dir = tmp_path / "recordings"
    output_dir = tmp_path / "build"
    input_dir.mkdir()
    return input_dir, output_dir


def test_full_pipeline_with_two_clips(workspace: tuple[Path, Path]) -> None:
    input_dir, output_dir = workspace
    _make_dummy_clip(input_dir / "01-intro.mp4", duration=2, color="red")
    _make_dummy_clip(input_dir / "02-outro.mp4", duration=3, color="blue")

    ctx = PipelineContext(
        input_dir=input_dir,
        output_dir=output_dir,
        detector="fixed_interval",
    )
    Pipeline.default().run(ctx)

    trimmed = output_dir / "trimmed.mp4"
    assert trimmed.exists(), "trimmed.mp4 should exist"
    actual = probe_duration(trimmed)
    assert 4.5 < actual < 5.5, f"expected ~5s, got {actual}"

    assert (output_dir / "keyframes").is_dir()
    pngs = sorted((output_dir / "keyframes").glob("*.png"))
    assert len(pngs) >= 2, f"expected at least 2 keyframes, got {len(pngs)}"

    cut_log = (output_dir / "cut_log.txt").read_text(encoding="utf-8")
    assert "01-intro" in cut_log
    assert "02-outro" in cut_log

    vo = (output_dir / "voiceover_script.md").read_text(encoding="utf-8")
    assert "Segment 01" in vo
    assert "Segment 02" in vo
    assert "TODO" in vo


def test_narration_is_preserved_across_runs(workspace: tuple[Path, Path]) -> None:
    input_dir, output_dir = workspace
    _make_dummy_clip(input_dir / "01-intro.mp4", duration=2, color="red")

    ctx1 = PipelineContext(input_dir=input_dir, output_dir=output_dir, detector="fixed_interval")
    Pipeline.default().run(ctx1)

    script_path = output_dir / "voiceover_script.md"
    text = script_path.read_text(encoding="utf-8")
    custom = "This is the narration for the intro clip, written by the AI supervisor."
    text = text.replace("> _TODO: narration for this segment._", f"> {custom}")
    script_path.write_text(text, encoding="utf-8")

    _make_dummy_clip(input_dir / "02-outro.mp4", duration=3, color="blue")
    ctx2 = PipelineContext(input_dir=input_dir, output_dir=output_dir, detector="fixed_interval")
    Pipeline.default().run(ctx2)

    text2 = script_path.read_text(encoding="utf-8")
    assert custom in text2, "narration for clip 1 must be preserved"
    assert "Segment 02" in text2, "new clip must be added as Segment 02"
    assert text2.count("TODO: narration") == 1, (
        "only the new clip should still have the TODO placeholder"
    )


def test_concat_is_idempotent(workspace: tuple[Path, Path]) -> None:
    input_dir, output_dir = workspace
    _make_dummy_clip(input_dir / "01.mp4", duration=2, color="green")
    _make_dummy_clip(input_dir / "02.mp4", duration=2, color="yellow")

    ctx1 = PipelineContext(input_dir=input_dir, output_dir=output_dir)
    Pipeline.default().run(ctx1)
    first_mtime = (output_dir / "trimmed.mp4").stat().st_mtime

    ctx2 = PipelineContext(input_dir=input_dir, output_dir=output_dir)
    Pipeline.default().run(ctx2)
    second_mtime = (output_dir / "trimmed.mp4").stat().st_mtime

    assert first_mtime == second_mtime, (
        "trimmed.mp4 should not be rebuilt on second run with unchanged inputs"
    )


def test_mixed_vertical_clips_keep_first_clip_geometry(workspace: tuple[Path, Path]) -> None:
    """Mismatched clips normalize to the FIRST clip's frame, not a fixed 1920x1080."""
    input_dir, output_dir = workspace
    _make_dummy_clip(input_dir / "01-a.mp4", duration=1, color="red", size="360x450")
    _make_dummy_clip(input_dir / "02-b.mp4", duration=1, color="blue", size="320x240")

    ctx = PipelineContext(input_dir=input_dir, output_dir=output_dir, detector="fixed_interval")
    Pipeline.default().run(ctx)

    info = probe_video(output_dir / "trimmed.mp4")
    assert (info["width"], info["height"]) == (360, 450)
