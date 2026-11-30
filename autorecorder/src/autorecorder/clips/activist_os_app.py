"""Activist OS — the LIVE Safety veto -> approval money shot (Band-backed).

Records the deployed friendly-domain console (aos.bernarduriza.com/app) running
a REAL Band coordination: submit one civic concern, let the live transport
stream the 8 handoffs (badge flips to LIVE / BAND + a real room chip), then
linger on the differentiator — Safety VETO, then APPROVED — and pan the
artifacts rail (Safety Gate / Evidence Brief / Campaign Packet).

This submit-and-waits ON PURPOSE: once Band serves on prod (CORS includes the
friendly domain), the live run completes deterministically in ~10-15s, so the
recording shows the truthful LIVE/BAND state instead of the MOCK FALLBACK seed.
If Band is down the clip errors and the .mov is discarded — re-run when green.
"""

from playwright.sync_api import Page

from ._base import settle, slow_scroll_to

INITIAL_URL = "https://aos.bernarduriza.com/app"

CONCERN = (
    "A restaurant advertises its takeout packaging as 100% compostable, "
    "but the city has no industrial composting that accepts it."
)


def run(page: Page) -> None:
    page.bring_to_front()
    page.wait_for_load_state("networkidle")
    settle(page, 1500)

    # Submit one concern — the live Band coordination begins.
    box = page.locator("textarea").first
    box.click()
    box.fill(CONCERN)
    settle(page, 900)
    page.keyboard.press("Enter")
    settle(page, 700)
    # Fallback: if Enter didn't submit, click the composer's send button.
    if box.input_value().strip():
        page.locator("form button, [class*='composer'] button").last.click()

    # Wait for the live run to land the canonical handoffs (transport-stable
    # bubble text). The run-specific veto reason renders in the Safety Gate.
    page.wait_for_selector("text=APPROVED — the only status", timeout=45_000)
    settle(page, 1800)

    # Beat 1 — the VETO. Linger here; this is the differentiator.
    slow_scroll_to(page, "text=VETO — blocked items", steps=3)
    settle(page, 3200)

    # Beat 2 — the APPROVED rewrite, the only status that unlocks public action.
    slow_scroll_to(page, "text=APPROVED — the only status", steps=2)
    settle(page, 2800)

    # Beat 3 — artifacts rail. The Safety Gate veto card is open by default;
    # its body now carries the run-specific veto reason + approved rewrite.
    page.get_by_text("Safety gate", exact=False).first.scroll_into_view_if_needed()
    settle(page, 2600)

    # Expand the Evidence Brief (collapsed by default) — provenance tiers.
    page.get_by_text("Evidence brief", exact=False).first.click()
    settle(page, 2200)

    # Expand the Campaign Packet (collapsed by default) — the assembled output.
    page.get_by_text("Campaign packet", exact=False).first.click()
    settle(page, 2800)
