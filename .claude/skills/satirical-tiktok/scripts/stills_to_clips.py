#!/usr/bin/env python3
"""Gallery stills -> Ken Burns clips on the beat grid (recordings_<id>/), vertical or 16:9.

Usage (from picturelock/):
    python3 -I ../.claude/skills/satirical-tiktok/scripts/stills_to_clips.py shots/<id>.json

shots/<id>.json:
    {"id": "vidanta", "bpm": 72, "format": "phone",       # "phone" (default) | "youtube"
     "shots": [{"name": "01-vencejos", "gallery": "d88e4e2c9964", "beats": 6,
                "cx": 0.5, "zoom": "in", "credit": null}, ...]}

- frames = beats * fps * 60 / bpm, and must be a whole number (72 BPM at 30 fps =
  25 frames/beat); the script refuses a grid that rounds.
- format: "phone" = 1178x2556 (the old default), "youtube" = 1920x1080.
- cx = horizontal centre of the crop (0..1) — put the subject in frame. cy = the vertical
  centre (default 0.5); it matters in 16:9, where a portrait or square still loses its top
  and bottom instead of its sides.
- fit = true: the WHOLE still, centred over a blurred, darkened copy of itself, instead of a
  crop. For a tower or any still much taller than the frame (16:9 kept a third of the
  Millennium Tower); cx/cy are ignored.
- zoom = "in" | "out" (alternate them); 1.0 <-> 1.2 over the shot, like Tulum.
- "file": "<path>" instead of "gallery" takes a local still that must NOT enter the gallery
  (a receipt card from receipt_card.py, a redacted document); its size is probed with ffprobe.
- credit = text burned small in the upper third when the author asks for it
  (e.g. "© Peter Potrowl"); null otherwise. On an insert it is the attribution
  ("Milenio · sep-2022").
- A 16:9 insert with a quote card in cards/<id>.json ("«QUOTE»@s09+shot") is scaled to 70 % of the
  frame, bottom-centred over its own blur, so the card on the top band never covers the speaker.
- "clip": {"src": "<video>", "from": <seconds>[, "to": <seconds>]} instead of "gallery"/"file" makes the shot an
  INSERT: beats × frames-per-beat of the real source video from `from`, letterboxed into the
  frame (no Ken Burns, no zoom), plus its original audio cut to the same span as
  `<name>.wav`. "to" ends the AUDIO at the quote's last word (faded, then silence) while the
  picture runs on to the whole beat: a quote is never a whole number of beats, and the next
  word in the source must not leak in. Every insert is listed in `recordings_<id>/inserts.json` with its place in
  trimmed.mp4 (`[{"audio", "start", "end"}]`) for `picturelock mix-audio --inserts`, which plays
  that audio leveled to the narration and silences the bed under it. No phrase may cover an
  insert: it sits in the gap between two slots (regrid.py keeps it there at its own length).
  The source stays outside the repo ($VIDEOPIPE_PRIVATE/<id>/src/); its key is its
  size + mtime, not a hash of a 1 GB newscast.
- "meme": true on an insert (a lore clip, corpus/lore.md) keeps the music bed playing under it, ducked
  MEME_BED_DB (-6 dB) instead of silenced; "bed_db": <negative dB> sets the duck on any insert. Both go
  to inserts.json as "bed_db" (Bernard, 2026-11-16: «que la música no se detenga»). A plain politician
  insert still silences the bed: the quote is the evidence and the bed's return is the accent.
- "cat": "watch" on an insert (a meme aimed at Catbor) makes `picturelock mascot` slide the cat in for that
  shot, quiet, half-lidded, looking at the speaker, in the free band: "cat_pos": "below" (default) or
  "above" the letterboxed clip on a vertical frame, the bottom-left corner on 16:9. A meme that speaks
  FOR us gets no cat.
- "clip": {...} plus "broll": true is NOT an insert: a silent excerpt of a public video (a YouTube
  tour, a Facebook reel) used like a still, under the narration, with its credit burned at the
  upper third like a still's. It stretches with its phrase (regrid counts it), keeps no audio
  and is not listed in inserts.json; the source must run at least beats x frames-per-beat
  past `from` (San Miguel 2, 2026-10-29: 15 b-roll shots were regridded as inserts).
  In 16:9 a card over it moves the picture below the card; `"card_over": true` keeps it full frame.
- "video": "<silent mp4>" instead of "gallery"/"file": a rendered shot (an animated diagram from
  `picturelock diagram`, build_diagrams/<name>-<format>.mp4) taken from its first frame, fitted to
  the frame, no Ken Burns; a source shorter than beats x frames-per-beat holds its last frame.
- "behind": {"src": "<video>", "from": <seconds>, "credit": "<text>"} on a "file" shot: a card or
  receipt on BEHIND_BG/BEHIND_BAND-dimmed footage instead of on black (Bernard, 2026-11-04: «imágenes
  detrás… con opacidad para que se pueda leer el texto»). A dark band runs behind the card's text. The card
  needs no alpha: it is blended by "lighten", and the band keeps the footage darker than any text. No Ken
  Burns: the footage moves. The credit is required, burned top right, like any b-roll. Under a card goes
  footage WITHOUT letters (no lower third, ticker, clock, bug): "crop_top"/"crop_bottom"/"crop_left"/
  "crop_right" inside "behind" (or on a b-roll shot) cut them away; "dim": 0.25 is the last resort, with
  "bg_text_ok": true on the shot. bg_text_check.py (run by verify_render) OCRs every card's background.
- First shot fades in 0.5 s, last shot fades out 2 s.
Re-running renders only the clips whose input changed: each clip has a sidecar
`<name>.mp4.hash` (the ffmpeg command, which carries the crop, zoom, frame count, fades and
credit, plus the SHA-256 of the source still), and a clip whose hash matches is skipped and
its sidecar touched (verify_render reads that as "checked against this shot list"). After a
patch take moves one phrase, only that phrase's shots (and the last one, if the bar padding
moved) are rendered again. It also deletes any .mp4 in recordings_<id>/ that is not in the
shot list; `picturelock run` then rebuilds trimmed.mp4.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import re
import sys
from pathlib import Path

FORMATS = {"phone": (1178, 2556), "youtube": (1920, 1080)}
FPS = 30
MEME_BED_DB = -6.0    # the bed under a "meme": true insert: down, never off. Measured on niebla-short-4
# (16-nov): -6 dB leaves it where the sidechain holds it under the narration (~-44 dB RMS), -10 sat 6 dB lower.
CAT_POS = ("below", "above")
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
# Every clip carries the SAME colour tags. A PNG card came out "unknown" while JPEG gallery
# shots came out tv/bt470bg; the stream-copy concat then changed tags mid-stream and ffmpeg 8
# re-initialised mix-audio's graph there, cutting the video at 19.1 s (El cambiazo, 2026-10-07).
# sidedata=mode=delete in every clip: iPhone footage carries HDR "ambient viewing" side data into the
# clip, and verify_render read it as a second set of colour tags (agua-mananera 2026-10-30).
COLOR_TAGS = ["-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709",
              "-color_trc", "bt709"]


def credit_text(credit: str, width: int, fontsize: int) -> tuple[str, str]:
    """The drawtext `text` for a credit plus the options it needs: a credit wider than its
    frame is broken at its « · » separators into lines that fit, right-aligned under one another.
    drawtext anchors the credit at x=w-tw-40, so a credit wider than the frame ran off the LEFT
    edge and lost its first words (amorr 2026-10-31: TD1/HC2 at 140 chars on 1920 px; a 59-char
    credit on a 1080 px Short, 2026-10-29). Width is estimated at 0.5 em per character (Arial,
    mixed case, measured 0.44 em) with the 40 px margins taken off."""
    text = credit.replace(":", r"\:").replace("'", "")
    max_chars = max(20, int((width - 80) / (0.5 * fontsize)))
    if len(text) <= max_chars:
        return text, ""
    lines: list[str] = []
    cur = ""
    for part in text.split(" · "):
        cand = part if not cur else f"{cur} · {part}"
        if cur and len(cand) > max_chars:
            lines.append(cur)
            cur = part
        else:
            cur = cand
    lines.append(cur)
    return "\n".join(lines), ":text_align=R:line_spacing=6"


def probe(path: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                          "stream=width,height", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    st = json.loads(out)["streams"][0]
    return st["width"], st["height"]


def start_inside(name: str, src: Path, t0: float) -> None:
    """Refuse footage whose `from` is at or past its end: ffmpeg -ss past the end next to a looped still waits
    forever for a frame (a card hung 81 min over an 8.5 s video asked from 13.5 s, 9-dic-2026)."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                         capture_output=True, text=True, check=True).stdout.strip()
    if out and t0 >= float(out) - 0.1:
        sys.exit(f"{name}: starts at {t0}s but {src.name} lasts {float(out):.2f}s")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def clip_key(cmd: list[str], src: Path) -> str:
    """Everything that decides a clip's frames: the command (output path included) + the still."""
    return hashlib.sha256((json.dumps(cmd) + "\0" + sha256(src)).encode()).hexdigest()


