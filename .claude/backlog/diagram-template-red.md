# Diagram template `red`: a small neural network training on screen

Status: Proposed
Proposed: 2026-11-16 by Claude (from Bernard's research question on how tech YouTubers animate mental models; channel Programación Aumentada)

## What it is

A new `picturelock diagram` template that draws a tiny neural network as knobs in
layers and shows it improving while it trains: nodes per layer, edges whose
thickness is the weight's magnitude and whose colour is its sign, and beside it
the fitted curve or decision boundary plus the loss going down. It is fed by a
JSON of training snapshots (weights and loss every N steps) written by a small
PyTorch script on Bernard's own data, so the picture is a real run and not a
drawing.

It serves the video idea «Deep learning no es big data: son perillas»
(`~/Documents/videopipe-ideas/canal-claude-code/material-didactico/deep-learning-ai394d.md`).
Research, sources and the tool comparison:
`~/Documents/videopipe-ideas/canal-claude-code/material-didactico/motores-de-animacion.md`.

## Canonical path to reuse (Art. 6)

- The existing engine, unchanged: `picturelock/src/picturelock/diagram.py` (JSON spec →
  `diagrams/<template>.html` → `window.renderFrame(t)` in headless Chrome → ffmpeg).
  Add `diagrams/red.html`, a `_check_red` param check and tests beside the other templates.
- Visual grammar: TensorFlow Playground's (arXiv 1708.03788) — the idea, not its code.
- Do NOT reuse code from `github.com/3b1b/videos`: it is CC BY-NC-SA and the channel is monetised.
  Karpathy's micrograd (MIT) is the reusable reference for a small MLP.
- No second animation engine (Manim, Remotion): the research found none that does this out of
  the box, and a second engine splits the channel's look and its render path.

## The decision that's the owner's

- Whether the video gets made at all, and when (the video idea is not decided).
- Which dataset of his the network learns from.

## Status / next step

Proposed. Verified 2026-11-16: PyPI lists `torch-2.15.0-cp314-cp314-macosx_14_0_arm64.whl`, so
PyTorch has a wheel for this Mac's Python 3.14. Not started: `diagram.py` and `globe.html` had
uncommitted edits from another session at 21:39 that day, so the build waits for that work to
land and for Bernard's go.
