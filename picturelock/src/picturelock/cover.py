"""Shorts cover frame: the designed opening frame a Short shows as its thumbnail.

On Shorts the first frame IS the thumbnail and the scroll is decided in the first second
(docs/research/2026-10-15-shorts-recepcion.md), so the Short opens on this still for ~1.2 s
under the voice hook, then cuts into the video (``burn_subtitles`` overlays it; the timeline
does not move). It has to work twice: as a static thumbnail in the shelf and as a hook in the
feed, so it carries the payoff fact (a verified stat), not a generic title.

Type system: two vendored OFL fonts (``picturelock/fonts/``): Anton for display (title, stat)
and Barlow Condensed Bold for labels (brand, kicker, caption). Because the fonts are ours, the
layout MEASURES every line (Pillow on the same TTF) and positions each line itself, on the cap
height, instead of guessing an average advance like ``thumbnail``: libass sizes a font by its
OS/2 win ascent+descent, which for Anton puts the caps at only ~half the "font size", so the
stack is computed in cap heights and every line is its own event (tight poster leading).

Safe zones (YouTube Shorts UI, portrait): the top ~10 % (search/menu), the right rail (like,
comment, share: ~15 % of the width), the bottom third (title, channel, caption bar). All type
lives in a left-aligned column inside them; the art may run under the UI.

Looks are the channel palette (red brand box, white title, yellow stat) in three arrangements:
``expediente`` (type on a darkened picture), ``tabloide`` (every line on its own colour block,
reads on any picture) and ``cartel`` (ink on a light, poster-like illustration).

AI art (``--background``): stylised illustration only (never photoreal, never a real person,
place or company doing anything); it is low-res (~1024 px), so it is upscaled with a little
sharpening and grain, and the type is always rendered here, never by the image model.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from functools import cache
from itertools import combinations
from pathlib import Path

from PIL import ImageFont

from picturelock.burn_subtitles import TARGETS, _ass_text, _escape_for_filter, tiktok_canvas
from picturelock.ffmpeg_runner import cached_run, ffmpeg_bin

FONTS_DIR = Path(__file__).resolve().parents[2] / "fonts"


@dataclass(frozen=True)
class Face:
    family: str
    file: str
    bold: bool = False

    @property
    def path(self) -> Path:
        return FONTS_DIR / self.file


DISPLAY = Face("Anton", "Anton-Regular.ttf")
LABEL = Face("Barlow Condensed", "BarlowCondensed-Bold.ttf", bold=True)


@dataclass(frozen=True)
class Metrics:
    """Per unit of ASS font size (libass sizes by win ascent + win descent)."""

    em: float       # 1 em in ASS-size units
    descent: float  # below the baseline
    cap: float      # cap height


@cache
def metrics(face: Face) -> Metrics:
    data = face.path.read_bytes()
    tables = {}
    for i in range(struct.unpack(">H", data[4:6])[0]):
        tag, _, off, _ = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        tables[tag] = off
    upm = struct.unpack(">H", data[tables[b"head"] + 18:tables[b"head"] + 20])[0]
    os2 = tables[b"OS/2"]
    win_a, win_d = struct.unpack(">HH", data[os2 + 74:os2 + 78])
    cap = struct.unpack(">h", data[os2 + 88:os2 + 90])[0]
    total = win_a + win_d
    return Metrics(em=upm / total, descent=win_d / total, cap=cap / total)


@cache
def _pil(face: Face) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(face.path), 200)


def text_width(face: Face, text: str, size: float, tracking: float = 0.0) -> float:
    """Rendered width in pixels at ASS ``size``; ``tracking`` in ems between letters."""
    em_px = metrics(face).em * size
    return _pil(face).getlength(text) / 200 * em_px + tracking * em_px * max(len(text) - 1, 0)


# ── Palette (channel colours; ASS wants &HAABBGGRR) ───────────────────────
def ass_colour(hex_rgb: str, alpha: int = 0) -> str:
    r, g, b = (int(hex_rgb.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


RED = "#E52C2C"
YELLOW = "#FFE500"
WHITE = "#FFFFFF"
INK = "#141414"


@dataclass(frozen=True)
class Ink:
    text: str
    box: str | None = None      # solid block behind each line
    box_alpha: int = 0          # 0 opaque .. 255 clear
    shadow: bool = False        # thin outline + soft drop shadow (type straight on a picture)


@dataclass(frozen=True)
class Look:
    brand: Ink
    kicker: Ink
    title: Ink
    stat: Ink
    caption: Ink
    shade: bool                 # darken the picture's upper part so light type reads


LOOKS: dict[str, Look] = {
    "expediente": Look(
        brand=Ink(WHITE, box=RED), kicker=Ink(YELLOW, shadow=True), title=Ink(WHITE, shadow=True),
        stat=Ink(YELLOW, shadow=True), caption=Ink(WHITE, box=INK, box_alpha=0x40), shade=True),
    "tabloide": Look(
        brand=Ink(INK, box=WHITE), kicker=Ink(WHITE, box=INK), title=Ink(WHITE, box=RED),
        stat=Ink(INK, box=YELLOW), caption=Ink(WHITE, box=INK), shade=False),
    "cartel": Look(
        brand=Ink(WHITE, box=INK), kicker=Ink(RED), title=Ink(INK), stat=Ink(RED),
        caption=Ink(INK), shade=False),
}


@dataclass(frozen=True)
class CoverText:
    title: str
    stat: str = ""
    stat_caption: str = ""
    kicker: str = ""
    brand: str = "PlusvalíaLeaks"


# ── Geometry, fractions of the frame ──────────────────────────────────────
COLUMN_X = 0.08          # left edge of the type
COLUMN_W = 0.76          # right edge at 0.84: clear of the Shorts rail
TEXT_TOP = 0.11          # under the top bar
TEXT_BOTTOM = 0.64       # above the title/channel block
LAYER_GAP = 0.045        # between layers, of the width
BOX_PAD_V = 0.30         # of the cap height
BOX_PAD_H = 0.35


@dataclass(frozen=True)
class _Spec:
    name: str
    face: Face
    size: float          # starting ASS size, fraction of the width
    body: str
    ink: Ink
    max_lines: int
    leading: float       # extra space between lines, of the cap height
    tracking: float = 0.0
    elastic: bool = False


@dataclass(frozen=True)
class Line:
    layer: str
    face: Face
    size: int
    text: str
    ink: Ink
    tracking: float
    x: float
    cap_top: float

    @property
    def cap_px(self) -> float:
        return metrics(self.face).cap * self.size

    @property
    def width(self) -> float:
        return text_width(self.face, self.text, self.size, self.tracking)


def _balanced(words: list[str], fits, measure) -> list[str] | None:
    """Fewest lines that fit, broken so the widest line is as narrow as possible."""
    n = len(words)
    for count in range(1, n + 1):
        best, best_w = None, float("inf")
        for cuts in combinations(range(1, n), count - 1):
            bounds = (0, *cuts, n)
            lines = [" ".join(words[a:b]) for a, b in zip(bounds, bounds[1:])]
            widest = max(measure(line) for line in lines)
            if fits(widest) and widest < best_w:
                best, best_w = lines, widest
        if best:
            return best
    return None


SEPARATOR = " · "


def _wrap(spec: _Spec, size: float, max_w: float) -> list[str] | None:
    """Balanced lines; a label breaks at its " · " separators first, so a line never ends
    on a dangling dot ("LO QUE AÚN TE COBRA EL RECIBO ·")."""
    measure = lambda line: text_width(spec.face, line, size, spec.tracking)  # noqa: E731
    fits = lambda x: x <= max_w  # noqa: E731
    whole = _balanced(spec.body.split(), fits, measure)
    if spec.face is DISPLAY or SEPARATOR not in spec.body or (whole and len(whole) == 1):
        return whole
    lines: list[str] = []
    for part in spec.body.split(SEPARATOR):
        got = _balanced(part.split(), fits, measure)
        if got is None:
            return None
        lines += got
    return lines


def _boxed(spec: _Spec) -> bool:
    return spec.ink.box is not None


def _step(spec: _Spec, size: float) -> float:
    """Cap top to cap top of consecutive lines."""
    cap = metrics(spec.face).cap * size
    lead = max(spec.leading, 2 * BOX_PAD_V + 0.12) if _boxed(spec) else spec.leading
    return cap * (1 + lead)


def layout(text: CoverText, width: int, height: int, look: Look, *,
           text_top: float = TEXT_TOP, text_bottom: float = TEXT_BOTTOM) -> list[Line]:
    """Every line of the cover, measured and placed (cap top, left edge)."""
    w = width
    specs = [_Spec("Brand", LABEL, 0.056, text.brand.upper(), look.brand, 1, 0.4, tracking=0.06)]
    if text.kicker:
        specs.append(_Spec("Kicker", LABEL, 0.07, text.kicker.upper(), look.kicker, 2, 0.35, tracking=0.03))
    specs.append(_Spec("Title", DISPLAY, 0.30, text.title.upper(), look.title, 4, 0.16, elastic=True))
    if text.stat:
        specs.append(_Spec("Stat", DISPLAY, 0.80, text.stat, look.stat, 2, 0.12, elastic=True))
    if text.stat_caption:
        specs.append(_Spec("Caption", LABEL, 0.062, text.stat_caption.upper(), look.caption, 3, 0.45,
                           tracking=0.02))

    max_w = w * COLUMN_W
    sizes = {s.name: s.size * w for s in specs}
    # The longest word sets a ceiling: a word never breaks.
    for s in specs:
        widest = max((text_width(s.face, word, 1, s.tracking) for word in s.body.split()), default=1)
        sizes[s.name] = min(sizes[s.name], max_w / max(widest, 1e-6) * 0.98)

    top, bottom = height * text_top, height * text_bottom
    gap = w * LAYER_GAP
    for _ in range(60):
        blocks = []
        for s in specs:
            size = sizes[s.name]
            pad_h = BOX_PAD_H * metrics(s.face).cap * size if _boxed(s) else 0
            lines = _wrap(s, size, max_w - 2 * pad_h)
            blocks.append((s, size, lines))
        too_many = [s for s, _, lines in blocks if lines is None or len(lines) > s.max_lines]
        total = sum(_block_height(s, size, len(lines or [])) for s, size, lines in blocks) + gap * (len(blocks) - 1)
        if not too_many and total <= bottom - top:
            break
        for s in too_many or [s for s in specs if s.elastic]:
            sizes[s.name] *= 0.96
    placed: list[Line] = []
    y = top
    for s, size, lines in blocks:
        isize = int(size)
        cap = metrics(s.face).cap * isize
        pad_v = BOX_PAD_V * cap if _boxed(s) else 0
        pad_h = BOX_PAD_H * cap if _boxed(s) else 0
        y += pad_v
        for i, line in enumerate(lines or []):
            placed.append(Line(s.name, s.face, isize, line, s.ink, s.tracking,
                               x=w * COLUMN_X + pad_h, cap_top=y + i * _step(s, isize)))
        y += _block_height(s, isize, len(lines or [])) - pad_v + gap
    return placed


def _block_height(s: _Spec, size: float, n: int) -> float:
    cap = metrics(s.face).cap * size
    pad = 2 * BOX_PAD_V * cap if _boxed(s) else 0
    return cap + (n - 1) * _step(s, size) + pad if n else 0


def cover_ass(text: CoverText, width: int, height: int, look: str = "expediente", *,
              text_top: float = TEXT_TOP, text_bottom: float = TEXT_BOTTOM) -> str:
    lk = LOOKS[look]
    lines = layout(text, width, height, lk, text_top=text_top, text_bottom=text_bottom)
    styles, events = {}, []
    for ln in lines:
        m = metrics(ln.face)
        if ln.layer not in styles:
            shadow = ln.ink.shadow and not ln.ink.box
            outline = max(2, round(ln.size * 0.018)) if shadow else 0
            drop = max(2, round(ln.size * 0.03)) if shadow else 0
            styles[ln.layer] = (
                f"Style: {ln.layer},{ln.face.family},{ln.size},{ass_colour(ln.ink.text)},"
                f"{ass_colour(ln.ink.text)},{ass_colour(INK, 0x30)},{ass_colour(INK, 0x70)},"
                f"{-1 if ln.face.bold else 0},0,0,0,100,100,{ln.tracking * m.em * ln.size:.1f},0,1,"
                f"{outline},{drop},1,0,0,0,1"
            )
        if ln.ink.box:
            pad_v, pad_h = BOX_PAD_V * ln.cap_px, BOX_PAD_H * ln.cap_px
            x1, y1 = round(ln.x - pad_h), round(ln.cap_top - pad_v)
            x2, y2 = round(ln.x + ln.width + pad_h), round(ln.cap_top + ln.cap_px + pad_v)
            events.append(
                f"Dialogue: 0,0:00:00.00,0:00:10.00,Box,,0,0,0,,"
                f"{{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\1c{ass_colour(ln.ink.box)[:2]}"
                f"{ass_colour(ln.ink.box)[4:]}&\\1a&H{ln.ink.box_alpha:02X}&}}"
                f"m {x1} {y1} l {x2} {y1} l {x2} {y2} l {x1} {y2}{{\\p0}}"
            )
        # \an1 anchors the bottom of the line box: the baseline sits descent*size above it.
        baseline = ln.cap_top + ln.cap_px
        events.append(
            f"Dialogue: 1,0:00:00.00,0:00:10.00,{ln.layer},,0,0,0,,"
            f"{{\\an1\\pos({round(ln.x)},{round(baseline + m.descent * ln.size)})}}{_ass_text(ln.text)}"
        )
    styles["Box"] = (f"Style: Box,{LABEL.family},20,{ass_colour(WHITE)},{ass_colour(WHITE)},"
                     f"{ass_colour(INK)},{ass_colour(INK)},0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1")
    return (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\n"
        f"PlayResX: {width}\nPlayResY: {height}\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + "\n".join(styles.values())
        + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "\n".join(events) + "\n"
    )


def target_size(target: str) -> tuple[int, int]:
    """The canvas a vertical render target burns at (the cover must match it pixel for pixel)."""
    t = TARGETS[target]
    if t.landscape:
        raise ValueError(f"{target} is landscape; a Shorts cover is vertical")
    c = tiktok_canvas(t.size)
    return c.width, c.height


def background_filter(width: int, height: int, *, art: bool, shade: bool) -> str:
    """Cover-crop the source to the frame. Art (a ~1024 px illustration) gets a light
    sharpen and grain so the upscale reads as print, not blur; a video frame a touch of
    darkening. ``shade`` darkens the upper part (where the type is) down to 45 %."""
    vf = [f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos",
          f"crop={width}:{height}", "setsar=1"]
    vf += ["unsharp=5:5:0.5", "noise=alls=7:allf=u"] if art else ["eq=brightness=-0.08:saturation=1.1"]
    if shade:
        vf += ["format=yuv444p",
               "geq=lum='lum(X\\,Y)*(0.45+0.55*min(1\\,Y/(H*0.72)))':cb='cb(X\\,Y)':cr='cr(X\\,Y)'"]
    return ",".join(vf)


def render_cover(*, text: CoverText, output: Path, size: tuple[int, int] = (1080, 1920),
                 look: str = "expediente", background: Path | None = None,
                 video: Path | None = None, at: float = 0.0,
                 text_top: float = TEXT_TOP, text_bottom: float = TEXT_BOTTOM) -> bool:
    """Write the cover JPEG. The source is ``background`` (art) or the frame of ``video`` at
    ``at``. Idempotent: skips (returns False) when the output exists and neither the source,
    the fonts nor the layout changed."""
    if look not in LOOKS:
        raise ValueError(f"look must be one of {list(LOOKS)}, got {look!r}")
    if (background is None) == (video is None):
        raise ValueError("give exactly one source: background or video")
    width, height = size
    output.parent.mkdir(parents=True, exist_ok=True)
    ass_path = output.with_suffix(".ass")
    ass = cover_ass(text, width, height, look, text_top=text_top, text_bottom=text_bottom)
    if not ass_path.exists() or ass_path.read_text(encoding="utf-8") != ass:
        ass_path.write_text(ass, encoding="utf-8")
    vf = (background_filter(width, height, art=background is not None, shade=LOOKS[look].shade)
          + f",ass='{_escape_for_filter(ass_path)}':fontsdir='{_escape_for_filter(FONTS_DIR)}'")
    source = ["-i", str(background)] if background else ["-ss", f"{at:.3f}", "-i", str(video)]
    args = [ffmpeg_bin(), "-y", "-loglevel", "error", *source, "-frames:v", "1", "-vf", vf,
            "-q:v", "2", str(output)]
    return cached_run(args, inputs=[background or video, ass_path, DISPLAY.path, LABEL.path],
                      output=output, cache_dir=output.parent / ".cache", cache_key=f"cover-{output.stem}")