def insert_key(cmds: list[list[str]], src: Path) -> str:
    st = src.stat()
    return hashlib.sha256((json.dumps(cmds) + f"\0{st.st_size}:{st.st_mtime_ns}").encode()).hexdigest()


CARD_BAND_FG = 70  # % of a 16:9 frame left to a speaker with a quote card above him
CARD_SHOT = re.compile(r"@s(\d+)(?:[+-]\d+(?:\.\d+)?)?\+(?:\d+(?:\.\d+)?|shot)$", re.S)


def carded_shots(cards: list) -> set[int]:
    """The shot numbers that carry a card, from cards/<id>.json ("«QUOTE»@s09+shot")."""
    return {int(m[1]) for c in cards if isinstance(c, str) and (m := CARD_SHOT.search(c))}


CARD_ANY = re.compile(r"@(?:(?P<kind>[ps])(?P<id>\d+))?(?P<at>[+-]?\d+(?:\.\d+)?)?\+(?P<dur>\d+(?:\.\d+)?|shot)$", re.S)
MIN_CARD_OVERLAP = 0.5  # s; a card that only grazes a shot does not move its picture


def cards_over_shots(doc: dict, shots: list[dict], bpm: float, phrase_starts: dict[int, float]) -> set[str]:
    """Names of the shots any card sits on, whatever its anchor (Bernard, 2026-11-04: «siguen las
    letras tapando la cara de la gente»; only "@sNN" quote cards counted, so the name cards anchored
    to a phrase still landed on foreheads)."""
    beat, t, spans, by_number = 60 / bpm, 0.0, [], {}
    for s in shots:
        length = s["beats"] * beat
        spans.append((s["name"], t, t + length))
        if num := re.match(r"\d+", s["name"]):
            by_number[int(num[0])] = (t, length)
        t += length
    windows = []
    hook = doc.get("hook")
    for card in [*doc.get("cards", []), *(hook.values() if isinstance(hook, dict) else [hook] if hook else [])]:
        m = CARD_ANY.search(card) if isinstance(card, str) else None
        if not m:
            continue
        at, length = float(m["at"] or 0), None
        if m["kind"] == "p":
            if int(m["id"]) not in phrase_starts:
                continue
            at += phrase_starts[int(m["id"])]
        elif m["kind"] == "s":
            if int(m["id"]) not in by_number:
                continue
            start, length = by_number[int(m["id"])]
            at += start
        windows.append((at, at + (length if m["dur"] == "shot" else float(m["dur"]))))
    return {name for name, a, b in spans
            if any(min(b, w1) - max(a, w0) >= MIN_CARD_OVERLAP for w0, w1 in windows)}


