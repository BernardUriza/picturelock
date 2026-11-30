"""Build the ffmpeg filter_complex for smooth punch-in zooms over the concatenated
video. Pure functions only — no I/O, easy to unit-test.

## Why scale-then-crop (not crop-then-scale)

The obvious approach is to crop a smaller rectangle around the target center,
then scale it back up — that's "zoom in" mechanically. The problem: ffmpeg's
`crop` filter documents that ``w`` and ``h`` are
"evaluated only once during the filter configuration", while only ``x`` and
``y`` re-evaluate per frame. So a dynamic ``w``/``h`` expression locks to its
``t=0`` value (= wide, = no zoom), and the output stays wide for the whole
clip — the visible bug was MASTER and ZOOMED frames being bit-identical at
``t=5``.

The fix is to flip the order:

1. ``scale`` the whole frame UP by ``Z(t)`` per frame (``eval=frame`` forces
   the per-frame re-evaluation on the width/height expressions).
2. ``crop`` a FIXED ``W × H`` window at a dynamic offset that keeps the target
   point ``(cx, cy)`` of the ORIGINAL frame centered on the output. After
   scaling, the original ``(cx, cy)`` lives at ``(cx*Z, cy*Z)``; the crop
   offset that centers it is ``(cx*Z - W/2, cy*Z - H/2)``, clamped to the
   upscaled-frame bounds so we never crop outside.

This way the output dimensions stay constant (``W × H``) and only the offset
moves — which is exactly the per-frame operation ffmpeg supports.

Source for the constraint: ffmpeg 8.0 crop filter docs (the canonical
``ffmpeg-filters.html`` reference). Verified empirically against
``demo_90s.mp4`` 2026-05-29: crop-then-scale produced wide output, scale-then-
crop with ``eval=frame`` produced the punch-in.

## Easing

``smoothstep(p) = 3p^2 - 2p^3``. Organic, no TikTok snap. Lives at the edges
of each beat (``fade_in`` / ``fade_out`` seconds), so the hold is a hard
constant in the middle.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ZoomBeat:
    """A single punch-in segment.

    Attributes:
        t0: Beat start in seconds (input-coordinate time).
        t1: Beat end in seconds.
        zoom: Peak zoom factor reached during the hold (1.0 = no zoom).
        cx: Target center X in the input's coordinate space (pre-scale).
        cy: Target center Y in the input's coordinate space.
        fade_in: Seconds of smoothstep ease-in from wide to peak.
        fade_out: Seconds of smoothstep ease-out from peak back to wide.
        label: Optional human label. Surfaced in voiceover_script.md as a cue;
            NEVER burned onto the video (Bernard narrates).
    """

    t0: float
    t1: float
    zoom: float
    cx: float
    cy: float
    fade_in: float = 1.5
    fade_out: float = 1.5
    label: str | None = None

    @property
    def duration(self) -> float:
        return self.t1 - self.t0


def _smoothstep(p: str) -> str:
    """Return an ffmpeg expression that evaluates ``smoothstep(p) = 3p^2 - 2p^3``.

    ``p`` is itself a sub-expression (e.g. ``(t-t0)/fade_in``). Wrapping in
    parens keeps precedence stable when the result is multiplied by ``(peak -
    wide)`` upstream.
    """
    return f"({p}*{p}*(3-2*{p}))"


def _piecewise(default: str, segments: list[tuple[float, float, str]]) -> str:
    """Compose a nested ``if(between(t,t0,t1), value, fallback)`` expression.

    Reads each ``(t0, t1, value_expr)`` triple, nests them in reverse so the
    earliest-time segment ends up at the outermost ``if`` (and therefore wins
    when ranges abut at integer-second boundaries).

    Inside ffmpeg's single-quoted argument values, commas are literal — no
    escape needed. Outside single quotes the filter-arg parser splits on
    comma, but the whole expression here is consumed quoted upstream.
    """
    expr = str(default)
    for t0, t1, val in reversed(segments):
        expr = f"if(between(t,{t0},{t1}),{val},{expr})"
    return expr


def build_zoom_filter(
    beats: list[ZoomBeat],
    width: int,
    height: int,
) -> str:
    """Return the full filter_complex string for a list of beats.

    The chain is ``scale=W*Z(t):H*Z(t):eval=frame,crop=W:H:x_off(t):y_off(t)``.
    No drawtext: this filter is image-only, by design — the script-stage
    surfaces beat labels as voiceover cues instead.

    Args:
        beats: One ``ZoomBeat`` per punch-in. May be empty (caller decides
            whether to no-op upstream); the function returns a valid passthrough
            (``scale=W:H:eval=frame,crop=W:H:0:0``) so the filter graph is
            always well-formed.
        width: Input width in pixels (e.g. ``1920``).
        height: Input height in pixels (e.g. ``1080``).

    Returns:
        A filter_complex string suitable for ``-filter_complex`` or, from a
        file, ``-/filter_complex``. Lanczos scaling, ``eval=frame`` on scale.
    """
    if width <= 0 or height <= 0:
        raise ValueError(f"build_zoom_filter: width/height must be positive (got {width}x{height})")

    wide_z = 1.0
    wide_cx = width / 2.0
    wide_cy = height / 2.0

    z_seg: list[tuple[float, float, str]] = []
    cx_seg: list[tuple[float, float, str]] = []
    cy_seg: list[tuple[float, float, str]] = []

    for b in beats:
        if b.fade_in > 0:
            p = f"((t-{b.t0})/{b.fade_in})"
            s = _smoothstep(p)
            t_in0, t_in1 = b.t0, b.t0 + b.fade_in
            z_seg.append((t_in0, t_in1, f"({wide_z}+({b.zoom}-{wide_z})*{s})"))
            cx_seg.append((t_in0, t_in1, f"({wide_cx}+({b.cx}-{wide_cx})*{s})"))
            cy_seg.append((t_in0, t_in1, f"({wide_cy}+({b.cy}-{wide_cy})*{s})"))

        t_hold0, t_hold1 = b.t0 + b.fade_in, b.t1 - b.fade_out
        if t_hold1 > t_hold0:
            z_seg.append((t_hold0, t_hold1, f"{b.zoom}"))
            cx_seg.append((t_hold0, t_hold1, f"{b.cx}"))
            cy_seg.append((t_hold0, t_hold1, f"{b.cy}"))

        if b.fade_out > 0:
            p = f"((t-{b.t1 - b.fade_out})/{b.fade_out})"
            s = _smoothstep(p)
            t_out0, t_out1 = b.t1 - b.fade_out, b.t1
            z_seg.append((t_out0, t_out1, f"({b.zoom}+({wide_z}-{b.zoom})*{s})"))
            cx_seg.append((t_out0, t_out1, f"({b.cx}+({wide_cx}-{b.cx})*{s})"))
            cy_seg.append((t_out0, t_out1, f"({b.cy}+({wide_cy}-{b.cy})*{s})"))

    z_e = _piecewise(str(wide_z), z_seg)
    cx_e = _piecewise(str(wide_cx), cx_seg)
    cy_e = _piecewise(str(wide_cy), cy_seg)

    sw = f"({width}*({z_e}))"
    sh = f"({height}*({z_e}))"
    x_off = f"max(0,min({sw}-{width},({cx_e})*({z_e})-{width}/2))"
    y_off = f"max(0,min({sh}-{height},({cy_e})*({z_e})-{height}/2))"

    return (
        f"scale=w='{sw}':h='{sh}':eval=frame:flags=lanczos,"
        f"crop={width}:{height}:x='{x_off}':y='{y_off}'"
    )


def zoom_encode_args(
    ffmpeg: str, src: Path, filter_script: Path, out: Path
) -> list[str]:
    """ffmpeg argv to render a zoom from a filter-graph file.

    The graph is read with ``-/filter_complex <file>`` (ffmpeg >= 7: a leading
    ``/`` loads any option's value from a file). ``-filter_complex_script`` was
    deprecated in 7 and removed in ffmpeg 9, where it fails with "Unrecognized
    option".

    The single source of truth for the encode settings — both the in-pipeline
    :class:`~picturelock.stages.zoom.ZoomStage` and the standalone ``zoom`` CLI
    call this, so the codec/preset/crf can never drift between the two paths.
    Image-only (``-an``): the voiceover is mixed in a later stage.
    """
    return [
        ffmpeg,
        "-y",
        "-i", str(src),
        "-/filter_complex", str(filter_script),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-an",
        str(out),
    ]
