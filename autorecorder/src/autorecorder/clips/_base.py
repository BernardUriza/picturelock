"""Shared, product-agnostic clip helpers.

These are generic Playwright moves any clip can compose — none of them know
about a specific app. Product-specific choreography (selectors, deep-links,
"turn done" signals) belongs in YOUR clip module, not here.

The pattern: each per-clip module composes high-level moves from this file
rather than hand-rolling Playwright primitives, so a paced scroll or a
read-beat pause is written once.
"""

from __future__ import annotations

from playwright.sync_api import Page


def settle(page: Page, ms: int = 1200) -> None:
    """Read-beat pause so the viewer's eye lands before the next move."""
    page.wait_for_timeout(ms)


def slow_scroll_to(page: Page, selector: str, steps: int = 6) -> None:
    """Bring a target into view in human-paced wheel increments, not a jump.

    Final ``scroll_into_view_if_needed`` guarantees the element is framed even
    if the incremental scroll under/overshoots on a given viewport height.
    """
    page.wait_for_selector(selector, timeout=30_000)
    for _ in range(steps):
        page.mouse.wheel(0, 220)
        page.wait_for_timeout(180)
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(400)
