# Autorecorder: load clips from an external / consumer-owned dir

Status: Proposed
Proposed: 2026-06-18 by Bernard (surfaced during activist-os money-shot recording)

## What it is

`autorecorder` discovers clips ONLY from `src/autorecorder/clips/` (hard-coded
`pkgutil.iter_modules(clips_pkg.__path__)` in `cli.py`). A product-specific clip
must be dropped inside the videopipe repo to be discoverable — which collides
with the doctrine that videopipe stays product-agnostic and product clips live
in the consuming project. Today the workaround is "drop it in `clips/` but never
commit it to videopipe" (untracked file), which works but is fragile and easy to
lose.

The improvement: let `run` / `list-clips` also discover clips from an
**external directory** the consumer owns — e.g. `--clips-dir <path>` and/or an
`AUTORECORDER_CLIPS_DIR` env var (added to the package path at runtime). Then a
consumer like `activist-os` keeps its `clips/activist_os_app.py` in its OWN repo
(or a gitignored dir) and points autorecorder at it. videopipe ships strictly
more capable, the consumer gets thinner, no untracked clip lives in the
framework repo.

## Canonical path to reuse (Art. 6)

Extend the existing discovery in `src/autorecorder/cli.py::discover_clips` — add
the external dir to the module search path (e.g. via `sys.path` + a namespace
package, or `importlib.util.spec_from_file_location` per `.py` in the dir). New
configurable level, opt-in; the default (built-in `clips/`) keeps working
unchanged. Mirror the flag style already used (`--display-index`, `--slow-mo`).

## The decision that's the owner's

Flag name + whether to also support an env var, and whether the external dir's
helpers (`_base`-style) resolve against the consumer dir or the framework. Pure
API-shape calls — Bernard's to set when this is built.

## Status / next step

Not built. Until it ships, the rule stands (see
`engineering-playbook/rules/video-recording-workflow.md` → "Product-specific
clips: discovered from the framework, never committed to it"): drop the clip in
`src/autorecorder/clips/`, record, leave it untracked. This item is the
canary-driven upstream fix that retires that workaround.
