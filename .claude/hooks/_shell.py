"""What a Bash command really runs: its own text, plus the `bash -c '…'` bodies and the shell scripts it calls.

The hooks read the command text. On 2026-12-04 `bash take2.sh` ran arbor_take.sh and ffmpeg and none of them
saw it, because the work lived in the script, not in the command (cruel-critic review of the hooks, Bernard:
«Arréglalo ya»). `pieces()` hands each hook every text that will run, one level deep: the command, each
`-c` body, and the contents of each existing `*.sh` / `*.bash` / `*.zsh` file the command runs or sources.
"""

from __future__ import annotations

import re
from pathlib import Path

MAX_SCRIPT_BYTES = 256_000
_C_BODY = re.compile(r"""\b(?:bash|sh|zsh)\s+(?:-\w+\s+)*-c\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")""")
_SCRIPT = re.compile(r"""(?:^|[\s;&|(])((?:~|\.{1,2}|/)?[^\s;&|<>()'"$`]*\.(?:sh|bash|zsh))(?=$|[\s;&|)])""")
_CD = re.compile(r"""(?:^|[;&|]\s*|\n\s*)cd\s+([^\s;&|]+)""")


def _cwd_after_cd(command: str, cwd: Path) -> list[Path]:
    """The start folder and every literal folder the command `cd`s into: a script path may be relative to any."""
    dirs = [cwd]
    for target in _CD.findall(command):
        if "$" in target or "`" in target:
            continue
        p = Path(target).expanduser()
        dirs.append((p if p.is_absolute() else dirs[-1] / p).resolve())
    return dirs


def pieces(command: str, cwd: Path | None = None) -> list[str]:
    """The command, then each `-c` body, then the text of each script file it runs (one level deep)."""
    cwd = cwd or Path.cwd()
    out = [command]
    out += [a or b for a, b in _C_BODY.findall(command)]
    dirs = _cwd_after_cd(command, cwd)
    seen: set[Path] = set()
    for raw in _SCRIPT.findall(command):
        p = Path(raw).expanduser()
        for base in ([p] if p.is_absolute() else [d / p for d in reversed(dirs)]):
            try:
                if base.is_file() and base.resolve() not in seen and base.stat().st_size <= MAX_SCRIPT_BYTES:
                    seen.add(base.resolve())
                    out.append(base.read_text(encoding="utf-8", errors="ignore"))
                    break
            except OSError:
                continue
    return out
