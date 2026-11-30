"""Series thumbnail: one frame of the video + the channel's case-file template.

A TikTok profile grid shows each cover cropped to a centred 3:4 band, so every
text layer is placed inside that band (``grid_band``); the full 9:16 frame is
what the feed shows. A 16:9 video (YouTube) gets the whole frame as its band. Same engine as ``burn_subtitles`` — an ASS script burned
by libass with PlayResX/PlayResY equal to the real pixels — on a single frame.

Layers, top to bottom inside the band: brand tag · title · big stat · stat
caption · footer ("receipts in the description"). Every video of a series uses
the same template, so the grid reads as one archive.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import combinations
from pathlib import Path

from picturelock.burn_subtitles import _ass_text, _escape_for_filter
from picturelock.ffmpeg_runner import ffmpeg_bin, probe_video, run

TITLE_FONT = "Impact"
LABEL_FONT = "DIN Condensed"

# ASS colours are &HAABBGGRR.
WHITE = "&H00FFFFFF"
BLACK = "&H00000000"
YELLOW = "&H0000E5FF"     # #FFE500
RED = "&H002C2CE5"        # #E52C2C
SHADE = "&H66000000"      # 60% black box behind labels


@dataclass(frozen=True)
class ThumbnailText:
    title: str
    stat: str = ""
    stat_caption: str = ""
    brand: str = "PlusvalíaLeaks"
    footer: str = "RECIBOS EN LA DESCRIPCIÓN"


def grid_band(width: int, height: int) -> tuple[int, int]:
    """(top, height) of the centred 3:4 band the profile grid shows."""
    band_h = min(height, round(width * 4 / 3))
    return (height - band_h) // 2, band_h


# Average advance of a glyph, in ems, measured on a render (casas-cover: Impact
# caps ~0.42, DIN Condensed ~0.30) plus a margin, so a line we think fits does. libass is told not to wrap (WrapStyle 2):
# the layout below owns every line break, because a wrap it doesn't know about
# pushes the second line onto the next layer (casas-cover, 2026-10-08).
ADVANCE = {TITLE_FONT: 0.46, LABEL_FONT: 0.34}
LINE_HEIGHT = 1.2         # libass line box, in ems
TEXT_WIDTH = 0.90         # of the frame width
STACK_HEIGHT = 0.92       # of the grid band
GAP = 0.03                # between layers, of the grid band
ELASTIC = {"Title", "Stat"}  # only the display type shrinks; labels keep a readable size


@dataclass(frozen=True)
class _Layer:
    name: str
    font: str
    size: int
    primary: str
    outline: str
    back: str
    border_style: int
    outline_w: int
    body: str

    def style(self) -> str:
        return (
            f"Style: {self.name},{self.font},{self.size},{self.primary},{self.primary},"
            f"{self.outline},{self.back},-1,0,0,0,100,100,0,0,{self.border_style},"
            f"{self.outline_w},0,5,0,0,0,1"
        )


def _text_width(text: str, font: str, size: float) -> float:
    return len(text) * ADVANCE[font] * size


def _wrap(text: str, font: str, size: float, max_w: float) -> list[str]:
    """Fewest lines that fit, with the breaks chosen so the lines come out as
    even as possible ("42,945 / vs 5,536", not "42,945 vs / 5,536")."""
    words = text.split()
    if not words:
        return [""]
    n = len(words)
    for count in range(1, n + 1):
        best: list[str] | None = None
        best_w = float("inf")
        for cuts in combinations(range(1, n), count - 1):
            bounds = (0, *cuts, n)
            lines = [" ".join(words[a:b]) for a, b in zip(bounds, bounds[1:])]
            widest = max(_text_width(line, font, size) for line in lines)
            if widest <= max_w and widest < best_w:
                best, best_w = lines, widest
        if best:
            return best
    return words


def _fit(layers: list[_Layer], max_w: float, max_h: float, gap: float) -> list[tuple[_Layer, list[str], float]]:
    """Shrink each layer until its longest word fits the width, then the display
    layers until the stack fits the band; return (layer, lines, block height)."""
    fitted = []
    for layer in layers:
        longest = max(layer.body.split() or [""], key=len)
        cap = max_w / max(_text_width(longest, layer.font, 1), 1)
        fitted.append(_replace_size(layer, min(layer.size, int(cap))))
    for _ in range(20):
        blocks = [
            (layer, lines, len(lines) * layer.size * LINE_HEIGHT + 2 * layer.outline_w)
            for layer in fitted
            for lines in [_wrap(layer.body, layer.font, layer.size, max_w)]
        ]
        total = sum(h for *_, h in blocks) + gap * (len(blocks) - 1)
        if total <= max_h:
            return blocks
        k = max(max_h / total, 0.95) if total > max_h * 1.05 else 0.97
        fitted = [
            _replace_size(layer, int(layer.size * k)) if layer.name in ELASTIC else layer
            for layer in fitted
        ]
    return blocks


def _replace_size(layer: _Layer, size: int) -> _Layer:
    """Resize, keeping the outline proportional to the type."""
    return replace(layer, size=size, outline_w=max(1, round(layer.outline_w * size / layer.size)))


def thumbnail_ass(text: ThumbnailText, width: int, height: int) -> str:
    top, band = grid_band(width, height)
    cx = width // 2
    # Type scales with the SHORT side: the width of a phone cover (unchanged), the height of a
    # 16:9 YouTube thumbnail, where width-based labels came out taller than the frame allows.
    unit = min(width, height)
    layer = lambda name, font, frac, primary, outline, back, bs, ow, body: _Layer(  # noqa: E731
        name, font, round(unit * frac), primary, outline, back, bs, round(unit * ow), _ass_text(body))
    layers = [
        layer("Brand", LABEL_FONT, 0.075, WHITE, RED, RED, 3, 0.018, text.brand.upper()),
        layer("Title", TITLE_FONT, 0.21, WHITE, BLACK, BLACK, 1, 0.012, text.title.upper()),
    ]
    if text.stat:
        layers.append(layer("Stat", TITLE_FONT, 0.27, YELLOW, BLACK, BLACK, 1, 0.014, text.stat))
    if text.stat_caption:
        layers.append(layer("Caption", LABEL_FONT, 0.066, WHITE, SHADE, SHADE, 3, 0.014, text.stat_caption))
    if text.footer:
        layers.append(layer("Footer", LABEL_FONT, 0.058, BLACK, YELLOW, YELLOW, 3, 0.014, text.footer.upper()))

    gap = band * GAP
    blocks = _fit(layers, width * TEXT_WIDTH, band * STACK_HEIGHT, gap)
    # The stack is centred in the band; each block is centred on its own \pos (\an5).
    y = top + (band - (sum(h for *_, h in blocks) + gap * (len(blocks) - 1))) / 2
    events = []
    for lyr, lines, h in blocks:
        events.append(
            f"Dialogue: 0,0:00:00.00,0:00:10.00,{lyr.name},,0,0,0,,"
            f"{{\\pos({cx},{round(y + h / 2)})}}{'\\N'.join(lines)}"
        )
        y += h + gap
    return (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\n"
        f"PlayResX: {width}\nPlayResY: {height}\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + "\n".join(lyr.style() for lyr, *_ in blocks)
        + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "\n".join(events) + "\n"
    )


def render_thumbnail(*, video: Path, at: float, text: ThumbnailText, output: Path) -> Path:
    """Grab the frame at ``at`` seconds, darken it a touch so the type pops,
    burn the template, write a JPEG at the video's own resolution."""
    info = probe_video(video)
    width, height = info["width"], info["height"]
    output.parent.mkdir(parents=True, exist_ok=True)
    ass_path = output.with_suffix(".ass")
    ass_path.write_text(thumbnail_ass(text, width, height), encoding="utf-8")
    run([
        ffmpeg_bin(), "-y", "-loglevel", "error", "-ss", f"{at:.3f}", "-i", str(video),
        "-frames:v", "1",
        "-vf", f"eq=brightness=-0.10:saturation=1.15,ass='{_escape_for_filter(ass_path)}'",
        "-q:v", "2", str(output),
    ])
    return output
