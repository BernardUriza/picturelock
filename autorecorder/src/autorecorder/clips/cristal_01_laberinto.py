"""CRISTAL.CLI trailer, shot 1 — the labyrinth breathes.

Spawn in the central cell, let the fog and the hum settle, then a few steps:
forward, a strafe, a pause. No UI, no text. ~12 s.
"""

from playwright.sync_api import Page

from ._base import settle
from ._cristal import BASE_URL, focus_world, hold, wait_for_world

INITIAL_URL = f"{BASE_URL}/laberinto.html"
WAIT_UNTIL = "load"


def run(page: Page) -> None:
    wait_for_world(page)
    focus_world(page)
    settle(page, 2500)
    hold(page, "KeyW", 2.6)
    settle(page, 900)
    hold(page, "KeyD", 1.6)
    settle(page, 700)
    hold(page, "KeyW", 1.8)
    settle(page, 2000)
