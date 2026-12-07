import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from picturelock.burn_subtitles import Cover, burn_subtitles, parse_cover, tiktok_canvas
from picturelock.cover import (
    COLUMN_W, COLUMN_X, DISPLAY, LABEL, LOOKS, BOX_PAD_H, BOX_PAD_V, CoverText, cover_ass, layout,
    metrics, render_cover, target_size,
)
from picturelock.ffmpeg_runner import ffmpeg_bin, probe_video

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude/skills/satirical-tiktok/scripts"
AGUA = CoverText(title="Aguas negras en la llave", stat="20%", kicker="Guadalajara · oct 2026",
                 stat_caption="del recibo te lo siguen cobrando · Congreso de Jalisco, jul-2026")


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_metrics_come_from_the_vendored_fonts():
    # libass sizes by win ascent + descent: Anton's caps are only ~half the "font size".
    assert metrics(DISPLAY).cap == pytest.approx(1760 / 3550)
    assert 0.4 < metrics(LABEL).cap < 0.6
    assert DISPLAY.path.exists() and LABEL.path.exists()


@pytest.mark.parametrize("look", list(LOOKS))
def test_every_line_stays_in_the_shorts_safe_column(look):
    w, h = 1178, 2556
    lines = layout(AGUA, w, h, LOOKS[look], text_bottom=0.5)
    assert {ln.layer for ln in lines} == {"Brand", "Kicker", "Title", "Stat", "Caption"}
    for ln in lines:
        pad_h = BOX_PAD_H * ln.cap_px if ln.ink.box else 0
        pad_v = BOX_PAD_V * ln.cap_px if ln.ink.box else 0
        assert ln.x - pad_h >= w * COLUMN_X - 1
        assert ln.x + ln.width + pad_h <= w * (COLUMN_X + COLUMN_W) + 1  # clear of the right rail
        assert ln.cap_top - pad_v >= h * 0.11 - 1
        assert ln.cap_top + ln.cap_px + pad_v <= h * 0.5 + 1
    # Stacked top to bottom, boxes included, never overlapping.
    spans = [(ln.cap_top - (BOX_PAD_V * ln.cap_px if ln.ink.box else 0),
              ln.cap_top + ln.cap_px + (BOX_PAD_V * ln.cap_px if ln.ink.box else 0)) for ln in lines]
    for (_, bottom), (top, _) in zip(spans, spans[1:]):
        assert top >= bottom


def test_display_type_is_the_biggest_and_the_stat_dominates():
    lines = layout(AGUA, 1080, 1920, LOOKS["expediente"])
    size = {ln.layer: ln.size for ln in lines}
    assert size["Stat"] > size["Title"] > size["Caption"]


def test_labels_break_at_their_separator_not_mid_phrase():
    lines = layout(AGUA, 1080, 1920, LOOKS["expediente"])
    caption = [ln.text for ln in lines if ln.layer == "Caption"]
    assert caption == ["DEL RECIBO TE LO SIGUEN COBRANDO", "CONGRESO DE JALISCO, JUL-2026"]
    assert not any(ln.text.endswith("·") for ln in lines)


def test_braces_cannot_inject_ass_tags_and_boxes_follow_the_look():
    ass = cover_ass(CoverText(title="{\\b0}hack"), 1080, 1920, "tabloide")
    assert "{\\b0}" not in ass
    assert "\\p1" in ass  # tabloide draws a block behind each line
    assert "\\p1" not in cover_ass(CoverText(title="x"), 1080, 1920, "cartel").split("Style: Box")[0]


def test_target_size_matches_the_render_canvas():
    canvas = tiktok_canvas("iphone-16")
    assert target_size("tiktok") == (canvas.width, canvas.height)
    assert target_size("reel") == (1080, 1920)
    with pytest.raises(ValueError):
        target_size("youtube")


def _video(path: Path, seconds: float = 2.0, size: str = "180x390") -> Path:
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"color=c=blue:size={size}:rate=30:duration={seconds}", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={seconds}", "-pix_fmt", "yuv420p", "-shortest",
                    str(path)], check=True)
    return path


