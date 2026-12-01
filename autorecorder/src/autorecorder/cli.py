"""CLI entry point for autorecorder.

Subcommands:

  autorecorder list-devices     # ffmpeg capture-device dump (avfoundation/gdigrab/x11grab)
  autorecorder list-clips       # show discovered clips + which already have output
  autorecorder run --clip example_clip
  autorecorder run --all
  autorecorder run --clip example_clip --display-index 2 --slow-mo 600

Clips are DISCOVERED, not registered: any module in `autorecorder/clips/`
that exposes `INITIAL_URL` + `run(page)` is a clip (files starting with `_`
are helpers, skipped). Drop your own `clips/<name>.py` and it shows up — the
tool knows nothing about any specific product. See `clips/example_clip.py`.

Idempotency: by default `run` SKIPS clips whose output .mov already
exists. Pass `--force` to overwrite. Same discipline as picturelock —
re-running the command is the recover path, not a danger.
"""

from __future__ import annotations

import importlib
import json
import pkgutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from . import clips as clips_pkg
from .clips._base import EVENTS as clip_events
from .playwright_runner import browser_session
from .screen_capture import (
    ScreenCaptureError,
    ensure_ffmpeg,
    list_capture_devices,
    screen_recorder,
)

app = typer.Typer(
    help="Drive any live product through demo clips with Playwright while ffmpeg records the screen.",
    no_args_is_help=True,
)
console = Console()

# Output lives a sibling of `src/` — gitignored, hands off to picturelock.
OUTPUT_DIR = Path(__file__).resolve().parent.parent.parent / "output"


def discover_clips() -> tuple[str, ...]:
    """Module names in `clips/` that are real clips (expose INITIAL_URL + run).

    Helper modules (name starts with `_`) are skipped. Sorted so `--all` and
    `list-clips` have a stable, predictable order.
    """
    found: list[str] = []
    for mod_info in pkgutil.iter_modules(clips_pkg.__path__):
        if mod_info.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{clips_pkg.__name__}.{mod_info.name}")
        if hasattr(mod, "INITIAL_URL") and hasattr(mod, "run"):
            found.append(mod_info.name)
    return tuple(sorted(found))


def _load_clip(clip_name: str):
    """Import the per-clip module by name and return (INITIAL_URL, run, WAIT_UNTIL).

    ``WAIT_UNTIL`` is optional on a clip (default ``"networkidle"``): a page that
    never goes quiet — a game loop streaming audio, a dev server's HMR socket —
    declares ``WAIT_UNTIL = "load"`` and does its own settling inside ``run``.
    ``SCALE`` (default 1.0, page capture only) zooms the whole page: 1.5 lays the
    page out and records it at 1280x720, and the transcode enlarges it to 1920x1080,
    so small UI text is readable.
    """
    if clip_name not in discover_clips():
        raise typer.BadParameter(
            f"unknown clip: {clip_name!r}. Run `autorecorder list-clips` to see options."
        )
    mod = importlib.import_module(f"{clips_pkg.__name__}.{clip_name}")
    return mod.INITIAL_URL, mod.run, getattr(mod, "WAIT_UNTIL", "networkidle"), float(getattr(mod, "SCALE", 1.0))


@app.command("list-devices")
def cmd_list_devices() -> None:
    """Dump ffmpeg's capture-device listing for this OS.

    On macOS (avfoundation) look for "Capture screen 0" — its index is what
    you pass to `--display-index` (screen 0 is index 1 on a stock MacBook; the
    FaceTime camera occupies index 0). On Windows (gdigrab) and Linux (x11grab)
    the whole desktop is captured, so `--display-index` is ignored.
    """
    try:
        ensure_ffmpeg()
    except ScreenCaptureError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1)
    console.print(list_capture_devices())


@app.command("list-clips")
def cmd_list_clips() -> None:
    """Table of discovered clips + which already have a recorded .mov on disk."""
    clips = discover_clips()
    table = Table(title="autorecorder clips")
    table.add_column("Clip")
    table.add_column("Status")
    table.add_column("Output")
    if not clips:
        console.print(
            "[yellow]No clips found.[/yellow] Add a module to "
            "`autorecorder/clips/` exposing INITIAL_URL + run(page) "
            "(see clips/example_clip.py)."
        )
        return
    for c in clips:
        out = OUTPUT_DIR / f"{c}.mov"
        status = "[green]ready[/green]" if out.exists() else "[yellow]pending[/yellow]"
        table.add_row(c, status, str(out))
    console.print(table)


