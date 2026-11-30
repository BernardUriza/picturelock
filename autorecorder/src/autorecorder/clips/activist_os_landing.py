"""Activist OS — landing intro/close (the framing bookend).

Records the deployed friendly-domain landing (aos.bernarduriza.com/): the
one-liner hero, then a paced scroll down to the six-agent governed handoff
chain that frames the whole demo. Used as the 0:00-0:20 intro and the
3:45-4:00 close in the picture-locked script.
"""

from playwright.sync_api import Page

from ._base import settle, slow_scroll_to

INITIAL_URL = "https://aos.bernarduriza.com/"


def run(page: Page) -> None:
    page.bring_to_front()
    page.wait_for_load_state("networkidle")
    # Hero — the one-liner. Let it land.
    settle(page, 2600)

    # The problem framing — why governance matters.
    slow_scroll_to(page, "text=Advocacy is easy to start", steps=4)
    settle(page, 2400)

    # The money frame — six specialized agents, one governed handoff chain.
    slow_scroll_to(page, "text=Six specialized agents", steps=4)
    settle(page, 3200)

    # Walk the chain: Evidence -> Campaign -> Safety (the gate).
    slow_scroll_to(page, "text=Safety", steps=2)
    settle(page, 2600)