def source_crop(d: dict) -> str:
    """ffmpeg crop of a footage source before it is fitted to the frame: "crop_top", "crop_bottom",
    "crop_left", "crop_right" (fractions) cut away the source's own text, such as a newscast's lower third
    and ticker or a creator's logo and «Suscríbete» bug (rule fondo-de-lamina-sin-letras, 2026-11-16).
    Read from the shot for b-roll and for an insert (a lore copy with a re-uploader's banner: Rivera,
    «www.informante.mx», multas 2026-11-29), and from "behind" for a card; bg_text_check.py OCRs the same crop."""
    t, b = float(d.get("crop_top", 0)), float(d.get("crop_bottom", 0))
    l, r = float(d.get("crop_left", 0)), float(d.get("crop_right", 0))
    if min(t, b, l, r) < 0 or t + b >= 0.9 or l + r >= 0.9:
        sys.exit(f"crop {t, b, l, r}: each edge >= 0 and less than 90 % cut per axis")
    return f"crop=iw*{1 - l - r:.3f}:ih*{1 - t - b:.3f}:iw*{l:.3f}:ih*{t:.3f}"


ZOOM_MAX = 0.2          # a long shot ends 20 % in (or starts there, for "out")
ZOOM_PER_SECOND = 0.02  # ...but never faster than this: a 2-beat still that zoomed 20 % in 1.7 s shook
SUPERSAMPLE = 4         # zoompan rounds its window to whole pixels; at 2x the picture stepped back and forth


def zoom_amount(n: int) -> float:
    """How far a still of n frames zooms: ZOOM_MAX on a long shot, less on a short one (same speed for all)."""
    return min(ZOOM_MAX, ZOOM_PER_SECOND * n / FPS)


def ken_burns(n: int, direction: str, W: int, H: int, crop: str | None) -> str:
    """The filter chain that turns one still into n frames of slow zoom, W x H.

    crop = the ffmpeg crop of the still's own pixels, or None for "fit" (the whole still, centred over a
    blurred, darkened copy of itself). Bernard, 2026-12-17, on osorio's first minute (six stills of 2-4 beats
    in a row): «empieza como a temblar la pantalla». Measured on those clips: the still's edge stepped 1 px
    backwards several times a second. Two causes, both here: zoompan positions its window in whole input
    pixels (so the input is SUPERSAMPLE times the output, and the error stays under a quarter pixel), and a
    fixed 20 % zoom on a 1.7 s shot is a lunge (so short shots zoom less, at the long shots' pace)."""
    amount = zoom_amount(n)
    step = amount / n
    z = f"min(1+{step:.6f}*on,{1 + amount:.4f})" if direction == "in" else f"max({1 + amount:.4f}-{step:.6f}*on,1)"
    SW, SH = W * SUPERSAMPLE, H * SUPERSAMPLE
    if crop is None:
        fh = SH * 92 // 100 // 2 * 2   # 4 % of air above and below at the zoom's widest
        fw = SW * 92 // 100 // 2 * 2   # ...and left/right: a WIDE still (a 16:9 cover in a phone frame,
        # halloween-short-2 2026-10-31) scaled to the full height overflowed the frame and was cropped,
        # exactly what "fit" exists to avoid; decrease bounds both sides. The backdrop is blurred small and
        # then enlarged: a blur looks the same and costs far less to compute.
        frame = (f"split=2[bg][fg];[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                 f"gblur=sigma=30,eq=brightness=-0.22:saturation=0.8,scale={SW}:{SH}[b];"
                 f"[fg]scale={fw}:{fh}:force_original_aspect_ratio=decrease[f];[b][f]overlay=(W-w)/2:(H-h)/2")
    else:
        frame = f"{crop},scale={SW}:{SH}"
    return f"{frame},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS}"


