export PS1='\[\e[38;2;107;255;69m\]$\[\e[0m\] '
export HISTFILE=/dev/null GIT_PAGER=cat PAGER=cat CLICOLOR=1 LSCOLORS=gxfxcxdxbxegedabagacad
export PYTHONDONTWRITEBYTECODE=1
cd "$HOME/Documents/videopipe"
# Replays the real `claude -p` answer captured on 2026-11-16 (deterministic take, no account UI on screen)
claude() { sleep 1.2; while IFS= read -r l; do echo "$l" | fold -s -w 84; echo; sleep 0.25; done < /tmp/pa01/respuesta.txt; }
