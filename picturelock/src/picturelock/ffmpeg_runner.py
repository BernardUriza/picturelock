from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Sequence


_FFMPEG_CACHE: dict[str, str] = {}


def _find_binary(name: str) -> str:
    if name in _FFMPEG_CACHE:
        return _FFMPEG_CACHE[name]

    on_path = shutil.which(name)
    if on_path:
        _FFMPEG_CACHE[name] = on_path
        return on_path

    winget_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget_root.exists():
        candidates = list(winget_root.glob(f"Gyan.FFmpeg_*/ffmpeg-*-full_build/bin/{name}.exe"))
        if candidates:
            resolved = str(candidates[0].resolve())
            _FFMPEG_CACHE[name] = resolved
            return resolved

    raise RuntimeError(
        f"{name} not found on PATH or in WinGet packages. "
        f"Install with: winget install Gyan.FFmpeg"
    )


def ffmpeg_bin() -> str:
    return _find_binary("ffmpeg")


def ffprobe_bin() -> str:
    return _find_binary("ffprobe")


def run(args: Sequence[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        list(args),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and result.returncode != 0:
        cmd = " ".join(args[:3]) + " ..."
        raise RuntimeError(
            f"command failed (exit {result.returncode}): {cmd}\n"
            f"stderr tail:\n{result.stderr[-1500:]}"
        )
    return result


def probe_duration(path: Path) -> float:
    args = [
        ffprobe_bin(),
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(path),
    ]
    result = run(args)
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def probe_video(path: Path) -> dict:
    """Return {width, height, fps, codec, pix_fmt} for the primary video stream.

    Used by concat / assemble to detect resolution mismatch and normalize.
    """
    args = [
        ffprobe_bin(),
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,codec_name,pix_fmt",
        "-of", "json",
        str(path),
    ]
    result = run(args)
    data = json.loads(result.stdout)
    stream = data["streams"][0]
    fps_num, fps_den = (int(x) for x in stream.get("r_frame_rate", "30/1").split("/"))
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "fps": fps_num / fps_den if fps_den else 30.0,
        "codec": stream.get("codec_name", "h264"),
        "pix_fmt": stream.get("pix_fmt", "yuv420p"),
    }


def streams_uniform(paths: Sequence[Path]) -> bool:
    """True if every input has the same width, height, fps, and pix_fmt."""
    if len(paths) <= 1:
        return True
    first = probe_video(paths[0])
    key = (first["width"], first["height"], round(first["fps"], 2), first["pix_fmt"])
    for p in paths[1:]:
        info = probe_video(p)
        if (info["width"], info["height"], round(info["fps"], 2), info["pix_fmt"]) != key:
            return False
    return True


_DIGESTS: dict[tuple[str, int, int, int], str] = {}


def file_digest(path: Path) -> str:
    """SHA-256 of the file's bytes, memoised within the process per (path, size, mtime, ctime):
    ctime changes on every write and, unlike mtime, cannot be set back."""
    stat = path.stat()
    key = (str(path.resolve()), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    if key not in _DIGESTS:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        _DIGESTS[key] = h.hexdigest()
    return _DIGESTS[key]


def hash_inputs(inputs: Sequence[Path], extra: str = "") -> str:
    """Cache key of a stage: each input's name + CONTENT, plus ``extra`` (the args).

    Content, not mtime: a clip re-rendered byte-identical, or merely touched, used to
    invalidate the concat and everything after it; a clip changed within the same second
    at the same size used to be served stale. Changing this from the old (name, size,
    mtime) key invalidates every existing sentinel once."""
    hasher = hashlib.sha256()
    for p in inputs:
        if p.exists():
            hasher.update(p.name.encode("utf-8"))
            hasher.update(str(p.stat().st_size).encode("utf-8"))
            hasher.update(file_digest(p).encode("utf-8"))
    hasher.update(extra.encode("utf-8"))
    return hasher.hexdigest()[:16]


def is_cached(args: Sequence[str], *, inputs: Sequence[Path], output: Path, cache_dir: Path,
              cache_key: str) -> bool:
    """Would ``cached_run`` with these arguments skip? Lets a stage skip the work that only
    feeds ffmpeg (e.g. rendering frames) when ffmpeg itself would not run."""
    sentinel = cache_dir / f"{cache_key}.hash"
    return (output.exists() and sentinel.exists()
            and sentinel.read_text(encoding="utf-8").strip() == hash_inputs(inputs, extra=" ".join(args)))


def cached_run(
    args: Sequence[str],
    *,
    inputs: Sequence[Path],
    output: Path,
    cache_dir: Path,
    cache_key: str,
) -> bool:
    """Run ffmpeg only if output is missing or inputs changed.

    Returns True if the command was executed, False if cache was hit.
    """
    if is_cached(args, inputs=inputs, output=output, cache_dir=cache_dir, cache_key=cache_key):
        return False
    cache_dir.mkdir(parents=True, exist_ok=True)
    sentinel = cache_dir / f"{cache_key}.hash"
    new_hash = hash_inputs(inputs, extra=" ".join(args))
    output.parent.mkdir(parents=True, exist_ok=True)
    # The sentinel goes BEFORE the run and the partial output after a failure: a good render,
    # its output deleted, then a re-run killed mid-write (ENOSPC, vidrios 2026-10-26) left a
    # truncated file beside a still-matching sentinel, and the next run served it as cached.
    sentinel.unlink(missing_ok=True)
    try:
        run(args)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    sentinel.write_text(new_hash, encoding="utf-8")
    return True