@app.command("run")
def cmd_run(
    clip: Annotated[
        str | None,
        typer.Option("--clip", help="Single clip to record (see list-clips)."),
    ] = None,
    all_clips: Annotated[
        bool,
        typer.Option("--all", help="Record every discovered clip (skips existing)."),
    ] = False,
    display_index: Annotated[
        int,
        typer.Option(
            "--display-index",
            help="macOS AVFoundation video index (usually 1). Ignored on Windows/Linux.",
        ),
    ] = 1,
    slow_mo: Annotated[
        int,
        typer.Option(
            "--slow-mo",
            help="ms between Playwright actions. 400 = confident-human pace.",
        ),
    ] = 400,
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite existing .mov files."),
    ] = False,
    capture: Annotated[
        str,
        typer.Option(
            "--capture",
            help="'screen' (default): headed browser, ffmpeg records the display — "
            "step away from the Mac. 'page': headless on the GPU, Playwright records "
            "only the tab — keep working, nothing on the desktop reaches the clip.",
        ),
    ] = "screen",
    keep_alive: Annotated[
        bool,
        typer.Option(
            "--keep-alive",
            help="After recording stops, KEEP the browser open so you can "
            "watch the turn finish. Stops ffmpeg but does NOT kill the page / "
            "in-flight turn. Idles up to 15 min; close the window or Ctrl-C to quit.",
        ),
    ] = False,
) -> None:
    """Drive the browser through one (or all) clips while ffmpeg records.

    The flow per clip:
      1. Resolve the per-clip module → get INITIAL_URL + run().
      2. Spawn ffmpeg recording the screen (warms up ~1s).
      3. Launch headed Chromium, navigate to INITIAL_URL.
      4. Execute run(page) — the clip choreography.
      5. Tear down browser, then send 'q' to ffmpeg to finalize the .mov.
    """
    if clip is None and not all_clips:
        raise typer.BadParameter("Pass either --clip <name> or --all.")
    if clip is not None and all_clips:
        raise typer.BadParameter("Use either --clip or --all, not both.")
    if capture not in ("screen", "page"):
        raise typer.BadParameter("--capture must be 'screen' or 'page'.")

    if all_clips:
        targets: list[str] = list(discover_clips())
        if not targets:
            console.print(
                "[yellow]No clips to record.[/yellow] Add a module to "
                "`autorecorder/clips/` (see clips/example_clip.py)."
            )
            raise typer.Exit(code=0)
    else:
        assert clip is not None
        targets = [clip]

    for clip_name in targets:
        out_path = OUTPUT_DIR / f"{clip_name}.mov"
        if out_path.exists() and not force:
            console.print(f"[dim]skip (exists):[/dim] {out_path.name}")
            continue
        if out_path.exists() and force:
            out_path.unlink()
            console.print(f"[yellow]overwriting:[/yellow] {out_path.name}")

        initial_url, run_fn, wait_until, scale = _load_clip(clip_name)
        console.print(f"[bold]recording[/bold] [cyan]{clip_name}[/cyan] → {out_path}")
        console.print(f"  initial url: {initial_url}")

        try:
            if capture == "page":
                _record_page(initial_url, run_fn, wait_until, out_path, slow_mo, scale)
                console.print(f"[green]✓ saved[/green] {out_path}")
                continue
            # Load-before-record: open the browser and navigate to the
            # initial URL OUTSIDE the recorder context, so the browser
            # startup flash and the page's first paint / asset load never
            # land in the .mov. Recording starts on a fully-painted page;
            # it captures only the clip's choreography.
            with browser_session(slow_mo_ms=slow_mo) as page:
                page.goto(initial_url, wait_until=wait_until)
                page.wait_for_timeout(1_200)  # let fonts + animations settle
                with screen_recorder(out_path, display_index=display_index):
                    run_fn(page)
                # ffmpeg has stopped here (.mov finalized). With --keep-alive we
                # do NOT fall through to browser_session's teardown yet: the page
                # — and any in-flight async work — stays alive so you can watch
                # the rest of a long turn play out instead of it vanishing the
                # instant recording ends. Stopping the RECORDING must not kill
                # the PROCESS.
                if keep_alive:
                    console.print(
                        "[yellow]recording stopped — browser stays open.[/yellow] "
                        "Watch the turn finish; idling up to 15 min "
                        "(close the window or Ctrl-C to quit)."
                    )
                    try:
                        page.wait_for_timeout(900_000)  # 15 min; you close it
                    except KeyboardInterrupt:
                        console.print("  closing on Ctrl-C.")
                    except Exception:
                        # Closing the Chromium window yourself raises a
                        # TargetClosed-style error from Playwright — that's the
                        # expected "I'm done watching" signal, not a failure.
                        console.print("  window closed — done.")
        except ScreenCaptureError as exc:
            console.print(f"[red]capture failed:[/red] {exc}")
            raise typer.Exit(code=1)
        except Exception as exc:
            # Don't leak a half-written .mov. Either ffmpeg already wrote
            # the moov atom (clean stop in the context manager) or we
            # delete the partial file.
            console.print(f"[red]clip failed:[/red] {exc}")
            if out_path.exists() and out_path.stat().st_size < 100_000:
                out_path.unlink(missing_ok=True)
                console.print(f"  removed empty output: {out_path.name}")
            raise typer.Exit(code=2)

        console.print(f"[green]✓ saved[/green] {out_path}")


def _record_page(initial_url: str, run_fn, wait_until: str, out_path: Path, slow_mo: int, scale: float = 1.0) -> None:
    """Page capture: Playwright records the tab to webm while the clip runs, then
    ffmpeg trims the page-load head off and writes the same H.264 .mov the screen
    path produces — picturelock never knows which mode shot the clip."""
    with tempfile.TemporaryDirectory(prefix="autorecorder-page-") as tmp:
        with browser_session(slow_mo_ms=slow_mo, capture="page", video_dir=tmp, scale=scale) as page:
            t_open = time.monotonic()
            page.goto(initial_url, wait_until=wait_until)
            page.wait_for_timeout(1_200)
            head = time.monotonic() - t_open
            first_frame = time.monotonic()
            clip_events.clear()
            run_fn(page)
            events = [{"t": round(at - first_frame, 3), "kind": kind} for at, kind in clip_events]
            webm = Path(page.video.path())
        # context is closed here: the webm is finalized
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", f"{head:.3f}", "-i", str(webm),
                "-vf", "scale=1920:1080:flags=lanczos",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                "-r", "30", "-an", str(out_path),
            ],
            check=True,
        )
        out_path.with_suffix(".events.json").write_text(json.dumps(events, indent=1) + "\n")


if __name__ == "__main__":
    app()
