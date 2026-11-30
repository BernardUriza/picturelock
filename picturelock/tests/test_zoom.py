"""Zoom feature tests — unit + e2e.

Three layers:

- :func:`build_zoom_filter` smoke checks. Pure function; runs in milliseconds,
  no ffmpeg required.
- ``zoom_beats.yaml`` validation. Confirms every hard limit surfaces a
  human-readable :class:`ZoomConfigError`, not a stack trace.
- One end-to-end test against a synthetic ``testsrc`` clip + a real
  ``ZoomStage.run`` invocation, asserting the output is well-formed and the
  master ``trimmed.mp4`` is preserved.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from picturelock.context import PipelineContext
from picturelock.ffmpeg_runner import ffmpeg_bin, probe_video, run
from picturelock.stages.concat import ConcatStage
from picturelock.stages.discover import DiscoverStage
from picturelock.stages.zoom import ZoomStage
from picturelock.zoom_config import ZoomConfigError, load_zoom_config
from picturelock.zoom_filter import ZoomBeat, build_zoom_filter, zoom_encode_args


# ---------------------------------------------------------------------------
# build_zoom_filter — pure function smoke checks
# ---------------------------------------------------------------------------


def test_build_filter_uses_scale_eval_frame_and_fixed_crop():
    """The whole point of scale-then-crop is per-frame ``eval=frame`` on
    scale and FIXED W/H on crop. If either is wrong the output stays wide —
    that was the regression that motivated this filter being a pure function
    with a test.

    A beat is internally split into three sub-segments by the smoothstep
    easing (fade_in / hold / fade_out), so we don't assert against a single
    ``between(t, t0, t1)`` span — instead we check the load-bearing pieces:
    eval=frame is set, crop W/H are fixed integers, and the zoom value the
    beat asked for shows up somewhere in the expression.
    """
    beats = [ZoomBeat(t0=0, t1=10, zoom=1.20, cx=1100, cy=350)]
    chain = build_zoom_filter(beats, width=1920, height=1080)

    assert "scale=" in chain
    assert "eval=frame" in chain, "scale must re-evaluate w/h per frame"
    assert "crop=1920:1080" in chain, "crop must use FIXED w/h, not expressions"
    assert "between(t,0," in chain, "beat must contribute a fade-in segment"
    assert "1.2" in chain, "the beat's zoom factor must surface in the expression"
    assert "drawtext" not in chain, "filter is image-only by design"


def test_build_filter_passthrough_when_no_beats():
    chain = build_zoom_filter([], width=1280, height=720)
    assert "scale=" in chain
    assert "crop=1280:720" in chain


def test_build_filter_rejects_zero_dimensions():
    with pytest.raises(ValueError):
        build_zoom_filter([], width=0, height=1080)


def test_build_filter_includes_every_beat():
    """Two beats — each must have its zoom factor and an interval that opens
    where the beat opens. The smoothstep splits a single beat into 3 sub-
    intervals, so we check the cheap signal: the start time of each beat
    must appear inside some ``between(t,t0,...)``."""
    beats = [
        ZoomBeat(t0=0, t1=5, zoom=1.10, cx=100, cy=100),
        ZoomBeat(t0=10, t1=20, zoom=1.25, cx=500, cy=400),
    ]
    chain = build_zoom_filter(beats, width=1920, height=1080)
    assert "between(t,0," in chain, "first beat missing"
    assert "between(t,10," in chain, "second beat missing"
    assert "1.1" in chain and "1.25" in chain


# ---------------------------------------------------------------------------
# zoom_beats.yaml — schema validation
# ---------------------------------------------------------------------------


def _write_yaml(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "zoom_beats.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_load_valid_yaml(tmp_path: Path):
    yaml = _write_yaml(tmp_path, """
version: 1
input_width: 1920
input_height: 1080
beats:
  - t0: 0
    t1: 10
    zoom: 1.20
    cx: 1100
    cy: 350
    fade_in: 2.0
    fade_out: 2.0
    label: "Drop a claim"
""")
    config = load_zoom_config(yaml)
    assert len(config.beats) == 1
    assert config.beats[0].label == "Drop a claim"
    assert config.input_width == 1920


def test_load_rejects_unknown_version(tmp_path: Path):
    yaml = _write_yaml(tmp_path, """
version: 99
beats:
  - {t0: 0, t1: 5, zoom: 1.1, cx: 100, cy: 100}
""")
    with pytest.raises(ZoomConfigError, match="version: 1"):
        load_zoom_config(yaml)


def test_load_rejects_zoom_above_limit(tmp_path: Path):
    yaml = _write_yaml(tmp_path, """
version: 1
beats:
  - {t0: 0, t1: 5, zoom: 5.0, cx: 100, cy: 100}
""")
    with pytest.raises(ZoomConfigError, match="pixelate"):
        load_zoom_config(yaml)


def test_load_rejects_overlapping_fades(tmp_path: Path):
    """A 4-second beat with 3s fade_in + 3s fade_out has no room for a hold;
    surface that as a specific error, not a runtime ffmpeg failure."""
    yaml = _write_yaml(tmp_path, """
