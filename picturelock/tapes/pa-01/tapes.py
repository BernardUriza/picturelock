"""pa-01 terminal footage: segs.json -> one VHS tape per segment (charmbracelet/vhs, `brew install vhs`).

Working dir is /tmp/pa01 (rc.sh, common.tape, respuesta.txt and gen/ live there; the hook fixture is
/tmp/demo/largo.json = fixture-largo.json). Render: `python3 tapes.py && vhs tapes/<seg>.tape`, then
`uv run python assemble.py` (from picturelock/) builds the silent timeline + voiceover/pa-01-cut/manifest.json.
rc.sh gives a clean bash (PS1='$ ', no history) in the repo; `claude` there replays the real `claude -p`
answer captured on 2026-11-16 (respuesta.txt) so the take is deterministic and shows no account UI.
"""
import json
T = "/tmp/pa01/tapes"
segs = json.load(open("/tmp/pa01/gen/segs.json"))
pre = {"b6b": ['Type "cd picturelock && clear"', 'Enter', 'Sleep 300ms']}
for name, steps in segs.items():
    fs = next((x[1] for x in steps if x[0] == "font"), 34)
    head = open("/tmp/pa01/common.tape").read().replace("Set FontSize 34", f"Set FontSize {fs}").rstrip().split("\n")
    hide = head.index("Hide")
    L = [f'Output "/tmp/pa01/out/{name}.mp4"'] + head[:hide] + ['Set TypingSpeed 35ms'] + head[hide:]
    if name in pre:
        i = L.index('Show'); L[i:i] = pre[name]
    for s in steps:
        if s[0] == "type":
            assert '`' not in s[1], name
            L.append("Type `" + s[1] + "`")
        elif s[0] == "enter":
            L.append("Enter")
        elif s[0] == "sleep":
            L.append(f"Sleep {int(s[1]*1000)}ms")
        elif s[0] == "font":
            pass
        elif s[0] == "speed":
            L.append(f"Set TypingSpeed {s[1]}")
    open(f"{T}/{name}.tape", "w").write("\n".join(L) + "\n")
print("ok")
