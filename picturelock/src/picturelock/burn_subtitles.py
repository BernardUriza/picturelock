"""Burn subtitles into an MP4 using ffmpeg.

KEY DESIGN: subtitles render inside a black bar appended at the bottom of
the video. The original 1920x1080 content is NEVER covered. The bar is
SUBTITLE_BAR_HEIGHT tall.

To make the subtitle position predictable, we convert the SRT to ASS with
EXPLICIT PlayResX/PlayResY matching the padded canvas. Without this, libass
treats MarginV as script units relative to its default 288px canvas, and
subtitles render WAY higher than intended on a 1200px tall video.

TIKTOK MODE (phones): a vertical canvas sized to a device screen (default
iPhone 16). The content is fitted, whole and as large as its aspect allows
(a 4:5 source fills the width and most of the height), over a blurred,
darkened copy of itself, and the subtitles sit large in the blurred
band just BELOW it — the "never cover the content" rule still holds, and
the text stays above the bottom ~25% that TikTok/Reels' own UI overlays.

HOOK (optional, both modes): a big boxed line centered on the content for the
first ~2 s, popping in and fading out. TikTok's creative guidance puts the
core message in the first 3 s (about half the recall impact lands in the
first 2 s). It is the ONE deliberate overlay on the content — short-lived, and
the subtitles keep their own band.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from picturelock.ffmpeg_runner import ffmpeg_bin, probe_video, run


# ── Canvas geometry ──────────────────────────────────────────────────────
SUBTITLE_BAR_HEIGHT = 140       # pixels added below the 1080 video
TARGET_W = 1920
TARGET_H = 1080
CANVAS_H = TARGET_H + SUBTITLE_BAR_HEIGHT   # 1220 total height

# ── Style. Coords are in PlayResY=CANVAS_H units == actual pixels. ────────
# MarginV=70 with text height ~30px lands the text centered in the 140px bar.
ASS_STYLE_FIELDS = {
    "Fontname": "Segoe UI Semibold",
    "Fontsize": "30",
    "PrimaryColour": "&H00FFFFFF",     # white
    "SecondaryColour": "&H000000FF",
    "OutlineColour": "&H00000000",     # black outline
    "BackColour": "&H00000000",
    "Bold": "-1",
    "Italic": "0",
    "Underline": "0",
    "StrikeOut": "0",
    "ScaleX": "100",
    "ScaleY": "100",
    "Spacing": "0",
    "Angle": "0",
    "BorderStyle": "1",                # outline only (we're in a black bar)
    "Outline": "1.5",
    "Shadow": "0",
    "Alignment": "2",                  # bottom-center
    "MarginL": "100",
    "MarginR": "100",
    "MarginV": "55",                   # 55 px from canvas bottom
    "Encoding": "1",
}


# ── TikTok mode (vertical, phone-sized) ──────────────────────────────────
# Native screen resolutions in portrait (width x height).
DEVICE_SIZES: dict[str, tuple[int, int]] = {
    "iphone-16": (1179, 2556),
}
DEFAULT_DEVICE = "iphone-16"


# Vertical layout, as fractions of the canvas height. TikTok/Reels draw their
# own UI over the top strip and the bottom quarter; content + subtitles live in
# between, grouped and centered.
TOP_SAFE = 0.06
BOTTOM_UI = 0.25
# Floor for captions that follow a cropped taller source down the screen (fit_content): Reels'
# own caption row and audio line cover roughly the bottom sixth of a 9:16 picture.
CROPPED_BOTTOM_UI_MIN = 0.18
SUBTITLE_LINES = 2


@dataclass(frozen=True)
class Canvas:
    """Final output geometry + the ASS style overrides it needs.

    A vertical canvas starts as a spec (size + base style); ``fit_content``
    places a concrete source inside it, because the content box follows the
    SOURCE aspect — a 4:5 clip fills far more of a phone than a 16:9 one.
    """

    width: int
    height: int
    style: dict[str, str]
    vertical: bool = False
    layout: str = "fit"      # vertical only: "fill" (cover the screen) | "fit"
    content_w: int = 0       # vertical only, set by fit_content
    content_h: int = 0
    content_y: int = 0
    band_color: str = ""     # "band" layout only: the colour behind the picture and the captions

    @property
    def content_center_y(self) -> int:
        if self.vertical or self.layout == "band":
            return self.content_y + self.content_h // 2
        return TARGET_H // 2

    @property
    def card_y(self) -> int:
        """Where hook/cards sit. Full-screen ("fill"): the upper third — the
        centre is usually the subject (a card at mid-height covered the sign
        it was talking about). Boxed layouts: centred on the content."""
        if self.layout == "fill":
            # Landscape fill (YouTube): the top band, above the subject and far from
            # the captions; a phone's 30 % would sit on the faces of a 16:9 frame.
            return round(self.height * (0.30 if self.vertical else 0.15))
        return self.content_center_y


LANDSCAPE = Canvas(width=TARGET_W, height=CANVAS_H, style=ASS_STYLE_FIELDS)

DEFAULT_HOOK_SECONDS = 2.0
DEFAULT_CARD_SECONDS = 1.5


@dataclass(frozen=True)
class Card:
    """A big boxed line centered on the content (the hook is the card at 0 s)."""

    text: str
    start: float
    seconds: float = DEFAULT_CARD_SECONDS


@dataclass(frozen=True)
class Cover:
    """A designed still (``picturelock cover``) over the first ``seconds`` of the render.

    It is overlaid on top of everything (picture, captions, cards), frame-exact, and never
    moves the timeline: the voice and the grid run underneath it."""

    image: Path
    seconds: float = 1.2


def parse_cover(spec: str) -> Cover:
    """``IMAGE`` or ``IMAGE@SECONDS`` (e.g. ``build_x/x-cover.jpg@1.2``)."""
    path, sep, secs = spec.rpartition("@")
    if not sep:
        path, secs = spec, ""
    try:
        seconds = float(secs) if secs else 1.2
    except ValueError:
        path, seconds = spec, 1.2
    if not 0 < seconds < 3:
        raise ValueError(f"cover must last 0-3 s (the scroll is decided in 3 s), got {seconds}")
    return Cover(Path(path), seconds)


def parse_card(spec: str) -> Card:
    """``TEXT@START`` or ``TEXT@START+SECONDS`` (e.g. ``¿Y qué más?@9.167``)."""
    text, sep, when = spec.rpartition("@")
    if not sep or not text.strip():
        raise ValueError(f"card must be TEXT@START[+SECONDS], got {spec!r}")
    start, _, dur = when.partition("+")
    return Card(text=text.strip(), start=float(start), seconds=float(dur) if dur else DEFAULT_CARD_SECONDS)


def hook_style(canvas: Canvas) -> dict[str, str]:
    """Boxed, bold, centered — reads at a glance over any image."""
    return {
        **canvas.style,
        "Fontsize": str(round(min(canvas.width, canvas.height) * 0.075)),
        "PrimaryColour": "&H00FFFFFF",
        "OutlineColour": "&H40000000",     # box colour under BorderStyle 3 (75% opaque)
        "BackColour": "&H00000000",
        "BorderStyle": "3",                # opaque box
        "Outline": str(round(canvas.width * 0.015)),  # box padding
        "Shadow": "0",
        "Alignment": "5",                  # centered on \pos
        "MarginL": str(round(canvas.width * 0.08)),
        "MarginR": str(round(canvas.width * 0.08)),
        "MarginV": "0",
    }


def _seconds_to_ass(t: float) -> str:
    cs = round(t * 100)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    sec, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{sec:02d}.{cs:02d}"


def _ass_text(text: str) -> str:
    # ASS uses {} for override tags; neutralize literal braces in user text.
    return text.replace("{", "(").replace("}", ")")


def parse_size(size: str) -> tuple[int, int]:
    """Resolve a device preset (``iphone-16``) or a ``WxH`` string to pixels."""
    key = size.strip().lower()
    if key in DEVICE_SIZES:
        return DEVICE_SIZES[key]
    m = re.fullmatch(r"(\d+)\s*[x×]\s*(\d+)", key)
    if not m:
        presets = ", ".join(DEVICE_SIZES)
        raise ValueError(f"size must be WxH (e.g. 1080x1920) or a preset: {presets}")
    w, h = int(m.group(1)), int(m.group(2))
    if w <= 0 or h <= 0 or w >= h:
        raise ValueError(f"tiktok size must be portrait (width < height), got {w}x{h}")
    return w, h


def _even(x: float) -> int:
    return int(x // 2) * 2


LAYOUTS = ("fill", "fit")


@dataclass(frozen=True)
class Target:
    """Where a vertical render goes: its canvas, its encode, its length limits."""

    name: str
    size: str
    encode: tuple[str, ...] = ()       # replaces the default "-c:a copy"
    min_seconds: float | None = None
    max_seconds: float | None = None
    landscape: bool = False            # True: youtube_canvas, not a phone canvas


# Meta Reels spec, read 2026-10-07 at
# developers.facebook.com/docs/video-api/guides/reels-publishing: 9:16 1080x1920, H.264 4:2:0,
# fixed 24-60 fps, closed GOP 2-5 s, AAC-LC 48 kHz STEREO >= 128 kbps, 3-90 s. Our masters
# are mono AAC, so the reel re-encodes the audio instead of copying it.
REEL_ENCODE = (
    "-r", "30", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0", "-flags", "+cgop",
    "-profile:v", "high",
    "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "160k", "-ar", "48000", "-ac", "2",
    "-movflags", "+faststart",
)
# YouTube's recommended upload encoding, read 2026-10-09 at
# support.google.com/youtube/answer/1722171: MP4 with the moov atom first, H.264 High, CABAC,
# progressive, closed GOP of half the frame rate, 2 consecutive B-frames, 4:2:0, 1080p SDR at
# 24-30 fps ~8 Mbps VBR; AAC-LC 48 kHz stereo at 384 kbps. CRF 18 lands above 8 Mbps on
# stills; YouTube re-encodes anyway, so the upload is the cleanest copy we can give it.
YOUTUBE_ENCODE = (
    "-crf", "18", "-preset", "slow",
    "-r", "30", "-g", "15", "-keyint_min", "15", "-sc_threshold", "0", "-flags", "+cgop",
    "-bf", "2", "-profile:v", "high", "-coder", "1",
    "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "384k", "-ar", "48000", "-ac", "2",
    "-movflags", "+faststart",
)
TARGETS: dict[str, Target] = {
    "tiktok": Target("tiktok", DEFAULT_DEVICE),
    "reel": Target("reel", "1080x1920", REEL_ENCODE, min_seconds=3, max_seconds=90),
    "youtube": Target("youtube", f"{TARGET_W}x{TARGET_H}", YOUTUBE_ENCODE, landscape=True),
}


def youtube_canvas() -> Canvas:
    """16:9 1920x1080, picture full frame, captions ON it near the bottom.

    The original LANDSCAPE canvas pads a black bar below the 1080 content (1920x1220), which
    YouTube would letterbox. Here the picture covers the frame and the captions sit on it with
    a heavy outline and a soft shadow, like the phone "fill" layout; cards go to the top band.
    """
    w, h = TARGET_W, TARGET_H
    style = {
        **ASS_STYLE_FIELDS,
        "Fontname": "Arial",
        "Fontsize": str(round(h * 0.052)),
        "Outline": str(round(h * 0.004)),
        "Shadow": str(round(h * 0.002)),
        "BackColour": "&H80000000",
        "Alignment": "2",
        "MarginL": str(round(w * 0.16)),
        "MarginR": str(round(w * 0.16)),
        "MarginV": str(round(h * 0.06)),
    }
    return Canvas(width=w, height=h, style=style, vertical=False, layout="fill")


BAND_HEIGHT = 144   # leaves 936 px of height, so a 16:9 picture is exactly 1664x936

_HEX_COLOUR = re.compile(r"[0-9A-Fa-f]{6}")


def band_canvas(color: str) -> Canvas:
    """16:9 1920x1080 for tutorials: the whole picture, a little smaller, above a plain band
    that holds the captions. Nothing covers the screen being taught and YouTube does not
    letterbox it, which the 1920x1220 LANDSCAPE bar does."""
    color = color.lstrip("#")
    if not _HEX_COLOUR.fullmatch(color):
        raise ValueError(f"band colour is six hex digits like 0A1630, got {color!r}")
    w, h = TARGET_W, TARGET_H
    content_h = h - BAND_HEIGHT
    style = {
        **ASS_STYLE_FIELDS,
        "Fontname": "Arial",
        "Fontsize": "40",
        "Outline": "0",
        "Alignment": "2",
        "MarginL": "140",
        "MarginR": "140",
        "MarginV": "40",
    }
    return Canvas(
        width=w, height=h, style=style, layout="band", band_color=color.upper(),
        content_w=_even(content_h * w / h), content_h=content_h, content_y=0,
    )


def tiktok_canvas(size: str = DEFAULT_DEVICE, layout: str = "fill") -> Canvas:
    """Vertical canvas spec for phones. Odd dimensions are rounded DOWN to
    even — yuv420p (what every phone decodes) needs them even, and rounding
    down never exceeds the screen (iPhone 16's 1179 wide becomes 1178).

    layout "fill" (default): the picture covers the whole screen (center crop
    if the source is not vertical) and captions sit ON it, just above the
    bottom UI — what short-form viewers expect. "fit": the whole source,
    never cropped, over a blurred copy of itself with captions in the band
    below — for screen captures, where cropping would cut the UI being shown.
    """
    if layout not in LAYOUTS:
        raise ValueError(f"layout must be one of {LAYOUTS}, got {layout!r}")
    w, h = parse_size(size)
    w, h = _even(w), _even(h)
    style = {
        **ASS_STYLE_FIELDS,
        "Fontsize": str(round(w * 0.055)),
        "Outline": str(max(2, round(w * 0.003))),
        "Alignment": "8",                       # top-center: anchored under the content
        "MarginL": str(round(w * 0.08)),
        "MarginR": str(round(w * 0.08)),
    }
    return Canvas(width=w, height=h, style=style, vertical=True, layout=layout)


def fit_content(canvas: Canvas, src_w: int, src_h: int) -> Canvas:
    """Place a ``src_w x src_h`` source in a vertical canvas: as large as fits
    above a SUBTITLE_LINES-tall caption block inside the safe area, never
    cropped, the content+captions group centered in that area."""
    w, h = canvas.width, canvas.height
    if canvas.layout == "fill":
        # Captions over the picture: bottom-anchored right above the UI strip,
        # heavier outline + soft shadow so they read on any image.
        margin_v = round(h * BOTTOM_UI) + round(h * 0.015)
        if src_w and src_h and src_h * w > h * src_w:
            # The source is itself a TALLER vertical canvas (a phone-canvas master cut down
            # to 9:16 for a reel): the crop takes the same strip off the top and the bottom,
            # so the picture slides down the screen. Its diagrams and its cat left the
            # caption band free at the PHONE position; the captions follow the picture
            # through the crop instead of landing on a diagram's label (camposanto-short-3,
            # 2026-11-08: «sobre el total,» over «LO QUE TE DEVUELVEN»).
            scaled_h = src_h * w / src_w
            band = (BOTTOM_UI + 0.015) * scaled_h - (scaled_h - h) / 2
            margin_v = max(round(band), round(h * CROPPED_BOTTOM_UI_MIN))
        style = {
            **canvas.style,
            "Alignment": "2",
            "MarginV": str(margin_v),
            "Outline": str(max(3, round(w * 0.005))),
            "Shadow": str(max(1, round(w * 0.002))),
            "BackColour": "&H80000000",
        }
        return replace(canvas, style=style, content_w=w, content_h=h, content_y=0)
    font = int(canvas.style["Fontsize"])
    gap = round(h * 0.02)
    caption_block = gap + SUBTITLE_LINES * round(font * 1.3)
    top = round(h * TOP_SAFE)
    max_h = round(h * (1 - TOP_SAFE - BOTTOM_UI)) - caption_block
    scale = min(w / src_w, max_h / src_h)
    box_w, box_h = _even(src_w * scale), _even(src_h * scale)
    content_y = _even(top + (max_h - box_h) / 2)
    style = {**canvas.style, "MarginV": str(content_y + box_h + gap)}
    return replace(
        canvas, style=style,
        content_w=box_w, content_h=box_h, content_y=content_y,
    )


_TIMESTAMP_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)


def _srt_time_to_ass(h: str, m: str, s: str, ms: str) -> str:
    """Convert SRT HH:MM:SS,ms to ASS H:MM:SS.cs (centiseconds, 2 digits)."""
    ms_int = int(ms.ljust(3, "0")[:3])
    cs = ms_int // 10
    return f"{int(h)}:{int(m):02d}:{int(s):02d}.{cs:02d}"


def _srt_to_ass(
    srt_text: str,
    canvas: Canvas = LANDSCAPE,
    *,
    hook: str | None = None,
    hook_seconds: float = DEFAULT_HOOK_SECONDS,
    cards: Sequence[Card] = (),
    cover: Cover | None = None,
) -> str:
    """Convert SRT text to an ASS string with explicit PlayRes + style."""
    fields_order = [
        "Fontname", "Fontsize",
        "PrimaryColour", "SecondaryColour", "OutlineColour", "BackColour",
        "Bold", "Italic", "Underline", "StrikeOut",
        "ScaleX", "ScaleY", "Spacing", "Angle",
        "BorderStyle", "Outline", "Shadow",
        "Alignment", "MarginL", "MarginR", "MarginV", "Encoding",
    ]
    style_line = "Style: Default," + ",".join(canvas.style[k] for k in fields_order)
    hook_fields = hook_style(canvas)
    hook_line = "Style: Hook," + ",".join(hook_fields[k] for k in fields_order)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {canvas.width}\n"
        f"PlayResY: {canvas.height}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n"
        + (f"; cover: {cover.image.name} 0-{cover.seconds:.3f}\n" if cover else "")
        + "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"{style_line}\n"
        f"{hook_line}\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )

    events: list[str] = []
    blocks = re.split(r"\r?\n\r?\n", srt_text.strip())
    for block in blocks:
        lines = [ln.rstrip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        ts_line_idx = 1 if lines[0].strip().isdigit() else 0
        m = _TIMESTAMP_RE.search(lines[ts_line_idx])
        if not m:
            continue
        start = _srt_time_to_ass(m.group(1), m.group(2), m.group(3), m.group(4))
        end = _srt_time_to_ass(m.group(5), m.group(6), m.group(7), m.group(8))
        body = _ass_text("\\N".join(lines[ts_line_idx + 1:]))
        events.append(
            f"Dialogue: 0,{start},{end},Default,,0,0,0,,{body}"
        )

    all_cards = ([Card(hook, 0.0, hook_seconds)] if hook else []) + list(cards)
    for card in all_cards:
        # Pop in (115% -> 100% over 150 ms), fade out over the last 250 ms.
        # \t and \fad take MILLISECONDS (karaoke \k would be centiseconds).
        tags = (
            f"{{\\pos({canvas.width // 2},{canvas.card_y})"
            "\\fad(0,250)\\fscx115\\fscy115\\t(0,150,\\fscx100\\fscy100)}"
        )
        events.append(
            f"Dialogue: 1,{_seconds_to_ass(card.start)},{_seconds_to_ass(card.start + card.seconds)},"
            f"Hook,,0,0,0,,{tags}{_ass_text(card.text)}"
        )

    return header + "\n".join(events) + "\n"


def _escape_for_filter(p: Path) -> str:
    """Single-backslash colon escape for ffmpeg subtitle filter paths."""
    posix = p.resolve().as_posix()
    return posix.replace(":", r"\:")


def _with_cover(video_args: list[str], canvas: Canvas, cover: Cover) -> list[str]:
    """Turn the -vf / -filter_complex of a render into a graph that lays the cover (input 1)
    over the finished picture for t < seconds. ``enable`` cuts on the exact frame; the main
    input keeps driving the duration, so the frame count is unchanged."""
    if video_args[0] == "-vf":
        base = f"[0:v]{video_args[1]}[base]"
    else:
        base = video_args[1].replace("[v]", "[base]")
    w, h = canvas.width, canvas.height
    graph = (
        f"{base};[1:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
        f"setsar=1,format=yuv420p[cover];"
        f"[base][cover]overlay=0:0:eof_action=pass:enable='lt(t,{cover.seconds:.3f})'[v]"
    )
    return ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?"]


def burn_subtitles(
    *,
    video_path: Path,
    subtitles_path: Path,
    output_path: Path,
    style: str | None = None,  # legacy, ignored — style lives in ASS_STYLE_FIELDS
    canvas: Canvas = LANDSCAPE,
    hook: str | None = None,
    hook_seconds: float = DEFAULT_HOOK_SECONDS,
    cards: Sequence[Card] = (),
    encode: Sequence[str] = (),
    cover: Cover | None = None,
) -> Path:
    """Burn the SRT outside the original content: in a black bar padded below
    it (landscape, default) or in the blurred band of a vertical phone canvas
    (``canvas=tiktok_canvas(...)``).
    """
    del style  # accepted for back-compat with old callers
    if not video_path.is_file():
        raise RuntimeError(f"video not found: {video_path}")
    if not subtitles_path.is_file():
        raise RuntimeError(f"subtitles not found: {subtitles_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Convert SRT to ASS with explicit PlayResY = CANVAS_H so MarginV is in
    # real pixels (not libass's default 288-script units).
    if canvas.vertical:
        src = probe_video(video_path)
        canvas = fit_content(canvas, src["width"], src["height"])

    srt_text = subtitles_path.read_text(encoding="utf-8", errors="replace")
    ass_text = _srt_to_ass(srt_text, canvas, hook=hook, hook_seconds=hook_seconds, cards=cards, cover=cover)

    # Write the ASS next to the output so re-runs are debuggable.
    ass_path = output_path.with_suffix(".ass")
    ass_path.write_text(ass_text, encoding="utf-8")

    ass_arg = _escape_for_filter(ass_path)

    if canvas.layout == "fill":
        w, h = canvas.width, canvas.height
        vf = (
            f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"setsar=1,ass='{ass_arg}'"
        )
        video_args = ["-vf", vf]
    elif canvas.layout == "band":
        w, h = canvas.width, canvas.height
        graph = (
            f"[0:v]scale={canvas.content_w}:{canvas.content_h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:({canvas.content_h}-ih)/2:color=0x{canvas.band_color},"
            f"setsar=1,ass='{ass_arg}'[v]"
        )
        video_args = ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?"]
    elif canvas.vertical:
        w, h = canvas.width, canvas.height
        # Background: the video itself, cover-scaled, blurred and darkened.
        # Foreground: the whole video at its fitted size (never cropped).
        graph = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},gblur=sigma=40,eq=brightness=-0.15[bgb];"
            f"[fg]scale={canvas.content_w}:{canvas.content_h}[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:{canvas.content_y},"
            f"setsar=1,ass='{ass_arg}'[v]"
        )
        video_args = ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?"]
    else:
        # Fit ANY input into the 1920x1080 content area first (letterbox if the
        # aspect differs) — `pad` can only ADD pixels, so an input wider/taller
        # than TARGET_W/TARGET_H (e.g. a 3360x2100 Retina screen capture) made
        # the bare pad fail with libx264 "Invalid argument" / no packets.
        # Scale-to-fit, then pad the SUBTITLE_BAR_HEIGHT bar below the content.
        vf = (
            f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=decrease,"
            f"pad={TARGET_W}:{TARGET_H}:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"pad=width={TARGET_W}:height={CANVAS_H}:x=0:y=0:color=black,"
            f"setsar=1,"
            f"ass='{ass_arg}'"
        )
        video_args = ["-vf", vf]

    cover_input: list[str] = []
    if cover is not None:
        if not cover.image.is_file():
            raise RuntimeError(f"cover not found: {cover.image}")
        video_args = _with_cover(video_args, canvas, cover)
        # The still runs past the cut (+1 s): a stream that ends exactly at ``seconds`` hits
        # EOF on its last frame's pts, and the frame before the cut showed the video.
        cover_input = ["-loop", "1", "-framerate", "30", "-t", f"{cover.seconds + 1:.3f}",
                       "-i", str(cover.image)]

    args = [
        ffmpeg_bin(),
        "-y",
        "-i", str(video_path),
        *cover_input,
        *video_args,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-crf", "23",
        *(encode or ("-c:a", "copy")),
        str(output_path),
    ]
    run(args)
    return output_path