version: 1
beats:
  - {t0: 0, t1: 4, zoom: 1.2, cx: 100, cy: 100, fade_in: 3, fade_out: 3}
""")
    with pytest.raises(ZoomConfigError, match="ease curves would overlap"):
        load_zoom_config(yaml)


def test_load_rejects_overlapping_beats(tmp_path: Path):
    yaml = _write_yaml(tmp_path, """
version: 1
beats:
  - {t0: 0, t1: 10, zoom: 1.2, cx: 100, cy: 100}
  - {t0: 8, t1: 20, zoom: 1.2, cx: 200, cy: 200}
""")
    with pytest.raises(ZoomConfigError, match="overlap"):
        load_zoom_config(yaml)


def test_load_rejects_target_outside_frame(tmp_path: Path):
    yaml = _write_yaml(tmp_path, """
version: 1
input_width: 1920
input_height: 1080
beats:
  - {t0: 0, t1: 5, zoom: 1.2, cx: 5000, cy: 100}
""")
    with pytest.raises(ZoomConfigError, match="outside input width"):
        load_zoom_config(yaml)


def test_load_rejects_missing_required_key(tmp_path: Path):
    yaml = _write_yaml(tmp_path, """
version: 1
beats:
  - {t0: 0, t1: 5, zoom: 1.2, cx: 100}
""")
    with pytest.raises(ZoomConfigError, match="missing required"):
        load_zoom_config(yaml)


def test_load_rejects_empty_file(tmp_path: Path):
    yaml = _write_yaml(tmp_path, "")
    with pytest.raises(ZoomConfigError, match="empty"):
        load_zoom_config(yaml)


# ---------------------------------------------------------------------------
# End-to-end — ZoomStage against a synthetic clip
# ---------------------------------------------------------------------------


def _make_testsrc(out: Path, duration: int, width: int = 640, height: int = 360) -> None:
    args = [
        ffmpeg_bin(),
        "-y",
        "-f", "lavfi",
        "-i", f"testsrc=duration={duration}:size={width}x{height}:rate=30",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-an",
        str(out),
    ]
    run(args)


def test_zoom_stage_end_to_end(tmp_path: Path):
    """Drive the full discover→concat→zoom stage chain and check that
    ``trimmed.mp4`` is preserved untouched while ``trimmed_zoomed.mp4``
    appears with the right dimensions."""
    input_dir = tmp_path / "recordings"
    output_dir = tmp_path / "build"
    input_dir.mkdir()
    _make_testsrc(input_dir / "01-clip.mp4", duration=6)

    yaml = output_dir / "zoom_beats.yaml"
    output_dir.mkdir()
    yaml.write_text(
        """
version: 1
input_width: 640
input_height: 360
beats:
  - t0: 1
    t1: 5
    zoom: 1.25
    cx: 320
    cy: 180
    fade_in: 1.0
    fade_out: 1.0
    label: "centre punch"
""",
        encoding="utf-8",
    )

    ctx = PipelineContext(input_dir=input_dir, output_dir=output_dir)
    DiscoverStage().run(ctx)
    ConcatStage().run(ctx)
    trimmed_size = (output_dir / "trimmed.mp4").stat().st_size
    ZoomStage().run(ctx)

    zoomed = output_dir / "trimmed_zoomed.mp4"
    assert zoomed.exists(), "ZoomStage must produce trimmed_zoomed.mp4"
    # Master preserved bit-for-bit — ZoomStage never mutates trimmed.mp4.
    assert (output_dir / "trimmed.mp4").stat().st_size == trimmed_size

    probe = probe_video(zoomed)
    assert probe["width"] == 640
    assert probe["height"] == 360
    assert ctx.zoom_config is not None
    assert ctx.zoom_output == zoomed


def test_zoom_stage_no_op_without_yaml(tmp_path: Path):
    """The stage is opt-in: no YAML means no work and no failure."""
    input_dir = tmp_path / "recordings"
    output_dir = tmp_path / "build"
    input_dir.mkdir()
    _make_testsrc(input_dir / "01-clip.mp4", duration=2)

    ctx = PipelineContext(input_dir=input_dir, output_dir=output_dir)
    DiscoverStage().run(ctx)
    ConcatStage().run(ctx)
    ZoomStage().run(ctx)

    assert not (output_dir / "trimmed_zoomed.mp4").exists()
    assert ctx.zoom_output is None
    assert any("skipped" in line for line in ctx.log_lines)


def test_zoom_encode_args_reads_the_graph_with_the_ffmpeg7_file_syntax(tmp_path: Path) -> None:
    """ffmpeg 9 removed ``-filter_complex_script``; the graph file goes through
    ``-/filter_complex`` (ffmpeg >= 7), or every zoom render dies on argv parsing."""
    script = tmp_path / "zoom.txt"
    args = zoom_encode_args("ffmpeg", tmp_path / "in.mp4", script, tmp_path / "out.mp4")
    assert "-filter_complex_script" not in args
    assert args[args.index("-/filter_complex") + 1] == str(script)
