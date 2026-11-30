"""autorecorder — Playwright-driven browser + ffmpeg full-screen capture.

Sibling of picturelock (post-processing) and recorder (voiceover). This
package owns the *pre*-step: producing the silent .mov that the rest of
the videopipe workflow expects.

Workflow position:

    autorecorder (THIS) → picturelock/recordings/ → picturelock pipeline
                                                  → recorder voiceover
                                                  → mix-audio → final.mp4

The autonomy promise: you say `autorecorder run --clip example_clip`, this
package launches ffmpeg recording the screen + Playwright driving Chromium
through the demo, stops both cleanly, and leaves a finished .mov on
disk.  No mouse twitch, no typos, no retake fatigue.
"""

__version__ = "0.1.0"
