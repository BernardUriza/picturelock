#!/usr/bin/env python3
"""PreToolUse + Stop guard: an idea from Bernard is written down before anything else.

Bernard, 2026-11-04: «si te doy una idea nueva, la anotas en ese momento. Nada de investigar primero
y debatirme». Rule: .claude/rules/private/ideas-se-anotan-ya.md.

When his last message reads like a video idea and this turn wrote nothing under corpus/ or editorial/,
blocks (exit 2) web research, launching agents, and ending the turn. Detection is a keyword match on
his own words, pasted text excluded, so it can misfire: NO_ES_IDEA in the assistant's text releases
the turn. Any internal failure lets the call through: a broken guard must not stop the work.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata

ESCAPE = "NO_ES_IDEA"
IDEA = re.compile(
    r"\bideas?\b|otro video|video nuevo|nuevo video|siguiente video|sig video|quiero hacer|"
    r"quiero un video|hagamos un|podriamos hacer|se me ocurr"
)
NOT_HIS_WORDS = re.compile(r"<(pasted_content|system-reminder)[^>]*>.*?</\1[^>]*>", re.S)
NOT_A_MESSAGE = ("<task-notification", "<command-", "<local-command", "<agent-message",
                 "[Request interrupted", "Stop hook feedback", "This session is being continued")
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
HOME_OF_IDEAS = re.compile(r"(^|/)(corpus|editorial)/")
BASH_HOME = re.compile(r"\b(corpus|editorial)/")
BASH_WRITES = re.compile(r"git add|write_text|>>|> |\btee\b|sed -i")


def plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn").lower()


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def his_words(entry: dict) -> str | None:
    """His own text if this transcript entry is a real message from Bernard, else None."""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary"):
        return None
    text = text_of(entry.get("message", {}).get("content")).strip()
    if not text or text.startswith(NOT_A_MESSAGE):
        return None
    return NOT_HIS_WORDS.sub("", text)


def wrote_the_idea(block: dict) -> bool:
    name, args = block.get("name"), block.get("input") or {}
    if name in WRITE_TOOLS:
        return bool(HOME_OF_IDEAS.search(str(args.get("file_path", ""))))
    if name == "Bash":
        command = str(args.get("command", ""))
        return bool(BASH_HOME.search(command) and BASH_WRITES.search(command))
    return False


def idea_unwritten(entries: list[dict]) -> bool:
    last = None
    for i, entry in enumerate(entries):
        words = his_words(entry)
        if words is not None:
            last = (i, words)
    if last is None or not IDEA.search(plain(last[1])):
        return False
    for entry in entries[last[0] + 1:]:
        if entry.get("type") != "assistant":
            continue
        content = entry.get("message", {}).get("content")
        if ESCAPE in text_of(content):
            return False
        if isinstance(content, list) and any(
            isinstance(b, dict) and b.get("type") == "tool_use" and wrote_the_idea(b) for b in content
        ):
            return False
    return True


def main() -> int:
    payload = json.load(sys.stdin)
    if payload.get("stop_hook_active"):
        return 0
    with open(payload["transcript_path"], encoding="utf-8", errors="ignore") as f:
        entries = [json.loads(line) for line in f if line.strip()]
    if not idea_unwritten(entries):
        return 0
    print(
        "BLOQUEADO (idea-se-anota-ya): el último mensaje de Bernard trae una idea y este turno no la "
        "escribió. Anótala YA con sus palabras en corpus/backlog.md, marcada «sin verificar», antes de "
        f"investigar, debatir o cerrar. Si el mensaje no traía ninguna idea, escribe {ESCAPE} y di por qué.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
