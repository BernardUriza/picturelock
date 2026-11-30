# Security

## Secrets — never commit them

Credentials (API keys, tokens, passwords) **never** go in the repo: not in
`.claude/`, not in memory files, not in committed `.env` files, not hardcoded in
source. Keep them outside every repository (e.g. `~/.secrets/`, one file per
secret, `chmod 600`) and hand them to the tools through the environment.

## What the tools read

| Variable | Used by | Purpose |
|---|---|---|
| `AZURE_OPENAI_TTS_KEY` | `picturelock/gen-voiceover-tts.mjs --azure` | TTS through an Azure-OpenAI-compatible gateway (`--endpoint`, `--deployment`) |
| `SUSURRO_KEY` (or `~/.secrets/susurro-key-picturelock.txt`) | `picturelock transcribe`, `split-take` (via `escucha`) | Whisper through the Susurro gateway |

```bash
export AZURE_OPENAI_TTS_KEY=...        # from your own secret store
node picturelock/gen-voiceover-tts.mjs <script-module.js> <out-dir> \
  --azure --endpoint https://<your-gateway>/ --deployment tts
```

Never echo a key into logs, never paste it into a committed file.

## Before every commit

The repository is public. `gitleaks protect --staged` must pass, and nothing under
the ignored content paths (per-video files, research, renders, recordings, the
gallery) may be force-added.
