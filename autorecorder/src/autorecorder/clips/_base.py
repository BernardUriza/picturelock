"""Shared, product-agnostic clip helpers.

These are generic Playwright moves any clip can compose — none of them know
about a specific app. Product-specific choreography (selectors, deep-links,
"turn done" signals) belongs in YOUR clip module, not here.

The pattern: each per-clip module composes high-level moves from this file
rather than hand-rolling Playwright primitives, so a paced scroll or a
read-beat pause is written once.
"""

from __future__ import annotations

import time

from playwright.sync_api import Page

# What happened and when, in monotonic seconds. A page capture writes it next to the clip as
# <clip>.events.json (seconds from the first frame), so sound effects can land on the clicks.
EVENTS: list[tuple[float, str]] = []


def mark(kind: str) -> None:
    """Note a moment of the clip: "click" and "type" are marked by the helpers, a clip adds its own."""
    EVENTS.append((time.monotonic(), kind))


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


# A headless page capture records the tab, not the desktop, so there is no system cursor in it.
# This one is drawn in the page and moved by the clip, so the viewer can follow every click.
_CURSOR_INIT = """
(() => {
  if (window.top !== window) return;
  const place = () => {
    if (document.getElementById('ar-cursor')) return;
    const [x, y] = (sessionStorage.getItem('ar-cursor') || (innerWidth / 2) + ',' + (innerHeight / 2)).split(',').map(Number);
    const cursor = document.createElement('div');
    cursor.id = 'ar-cursor';
    cursor.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;'
      + 'transition:transform .6s cubic-bezier(.3,.1,.2,1);transform:translate(' + x + 'px,' + y + 'px)';
    cursor.innerHTML = '<div id="ar-cursor-ring" style="position:absolute;left:-18px;top:-18px;width:36px;height:36px;'
      + 'border-radius:50%;background:rgba(255,196,0,.45);transform:scale(0);transition:transform .18s ease-out"></div>'
      + '<svg width="28" height="28" viewBox="0 0 24 24" style="position:absolute;left:-3px;top:-2px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.5))">'
      + '<path d="M4 2l15 9-6.5 1.6L9.8 19z" fill="#111" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    document.documentElement.appendChild(cursor);
  };
  window.__arCursorTo = (x, y) => {
    place();
    sessionStorage.setItem('ar-cursor', x + ',' + y);
    document.getElementById('ar-cursor').style.transform = 'translate(' + x + 'px,' + y + 'px)';
  };
  window.__arCursorPulse = () => {
    place();
    const ring = document.getElementById('ar-cursor-ring');
    ring.style.transform = 'scale(1)';
    setTimeout(() => { ring.style.transform = 'scale(0)'; }, 220);
  };
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', place) : place();
})();
"""


def show_cursor(page: Page) -> None:
    """Draw a cursor in the page, kept across navigations; call once at the start of a clip."""
    page.add_init_script(_CURSOR_INIT)
    page.evaluate(_CURSOR_INIT)


def glide_to(page: Page, locator, ms: int = 750) -> None:
    """Move the drawn cursor (and the real pointer) to the middle of an element, at a human pace."""
    locator.first.scroll_into_view_if_needed()
    box = locator.first.bounding_box()
    if box is None:
        return
    x, y = round(box["x"] + box["width"] / 2), round(box["y"] + box["height"] / 2)
    page.evaluate("([x, y]) => window.__arCursorTo(x, y)", [x, y])
    page.mouse.move(x, y)
    page.wait_for_timeout(ms)


def glide_click(page: Page, locator, ms: int = 750) -> None:
    """Glide to an element, show the click, then click it."""
    glide_to(page, locator, ms)
    page.evaluate("() => window.__arCursorPulse()")
    mark("click")
    page.wait_for_timeout(180)
    locator.first.click()


def type_human(page: Page, text: str, delay_ms: int = 38) -> None:
    """Type into whatever has the focus, one key at a time."""
    mark("type")
    page.keyboard.type(text, delay=delay_ms)
    mark("type-end")
