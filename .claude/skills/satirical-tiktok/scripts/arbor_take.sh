#!/usr/bin/env bash
# Record the WHOLE script as ONE Arbor take (ChatGPT "Read aloud" voice) via arbor-tts.
#
#   arbor_take.sh <take.txt> <out.mp3> [conv_state_file]
#   ARBOR_VOICE=maple arbor_take.sh <take.txt> <out.mp3>      # another Read Aloud voice
#
# take.txt comes from `phrases.mjs script-<id>.js take`. Output goes to
# picturelock/voiceover/takes/<id>-arbor.mp3, then `picturelock split-take`.
#
# Needs: the debug Chrome on 127.0.0.1:9333 logged into ChatGPT, and an arbor-tts that
# survives the 2026-10 ChatGPT UI (ProseMirror composer, "Keep using GPT" plugin card,
# reply read from /backend-api/conversation). Since 2026-10-30 that fix is on free-intelligence
# main (PR #617, cherry-picked as dabaed93); before it a take died in a 60 s "#prompt-textarea" timeout.
# The CLI does not load .env by itself: CHATGPT_GPT_URL (the echo GPT) comes from it.
set -euo pipefail

# Read the caller's voice NOW: arbor-tts's .env (sourced below) sets ARBOR_VOICE=arbor and would
# overwrite it (2026-12-28: a take asked for maple came out in Arbor).
voice=${ARBOR_VOICE:-arbor}
take=${1:?take.txt}
out=${2:?out.mp3}
# ONE Mirror chat for every take, every session (Bernard, 2026-10-08: "siempre utilice el mirror
# GPT más cercano antes de irse directamente a crear uno nuevo... ahora tengo muchísimos chats").
# The state lived in $TMPDIR or a session scratchpad, so each session opened a new chat (13 take
# chats in three days). It lives in ~/.cache now; when it is missing, the closest existing Mirror
# chat (the most recently updated one of the GPT in CHATGPT_GPT_URL) is adopted. arbor-tts opens a
# new chat only if reusing that one fails.
conv=${3:-$HOME/.cache/arbor-tts/mirror-conv.txt}
COAGENT=${COAGENT:-$HOME/.claude/skills/exchange-coagent/scripts/coagent.mjs}
# 2026-10-08: server-bot was absorbed into free-intelligence as apps/server-bot (git subtree), which
# rewrote every hash: c740c3b is 46967309 there, and dabaed93 on main after PR #617 (2026-10-30). The
# take runs from main; .env and auth/ are symlinked from ~/Documents/archive/server-bot-untracked-2026-10-08/arbor-tts
# (the old detached worktree ~/Documents/server-bot-arbor-fix is no longer needed).
ARBOR_DIR=${ARBOR_DIR:-$HOME/Documents/free-intelligence/apps/server-bot/arbor-tts}

curl -sf -o /dev/null http://127.0.0.1:9333/json/version || { echo "debug Chrome is not on :9333" >&2; exit 1; }
# A text grep is not a guard: "Keep using GPT" was already in f50f219, whose composer check let
# the hidden-but-editable composer win the race (60 s timeout, 2026-10-07). Require the commit.
FIX=c740c3b
has_fix() { for c in c740c3b 46967309 dabaed93; do git -C "$ARBOR_DIR" merge-base --is-ancestor "$c" HEAD 2>/dev/null && return 0; done; return 1; }
has_fix || {
  echo "arbor-tts at $ARBOR_DIR does not contain $FIX (fix/arbor-tts-chatgpt-ui-2026-10:" >&2
  echo "click 'Keep using GPT' when the composer is locked). Point ARBOR_DIR at a checkout that has it." >&2
  exit 1
}
git -C "$ARBOR_DIR" diff --quiet HEAD -- src/synthesize.js || {
  echo "arbor-tts at $ARBOR_DIR has local edits to src/synthesize.js; commit or drop them first." >&2
  exit 1
}
chars=$(wc -m < "$take")
[ "$chars" -le 4096 ] || { echo "take is $chars chars; MAX_TEXT_CHARS is 4096" >&2; exit 1; }

out_abs=$(cd "$(dirname "$out")" && pwd)/$(basename "$out")
text=$(cat "$take")
cd "$ARBOR_DIR"
set -a; . ./.env; set +a
mkdir -p "$(dirname "$conv")"
if [ ! -s "$conv" ]; then
  gizmo=$(printf '%s' "${CHATGPT_GPT_URL:-}" | grep -oE 'g-[A-Za-z0-9]+' | head -1 || true)
  [ -n "$gizmo" ] || { echo "CHATGPT_GPT_URL has no g-<id>: cannot look for the closest Mirror chat" >&2; exit 1; }
  nearest=$(node "$COAGENT" list --gizmo "$gizmo" --max 1 | node -e '
    let s = ""; process.stdin.on("data", (d) => (s += d)).on("end", () => {
      const r = JSON.parse(s); if (r.ok && r.chats.length) console.log(r.chats[0].id); });')
  if [ -n "$nearest" ]; then
    echo "https://chatgpt.com/g/$gizmo/c/$nearest" > "$conv"
    echo "reusing the closest Mirror chat: $nearest" >&2
  else
    echo "no Mirror chat exists yet: arbor-tts opens the first one" >&2
  fi
fi
export CDP_URL=http://127.0.0.1:9333 CONV_STATE_FILE="$conv"
# Since free-intelligence PR #621 (2026-11-01, Bernard: «cientos y cientos de chats») arbor-tts never
# opens a new chat when a saved one exists: a failed reuse is retried once on the SAME chat, then the
# take fails. The only case handled here: the saved chat is GONE (deleted in a cleanup). Then the
# state file is dropped and the take reruns once, adopting the closest existing Mirror chat above.
# ARBOR_ALLOW_NEW_CHAT=1 is the explicit, one-take escape hatch; never set it in a script.
log=$(mktemp)
# The voice is per take: ARBOR_VOICE=maple for the videos the budgie narrates (Bernard, 2026-12-28:
# «maple se queda!»); Arbor stays the default for what was recorded with the cat. The account's
# read_aloud_model must match the voice BEFORE the take: `legacy` for Arbor (gone on 2027-01-05),
# `latest` for Maple. This script does not switch it.
echo "voice: $voice" >&2
if ! node src/cli.js "$text" "$voice" "$out_abs" 2> >(tee "$log" >&2); then
  if grep -q "is not accessible" "$log" && [ -z "${ARBOR_TAKE_RETRIED:-}" ]; then
    echo "the saved Mirror chat is gone: adopting the closest existing one and retrying once" >&2
    rm -f "$conv"; rm -f "$log"
    ARBOR_TAKE_RETRIED=1 exec "$0" "$take" "$out" "$conv"
  fi
  rm -f "$log"; exit 1
fi
rm -f "$log"
ffprobe -v error -show_entries format=duration -of csv=p=0 "$out_abs"
