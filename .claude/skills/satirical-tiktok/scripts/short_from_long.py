#!/usr/bin/env python3
"""A teaser Short from a finished 16:9 video, without a new full take (skill §5a, Bernard 2026-10-15).

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/short_from_long.py <id> \
        --phrases 0,1,2,3 --closing "Eso es sólo el capítulo 1. Los recibos completos están en el video del canal." \
        [--suffix short] [--open 000-d0-mayor-coldopen] [--inserts 04-amlo-2022,13-sheinbaum-2026] [--tempo 1.1] [--force]

--open names one insert of the long video that plays from beat 0, before the first kept phrase (a cold open:
the Short opens on the politician's face and voice, Bernard 2026-12-05). Its quote card becomes the hook
(@s00+shot), so render_target must not burn a cover over it.

Writes:
  script-<id>-<suffix>.js        the kept phrases with their ORIGINAL ids and text (their recorded audio
                                 is reused), plus the closing phrase as the next id; provisional slots
                                 on the 72 BPM grid (regrid fits them to the audio).
  voiceover/<id>-<suffix>-demo/  the kept phrases copied from voiceover/<id>-demo (audio, transcripts,
                                 manifest at the long video's tempo). The closing phrase is NOT there
                                 yet: it is recorded as a patch take (commands printed at the end).
  shots/<id>-<suffix>.json       a STUB (format phone): the chosen inserts of the long video with their
                                 clip spans and credits, between "todo" placeholders for the stills
                                 (one per kept phrase) that must be replaced by gallery ids ≥ 1800 px
                                 tall before stills_to_clips (it refuses a "todo" shot).
  cards/<id>-<suffix>.json       hook = the long video's youtube hook (rewrite it as the accusation),
                                 the title card on the phrase that names it, one «quote» card per
                                 insert (copied from the long cards, re-anchored), and the closing
                                 question + "el video completo está en el canal" on the last phrase.

Why: the Nacer Short (2026-10-15) was assembled by hand in four steps (script by hand, manifest copied
with a Python one-liner, retempo refusing the patched phrase because the manifest already said 1.1,
cards re-anchored twice) and came out at 70 s before two phrases were pruned. The budget check here
says up front whether the pick fits in 60 s. Every Short of the series reuses the long video's voice:
one Arbor turn per teaser, the closing line only.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

BEAT = 60 / 72
WPS, AIR = 2.3, 0.7  # provisional slot: words / 2.3 + 0.7 s, rounded up to beats
LIMIT_S = 60.0


def load_script(path: Path) -> dict:
    """Import the ES module with node and return its single exported object."""
    js = f"import('{path.resolve()}').then(m=>process.stdout.write(JSON.stringify(Object.values(m)[0])))"
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def slot_beats(text: str) -> int:
    return math.ceil((len(text.split()) / WPS + AIR) / BEAT - 1e-9)


def js_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("id")
    ap.add_argument("--phrases", required=True, help="comma list of phrase ids of script-<id>.js to keep, in order")
    ap.add_argument("--closing", required=True, help="the one new phrase (points to the full video)")
    ap.add_argument("--suffix", default="short")
    ap.add_argument("--inserts", default="", help="comma list of insert shot names of shots/<id>.json, in order; "
                    "each is placed after the kept phrase that precedes it in the long video")
    ap.add_argument("--open", default="", help="insert shot name of shots/<id>.json played from beat 0 (cold open)")
    ap.add_argument("--tempo", type=float, default=None, help="voice tempo (default: the long bundle's)")
    ap.add_argument("--force", action="store_true", help="overwrite an existing script/bundle/shots/cards")
    a = ap.parse_args()

    lid, sid = a.id, f"{a.id}-{a.suffix}"
    script_in, script_out = Path(f"script-{lid}.js"), Path(f"script-{sid}.js")
    bundle_in, bundle_out = Path(f"voiceover/{lid}-demo"), Path(f"voiceover/{sid}-demo")
    shots_in, shots_out = Path(f"shots/{lid}.json"), Path(f"shots/{sid}.json")
    cards_in, cards_out = Path(f"cards/{lid}.json"), Path(f"cards/{sid}.json")
    for p in (script_in, bundle_in / "manifest.json", shots_in):
        if not p.exists():
            sys.exit(f"missing {p}: the long video must be split and rendered first")
    for p in (script_out, bundle_out, shots_out, cards_out):
        if p.exists() and not a.force:
            sys.exit(f"{p} exists; pass --force to overwrite")

    long = load_script(script_in)
    by_id = {int(p["id"]): p for p in long["phrases"]}
    keep = [int(x) for x in a.phrases.split(",") if x.strip()]
    missing = [i for i in keep if i not in by_id]
    if missing:
        sys.exit(f"phrase ids not in {script_in}: {missing}")
    new_id = max(by_id) + 1

    man = json.loads((bundle_in / "manifest.json").read_text())
    rec = {int(p["id"]): p for p in man["phrases"]}
    tempo = a.tempo or float(man.get("tempo", 1.0))

    shots = json.loads(shots_in.read_text())["shots"]
    ins_names = [x for x in a.inserts.split(",") if x.strip()]
    ins_by_name = {s["name"]: s for s in shots}
    bad = [n for n in ins_names + ([a.open] if a.open else []) if n not in ins_by_name or "clip" not in ins_by_name[n]]
    if bad:
        sys.exit(f"not inserts of {shots_in}: {bad}")

    # Which kept phrase does each insert follow? The insert sits after the last long-video phrase whose
    # slot ends before the insert starts (cumulative beats of the long shot list).
    starts, t = {}, 0.0
    for s in shots:
        starts[s["name"]] = t
        t += s["beats"] * BEAT
    after: dict[int, list[str]] = {}
    for n in ins_names:
        # script slots are rounded to the millisecond (31.667 vs the grid's 31.6667): 0.01 s slack,
        # the same tolerance regrid uses
        prev = [p for p in long["phrases"] if float(p["end"]) <= starts[n] + 0.01]
        if not prev:
            sys.exit(f"insert {n} starts before any phrase")
        host = int(prev[-1]["id"])
        if host not in keep:
            sys.exit(f"insert {n} follows phrase {host} in the long video, which is not kept; keep it or drop the insert")
        after.setdefault(host, []).append(n)

    # ---- budget: recorded audio at the tempo + air + inserts, against 60 s
    voice = sum(float(rec[i]["recordedDurationSeconds"]) for i in keep if i in rec) * float(man.get("tempo", 1.0)) / tempo
    closing_est = len(a.closing.split()) / WPS / tempo
    ins_s = sum(ins_by_name[n]["beats"] * BEAT for n in ins_names + ([a.open] if a.open else []))
    est = 2 * BEAT + voice + closing_est + AIR * (len(keep) + 1) + ins_s + 3 * BEAT
    print(f"budget: voice {voice:.1f}s (+ closing ≈{closing_est:.1f}s) + inserts {ins_s:.1f}s + air ≈ {est:.1f}s "
          f"of {LIMIT_S:.0f}s -> {'fits' if est <= LIMIT_S else 'OVER: drop a phrase or an insert'}")
    not_rec = [i for i in keep if i not in rec]
    if not_rec:
        sys.exit(f"kept phrases without recorded audio in {bundle_in}: {not_rec}")

    # ---- script
    open_beats = ins_by_name[a.open]["beats"] if a.open else 0
    beat = open_beats + 2
    lines, slots = [], {}
    for i in keep:
        p = by_id[i]
        b = slot_beats(p["text"])
        slots[i] = (beat * BEAT, (beat + b) * BEAT)
        lines.append(f'    {{ id: {i}, start: {beat * BEAT:.3f}, end: {(beat + b) * BEAT:.3f}, cue: {js_str(p.get("cue", ""))},\n'
                     f'      text: {js_str(p["text"])} }},')
        beat += b
        for n in after.get(i, []):
            beat += ins_by_name[n]["beats"]
    b = slot_beats(a.closing)
    slots[new_id] = (beat * BEAT, (beat + b) * BEAT)
    lines.append(f'    {{ id: {new_id}, start: {beat * BEAT:.3f}, end: {(beat + b) * BEAT:.3f}, cue: "GATO · cierre → video completo.",\n'
                 f'      text: {js_str(a.closing)} }},')
    beat += b
    total = beat + (-beat) % 4
    const = re.sub(r"[^A-Z0-9]", "_", sid.upper())
    ins_doc = "\n".join(f" *   INSERT {n}: {Path(ins_by_name[n]['clip']['src']).name} "
                        f"{ins_by_name[n]['clip']['from']}-{ins_by_name[n]['clip'].get('to', '')} ({ins_by_name[n]['beats']} beats) after phrase {h}"
                        for h, ns in after.items() for n in ns)
    if a.open:
        o = ins_by_name[a.open]
        ins_doc = (f" *   COLD OPEN {a.open}: {Path(o['clip']['src']).name} {o['clip']['from']}-{o['clip'].get('to', '')} "
                   f"({o['beats']} beats) from beat 0\n" + ins_doc).rstrip("\n")
    script_out.write_text(f"""/**
 * {sid.upper()} — teaser Short of the 16:9 "{lid}" (skill §5a; short_from_long.py, slots provisional).
 * Phrases {', '.join(map(str, keep))} keep their ids and text from script-{lid}.js (recorded audio reused);
 * phrase {new_id} is Short-only and is recorded as a patch take in the same Mirror chat.
{ins_doc or ' *   (no inserts)'}
 * Grid 72 BPM; {total} beats = {total // 4} bars = {total * BEAT:.3f} s before the regrid. Target ≤ 60 s.
 */
