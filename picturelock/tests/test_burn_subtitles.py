from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from picturelock.burn_subtitles import (
    BOTTOM_UI, CANVAS_H, CROPPED_BOTTOM_UI_MIN, LANDSCAPE, TARGET_W, _srt_to_ass, burn_subtitles,
    fit_content, parse_size, tiktok_canvas,
)
from picturelock.ffmpeg_runner import ffmpeg_bin, run

SRT = "1\n00:00:00,000 --> 00:00:01,500\nHola barrio.\n"


def test_parse_size_presets_and_wxh() -> None:
    assert parse_size("iphone-16") == (1179, 2556)
    assert parse_size("1080x1920") == (1080, 1920)
    with pytest.raises(ValueError):
        parse_size("1920x1080")  # landscape is not a phone canvas
    with pytest.raises(ValueError):
        parse_size("big")


def test_tiktok_canvas_is_even() -> None:
    c = tiktok_canvas()
    assert (c.width, c.height) == (1178, 2556)  # 1179 rounded down for yuv420p


@pytest.mark.parametrize("src", [(1920, 1080), (1080, 1350), (1080, 1920)])
def test_fit_content_keeps_subs_below_content_and_above_ui(src: tuple[int, int]) -> None:
    c = fit_content(tiktok_canvas(layout="fit"), *src)
    assert c.content_w <= c.width and c.content_w % 2 == 0 and c.content_h % 2 == 0
    assert abs(c.content_w / c.content_h - src[0] / src[1]) < 0.01  # never cropped
    margin_v = int(c.style["MarginV"])
    assert margin_v > c.content_y + c.content_h
    assert margin_v < c.height * (1 - BOTTOM_UI)


def test_portrait_source_fills_more_screen_than_landscape() -> None:
    landscape = fit_content(tiktok_canvas(layout="fit"), 1920, 1080)
    portrait = fit_content(tiktok_canvas(layout="fit"), 1080, 1350)  # 4:5
    assert portrait.content_w == portrait.width  # 4:5 spans the full width
    assert portrait.content_h > 2 * landscape.content_h


def test_ass_playres_follows_canvas() -> None:
    assert f"PlayResX: {TARGET_W}\nPlayResY: {CANVAS_H}" in _srt_to_ass(SRT, LANDSCAPE)
    assert "PlayResX: 1178\nPlayResY: 2556" in _srt_to_ass(SRT, tiktok_canvas())


def test_burn_tiktok_mode_renders_vertical(tmp_path: Path) -> None:
    src = tmp_path / "in.mp4"
    run([
        ffmpeg_bin(), "-y",
        "-f", "lavfi", "-i", "testsrc=duration=2:size=640x360:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        str(src),
    ])
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    out = burn_subtitles(
        video_path=src, subtitles_path=srt, output_path=tmp_path / "out.mp4",
        canvas=tiktok_canvas("1080x1920"),
    )
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
         "-of", "json", str(out)],
        capture_output=True, text=True, check=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in streams)


def test_fill_layout_covers_the_screen_with_captions_above_the_ui() -> None:
    c = fit_content(tiktok_canvas(), 1080, 1350)  # default layout = fill
    assert (c.content_w, c.content_h, c.content_y) == (c.width, c.height, 0)
    assert c.style["Alignment"] == "2"
    assert int(c.style["MarginV"]) > c.height * BOTTOM_UI  # clears TikTok's bottom UI
    with pytest.raises(ValueError):
        tiktok_canvas(layout="stretch")


def test_fill_render_is_full_screen(tmp_path: Path) -> None:
    src = tmp_path / "in.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "testsrc=duration=1:size=640x360:rate=30",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)])
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    out = burn_subtitles(video_path=src, subtitles_path=srt, output_path=tmp_path / "out.mp4",
                         canvas=tiktok_canvas("1080x1920"))
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True, check=True)
    assert probe.stdout.strip() == "1080,1920"


def _probe_json(path: Path, *args: str) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", *args, "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_reel_target_meets_meta_reels_spec(tmp_path: Path) -> None:
    """Meta's Reels spec (developers.facebook.com/docs/video-api/guides/reels-publishing,
    read 2026-10-07): 9:16 1080x1920, H.264 4:2:0, fixed fps, closed GOP 2-5 s, AAC-LC 48 kHz
    STEREO >= 128 kbps, 3-90 s. Our masters are mono; copying the audio broke the spec."""
    from picturelock.burn_subtitles import TARGETS
    src = tmp_path / "in.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "testsrc=duration=4:size=1178x2556:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=4:sample_rate=48000",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "1", "-shortest", str(src)])
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    reel = TARGETS["reel"]
    out = burn_subtitles(video_path=src, subtitles_path=srt, output_path=tmp_path / "reel.mp4",
                         canvas=tiktok_canvas(reel.size), encode=reel.encode)
    streams = {s["codec_type"]: s for s in _probe_json(out, "-show_streams")["streams"]}
    v, a = streams["video"], streams["audio"]
    assert (v["codec_name"], v["width"], v["height"], v["pix_fmt"]) == ("h264", 1080, 1920, "yuv420p")
    assert v["r_frame_rate"] == "30/1"
    assert (a["codec_name"], a["profile"], a["sample_rate"], a["channels"]) == ("aac", "LC", "48000", 2)
    assert int(a["bit_rate"]) >= 128_000
    keys = [float(f["pts_time"]) for f in _probe_json(
        out, "-select_streams", "v", "-skip_frame", "nokey", "-show_entries", "frame=pts_time",
        "-show_frames")["frames"]]
    assert all(1.9 <= b - a_ <= 5.0 for a_, b in zip(keys, keys[1:]))  # GOP 2-5 s


