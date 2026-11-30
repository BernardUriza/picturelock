"""crons-de-salida: a new session is told which channel-output tasks are overdue."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HOOK = Path(__file__).resolve().parents[2] / ".claude/hooks/crons-de-salida.py"
spec = importlib.util.spec_from_file_location("crons_de_salida", HOOK)
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

TEXT = """# crons
## 2026-11-07 16:04 (cron `4 16 7 11 *`)
Cyberpunk largo.
## 2026-11-13 20:04
Halloween short 3.
## Ola del 6-nov
- **7-nov 16:21:** relacionado.
- **19-nov 10:13:** transparencia.
"""


def test_counts_overdue_and_upcoming():
    out = mod.report(TEXT, datetime(2026, 11, 7, 18, 30))
    assert "2 tareas vencidas y 2 por venir" in out
    assert "07-11 16:04" in out
    assert "barrido horario" in out


def test_silent_when_nothing_pending():
    assert mod.report("# vacío\n", datetime(2026, 11, 7)) == ""


def test_hook_prints_and_never_fails(tmp_path: Path):
    f = tmp_path / "crons.md"
    f.write_text(TEXT, encoding="utf-8")
    run = lambda env: subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"hook_event_name": "SessionStart"}),
                                     capture_output=True, text=True, env=env)
    ok = run({"CRONS_SALIDA_FILE": str(f), "HOME": str(tmp_path)})
    assert ok.returncode == 0 and "tareas vencidas" in ok.stdout
    missing = run({"CRONS_SALIDA_FILE": str(tmp_path / "no.md"), "HOME": str(tmp_path)})
    assert missing.returncode == 0 and missing.stdout == ""
