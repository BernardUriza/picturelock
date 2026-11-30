"""Per-clip scripts. Each module exposes:

  - `INITIAL_URL: str` — the URL the browser opens with for this clip.
    Lets the runner pre-navigate before recording starts, so the first
    frame of the .mov is the landed page, not a blank tab.
  - `run(page: Page) -> None` — the demo choreography. Whatever this
    function does, the screen recording will capture.

Modules whose name starts with `_` are helpers, not clips (see `_base.py`).
The CLI discovers clips by this contract — no registration. Copy
`example_clip.py` to start a new one.

Why so granular: each clip is independently reshootable. A flaky network
call only invalidates one .mov, not the whole video.
"""
