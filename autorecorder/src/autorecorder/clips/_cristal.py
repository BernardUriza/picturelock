"""Shared moves for the CRISTAL.CLI trailer clips (cristal_*).

The labyrinth is a Three.js world driven by WASD + E, not a page of selectors,
so these helpers hold keys for a duration instead of clicking elements. The
dev build exposes ``window.__player`` (the player's position ref), which lets
a clip start right where the shot needs it instead of walking the whole maze.
"""

from __future__ import annotations

import time

from playwright.sync_api import Page

# The vite dev server, pointed at the production cristal-api (see the session
# notes): the dev build is what exposes ``__player``; the API is the real voice.
BASE_URL = "http://localhost:5173"

# cellCenter(maze, 6, 7) for an 8x8 maze with CELL = 4: EL VELADOR's cell.
VELADOR_XZ = (10.0, 14.0)


def hold(page: Page, code: str, seconds: float) -> None:
    """Hold one key (W/A/S/D…) for ``seconds`` — a walk, not a tap."""
    page.keyboard.down(code)
    page.wait_for_timeout(int(seconds * 1000))
    page.keyboard.up(code)


def teleport(page: Page, x: float, z: float) -> None:
    """Drop the player at world (x, z). Dev build only (``window.__player``)."""
    page.evaluate(
        "([x, z]) => { const p = window.__player; if (!p) throw new Error('no __player: not the dev build'); p.current.set(x, 0, z); }",
        [x, z],
    )


def wait_for_world(page: Page, timeout_ms: int = 60_000) -> None:
    """The labyrinth never reaches networkidle (music streams, HMR socket), so a
    clip waits for the player ref the dev build publishes once the scene mounts."""
    page.wait_for_function("() => Boolean(window.__player && window.__player.current)", timeout=timeout_ms)
    page.wait_for_timeout(1500)  # first frames, fog, character skin


def focus_world(page: Page) -> None:
    """Give the page keyboard focus WITHOUT clicking the canvas (a click would
    request pointer lock and Chromium's 'press Esc' bubble would land in the shot)."""
    page.bring_to_front()
    page.evaluate("() => { document.body.focus(); }")


def wait_for_velador_reply(page: Page, timeout_ms: int = 150_000) -> float:
    """Block until a second voice line (the reply, after the greeting) shows up.
    Returns the seconds it took — the trailer cut removes most of that wait."""
    t0 = time.monotonic()
    page.wait_for_function(
        "() => document.querySelectorAll('.console-overlay .line.voice').length >= 2",
        timeout=timeout_ms,
    )
    return time.monotonic() - t0