def bed_db(s: dict) -> float | None:
    """The bed's duck under an insert: "bed_db" as given, MEME_BED_DB for a "meme", else None
    (silent bed). Also checks the shot's "cat" flags, which only an insert may carry."""
    if s.get("cat") not in (None, "watch"):
        sys.exit(f"{s['name']}: \"cat\" must be \"watch\" (got {s['cat']!r})")
    if s.get("cat_pos", "below") not in CAT_POS:
        sys.exit(f"{s['name']}: \"cat_pos\" must be one of {CAT_POS} (got {s['cat_pos']!r})")
    if "bed_db" in s:
        db = float(s["bed_db"])
        if db >= 0:
            sys.exit(f"{s['name']}: bed_db {db} must be below 0 dB (it is a duck)")
        return db
    return MEME_BED_DB if s.get("meme") else None


def render_insert(s: dict, i: int, n_shots: int, n: int, out_dir: Path, W: int, H: int,
                  bed: float | None = None) -> Path:
    """One insert shot: the source video's frames + its audio, cut to exactly n frames.

    The sidecar also records ``bed`` (the insert's "bed_db" in inserts.json): it changes no
    pixel, so a change in "meme"/"bed_db" rewrites the sidecar without re-encoding, and says so,
    instead of "unchanged, skipped" over an inserts.json that changed under narrated."""
    src = Path(s["clip"]["src"]).expanduser()
    t0, dur = float(s["clip"]["from"]), n / FPS
    # A source shorter than its slot holds its last frame (agua-mananera 2026-10-30: a 3.37 s chant
    # in a 5-beat slot came out 24 frames short and the whole timeline with it).
    beside = s.get("beside")
    if beside:
        # The speaker, center-cropped to the left two thirds, and a vertical clip running beside him
        # (agua-mananera 2026-10-30, Bernard: «mientras estos políticos hablan, la marcha de la gente
        # gritando»). Its sound stays under the speaker at `gain`.
        side = Path(beside["src"]).expanduser()
        lw = W * 2 // 3
        vf = (f"[0:v]fps={FPS},tpad=stop_mode=clone:stop={n},scale=-2:{H},crop={lw}:{H},setsar=1[l];"
              f"[1:v]fps={FPS},scale={W - lw}:{H}:force_original_aspect_ratio=increase,"
              f"crop={W - lw}:{H},setsar=1[r];[l][r]hstack=inputs=2")
        if beside.get("credit"):
            fs = round(min(W, H) * 0.022)
            text, opts = credit_text(beside["credit"], W - lw, fs)
            vf += (f",drawtext=fontfile={FONT}:text='{text}':x={lw}+(({W - lw})-tw)/2:y=40:"
                   f"fontsize={fs}:fontcolor=white@0.85:box=1:boxcolor=black@0.55:boxborderw=10{opts.replace(':text_align=R', ':text_align=C')}")
    elif W > H and s.get("carded"):
        # The quote card sits on the top 30 % (burn_subtitles card_y): the speaker goes below it, not
        # under it (preventa ~125 s: a 3-line card cut Flores Saldívar's forehead; a viewer, 2026-11-04).
        fh = H * CARD_BAND_FG // 100
        vf = (f"fps={FPS},{source_crop(s)},tpad=stop_mode=clone:stop={n},split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"boxblur=40:2,eq=brightness=-0.25[bg];[b]scale=-2:{fh}[fg];"
              f"[bg][fg]overlay=(W-w)/2:H-h,setsar=1")
    elif s.get("backdrop") == "blur":
        # A vertical clip in a 16:9 frame: itself, blurred, fills the pillarbox instead of black.
        vf = (f"fps={FPS},{source_crop(s)},tpad=stop_mode=clone:stop={n},split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"boxblur=40:2,eq=brightness=-0.15[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
              f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")
    else:
        vf = (f"fps={FPS},{source_crop(s)},tpad=stop_mode=clone:stop={n},scale={W}:{H}:force_original_aspect_ratio=decrease,"
              f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1")
    if i == 0:
        vf += ",fade=t=in:st=0:d=0.5"
    if i == n_shots - 1:
        vf += f",fade=t=out:st={dur - 2:.3f}:d=2"
    if s.get("credit"):
        # Bottom-right: the quote card sits on top and narration captions are off during an
        # insert; top-left collided with a two-line quote card (Zapotillo, 2026-10-09). Sized from the
        # short side: H * 0.03 on a 1080x1920 Short is 58 px; a credit wider than the frame wraps (credit_text).
        fs = round(min(W, H) * 0.03)
        text, opts = credit_text(s["credit"], W * 2 // 3 if beside else W, fs)
        right = f"{W * 2 // 3}-tw-40" if beside else "w-tw-40"
        vf += (f",drawtext=fontfile={FONT}:text='{text}':x={right}:y=h-th-40:fontsize={fs}:"
               f"fontcolor=white@0.85:box=1:boxcolor=black@0.55:boxborderw=12{opts}")
    vf += ",sidedata=mode=delete,scale=out_range=tv:out_color_matrix=bt709,format=yuv420p"
    out = out_dir / f"{s['name']}.mp4"
    wav = out_dir / f"{s['name']}.wav"
    if beside:
        vcmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-i", str(src),
                "-stream_loop", "-1", "-ss", f"{float(beside.get('from', 0)):.3f}", "-i", str(side),
                "-filter_complex", vf, "-frames:v", str(n), "-an", "-c:v", "libx264", "-crf", "18",
                *COLOR_TAGS, str(out)]
    else:
        vcmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-i", str(src), "-vf", vf,
                "-frames:v", str(n), "-an", "-c:v", "libx264", "-crf", "18", *COLOR_TAGS, str(out)]
    said = min(dur, float(s["clip"].get("to", t0 + dur)) - t0)
    if said <= 0:
        sys.exit(f"{s['name']}: clip 'to' must come after 'from'")
    if said < dur:
        af = f"afade=t=out:st={max(0.0, said - 0.12):.3f}:d=0.12,apad=whole_dur={dur:.3f}"
    else:
        af = "anull"
    acmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-t", f"{said:.3f}", "-i", str(src),
            "-vn", "-ac", "2", "-ar", "48000", "-af", af, str(wav)]
    if beside and beside.get("gain"):
        acmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-t", f"{said:.3f}", "-i", str(src),
                "-stream_loop", "-1", "-ss", f"{float(beside.get('from', 0)):.3f}", "-t", f"{dur:.3f}", "-i", str(side),
                "-filter_complex", f"[0:a]aformat=channel_layouts=stereo,aresample=48000,{af}[s];"
                f"[1:a]aformat=channel_layouts=stereo,aresample=48000,volume={float(beside['gain'])},"
                f"afade=t=in:d=0.3,afade=t=out:st={max(0.0, dur - 0.4):.3f}:d=0.4[m];"
                "[s][m]amix=inputs=2:duration=first:normalize=0",
                "-vn", "-ac", "2", "-ar", "48000", str(wav)]
    sidecar = out.with_name(out.name + ".hash")
    render_key = insert_key([vcmd, acmd], src) + (insert_key([], side) if beside else "")
    key = f"{render_key} bed={bed}"
    if out.exists() and wav.exists() and sidecar.exists():
        old = sidecar.read_text().strip()
        if old == key:
            sidecar.touch()
            print(f"{out}  {n} frames  unchanged, skipped")
            return wav
        if old.split(" bed=")[0] == render_key:  # same pixels and sound, another bed under it
            sidecar.write_text(key + "\n")
            print(f"{out}  {n} frames  unchanged; bed_db now {bed} (inserts.json: rerun mix-audio)")
            return wav
    subprocess.run(vcmd, check=True)
    subprocess.run(acmd, check=True)
    sidecar.write_text(key + "\n")
    print(f"{out}  {n} frames  (insert {src.name} from {t0:.2f}s)")
    return wav