export const {const} = {{
  id: "{sid}-demo",
  videoFile: "trimmed.mp4",
  videoDuration: {total * BEAT:.3f},
  phrases: [
{chr(10).join(lines)}
  ],
}};
""")

    # ---- bundle: copy the kept phrases
    if bundle_out.exists():
        shutil.rmtree(bundle_out)
    bundle_out.mkdir(parents=True)
    out_phrases = []
    for i in keep:
        p = dict(rec[i])
        p["start"], p["end"] = slots[i]
        out_phrases.append(p)
        for f in bundle_in.glob(f"phrase-{i:02d}.*"):
            shutil.copy(f, bundle_out)
    (bundle_out / "manifest.json").write_text(json.dumps(
        {"clip": f"{sid}-demo", "source": man.get("source"), "tempo": man.get("tempo", 1.0),
         "from": str(bundle_in), "phrases": out_phrases}, ensure_ascii=False, indent=1))

    # ---- shots stub
    stub_with_ins = []
    if a.open:
        src = ins_by_name[a.open]
        stub_with_ins.append({"name": "", "base": a.open.split("-", 1)[1], "clip": src["clip"], "credit": src.get("credit"),
                              "quiet": True, "beats": src["beats"], "_long": a.open})
    for k, i in enumerate(keep):
        stub_with_ins.append({"name": "", "base": f"p{i}", "todo": f"still for phrase {i} (gallery id, ≥ 1800 px tall)",
                              "beats": (2 if k == 0 else 0) + slot_beats(by_id[i]["text"]), "zoom": "in" if k % 2 == 0 else "out"})
        for n in after.get(i, []):
            src = ins_by_name[n]
            stub_with_ins.append({"name": "", "base": n.split("-", 1)[1], "clip": src["clip"], "credit": src.get("credit"),
                                  "quiet": True, "beats": src["beats"], "_long": n})
    stub_with_ins.append({"name": "", "base": f"p{new_id}", "todo": f"still for the closing phrase {new_id}",
                          "beats": slot_beats(a.closing) + (total - beat), "zoom": "in"})
    for k, s in enumerate(stub_with_ins):
        s["name"] = f"{k:02d}-{s.pop('base')}"
    shots_out.write_text(json.dumps({"id": sid, "bpm": 72, "format": "phone",
                                     "shots": [{k: v for k, v in x.items() if k != "_long"} for x in stub_with_ins]}, ensure_ascii=False, indent=1) + "\n")

    # ---- cards
    cards_long = json.loads(cards_in.read_text()) if cards_in.exists() else {}
    hook = (cards_long.get("hook") or {}).get("youtube") or (cards_long.get("hook") or {}).get("tiktok") or f"{lid.upper()}@0+1.6"
    hook = re.sub(r"@.*$", "@0+1.6", hook)
    quote_cards = []
    for k, s in enumerate(stub_with_ins):
        if "clip" not in s:
            continue
        idx = s.pop("_long").split("-", 1)[0]  # the long's shot number, 2 or 3 digits
        for c in cards_long.get("cards", []):
            m = re.search(rf"@s{idx}((?:[+-][\d.]+)?\+shot)$", c)
            if m:
                quote_cards.append(c[:m.start()] + f"@s{k:02d}" + m.group(1))
        if k == 0 and a.open and not any(q.endswith("@s00+shot") for q in quote_cards):
            # the cold open's line is also used earlier in the long under another shot: reuse the long's hook text
            quote_cards.append(re.sub(r"@.*$", "@s00+shot", (cards_long.get("hook") or {}).get("youtube", "")))
    cards = [f"{lid.upper()}@p{keep[1] if len(keep) > 1 else keep[0]}+0.2+3", *quote_cards,
             f"¿Y A TI? CUÉNTALO EN LOS COMENTARIOS · EL VIDEO COMPLETO ESTÁ EN EL CANAL@p{new_id}+0.5+{slot_beats(a.closing) * BEAT - 1:.0f}"]
    cards_out.write_text(json.dumps({
        "id": sid,
        "_doc": "Teaser Short (short_from_long.py). hook = the ACCUSATION in 3-7 words (rewrite it); last card = question + "
                "pointer to the full video; the cat on the hook, the return from each insert and the close, left edge only.",
        "hook": {"tiktok": hook, "youtube": hook} if not a.open else
                {t: next(q for q in quote_cards if q.endswith("@s00+shot")) for t in ("tiktok", "youtube")},
        "cards": [c for c in cards if not (a.open and c.endswith("@s00+shot"))],
        # the cat: the hook, the phrase that RETURNS from each insert, the close (dedup, in order)
        "mascot": {"phrases": [[p] for p in dict.fromkeys(
            [keep[0], *[(keep + [new_id])[keep.index(h) + 1] for h in after], new_id])]},
    }, ensure_ascii=False, indent=1) + "\n")

    S = "../.claude/skills/satirical-tiktok/scripts"
    ctx = keep[-1]
    print(f"""wrote {script_out}, {bundle_out}/ ({len(keep)} phrases), {shots_out} (stub), {cards_out}
