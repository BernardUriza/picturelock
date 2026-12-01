"""Playwright headed-browser harness for the demo clips.

Headed-not-headless because we're recording the SCREEN with ffmpeg — if
Chromium runs in headless mode nothing shows up to record. `slow_mo` is
the load-bearing UX tuning here: 400ms between Playwright actions reads
as a confident-human pace; below ~200ms reads as a bot, above ~600ms
reads as a hesitant intern.

The viewport is pinned to 1440x900 so every clip frames identically — if
ever the demo needs a 1080p edit, change once here. The window is
intentionally NOT maximized to fullscreen of the OS; we want a normal
window inside the recorded display so the macOS menu bar and any minor
chrome stay visible (the "real product, real browser" feel).
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

from playwright.sync_api import Page, sync_playwright


# Headless Chromium picks SwiftShader (software GL, ~2 fps on a Three.js scene)
# unless told to use the real GPU. With ANGLE on Metal an M-series Mac renders a
# WebGL game at 60 fps with no window on screen at all.
PAGE_CAPTURE_ARGS = ("--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist")
PAGE_CAPTURE_SIZE = {"width": 1920, "height": 1080}


def _layout_size(scale: float) -> dict[str, int]:
    """The viewport a zoomed clip is laid out and recorded at; the transcode enlarges it to the capture size."""
    return {"width": round(PAGE_CAPTURE_SIZE["width"] / scale), "height": round(PAGE_CAPTURE_SIZE["height"] / scale)}


@contextmanager
def browser_session(
    slow_mo_ms: int = 400,
    capture: str = "screen",
    video_dir: str | None = None,
    scale: float = 1.0,
) -> Iterator[Page]:
    """Yield a single Page ready to drive — closes the browser cleanly on exit.

    ``capture="screen"`` (the original mode): headed, maximized, ffmpeg records
    the display — the recording shows whatever is on the physical screen, so the
    operator must leave the Mac alone while a clip runs.

    ``capture="page"``: headless on the GPU, and Playwright records the TAB into
    ``video_dir`` (webm, 1920x1080). Nothing is drawn on the desktop and nothing
    on the desktop can leak into the clip: the operator keeps working. The video
    starts when the context opens (so it includes the page load); the caller
    trims that head when it transcodes.

    The launched Chromium is intentionally minimal:
      - `--disable-blink-features=AutomationControlled` hides the
        navigator.webdriver flag and suppresses the "Chrome is being
        controlled by automated test software" infobar on recent
        Chromium versions. Still imperfect — if the banner peeks through
        on a given Chromium build, post-edit can crop the top 30px.
      - `--no-default-browser-check` and `--no-first-run` skip the
        first-launch wizard that would otherwise appear in a fresh
        Playwright profile and contaminate the recording.
    """
    page_capture = capture == "page"
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=page_capture,
            slow_mo=slow_mo_ms,
            args=list(PAGE_CAPTURE_ARGS) if page_capture else [
                # Maximize so the browser fills the screen — ffmpeg captures
                # the WHOLE display, and a 1440x900 window would leave the
                # desktop (editor, terminal, wallpaper) visible around it.
                # Maximized + no_viewport = the recording is ~100% browser.
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                "--no-default-browser-check",
                "--no-first-run",
            ],
        )
        # Fresh context = no cached cookies / localStorage. Matches the
        # "user lands on this page for the first time" framing for every
        # clip, so any first-run UI (onboarding dialogs, cookie banners)
        # actually triggers rather than being silently skipped because a
        # prior session set a localStorage flag.
        #
        # no_viewport=True lets the page follow the maximized WINDOW size
        # instead of a fixed emulated viewport — required for the window to
        # actually fill the screen.
        #
        # Optional auth injection for clips that drive an AUTHENTICATED app:
        # AUTORECORDER_STORAGE_STATE points at a Playwright storageState JSON
        # (cookies). Unset → fresh context (the original "first visit" framing,
        # unchanged for every existing clip).
        ctx_kwargs: dict = (
            {"viewport": _layout_size(scale), "record_video_dir": video_dir, "record_video_size": _layout_size(scale)}
            if page_capture
            else {"no_viewport": True}
        )
        storage_state = os.environ.get("AUTORECORDER_STORAGE_STATE")
        if storage_state:
            ctx_kwargs["storage_state"] = storage_state
        context = browser.new_context(**ctx_kwargs)
        page = context.new_page()
        try:
            yield page
        finally:
            context.close()
            browser.close()