def render_broll(s: dict, i: int, n_shots: int, n: int, out_dir: Path, W: int, H: int) -> None:
    """A silent b-roll excerpt: n frames of the source from `from`, fitted, credit like a still's."""
    src = Path(s["clip"]["src"]).expanduser()
    t0 = float(s["clip"]["from"])
    start_inside(s["name"], src, t0)
    # "crop_bottom": 0.2 drops the source's own lower third, which our caption would land on (source_crop).
    crop = source_crop(s)
    # "card_over": true keeps the frame full under a card: footage with nobody speaking (a game plate),
    # where shrinking a whole shot for a 3 s card costs more than the card covers (Outlast 2, 2026-11-04).
    if W > H and s.get("carded") and not s.get("card_over"):  # same layout as a carded insert
        fh = H * CARD_BAND_FG // 100
        vf = (f"fps={FPS},{crop},tpad=stop_mode=clone:stop={n},split[a][b];"
              f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:2,"
              f"eq=brightness=-0.25[bg];[b]scale=-2:{fh}[fg];[bg][fg]overlay=(W-w)/2:H-h,setsar=1")
    else:
        vf = (f"fps={FPS},{crop},scale={W}:{H}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H},setsar=1,tpad=stop_mode=clone:stop={n}")
    if i == 0:
        vf += ",fade=t=in:st=0:d=0.5"
    if i == n_shots - 1:
        vf += f",fade=t=out:st={n / FPS - 2:.3f}:d=2"
    if s.get("credit"):
        fs = 30 if H > W else round(H * 0.026)
        text, opts = credit_text(s["credit"], W, fs)
        vf += (f",drawtext=fontfile={FONT}:text='{text}':x=w-tw-40:y=h*0.30:fontsize={fs}:"
               f"fontcolor=white@0.75:shadowcolor=black@0.6:shadowx=2:shadowy=2{opts}")
    vf += ",sidedata=mode=delete,scale=out_range=tv:out_color_matrix=bt709,format=yuv420p"
    out = out_dir / f"{s['name']}.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-i", str(src), "-vf", vf, "-frames:v", str(n),
           "-an", "-c:v", "libx264", "-crf", "18", *COLOR_TAGS, str(out)]
    sidecar = out.with_name(out.name + ".hash")
    key = insert_key([cmd], src)
    if out.exists() and sidecar.exists() and sidecar.read_text().strip() == key:
        sidecar.touch()
        print(f"{out}  {n} frames  unchanged, skipped")
        return
    subprocess.run(cmd, check=True)
    sidecar.write_text(key + "\n")
    print(f"{out}  {n} frames  (b-roll {src.name} from {t0:.2f}s)")


