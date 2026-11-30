"""Example clip — the template every real clip copies.

A clip module is a tiny contract: expose ``INITIAL_URL`` (the page the browser
opens with, pre-navigated before recording starts) and ``run(page)`` (the demo
choreography ffmpeg captures). Drop a copy of this file next to it, point it at
YOUR product, and `autorecorder list-clips` discovers it automatically — no
registration anywhere.

This one drives a public page so it runs with zero setup; replace it with your
own surface.
"""

from playwright.sync_api import Page

from ._base import settle, slow_scroll_to

INITIAL_URL = "https://example.com/"


def run(page: Page) -> None:
    page.bring_to_front()
    page.wait_for_load_state("networkidle")
    settle(page, 1500)
    slow_scroll_to(page, "text=More information")
    settle(page, 1500)