next:
  1. {shots_out}: replace every "todo" with a gallery id (≥ 1800 px tall; fetch-commons --min-height 1800) and look at the crops.
  2. the closing phrase, one Arbor turn in the same Mirror chat:
     node {S}/phrases.mjs {script_out} take --ids {ctx},{new_id} > <scratch>/take-{sid}-p{new_id}.txt
     ARBOR_DIR=<fix checkout> {S}/arbor_take.sh <scratch>/take-{sid}-p{new_id}.txt voiceover/takes/{sid}-p{new_id}.mp3
     node {S}/phrases.mjs {script_out} json --ids {ctx},{new_id} > <scratch>/phrases-{sid}-p{new_id}.json
     uv run picturelock split-take --take voiceover/takes/{sid}-p{new_id}.mp3 --phrases <scratch>/phrases-{sid}-p{new_id}.json --keep {new_id} --into {bundle_out} --language es
     python3 -I {S}/retempo.py {bundle_out} --tempo 1.0 && python3 -I {S}/retempo.py {bundle_out} --tempo {tempo}   # the patch lands at 1.0; reset, then re-time all
  3. python3 -I {S}/regrid.py {script_out} {shots_out} {bundle_out}/manifest.json --shots-per-phrase {','.join(['1'] * (len(keep) + 1))} --margin 0.5
     then stills_to_clips, music_from_shots --sfx-out --force, picturelock run, verify_render --upto trimmed, unborn, transcribe,
     mix-audio --inserts, loudnorm, render_target {sid} tiktok, verify_render {sid}. Keep it ≤ 60 s: the regrid prints the length.""")
    return 0


if __name__ == "__main__":
    sys.exit(main())
