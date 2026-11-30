"""CRISTAL.CLI trailer, shot 2 — EL VELADOR answers.

Start a step south of the inhabitant's cell, walk up until the prompt reads
«E hablar con EL VELADOR», press E, read his greeting, type one line, send it,
and wait for the real voice (AIRE, 30–60 s) to answer. The wait is recorded
whole and cut in post; the clip prints the timestamps the cut needs.
"""

import time

from playwright.sync_api import Page

from ._base import settle
from ._cristal import BASE_URL, VELADOR_XZ, focus_world, hold, teleport, wait_for_velador_reply, wait_for_world

INITIAL_URL = f"{BASE_URL}/laberinto.html"
WAIT_UNTIL = "load"

LINE = "llevo horas aquí y no sé qué siento"


def run(page: Page) -> None:
    wait_for_world(page)
    focus_world(page)
    x, z = VELADOR_XZ
    teleport(page, x, z - 1.75)
    t0 = time.monotonic()
    settle(page, 1800)
    hold(page, "KeyW", 0.6)          # the prompt lights up as we close in
    settle(page, 2200)
    page.keyboard.press("KeyE")      # camera swings to him, his greeting is already there
    settle(page, 5500)
    page.keyboard.type(LINE, delay=70)
    settle(page, 700)
    page.keyboard.press("Enter")
    t_sent = time.monotonic() - t0
    waited = wait_for_velador_reply(page)
    t_reply = time.monotonic() - t0
    print(f"[cristal_02] sent at {t_sent:.1f}s, reply after {waited:.1f}s (at {t_reply:.1f}s)")
    settle(page, 9000)               # let the line stream in and be read
    page.keyboard.press("Escape")
    settle(page, 1500)
    hold(page, "KeyS", 1.4)          # step back, leave him in his light
    settle(page, 2500)
    print(f"[cristal_02] end at {time.monotonic() - t0:.1f}s")
