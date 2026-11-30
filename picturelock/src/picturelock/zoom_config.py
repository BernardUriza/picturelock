"""Load and validate ``zoom_beats.yaml``.

The YAML schema is the user-facing surface of the zoom feature. Validation
errors here travel back to the CLI as Rich-formatted, actionable messages —
NOT stack traces — because picturelock is published OSS and the people writing
``zoom_beats.yaml`` are not necessarily Python developers.

Schema (version 1):

.. code-block:: yaml

    version: 1
    input_width: 1920    # optional, defaults to ffprobe of the input
    input_height: 1080
    beats:
      - t0: 0            # required: beat start (sec)
        t1: 10           # required: beat end (sec)
        zoom: 1.20       # required: peak zoom factor (1.0 = no zoom)
        cx: 1100         # required: target center X in input coords
        cy: 350          # required: target center Y in input coords
        fade_in: 2.0     # optional: ease-in seconds, default 1.5
        fade_out: 2.0    # optional: ease-out seconds, default 1.5
        label: "..."     # optional: surfaced in voiceover_script.md as a cue

Hard limits (encoded in the validator):

- ``zoom`` ∈ [1.0, 3.0] — anything beyond 3.0 pixelates at 1080p and the cure
  is to re-record a tighter source clip, not to push the zoom higher.
- ``fade_in + fade_out ≤ t1 - t0`` — otherwise the hold collapses to a
  negative duration and the easing curves overlap, which looks like a swerve.
- ``0 ≤ cx ≤ input_width`` / ``0 ≤ cy ≤ input_height`` — the target has to be
  inside the frame; clamping silently would just centre the zoom near the
  closest edge, which is the wrong default.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from picturelock.zoom_filter import ZoomBeat


class ZoomConfigError(ValueError):
    """Raised for any ``zoom_beats.yaml`` schema or value violation.

    Callers should catch this and print ``str(err)`` to the user — the message
    is written to be human-readable and actionable. Never let it bubble as a
    stack trace.
    """


@dataclass(frozen=True)
class ZoomConfig:
    """Parsed and validated ``zoom_beats.yaml``.

    ``input_width`` / ``input_height`` may be ``None`` if the YAML omits them;
    the ZoomStage will fill those from ``ffprobe`` of the actual input file.
    """

    beats: list[ZoomBeat]
    input_width: int | None = None
    input_height: int | None = None


_MAX_ZOOM = 3.0
_MIN_ZOOM = 1.0


def _require(condition: bool, msg: str) -> None:
    if not condition:
        raise ZoomConfigError(msg)


def _coerce_float(value: object, *, field: str, beat_index: int) -> float:
    if isinstance(value, bool):
        raise ZoomConfigError(
            f"beat #{beat_index + 1} `{field}`: expected a number, got bool"
        )
    if not isinstance(value, (int, float)):
        raise ZoomConfigError(
            f"beat #{beat_index + 1} `{field}`: expected a number, got "
            f"{type(value).__name__} ({value!r})"
        )
    return float(value)


def _validate_beat(
    raw: object,
    *,
    index: int,
    input_width: int | None,
    input_height: int | None,
) -> ZoomBeat:
    if not isinstance(raw, dict):
        raise ZoomConfigError(
            f"beat #{index + 1}: expected a mapping with keys "
            f"t0/t1/zoom/cx/cy, got {type(raw).__name__}"
        )

    required = ("t0", "t1", "zoom", "cx", "cy")
    missing = [k for k in required if k not in raw]
    if missing:
        raise ZoomConfigError(
            f"beat #{index + 1}: missing required key(s): {', '.join(missing)}"
        )

    t0 = _coerce_float(raw["t0"], field="t0", beat_index=index)
    t1 = _coerce_float(raw["t1"], field="t1", beat_index=index)
    zoom = _coerce_float(raw["zoom"], field="zoom", beat_index=index)
    cx = _coerce_float(raw["cx"], field="cx", beat_index=index)
    cy = _coerce_float(raw["cy"], field="cy", beat_index=index)
    fade_in = _coerce_float(raw.get("fade_in", 1.5), field="fade_in", beat_index=index)
    fade_out = _coerce_float(raw.get("fade_out", 1.5), field="fade_out", beat_index=index)
    label_raw = raw.get("label")
    label = str(label_raw) if label_raw is not None else None

    _require(t0 >= 0, f"beat #{index + 1}: t0 must be >= 0 (got {t0})")
    _require(
        t1 > t0,
        f"beat #{index + 1}: t1 must be > t0 (got t0={t0}, t1={t1})",
    )
    _require(
        _MIN_ZOOM <= zoom <= _MAX_ZOOM,
        f"beat #{index + 1}: zoom must be in [{_MIN_ZOOM}, {_MAX_ZOOM}] "
        f"(got {zoom}). Heavier zooms pixelate — consider re-recording a "
        f"tighter source clip.",
    )
    _require(
        fade_in >= 0 and fade_out >= 0,
        f"beat #{index + 1}: fade_in and fade_out must be >= 0",
    )
    _require(
        fade_in + fade_out <= t1 - t0,
        f"beat #{index + 1}: fade_in + fade_out ({fade_in + fade_out:.2f}s) "
        f"exceeds beat duration ({t1 - t0:.2f}s) — the ease curves would "
        f"overlap. Shorten the fades or extend the beat.",
    )
    if input_width is not None:
        _require(
            0 <= cx <= input_width,
            f"beat #{index + 1}: cx={cx} is outside input width "
            f"[0, {input_width}]",
        )
    if input_height is not None:
        _require(
            0 <= cy <= input_height,
            f"beat #{index + 1}: cy={cy} is outside input height "
            f"[0, {input_height}]",
        )

    return ZoomBeat(
        t0=t0,
        t1=t1,
        zoom=zoom,
        cx=cx,
        cy=cy,
        fade_in=fade_in,
        fade_out=fade_out,
        label=label,
    )


def validate_targets_in_frame(
    beats: list[ZoomBeat], width: int, height: int
) -> None:
    """Re-check every beat's ``(cx, cy)`` against an actual frame size.

    Used after the real dimensions are known from ``ffprobe`` — the YAML may
    have omitted ``input_width``/``input_height``, in which case
    :func:`load_zoom_config` could not bound-check the targets at load time.
    Raises :class:`ZoomConfigError` (axis-specific message) on the first miss;
    callers wrap it into their own error surface (RuntimeError / CLI exit).
    """
    for i, beat in enumerate(beats):
        if not (0 <= beat.cx <= width):
            raise ZoomConfigError(
                f"beat #{i + 1}: cx={beat.cx} is outside input width [0, {width}]"
            )
        if not (0 <= beat.cy <= height):
            raise ZoomConfigError(
                f"beat #{i + 1}: cy={beat.cy} is outside input height [0, {height}]"
            )


def load_zoom_config(path: Path) -> ZoomConfig:
    """Read and validate a ``zoom_beats.yaml`` file.

    Raises:
        ZoomConfigError: For any schema or value violation. The message is
            user-facing and actionable; print it as-is.
        FileNotFoundError: If ``path`` does not exist. Callers that want a
            no-op (e.g. ``ZoomStage.run`` when the YAML is missing) should
            check ``path.exists()`` first instead of catching this.
    """
    try:
        import yaml  # noqa: PLC0415 — optional dep, lazy-imported
    except ImportError as exc:  # pragma: no cover — caught at install time
        raise ZoomConfigError(
            "pyyaml is required to read zoom_beats.yaml. "
            "Install with: pip install pyyaml"
        ) from exc

    if not path.exists():
        raise FileNotFoundError(path)

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ZoomConfigError(
            f"{path.name}: YAML parse error — {exc}"
        ) from exc

    if raw is None:
        raise ZoomConfigError(f"{path.name}: file is empty")
    if not isinstance(raw, dict):
        raise ZoomConfigError(
            f"{path.name}: top level must be a mapping, got {type(raw).__name__}"
        )

    version = raw.get("version")
    _require(
        version == 1,
        f"{path.name}: only `version: 1` is supported (got {version!r}). "
        f"This file may have been written for a newer picturelock release.",
    )

    iw_raw = raw.get("input_width")
    ih_raw = raw.get("input_height")
    iw = int(iw_raw) if iw_raw is not None else None
    ih = int(ih_raw) if ih_raw is not None else None
    if iw is not None:
        _require(iw > 0, f"{path.name}: input_width must be positive")
    if ih is not None:
        _require(ih > 0, f"{path.name}: input_height must be positive")

    beats_raw = raw.get("beats")
    if not isinstance(beats_raw, list) or len(beats_raw) == 0:
        raise ZoomConfigError(f"{path.name}: `beats:` must be a non-empty list")

    beats: list[ZoomBeat] = []
    for i, raw_beat in enumerate(beats_raw):
        beats.append(
            _validate_beat(raw_beat, index=i, input_width=iw, input_height=ih)
        )

    for i in range(len(beats) - 1):
        if beats[i + 1].t0 < beats[i].t1:
            raise ZoomConfigError(
                f"{path.name}: beats #{i + 1} and #{i + 2} overlap "
                f"(beat #{i + 1} ends at {beats[i].t1}, "
                f"beat #{i + 2} starts at {beats[i + 1].t0}). "
                f"Beats must be in time order with no overlap."
            )

    return ZoomConfig(beats=beats, input_width=iw, input_height=ih)