BEHIND_BG = 0.62  # footage brightness outside the band
BEHIND_BAND = 0.60  # black over the footage behind the text: 0.62 x 0.40 tops out at 63/255
BEHIND_PAD = 0.04  # band margin above and below the text, as a fraction of the frame height
CARD_BG_TOLERANCE = 8  # a card pixel this close to its corner colour is background


def text_band(card: Path, H: int) -> tuple[int, int]:
    """Top and height, in a frame H tall, of the band that covers everything drawn on the card."""
    iw, ih = probe(card)
    gray = subprocess.run(["ffmpeg", "-v", "error", "-i", str(card), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                          capture_output=True, check=True).stdout
    bg = gray[0]
    rows = [y for y in range(ih) if (r := gray[y * iw:(y + 1) * iw])
            and (max(r) - bg > CARD_BG_TOLERANCE or bg - min(r) > CARD_BG_TOLERANCE)]
    if not rows:
        sys.exit(f"{card}: the card is blank")
    scale = H / ih
    pad = round(H * BEHIND_PAD)
    top = max(0, round(rows[0] * scale) - pad)
    return top, min(H - top, round((rows[-1] + 1 - rows[0]) * scale) + 2 * pad)


def render_behind(s: dict, card: Path, i: int, n_shots: int, n: int, out_dir: Path, W: int, H: int) -> None:
    """A card over dimmed footage: see "behind" in the module docstring."""
    behind = s["behind"]
    if not behind.get("credit"):
        sys.exit(f"{s['name']}: footage behind a card needs its credit")
    src = Path(behind["src"]).expanduser()
    start_inside(s["name"], src, float(behind["from"]))
    top, height = text_band(card, H)
    k = BEHIND_BG
    fs = round(H * 0.026) if W > H else 30
    text, opts = credit_text(behind["credit"], W, fs)
    if "dim" in behind:  # the last resort: footage whose letters cannot be avoided, dimmed past reading.
        # It must also carry "bg_text_ok": true on the shot, or bg_text_check.py fails it.
        k = float(behind["dim"])
    vf = (f"[0:v]fps={FPS},{source_crop(behind)},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
          f"tpad=stop_mode=clone:stop={n},format=gbrp,colorchannelmixer=rr={k}:gg={k}:bb={k},format=yuv444p,"
          f"drawbox=x=0:y={top}:w={W}:h={height}:color=black@{BEHIND_BAND}:t=fill,format=gbrp[bg];"
          f"[1:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,format=gbrp[card];"
          f"[bg][card]blend=all_mode=lighten:shortest=1,"
          f"drawtext=fontfile={FONT}:text='{text}':x=w-tw-40:y=40:fontsize={fs}:"
          f"fontcolor=white@0.75:shadowcolor=black@0.6:shadowx=2:shadowy=2{opts}")
    if i == 0:
        vf += ",fade=t=in:st=0:d=0.5"
    if i == n_shots - 1:
        vf += f",fade=t=out:st={n / FPS - 2:.3f}:d=2"
    vf += ",sidedata=mode=delete,scale=out_range=tv:out_color_matrix=bt709,format=yuv420p"
    out = out_dir / f"{s['name']}.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{float(behind['from']):.3f}", "-i", str(src),
           "-loop", "1", "-framerate", str(FPS), "-i", str(card), "-filter_complex", vf, "-frames:v", str(n),
           "-an", "-c:v", "libx264", "-crf", "18", *COLOR_TAGS, str(out)]
    sidecar = out.with_name(out.name + ".hash")
    key = clip_key(cmd, card) + insert_key([], src)
    if out.exists() and sidecar.exists() and sidecar.read_text().strip() == key:
        sidecar.touch()
        print(f"{out}  {n} frames  unchanged, skipped")
        return
    subprocess.run(cmd, check=True)
    sidecar.write_text(key + "\n")
    print(f"{out}  {n} frames  ({card.name} over {src.name} from {behind['from']}s)")