def test_reel_target_limits() -> None:
    from picturelock.burn_subtitles import TARGETS
    assert TARGETS["reel"].min_seconds == 3 and TARGETS["reel"].max_seconds == 90


def test_youtube_target_is_full_frame_16x9_with_youtubes_encode(tmp_path: Path) -> None:
    """YouTube (support.google.com/youtube/answer/1722171, read 2026-10-09): H.264 High,
    closed GOP of half the frame rate, 4:2:0, AAC-LC 48 kHz stereo, moov first. The old
    LANDSCAPE canvas padded a caption bar to 1920x1220, which YouTube would letterbox."""
    from picturelock.burn_subtitles import TARGETS, youtube_canvas
    src = tmp_path / "in.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "testsrc=duration=2:size=1280x720:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=44100",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "1", "-shortest", str(src)])
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    yt = TARGETS["youtube"]
    canvas = youtube_canvas()
    assert yt.landscape and canvas.card_y < canvas.height * 0.2  # cards in the top band
    out = burn_subtitles(video_path=src, subtitles_path=srt, output_path=tmp_path / "yt.mp4",
                         canvas=canvas, encode=yt.encode)
    assert "PlayResX: 1920\nPlayResY: 1080" in (tmp_path / "yt.ass").read_text()
    streams = {s["codec_type"]: s for s in _probe_json(out, "-show_streams")["streams"]}
    v, a = streams["video"], streams["audio"]
    assert (v["codec_name"], v["profile"], v["width"], v["height"], v["pix_fmt"]) == (
        "h264", "High", 1920, 1080, "yuv420p")
    assert (a["codec_name"], a["profile"], a["sample_rate"], a["channels"]) == ("aac", "LC", "48000", 2)
    keys = [float(f["pts_time"]) for f in _probe_json(
        out, "-select_streams", "v", "-skip_frame", "nokey", "-show_entries", "frame=pts_time",
        "-show_frames")["frames"]]
    assert all(abs(b - a_ - 0.5) < 0.01 for a_, b in zip(keys, keys[1:]))  # GOP = fps / 2
    assert b"moov" in out.read_bytes()[:64]  # faststart: the index right after ftyp


def test_fill_captions_follow_a_taller_source_through_the_crop() -> None:
    """A phone-canvas master (1178x2556) cut down to a 9:16 reel loses the same strip top and
    bottom, so the picture slides down: the captions keep their place ON THE PICTURE (the gap a
    diagram leaves for them), not their place on the screen. camposanto-short-3, 2026-11-08:
    the reel put «sobre el total,» over the diagram's «LO QUE TE DEVUELVEN» label."""
    phone = fit_content(tiktok_canvas(), 1178, 2556)            # same canvas: nothing moves
    assert int(phone.style["MarginV"]) == round(2556 * BOTTOM_UI) + round(2556 * 0.015)

    reel = fit_content(tiktok_canvas("1080x1920"), 1178, 2556)
    scale = 1080 / 1178
    lost = (2556 * scale - 1920) / 2
    expected = int(phone.style["MarginV"]) * scale - lost       # the phone band, seen through the crop
    assert abs(int(reel.style["MarginV"]) - expected) <= 2
    assert int(reel.style["MarginV"]) >= 1920 * CROPPED_BOTTOM_UI_MIN   # still above Reels' own UI

    # A source that is not taller than the canvas is cropped on the sides, not top and bottom.
    wide = fit_content(tiktok_canvas("1080x1920"), 1920, 1080)
    assert int(wide.style["MarginV"]) == round(1920 * BOTTOM_UI) + round(1920 * 0.015)


def test_band_layout_keeps_16x9_with_the_whole_picture_above_a_coloured_band(tmp_path: Path) -> None:
    """A tutorial shows a screen: captions must not cover it, and YouTube must not letterbox it."""
    from picturelock.burn_subtitles import BAND_HEIGHT, band_canvas
    src = tmp_path / "in.mp4"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "color=c=white:duration=1:size=1920x1080:rate=30",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)])
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    canvas = band_canvas("#0a1630")
    assert (canvas.content_w, canvas.content_h, canvas.band_color) == (1664, 1080 - BAND_HEIGHT, "0A1630")
    out = burn_subtitles(video_path=src, subtitles_path=srt, output_path=tmp_path / "band.mp4", canvas=canvas)
    video = next(s for s in _probe_json(out, "-show_streams")["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1920, 1080)
    frame = tmp_path / "frame.rgb"
    run([ffmpeg_bin(), "-y", "-ss", "0.5", "-i", str(out), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", str(frame)])
    pixels = frame.read_bytes()

    def pixel(x: int, y: int) -> tuple[int, int, int]:
        at = (y * 1920 + x) * 3
        return pixels[at], pixels[at + 1], pixels[at + 2]

    assert all(c > 230 for c in pixel(960, 400))                       # the picture
    for x, y in ((40, 400), (960, 1080 - 12)):                         # beside it and in the band
        r, g, b = pixel(x, y)
        assert abs(r - 0x0A) < 12 and abs(g - 0x16) < 12 and abs(b - 0x30) < 12


def test_band_colour_must_be_six_hex_digits() -> None:
    from picturelock.burn_subtitles import band_canvas
    with pytest.raises(ValueError):
        band_canvas("navy")
