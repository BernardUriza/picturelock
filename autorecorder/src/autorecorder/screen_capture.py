"""ffmpeg screen capture — cross-platform.

Why a subprocess and not a native capture API: ffmpeg is already a hard
dependency of picturelock — reaching for pyobjc / a Windows capture lib just
to avoid one subprocess is a layering tax with no win. ffmpeg also handles
the H.264 encode + container muxing in one shot, which is what the downstream
pipeline expects.

The input device is the only platform-specific part; the control flow
(Popen → warmup → 'q'-to-stdin graceful stop) is identical everywhere:

  - macOS   → avfoundation (`{display_index}:none`)
  - Windows → gdigrab (`desktop` — the whole virtual desktop)
  - Linux   → x11grab (`$DISPLAY`, default `:0.0`)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from os import environ
from pathlib import Path
from typing import Iterator


class ScreenCaptureError(RuntimeError):
    """ffmpeg refused to start, refused to stop, or returned non-zero."""


class UnsupportedPlatformError(ScreenCaptureError):
    """No capture backend wired for this OS."""


def _install_hint() -> str:
    """Platform-appropriate 'how to get ffmpeg' line for error messages."""
    if sys.platform == "darwin":
        return "Install with `brew install ffmpeg`."
    if sys.platform == "win32":
        return "Install with `winget install Gyan.FFmpeg` (or `choco install ffmpeg`)."
    return "Install with your package manager, e.g. `apt install ffmpeg`."


def ensure_ffmpeg() -> None:
    """Fail fast at the top of a CLI command if ffmpeg isn't on PATH.

    picturelock relies on ffmpeg downstream; if it's missing the user is
    going to hit the wall there anyway. Better to surface it before we
    spend 60 seconds driving a browser whose output can't be encoded.
    """
    if shutil.which("ffmpeg") is None:
        raise ScreenCaptureError(f"ffmpeg not found on PATH. {_install_hint()}")


def list_capture_devices() -> str:
    """Return a human-readable listing of what `--display-index` can target.

    Only avfoundation (macOS) and dshow (Windows) expose enumerable devices;
    gdigrab/x11grab capture a screen region by name, so there's nothing to
    list. We don't parse the output — the format shifts between ffmpeg
    versions and the value is for human eyes.
    """
    ensure_ffmpeg()
    if sys.platform == "darwin":
        # `-list_devices true` makes ffmpeg dump devices then exit non-zero
        # (no input file). We capture stderr and ignore the return code.
        result = subprocess.run(
            ["ffmpeg", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.stderr
    if sys.platform == "win32":
        # gdigrab captures the whole desktop, no index needed. dshow's device
        # dump is still useful context (e.g. screen-capture-recorder filters).
        result = subprocess.run(
            ["ffmpeg", "-f", "dshow", "-list_devices", "true", "-i", "dummy"],
            capture_output=True,
            text=True,
            check=False,
        )
        return (
            "Windows uses gdigrab to capture the full desktop — --display-index "
            "is ignored (macOS-only).\n\ndshow devices:\n" + result.stderr
        )
    return (
        "Linux uses x11grab on $DISPLAY (default :0.0) — --display-index is "
        "ignored (macOS-only). Set DISPLAY to capture a different screen."
    )


# Back-compat alias: earlier code/imports referenced the mac-specific name.
list_avfoundation_devices = list_capture_devices


def _capture_input_args(display_index: int, framerate: int) -> list[str]:
    """Build the platform-specific ffmpeg INPUT args (everything up to, but
    not including, the encoder flags).

    The encoder/output tail is shared (see `screen_recorder`); only the input
    device differs per OS. Cursor is drawn in all three (the 'tutorial' feel):
    avfoundation `-capture_cursor`, gdigrab/x11grab `-draw_mouse` (default on,
    set explicitly for clarity).
    """
    if sys.platform == "darwin":
        return [
            "-f", "avfoundation",
            "-framerate", str(framerate),
            "-capture_cursor", "1",
            "-i", f"{display_index}:none",  # video:audio — none = no mic
        ]
    if sys.platform == "win32":
        return [
            "-f", "gdigrab",
            "-framerate", str(framerate),
            "-draw_mouse", "1",
            "-i", "desktop",  # whole virtual desktop; display_index N/A here
        ]
    if sys.platform.startswith("linux"):
        return [
            "-f", "x11grab",
            "-framerate", str(framerate),
            "-draw_mouse", "1",
            "-i", environ.get("DISPLAY", ":0.0"),
        ]
    raise UnsupportedPlatformError(
        f"no screen-capture backend for platform {sys.platform!r}. "
        f"Supported: macOS (avfoundation), Windows (gdigrab), Linux (x11grab)."
    )


def _warmup_failure_hint() -> str:
    """Most-likely cause of ffmpeg dying during warmup, per platform."""
    if sys.platform == "darwin":
        return (
            "Most likely cause: macOS Screen Recording permission denied "
            "(System Settings → Privacy & Security → Screen Recording), or a "
            "wrong --display-index. Run `autorecorder list-devices`."
        )
    if sys.platform == "win32":
        return (
            "Most likely cause: ffmpeg lacks gdigrab support, or the session "
            "has no desktop to capture (e.g. running headless / over an SSH "
            "session). Run `autorecorder list-devices` to verify ffmpeg."
        )
    return (
        "Most likely cause: $DISPLAY is unset or points at a screen ffmpeg "
        "can't open. Run `autorecorder list-devices`."
    )


@contextmanager
def screen_recorder(
    output_path: Path,
    display_index: int = 1,
    framerate: int = 30,
    warmup_seconds: float = 1.2,
) -> Iterator[None]:
    """Spawn ffmpeg recording the screen to output_path.

    The context yields once ffmpeg is warmed up (so the first frame the user
    sees in the recording is whatever's on screen when the inner block starts,
    not an unrelated desktop snapshot). On exit, sends 'q' to stdin — ffmpeg's
    canonical graceful-stop signal — which finalizes the moov atom on the .mov
    so the file isn't corrupt.

    `display_index` is the macOS AVFoundation video index (1 = "Capture
    screen 0" on most Macs; the FaceTime camera is 0 — run `autorecorder
    list-devices` to confirm). It is ignored on Windows/Linux, which capture
    the whole desktop. First run on a new Mac triggers the OS Screen Recording
    permission prompt — grant it once and ffmpeg never asks again.
    """
    ensure_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg",
        "-y",                       # overwrite — clip is idempotent at CLI level
        *_capture_input_args(display_index, framerate),
        "-c:v", "libx264",
        "-preset", "ultrafast",     # encode speed > file size; we re-encode in picturelock
        "-pix_fmt", "yuv420p",      # broadcast-safe pixel format (QuickTime, browser)
        str(output_path),
    ]
    # stderr goes to a temp FILE, never a PIPE: a long capture would fill an
    # unread pipe buffer and deadlock ffmpeg. A file never blocks, and lets us
    # surface ffmpeg's REAL error on a warmup failure instead of guessing.
    stderr_log = tempfile.NamedTemporaryFile(
        mode="w+", suffix=".ffmpeg-stderr.log", delete=False
    )
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=stderr_log,
    )

    def _read_stderr_tail(limit: int = 2000) -> str:
        stderr_log.flush()
        try:
            text = Path(stderr_log.name).read_text(errors="replace").strip()
        except OSError:
            return ""
        return text[-limit:]

    def _cleanup_stderr_log() -> None:
        try:
            stderr_log.close()
        except OSError:
            pass
        Path(stderr_log.name).unlink(missing_ok=True)

    # Warmup: ffmpeg takes ~0.5-1s to open the capture device and start
    # writing frames. Yielding immediately would mean the first seconds of
    # the recording are blank or sampled before the browser is fully painted.
    time.sleep(warmup_seconds)

    if proc.poll() is not None:
        ffmpeg_stderr = _read_stderr_tail()
        _cleanup_stderr_log()
        detail = f"\nffmpeg stderr:\n{ffmpeg_stderr}" if ffmpeg_stderr else ""
        raise ScreenCaptureError(
            f"ffmpeg exited during warmup with code {proc.returncode}. "
            f"{_warmup_failure_hint()}{detail}"
        )

    try:
        yield
    finally:
        # Graceful stop: 'q' is the ffmpeg keyboard shortcut for "quit".
        # Sending SIGTERM works too but can leave the moov atom missing
        # on the container, producing an unplayable file.
        try:
            if proc.stdin is not None:
                proc.stdin.write(b"q")
                proc.stdin.flush()
                proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        _cleanup_stderr_log()