def refresh_diagram(src: Path, n: int) -> None:
    """Re-render build_diagrams/<name>-<fmt>.mp4 from diagrams/<name>.json when it is stale, and
    refuse one longer than its n-frame shot: the cut lands mid-animation, on a number still
    counting (agua-mananera 2026-10-30: a 14-beat bars spec in an 11-beat slot froze 3,416.0
    for 3,473.8).

    `picturelock diagram` is idempotent (its .hash covers spec + templates), so this is a no-op
    when the MP4 is current. Without it a template fix never reached the video: agua-mananera
    (2026-10-30) shipped bars rendered before the decimals fix while its --still PNG looked right."""
    if src.parent.name != "build_diagrams":
        return
    name, _, fmt = src.stem.rpartition("-")
    spec = Path("diagrams") / f"{name}.json"
    if name and spec.exists():
        subprocess.run(["uv", "run", "picturelock", "diagram", str(spec), "-f", fmt], check=True)
        frames = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets",
                                     "-show_entries", "stream=nb_read_packets", "-of", "default=nw=1:nk=1", str(src)],   # csv=p=0 printed "350," on the backdrop renders
                                    capture_output=True, text=True, check=True).stdout.strip())
        if frames > n:
            sys.exit(f"{src}: {frames} frames in a {n}-frame shot, cut mid-animation. "
                     f"Set \"beats\" in {spec} to the shot's beats.")


def render_video_shot(s: dict, i: int, n_shots: int, n: int, out_dir: Path, W: int, H: int) -> None:
    """A silent video shot (an animated diagram): n frames from its start, fitted to the frame.

    A source shorter than the shot holds its last frame; no zoom (the diagram already moves)."""
    src = Path(s["video"])
    refresh_diagram(src, n)
    vf = (f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=decrease,"
          f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x101216,setsar=1,tpad=stop_mode=clone:stop={n}")
    if i == 0:
        vf += ",fade=t=in:st=0:d=0.5"
    if i == n_shots - 1:
        vf += f",fade=t=out:st={n / FPS - 2:.3f}:d=2"
    vf += ",sidedata=mode=delete,scale=out_range=tv:out_color_matrix=bt709,format=yuv420p"
    out = out_dir / f"{s['name']}.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", vf, "-frames:v", str(n), "-an",
           "-c:v", "libx264", "-crf", "18", *COLOR_TAGS, str(out)]
    sidecar = out.with_name(out.name + ".hash")
    key = clip_key(cmd, src)
    if out.exists() and sidecar.exists() and sidecar.read_text().strip() == key:
        sidecar.touch()
        print(f"{out}  {n} frames  unchanged, skipped")
        return
    subprocess.run(cmd, check=True)
    sidecar.write_text(key + "\n")
    print(f"{out}  {n} frames  (video {src.name})")


