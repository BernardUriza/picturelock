#!/usr/bin/env python3
"""PreToolUse guard: a long video's shot list repeats its meme and shows the game it dresses up as.

Bernard, 2026-11-16, on agua-cdmx v1 (the cafecito once, Fallout 3 with no game footage):
«ese meme lo tienes que explotar, tiene que aparecer varias veces… funcionan por la
repetición… deberían aparecer imágenes del videojuego y también cortes del tráiler».
Rule: .claude/rules/private/memes-se-repiten-y-el-disfraz-se-ve.md.

Fires on a Bash call that RUNS `stills_to_clips.py <shots.json>` (python/uv run/the script itself;
a grep or git add that only names the file is ignored). Shorts and Reels (`-short`/`-reel` in the id)
are exempt. Blocks (exit 2) when:
- the list has no meme source used MIN_REPEATS times (a long with no `"meme": true` shot at all too);
- the list declares `"disguise": "<game>"` and fewer than MIN_GAME_CLIPS clip shots carry
  that name in their credit (footage of the game itself, not cards about it);
- one TV/news outlet (NEWS_OUTLETS) supplies more than MAX_OUTLET_SHARE of the footage: the
  `"broll": true` clips plus the `"behind"` footage under cards, by credit (disguise footage excluded;
  independent creators are never counted against). Bernard 2026-11-16: «busca tomas aéreas de
  creadores independientes, no dependas solamente de N+». Rule .claude/rules/private/fondo-de-lamina-sin-letras.md.
- the shot list cannot be found or read: it fails closed. The command's JSON argument is resolved
  through quotes, `VAR=value` / `export VAR=value` set earlier in the same command, `$VAR`/`${VAR}`, `~`
  and `cd <dir>`; anything else (a loop variable, `$(...)`) blocks with "pass the literal path".
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _shell import pieces  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
MIN_REPEATS = 3
MIN_GAME_CLIPS = 3
MAX_OUTLET_SHARE = 0.4
MIN_BROLL_FOR_SHARE = 5
# Whole names only: plain «Imagen» or «Azteca» also name a drone shot or the stadium (review 2026-11-16).
NEWS_OUTLETS = ("N+", "Nmas", "ForoTV", "Foro TV", "Televisa", "TV Azteca", "Azteca Noticias", "Azteca Uno",
                "Milenio", "Imagen Televisión", "Imagen Television", "Imagen Noticias", "Latinus",
                "El Universal", "Excélsior", "ADN40", "Capital 21", "Canal Once", "Canal 22")
SCRIPT = "stills_to_clips.py"
WRAPPERS = {"nohup", "time", "exec", "env", "caffeinate", "command"}
PYTHON = re.compile(r"python[\d.]*$")
VAR = re.compile(r"\$(?:\{(\w+)\}|(\w+))")


class Unresolved(Exception):
    """The command runs stills_to_clips.py but its shot list cannot be pinned down."""


def _shots(path: Path) -> tuple[dict, list[dict]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("shots", []) if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("\"shots\" is not a list")
    return (data if isinstance(data, dict) else {}), [s for s in items if isinstance(s, dict)]


def _credit(d: dict) -> str:
    return str(d.get("credit") or "")


def problems(path: Path) -> list[str]:
    meta, shots = _shots(path)
    vid = str(meta.get("id") or path.stem)
    if "-short" in vid or "-reel" in vid:
        return []
    out = []
    memes = Counter(str((s["clip"] if isinstance(s.get("clip"), dict) else {}).get("src", s.get("name")))
                    for s in shots if s.get("meme"))
    if not memes:
        out.append(f"no \"meme\": true shot; a long picks one meme from corpus/lore.md and places it at least "
                   f"{MIN_REPEATS} times, each right after a line on its theme")
    elif max(memes.values()) < MIN_REPEATS:
        top, n = memes.most_common(1)[0]
        out.append(
            f"the recurring meme appears {n} time(s) ({Path(top).name}); place it at least "
            f"{MIN_REPEATS} times, each right after a line on its theme (first one full, repeats short)"
        )
    game = str(meta.get("disguise") or "").strip().lower()
    if game:
        clips = [s for s in shots if s.get("clip") and game in _credit(s).lower()]
        if len(clips) < MIN_GAME_CLIPS:
            out.append(
                f"disguise «{meta['disguise']}» has {len(clips)} clip shot(s) of the game; use at least "
                f"{MIN_GAME_CLIPS} cuts of its trailer/gameplay where something happens, credited "
                f"«{meta['disguise']} · <studio> · tráiler, <year>»"
            )
    # The footage: b-roll clips and the footage under cards ("behind"), each by its own credit.
    footage = [_credit(s) for s in shots if s.get("broll") and s.get("clip")]
    footage += [_credit(s["behind"]) for s in shots if isinstance(s.get("behind"), dict)]
    footage = [c for c in footage if not (game and game in c.lower())]
    if len(footage) >= MIN_BROLL_FOR_SHARE:
        outlets = Counter(o for c in footage if (o := news_outlet(c)))
        if outlets:
            name, n = outlets.most_common(1)[0]
            if n / len(footage) > MAX_OUTLET_SHARE:
                out.append(
                    f"{n} of {len(footage)} footage shots (b-roll + behind cards) come from «{name}» (max "
                    f"{int(MAX_OUTLET_SHARE * 100)}% from one TV/news outlet); look for independent creators "
                    "first (drone, street walks, residents) on YouTube"
                )
    return out


def news_outlet(credit: str) -> str:
    """The TV/news outlet named in a credit, or "" for an independent source."""
    padded = f" {credit} "
    for name in NEWS_OUTLETS:
        if re.search(rf"(?<![\w+]){re.escape(name)}(?![\w+])", padded, re.I):
            return name
    return ""


def _expand(word: str, env: dict[str, str]) -> str:
    def sub(m: re.Match) -> str:
        name = m[1] or m[2]
        if name in env:
            return env[name]
        if name in os.environ and name in ("HOME", "USER", "CLAUDE_PROJECT_DIR"):
            return os.environ[name]
        raise Unresolved(f"${name} is not set earlier in the command")
    if "$(" in word or "`" in word or word.endswith("$"):  # shlex leaves "$" before a "(" token
        raise Unresolved("command substitution")
    return str(Path(VAR.sub(sub, word)).expanduser()) if word.startswith("~") else VAR.sub(sub, word)


HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(?:.*\n)*?[ \t]*\2[ \t]*(?:\n|$)")


def _segments(command: str):
    """Simple commands of the shell text, in order, as token lists (heredoc bodies are dropped)."""
    text = HEREDOC.sub("\n", command.replace("\\\n", " "))
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars="();<>|&\n")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        lex.commenters = "#"
        tokens = list(lex)
    except ValueError:
        if re.search(rf"(python[\d.]*|uv run)[^\n|;&]*{re.escape(SCRIPT)}", text):
            raise Unresolved("the command line could not be parsed")
        return
    seg: list[str] = []
    for t in tokens:
        if t and set(t) <= set("&|;\n"):
            if seg:
                yield seg
            seg = []
        elif t in ("(", ")", "{", "}", "then", "do", "else", "fi", "done"):
            continue
        else:
            seg.append(t)
    if seg:
        yield seg


def _script_arg(words: list[str]) -> tuple[bool, str | None]:
    """(runs stills_to_clips.py, its first argument) for one simple command (assignments stripped)."""
    while words and (words[0] in WRAPPERS or (words[0].startswith("-") and len(words) > 1)):
        words = words[1:]
    if not words:
        return False, None
    cmd, args = words[0], words[1:]
    if cmd == "uv":
        if "run" not in args:
            return False, None
        args = args[args.index("run") + 1:]
        while args and args[0].startswith("-"):
            args = args[1:]
        if not args:
            return False, None
        cmd, args = args[0], args[1:]
    if cmd.endswith(SCRIPT):
        return True, args[0] if args else None
    if not PYTHON.search(Path(cmd).name):
        return False, None
    while args and args[0].startswith("-") and args[0] != "-":
        if args[0] in ("-c", "-m"):
            return False, None
        args = args[1:]
    if args and args[0].endswith(SCRIPT):
        return True, args[1] if len(args) > 1 else None
    return False, None


def shot_lists(command: str, cwd: Path) -> list[Path]:
    """Every shot list the command hands to stills_to_clips.py, resolved; Unresolved if one cannot be."""
    env: dict[str, str] = {}
    found: list[Path] = []
    for seg in _segments(command):
        words = list(seg)
        if words and words[0] == "export":
            words = words[1:]
        while words and re.match(r"^\w+=", words[0]):
            name, _, value = words[0].partition("=")
            try:
                env[name] = _expand(value, env)
            except Unresolved:
                env.pop(name, None)
            words = words[1:]
        if not words:
            continue
        if words[0] == "cd":
            target = words[1] if len(words) > 1 else "~"
            try:
                cwd = (cwd / _expand(target, env)).resolve() if target != "-" else cwd
            except Unresolved:
                pass
            continue
        runs, arg = _script_arg(words)
        if not runs:
            continue
        if arg is None:
            raise Unresolved("no shot list argument")
        raw = Path(_expand(arg, env))
        cands = [raw] if raw.is_absolute() else [cwd / raw, REPO / "picturelock" / raw, REPO / raw]
        path = next((p for p in cands if p.is_file()), None)
        if path is None:
            raise Unresolved(f"{arg} does not exist (looked in {cwd})")
        found.append(path)
    return found


def block(msg: str) -> None:
    print(f"BLOCKED (memes-y-disfraz): {msg}. Rule .claude/rules/private/memes-se-repiten-y-el-disfraz-se-ve.md "
          "(Bernard 2026-11-16).", file=sys.stderr)
    sys.exit(2)


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or event.get("tool_name") != "Bash":
        return
    tool_input = event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return
    cwd = Path(event["cwd"]) if isinstance(event.get("cwd"), str) else Path.cwd()
    texts = [t for t in pieces(command, cwd) if SCRIPT in t]  # a script or `bash -c` may run it (_shell.py)
    if not texts:
        return
    try:
        paths = [p for t in texts for p in shot_lists(t, cwd)]
    except Unresolved as e:
        block(f"could not read the shot list stills_to_clips.py renders ({e}); pass the literal path "
              "(shots/<id>.json from picturelock/, or an absolute one) so the shot list can be checked")
    for path in paths:
        try:
            found = problems(path)
        except (ValueError, OSError, TypeError, AttributeError, KeyError) as e:
            block(f"{path}: malformed shot list ({type(e).__name__}: {e})")
        if found:
            block(f"{path.name}: " + "; ".join(found))


if __name__ == "__main__":
    main()