def test_render_cover_is_idempotent_and_sized(tmp_path: Path):
    art = tmp_path / "art.png"
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=c=0x202020:size=100x180", "-frames:v", "1", str(art)], check=True)
    out = tmp_path / "cover.jpg"
    assert render_cover(text=AGUA, output=out, size=(360, 640), background=art) is True
    assert (probe_video(out)["width"], probe_video(out)["height"]) == (360, 640)
    assert render_cover(text=AGUA, output=out, size=(360, 640), background=art) is False
    assert render_cover(text=AGUA, output=out, size=(360, 640), background=art, look="cartel") is True
    with pytest.raises(ValueError):
        render_cover(text=AGUA, output=out, size=(360, 640))  # no source


def test_parse_cover():
    assert parse_cover("x.jpg@1.5") == Cover(Path("x.jpg"), 1.5)
    assert parse_cover("x.jpg") == Cover(Path("x.jpg"), 1.2)
    with pytest.raises(ValueError):
        parse_cover("x.jpg@4")


def _mean_rgb(video: Path, frame: int) -> tuple[int, int, int]:
    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", str(video), "-vf",
                          f"select=eq(n\\,{frame}),scale=1:1", "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return tuple(raw[:3])


def test_cover_overlays_the_start_without_moving_the_timeline(tmp_path: Path):
    video = _video(tmp_path / "v.mp4")
    srt = tmp_path / "v.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,900\nhola\n", encoding="utf-8")
    still = tmp_path / "c.png"
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=c=red:size=180x390", "-frames:v", "1", str(still)], check=True)
    out = burn_subtitles(video_path=video, subtitles_path=srt, output_path=tmp_path / "o.mp4",
                         canvas=tiktok_canvas("180x390"), cover=Cover(still, 1.2))
    count = lambda p: int(subprocess.run(  # noqa: E731
        ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
         "stream=nb_read_frames", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout)
    assert count(out) == count(video) == 60
    r, _, b = _mean_rgb(out, 35)          # last cover frame (t = 1.167)
    assert r > 150 and b < 100
    r, _, b = _mean_rgb(out, 36)          # t = 1.2: the video
    assert b > 150 and r < 100
    assert "; cover: c.png 0-1.200" in out.with_suffix(".ass").read_text()


def test_render_target_drops_or_moves_the_hook_under_a_cover():
    rt = _script("render_target")
    hook = "AGUAS NEGRAS@0+1.6"
    assert rt.place_hook(hook, None) == hook
    assert rt.place_hook(hook, {"title": "x"}) is None
    assert rt.place_hook(hook, {"title": "x", "burn": False}) == hook  # thumbnail only: the cold open keeps its card
    assert rt.place_hook("AGUAS@0+2.4", {"keep_hook": True, "seconds": 1.2}) == "AGUAS@1.200+1.200"
    with pytest.raises(SystemExit):
        rt.place_hook(hook, {"keep_hook": True})  # 0.4 s left after the cover: a flash
    cmd = rt.cover_command({"title": "T", "stat": "20%", "look": "cartel", "background": "a.png",
                            "text_bottom": 0.47}, "tiktok", Path("o.jpg"))
    assert cmd[:5] == ["uv", "run", "picturelock", "cover", "--target"]
    assert ["--background", "a.png"] == cmd[-2:] and "--text-bottom" in cmd and "--video" not in cmd


def test_verify_render_checks_the_cover_instead_of_the_hook(tmp_path: Path):
    vr = _script("verify_render")
    out = tmp_path / "x-tiktok.mp4"
    out.with_suffix(".ass").write_text("[Script Info]\n; cover: x-tiktok-cover.jpg 0-1.200\n")
    spec = json.loads('{"hook": {"tiktok": "H@0+1.6"}, "cover": {"seconds": 1.2}}')
    assert vr.hook_fails(out, spec, "tiktok") == []
    spec["cover"]["seconds"] = 1.5
    assert vr.hook_fails(out, spec, "tiktok")
    out.with_suffix(".ass").write_text("[Script Info]\n")
    assert vr.hook_fails(out, {"cover": {"title": "x"}}, "tiktok")