def main(spec_path: str) -> None:
    spec = json.loads(Path(spec_path).read_text())
    fpb = FPS * 60 / spec["bpm"]
    if abs(fpb - round(fpb)) > 1e-9:
        sys.exit(f"{spec['bpm']} BPM = {fpb} frames/beat: pick a tempo whose beat is whole frames")
    fpb = round(fpb)
    W, H = FORMATS[spec.get("format", "phone")]
    index = {}
    gallery_index = Path("gallery/index.jsonl")
    for line in (gallery_index.read_text().splitlines() if gallery_index.exists() else []):
        o = json.loads(line)
        index[o["id"]] = o
    out_dir = Path(f"recordings_{spec['id']}")
    out_dir.mkdir(exist_ok=True)
    shots = spec["shots"]
    cards_path = Path("cards") / f"{spec['id']}.json"
    manifest = Path(f"voiceover/{spec['id']}-demo/manifest.json")
    starts = {int(p["id"]): float(p["start"]) for p in json.loads(manifest.read_text())["phrases"]} if manifest.exists() else {}
    carded = cards_over_shots(json.loads(cards_path.read_text()), shots, spec["bpm"], starts) if cards_path.exists() else set()
    for s in shots:
        s["carded"] = s["name"] in carded
    total = 0
    inserts = []
    for i, s in enumerate(shots):
        if "clip" in s and s.get("broll"):
            n = s["beats"] * fpb
            total += n
            render_broll(s, i, len(shots), n, out_dir, W, H)
            continue
        if "clip" in s:
            n = s["beats"] * fpb
            bed = bed_db(s)
            wav = render_insert(s, i, len(shots), n, out_dir, W, H, bed)
            item = {"audio": wav.name, "start": round(total / FPS, 3), "end": round((total + n) / FPS, 3)}
            if "to" in s["clip"]:
                said = float(s["clip"]["to"]) - float(s["clip"]["from"])
                item["speech_end"] = round(min(total / FPS + said, (total + n) / FPS), 3)
            if bed is not None:
                item["bed_db"] = bed
            inserts.append(item)
            total += n
            continue
        if "video" in s:  # a silent rendered shot (`picturelock diagram`): its first n frames, as is
            n = s["beats"] * fpb
            total += n
            render_video_shot(s, i, len(shots), n, out_dir, W, H)
            continue
        if "file" in s:
            src = Path(s["file"]).expanduser()  # a private still (~/Movies/...) like a clip's src
            iw, ih = probe(src)
            img = {"title": src.name}
        else:
            img = index[s["gallery"]]
            src = Path("gallery") / img["file"]
            iw, ih = img["width"], img["height"]
        if s.get("receipt") and not s.get("fit"):
            # A receipt card built for the other format loses its edges in this one: a 1920x1080
            # card in a 1178x2556 frame keeps 498 of its 1920 px (torrepatria-short, imss-short,
            # 2026-10). A receipt that cannot be read is not a receipt: refuse, do not crop.
            ratio = (iw / ih) / (W / H)
            if ratio > 1.25 or ratio < 0.8:
                want = "phone" if H > W else "youtube"
                sys.exit(f"{s['name']}: receipt {src.name} is {iw}x{ih} for a {W}x{H} frame: the crop would "
                         f"cut its text. Rebuild it with receipt_card.py/text_card.py --format {want}, "
                         f"or set \"fit\": true to show the whole card over its blur.")
        if s.get("behind"):
            n = s["beats"] * fpb
            total += n
            render_behind(s, src, i, len(shots), n, out_dir, W, H)
            continue
        cw = min(round(ih * W / H), iw)
        ch = min(round(cw * H / W), ih)  # rounding can overshoot the source by 1 px
        x = max(0, min(iw - cw, round(iw * s.get("cx", 0.5) - cw / 2)))
        y = max(0, min(ih - ch, round(ih * s.get("cy", 0.5) - ch / 2)))
        n = s["beats"] * fpb
        vf = ken_burns(n, s.get("zoom", "in"), W, H, None if s.get("fit") else f"crop={cw}:{ch}:{x}:{y}")
        if i == 0:
            vf += ",fade=t=in:st=0:d=0.5"
        if i == len(shots) - 1:
            vf += f",fade=t=out:st={n / FPS - 2:.3f}:d=2"
        if s.get("credit"):
            fs = 30 if H > W else round(H * 0.026)
            text, opts = credit_text(s["credit"], W, fs)
            vf += (f",drawtext=fontfile={FONT}:text='{text}':x=w-tw-40:y=h*0.30:fontsize={fs}:"
                   f"fontcolor=white@0.75:shadowcolor=black@0.6:shadowx=2:shadowy=2{opts}")
        vf += ",sidedata=mode=delete,scale=out_range=tv:out_color_matrix=bt709,format=yuv420p"
        out = out_dir / f"{s['name']}.mp4"
        cmd = ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(src), "-vf", vf,
               "-frames:v", str(n), "-an", "-c:v", "libx264", "-crf", "18", *COLOR_TAGS, str(out)]
        sidecar = out.with_name(out.name + ".hash")
        key = clip_key(cmd, src)
        total += n
        if out.exists() and sidecar.exists() and sidecar.read_text().strip() == key:
            sidecar.touch()
            print(f"{out}  {n} frames  unchanged, skipped")
            continue
        subprocess.run(cmd, check=True)
        sidecar.write_text(key + "\n")
        print(f"{out}  {n} frames  ({img['title']})")
    # A clip whose shot was renamed or dropped would still be concatenated by `picturelock run`
    # (it globs the directory): La denuncia carried 05-laptop.mp4 next to 05-pago.mp4.
    keep = {f"{s['name']}.mp4" for s in shots}
    for orphan in sorted(p for p in out_dir.glob("*.mp4") if p.name not in keep):
        orphan.unlink()
        orphan.with_name(orphan.name + ".hash").unlink(missing_ok=True)
        print(f"removed orphan {orphan} (not in {spec_path})")
    keep_wav = {f"{s['name']}.wav" for s in shots if "clip" in s and not s.get("broll")}
    for orphan in sorted(p for p in out_dir.glob("*.wav") if p.name not in keep_wav):
        orphan.unlink()
    manifest = out_dir / "inserts.json"
    if inserts:
        text = json.dumps(inserts, indent=1) + "\n"
        if not manifest.exists() or manifest.read_text() != text:
            manifest.write_text(text)
        print(f"{len(inserts)} inserts -> {manifest} (mix-audio --inserts {manifest})")
    else:
        manifest.unlink(missing_ok=True)
    print(f"{len(shots)} clips, {total} frames = {total / FPS:.3f} s")


if __name__ == "__main__":
    main(sys.argv[1])
