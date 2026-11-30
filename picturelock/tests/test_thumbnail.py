import subprocess
from pathlib import Path

from picturelock.ffmpeg_runner import ffmpeg_bin, probe_video
from picturelock.thumbnail import ThumbnailText, grid_band, render_thumbnail, thumbnail_ass


def test_grid_band_is_centred_3x4():
    top, band = grid_band(1178, 2556)
    assert band == round(1178 * 4 / 3)
    assert top == (2556 - band) // 2


def test_every_layer_sits_inside_the_grid_band():
    w, h = 1178, 2556
    top, band = grid_band(w, h)
    ass = thumbnail_ass(ThumbnailText(title="Tulum", stat="-47.6%", stat_caption="2023 → 2025"), w, h)
    ys = [int(line.split("\\pos(")[1].split(",")[1].split(")")[0]) for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert len(ys) == 5
    assert all(top < y < top + band for y in ys)
    assert f"PlayResX: {w}" in ass and f"PlayResY: {h}" in ass
    assert "TULUM" in ass  # title is upper-cased


def test_optional_layers_drop_out():
    ass = thumbnail_ass(ThumbnailText(title="x", footer=""), 1080, 1920)
    styles = [line.split(",")[3] for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert styles == ["Brand", "Title"]


def test_braces_in_text_cannot_inject_ass_tags():
    ass = thumbnail_ass(ThumbnailText(title="{\\b0}hack"), 1080, 1920)
    assert "{\\b0}" not in ass


def test_render_writes_a_frame_at_video_resolution(tmp_path: Path):
    video = tmp_path / "v.mp4"
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=duration=2:size=360x780:rate=30", "-pix_fmt", "yuv420p", str(video)], check=True)
    out = render_thumbnail(video=video, at=1.0, output=tmp_path / "cover.jpg",
                           text=ThumbnailText(title="Tulum", stat="-47.6%"))
    info = probe_video(out)
    assert (info["width"], info["height"]) == (360, 780)


def test_long_title_and_stat_wrap_inside_their_own_block():
    # casas-cover, 2026-10-08: libass auto-wrapped "CASAS FANTASMA" and the stat
    # at fixed \pos, so the second lines landed on the next layer.
    w, h = 1178, 2556
    ass = thumbnail_ass(ThumbnailText(title="Casas Fantasma", stat="42,945 vs 5,536",
                                      stat_caption="casas reportadas vs reales · SEC, 2012"), w, h)
    assert "WrapStyle: 2" in ass  # the layout owns every break
    sizes = {line.split(",")[0][7:]: int(line.split(",")[2]) for line in ass.splitlines() if line.startswith("Style:")}
    events = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    stat = next(e for e in events if ",Stat," in e)
    assert stat.endswith("42,945\\Nvs 5,536")  # balanced, no dangling "vs"
    # Consecutive blocks never overlap: centre distance >= half of each block's height.
    blocks = []
    for e in events:
        style = e.split(",")[3]
        y = int(e.split("\\pos(")[1].split(",")[1].split(")")[0])
        n_lines = e.count("\\N") + 1
        blocks.append((y, n_lines * sizes[style] * 1.2 / 2))
    for (y1, half1), (y2, half2) in zip(blocks, blocks[1:]):
        assert y2 - y1 >= half1 + half2
    top, band = grid_band(w, h)
    assert top <= blocks[0][0] - blocks[0][1] and blocks[-1][0] + blocks[-1][1] <= top + band
