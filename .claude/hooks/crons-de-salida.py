#!/usr/bin/env python3
"""SessionStart: the channel-output crons die with the session; say what is due the moment one opens.

Crons made with CronCreate live only in the session. On 2026-11-07 the session of the 6th died at
20:05, the next one opened without re-arming anything, and five tasks of the day (pinned credits,
«Vídeo relacionado») went undone until Bernard asked «como van los comments o shorts?».

The pending tasks live in the memory file `crons-canal-pendientes.md`, as `## YYYY-MM-DD HH:MM`
sections and `- **D-nov HH:MM:**` bullets. This hook counts the overdue and the upcoming ones and
tells the session to run the overdue now and arm the hourly sweep. Rule: .claude/rules/private/canal-salida.md.
It fails open: a bug here must never be what stops the session.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

MONTHS = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
          "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}
SECTION = re.compile(r"^## (\d{4})-(\d{2})-(\d{2}) (\d{1,2}):(\d{2})", re.M)
BULLET = re.compile(r"^- \*\*(\d{1,2})-([a-z]{3}) (\d{1,2}):(\d{2}):\*\*", re.M)


def memory_file(project_dir: str) -> Path:
    slug = project_dir.replace("/", "-")
    return Path.home() / ".claude/projects" / slug / "memory/crons-canal-pendientes.md"


def due_times(text: str, year: int) -> list[datetime]:
    times = [datetime(int(y), int(mo), int(d), int(h), int(mi)) for y, mo, d, h, mi in SECTION.findall(text)]
    for d, mon, h, mi in BULLET.findall(text):
        if mon in MONTHS:
            times.append(datetime(year, MONTHS[mon], int(d), int(h), int(mi)))
    return sorted(times)


def report(text: str, now: datetime) -> str:
    times = due_times(text, now.year)
    if not times:
        return ""
    overdue = [t for t in times if t <= now]
    upcoming = [t for t in times if t > now]
    lines = [f"Salida del canal: {len(overdue)} tareas vencidas y {len(upcoming)} por venir en "
             "memory/crons-canal-pendientes.md. Los crons de la sesión anterior murieron con ella."]
    if overdue:
        lines.append("Ejecuta YA las vencidas, en orden de hora (la más vieja: "
                     f"{overdue[0]:%d-%m %H:%M}), sin esperar a que Bernard pregunte.")
    if upcoming:
        lines.append("Arma con CronCreate el barrido horario (minuto :06) que ejecuta cada sección al vencer; "
                     "las que caen a más de 7 días van en un cron de una sola vez.")
    return "\n".join(lines)


def main() -> int:
    try:
        event = json.load(sys.stdin)
        if event.get("hook_event_name") not in (None, "SessionStart"):
            return 0
        project = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
        path = Path(os.environ.get("CRONS_SALIDA_FILE") or memory_file(project))
        if path.exists():
            out = report(path.read_text(encoding="utf-8"), datetime.now())
            if out:
                print(out)
    except Exception:  # fail open
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
