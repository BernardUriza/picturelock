"""The PlusvalíaLeaks cat, talking: one drawing -> lip-synced sprites -> overlay on the video.

Why sprite swap and not an AI talking head (researched 2026-10-09): D-ID and Kling refuse
animal faces, Hallo is English-only, LivePortrait takes no audio, and every generator that
does accept a cartoon re-synthesises the pixels, which softens a flat ink line. Rhubarb Lip
Sync, the usual 2D timing tool, segfaults on this Mac (x86_64 build, issue #140) and its
non-English mode ignores the script. So:

- **Art** (``build_sprites``): the original drawing is split into a plate (head, ears, nose,
  white inside, no mouth, no eyes), the eyes, and the original zigzag mouth (rest, "X"). Seven
  new mouths (Rhubarb's A-G) and a blink are drawn in the same crayon stroke, measured from
  the drawing. Each mouth lives in a fixed box: outside it, every viseme composite is the
  plate byte for byte (``registration_ok``), so the cat never changes but its mouth.
- **Timing** (``viseme_track``): the SCRIPT text (``spoken`` in the bundle) gives the sounds,
  Whisper's word stamps give the times, matched by count — the same rule as the captions
  (CLAUDE.md, hard rule 2). Spanish spelling is close to phonetic: a vowel decides the open
  shape, m/b/p close the lips, f/v bite the lip.
- **Show** (``render_mascot``): the cat speaks whole phrases, chosen in cards/<id>.json
  ("mascot"), leaning in from a bottom corner with part of the head cut by the frame edge.
  Consecutive phrases are one appearance; a 3-drawing "boil" (the line trembling, like
  Squigglevision) runs at 10 fps.
- **Acting** (2026-10-17, the numbers and their sources are in ``mascot_motion``): it springs
  out of the edge 0.3 s before the first word, overshoots and settles, stretched while it flies
  and squashed at the top; it nods on the stressed words of the voice (loudness peaks of the
  phrase audio), breathes and sways; its pupils (the drawing's own slits) glance at the video
  mid-sentence and come back at pauses, where it blinks, closing fast and opening slow; it dips
  and zips out after the last word. The mouth follows Rhubarb's rules: two frames ahead of the
  sound, held two frames at least, kept or relaxed through short pauses instead of snapping
  shut between words. Faces are editorial, set per phrase in the cards file ("faces"): ``wide``
  (a double take: squint, then round pupils and a pop), ``squint``, ``deadpan`` (after
  the punchline it stares at the viewer, half-lidded and still, for two beats) and ``laugh``
  (^ ^ eyes, a wide open grin, five hops at 7.5 Hz; ~1.8 s). The laugh starts at word "@<k>"
  of the phrase (like wide) and owns the mouth, eyes and body while it plays; its sound is the
  «jajaja» written in the script and spoken in the voice take, so "@" points at that word.
  The cat is sized from the frame's SHORT side, so it is the same cat on 16:9 and on a phone.
  On a portrait frame (Shorts) it does not use the bottom corners: the bottom quarter is the
  player's UI (title, channel, buttons) and the captions sit right above it, while the right
  edge carries the like/comment/share rail. There it peeks in from the LEFT edge, above the
  caption block (``placement``), sliding in sideways.
- **Watching a meme** (Bernard, 2026-11-16): an insert shot with ``"cat": "watch"`` (a meme aimed
  at the cat, Taddei's «muy majadero» after a Catbor punchline) brings the cat on for that shot
  in the frame's free band (``watch_placement``: below or above the letterboxed clip, or the
  bottom-left corner on 16:9), never over the speaker. It springs in, keeps its mouth shut and
  its lids half down, looks at the speaker, blinks once and leaves the same way
  (``watch_act``): it is being told off, it does not answer.

- **The budgie** (``character="parraleak"``, 2026-12): the same show with another actor. Phrases,
  sides, placement, spring, nods, blinks and faces come from the functions above; only the
  drawing (``parrot.compose_bird``) and the mouth change: no visemes, the beak opens on the words
  Whisper heard (``bird_beak``). The drawing faces left, so on the left side it is mirrored and
  always looks into the frame. On 16:9 the frame edge cuts it at the chest (``BIRD``), which
  hides the drawing's flat cut under the belly; on a phone the whole bird shows, but its tail.

Sprites and frames are cached under the output's build dir; the overlay re-runs only when the
video, the bundle, the spec or the drawing change.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import subprocess
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as nd

from picturelock.ffmpeg_runner import cached_run, ffmpeg_bin, is_cached, probe_duration, probe_video
from picturelock.burn_subtitles import BOTTOM_UI, SUBTITLE_LINES, TOP_SAFE
from picturelock.parrot import compose_bird, load_rig, phrase_beak
from picturelock.mascot_motion import (
    BLINK, GESTURES, NOD_LEAD, PAUSE_S, blink_track, gaze_track, gesture, idle, nod_track, parse_faces,
    presence, squash_stretch, stress_peaks,
)

FPS = 30
VISEMES = ("X", "A", "B", "C", "D", "E", "F", "G")
SS = 4                      # supersampling for the drawn strokes
BOIL_FRAMES = 3             # drawings in the boil cycle
BOIL_EVERY = 3              # frames per boil drawing (30 fps / 3 = 10 fps)
LEAD_IN = 0.3               # seconds on screen before the first word
TAIL = 0.35                 # and after the last
DEADPAN_S = 50 / FPS        # a deadpan stare after the punchline: 2 beats of the 72 BPM grid

PUPIL_DEPTH = 11            # crop px from the eye's outer edge where the slit begins
PUPIL_BAND = 26             # half width of the slit's column
RING_INNER = 9              # a moved pupil stays this far inside the ring

# Lip sync (Rhubarb's own rules, read from its source 2026-10-17: animationRules.cpp,
# timingOptimization.cpp, pauseAnimation.cpp). The mouth leads the sound: a picture up to
# ~125 ms early goes unnoticed, 45 ms late does not (ITU-R BT.1359).
LEAD_FRAMES = 2
MIN_HOLD = 2                # Rhubarb: 7 cs; shorter flickers
HOLD_PAUSE = 3              # a pause this short keeps the last shape...
RELAX_PAUSE = 10            # ...up to this long relaxes it; only longer ones close to X
RELAX = {"A": "X", "B": "B", "C": "B", "D": "C", "E": "C", "F": "B", "G": "X", "X": "X"}

# Acting, on top of mascot_motion's curves (output px are relative to the posed head height).
RENDER_VERSION = 2          # bump when a change alters frames that hash the same
LEAN_DEG = 9                # resting lean toward the centre
FOLLOW_DEG = 5              # the lean trails the travel, then swings past (follow-through)
SWAY_DEG = 1.5
BREATH = 0.012              # vertical scale of a breath
NOD_DEG, NOD_DIP = 2.5, 0.035
GAZE_PX = 22                # crop px the slit travels to glance at the video
WIDE_EYES, WIDE_POP = 1.14, 0.07
PIVOT_Y = 0.9               # the neck, as a fraction of the head's height
PAD = 24
STAGE_MARGIN = 0.16          # of the head height, around the old canvas

# Who is on screen -> its geometry file.
CHARACTERS = {"cat": Path("mascot/cat.json"), "parraleak": Path("mascot/parraleak/parraleak.json")}


@dataclass(frozen=True)
class BirdLayout:
    size: float             # whole drawing (head to tail tip) per unit of the cat's head height
    cut_frac: float         # slice of the canvas past the frame edge, see placement()
    aside: float            # and this much further past the side edge: its beak off the captions


BIRD = {"landscape": BirdLayout(2.2, 0.55, 0.1), "portrait": BirdLayout(1.5, 0.45, 0.0)}
BIRD_VERSION = 1            # bump when the bird is drawn differently from the same inputs
BIRD_PIVOT_Y = 0.55         # it tips around its belly, not around its tail
BIRD_LID = {"open": 0.0, "half": 0.5, "closed": 1.0, "laugh": 1.0}
BIRD_LAUGH = {"L1": 2, "L2": 1, "D": 2, "C": 1, "X": 0}   # the laugh's mouths as beak levels
BIRD_WIDE_EYE = 1.35        # its eye is a dot: the cat's 1.14 would not show


# ── art ───────────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Sprites:
    plate: np.ndarray                  # RGBA, crop size
    eyes_open: np.ndarray
    eyes_closed: np.ndarray
    eyes_laugh: np.ndarray             # ^ ^  the laugh
    mouths: dict[str, np.ndarray]
    mouth_box: tuple[int, int, int, int]   # x0, y0, x1, y1 in crop coords
    # The eyes as ink coverage (0..1, crop size), so the parts add up to the drawing:
    # ring + pupil == the eyes of eyes_open. The pupil is the drawing's own slit.
    ink: tuple[int, int, int]
    ring: np.ndarray
    pupil: np.ndarray
    pupil_round: np.ndarray            # dilated: the surprised cat
    lid_half: np.ndarray               # a lid line across each eye
    below_lid: np.ndarray              # 1 where a pupil still shows under the half lid
    inside: np.ndarray                 # 1 inside the rings: a moved pupil is clipped to it
    eye_centers: tuple[tuple[float, float, float, float], ...]   # cx, cy, rx, ry


def _component(lab: np.ndarray, ink: np.ndarray, box: list[int]) -> np.ndarray:
    """The ink component that has most of its pixels inside ``box`` (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    ids, counts = np.unique(lab[y0:y1, x0:x1][ink[y0:y1, x0:x1]], return_counts=True)
    return lab == ids[counts.argmax()]


def _over(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    a = src[..., 3:4] / 255.0
    out = dst.astype(float)
    out[..., :3] = src[..., :3] * a + out[..., :3] * (1 - a)
    out[..., 3:4] = 255 * (a + out[..., 3:4] / 255 * (1 - a))
    return out.round().astype(np.uint8)


class _Pen:
    """A dry-crayon stroke like the drawing's: jittered centre line, wobbling width, tapered
    ends, a noisy threshold on the edge. RGB is ink everywhere and the shape lives in alpha,
    so straight and premultiplied alpha composite the same (no dark/light halo)."""

    def __init__(self, size: tuple[int, int], ink: tuple[int, int, int], half_width: float):
        self.w, self.h = size
        self.ink = ink
        # The edge threshold eats ~1.5 px a side: +30 % lands on the measured width.
        self.half = half_width * 1.3

    def draw(self, paths: list[list[tuple[float, float]]],
             fills: list[list[tuple[float, float]]] | None = None, seed: int = 0) -> np.ndarray:
        rnd = np.random.default_rng(seed)
        big = Image.new("L", (self.w * SS, self.h * SS), 0)
        d = ImageDraw.Draw(big)
        for poly in fills or []:
            d.polygon([(x * SS, y * SS) for x, y in poly], fill=255)
        for pts in paths:
            pts = np.array(pts, float)
            seg = [np.linspace(a, b, max(2, int(np.hypot(*(b - a)) * SS / 2)), endpoint=False)
                   for a, b in zip(pts[:-1], pts[1:])]
            p = np.vstack(seg + [pts[-1:]])
            p = p + nd.gaussian_filter1d(rnd.normal(0, 0.9, p.shape), 6, axis=0)
            width = self.half * (1 + nd.gaussian_filter1d(rnd.normal(0, 0.35, len(p)), 4))
            k = min(len(p) // 4, 12)
            if k:
                width[:k] *= np.linspace(0.55, 1, k)
                width[-k:] *= np.linspace(1, 0.6, k)
            for (x, y), r in zip(p * SS, width * SS):
                d.ellipse([x - r, y - r, x + r, y + r], fill=255)
        a = nd.gaussian_filter(np.asarray(big, float) / 255, SS * 0.6)
        grain = nd.gaussian_filter(rnd.normal(0, 1, a.shape), 1.2)
        a = np.clip((a - 0.5 + 0.10 * grain) * 3 + 0.5, 0, 1)
        a = Image.fromarray((a * 255).astype(np.uint8)).resize((self.w, self.h), Image.Resampling.LANCZOS)
        out = np.zeros((self.h, self.w, 4), np.uint8)
        out[..., :3] = self.ink
        out[..., 3] = np.asarray(a)
        return out


def _oval(cx: float, cy: float, rx: float, ry: float, n: int = 36,
          t0: float = 0.0, t1: float = 2 * math.pi) -> list[tuple[float, float]]:
    return [(cx + rx * math.cos(t), cy + ry * math.sin(t)) for t in np.linspace(t0, t1, n)]


def build_sprites(geometry: Path) -> Sprites:
    """Split the drawing named in ``geometry`` (cat.json) and draw the mouths and the blink."""
    g = json.loads(geometry.read_text())
    rgb = np.asarray(Image.open(geometry.parent / g["drawing"]).convert("RGB")).astype(float)
    ink_rgb, paper = tuple(g["ink"]), g["paper"]
    gray = rgb.mean(2)
    cov = np.clip((paper - gray) / (paper - ink_rgb[0]), 0, 1)
    ink = gray < 128
    lab, _ = nd.label(nd.binary_dilation(ink, iterations=2))
    head = _component(lab, ink, g["head"])
    nose = _component(lab, ink, g["nose"])
    eyes = _component(lab, ink, g["eyes"][0]) | _component(lab, ink, g["eyes"][1])
    mouth = _component(lab, ink, g["mouth"])
    if (head & mouth).any() or (head & eyes).any():
        raise ValueError(f"{geometry}: the mouth or the eyes touch the head outline")

    X0, Y0, X1, Y1 = g["crop"]
    W, H = X1 - X0, Y1 - Y0

    def crop(a: np.ndarray) -> np.ndarray:
        return a[Y0:Y1, X0:X1]

    def layer(mask: np.ndarray, fill: np.ndarray | None = None) -> np.ndarray:
        a = crop(cov * nd.binary_dilation(mask, iterations=1))
        out = np.zeros((H, W, 4), np.uint8)
        out[..., :3] = ink_rgb
        out[..., 3] = (a * 255).astype(np.uint8)
        if fill is not None:  # the head is opaque paper under its outline
            out[..., :3] = (np.array(ink_rgb) * a[..., None] + paper * (1 - a[..., None])).astype(np.uint8)
            out[..., 3] = np.where(crop(fill), 255, out[..., 3])
        return out

    def C(x: float, y: float) -> tuple[float, float]:
        return (x - X0, y - Y0)

    mx, my = g["mouth_center"]

    def M(dx: float, dy: float) -> tuple[float, float]:   # offsets from the mouth's centre
        return C(mx + dx, my + dy)

    zz = g["zigzag"]
    tail = [C(*zz[0]), C(*zz[1])]          # the flat stroke on the left: the cat's signature

    def lip(squash: float) -> list[tuple[float, float]]:
        return [C(x, my + (y - my) * squash) for x, y in zz]

    pen = _Pen((W, H), ink_rgb, g["stroke_half_width"])
    open_c = _oval(*M(-1, -5), 54, 30, 30, 0, math.pi)
    open_d = _oval(*M(0, -10), 63, 46, 34, 0, math.pi)
    o_e = _oval(*M(0, 6), 30, 30)
    o_f = _oval(*M(0, 6), 17, 19, 30)
    mouths = {
        "X": layer(mouth),                                                   # the drawing's own
        "A": pen.draw([lip(0.55)], seed=11),                                 # M B P: pressed
        "B": pen.draw([lip(0.7), [M(-43, 36), M(0, 42), M(49, 36)]], seed=12),   # S T K I: ajar
        "C": pen.draw([tail + [M(-55, -5)], [M(-55, -5), M(0, -12), M(53, -5)], open_c],
                      fills=[open_c], seed=13),                              # E
        "D": pen.draw([tail + [M(-63, -10)], [M(-63, -10), M(0, -18), M(63, -10)], open_d],
                      fills=[open_d], seed=14),                              # A: wide open
        "E": pen.draw([tail + [M(-33, -2)], o_e], fills=[o_e], seed=15),     # O
        "F": pen.draw([tail + [M(-19, 2)], o_f], fills=[o_f], seed=16),      # U W: pucker
        "G": pen.draw([lip(0.45), [M(-27, 28), M(0, 34), M(29, 28)]], seed=17),  # F V
    }
    # The laugh: wider than D, corners turned up, open (L1) and half open (L2) for the hops.
    for name, ry, seed in (("L1", 52, 41), ("L2", 34, 42)):
        o = _oval(*M(0, -14), 68, ry, 36, 0, math.pi)
        mouths[name] = pen.draw([[M(-82, -26), M(-68, -14), M(0, -20), M(68, -14), M(82, -26)], o],
                                fills=[o], seed=seed)
    lids = []
    for x0, y0, x1, y1 in g["eyes"]:
        ex, ey, rx = (x0 + x1) / 2, (y0 + y1) / 2 + 8, (x1 - x0) / 2 - 6
        lids.append([C(ex + rx * math.cos(t), ey + 18 * math.sin(t))
                     for t in np.linspace(math.pi * 0.95, math.pi * 0.05, 24)])
    # The slit is drawn in one stroke with its ring. It is the ink deep inside the eye (farther
    # than PUPIL_DEPTH from the outer edge) AND in a band around the eye's centre column; the
    # band keeps the ring's ragged inner edge out of it.
    eyes_a = crop(cov * nd.binary_dilation(eyes, iterations=1))
    pupil_a = np.zeros_like(eyes_a)
    inside = np.zeros_like(eyes_a)
    centers, half_lids, round_pupils = [], [], []
    below = Image.new("L", (W, H), 255)
    for box in g["eyes"]:
        comp = _component(lab, ink, box)
        filled = nd.binary_fill_holes(comp)
        depth = np.asarray(nd.distance_transform_edt(filled), float)
        band = np.zeros_like(comp)
        mid = (box[0] + box[2]) / 2
        band[:, round(mid - PUPIL_BAND):round(mid + PUPIL_BAND)] = True
        slit = comp & (depth > PUPIL_DEPTH) & band
        pupil_a += crop(cov * nd.binary_dilation(slit, iterations=1) * (depth > PUPIL_DEPTH - 1) * band)
        inside = np.maximum(inside, crop(depth > RING_INNER).astype(float))
        ys, xs = np.nonzero(crop(filled))
        cx, cy = xs.mean(), ys.mean()
        rx, ry = (xs.max() - xs.min()) / 2, (ys.max() - ys.min()) / 2
        centers.append((float(cx), float(cy), float(rx), float(ry)))
        # Half lid: a line just above the centre, sagging a little, from ring to ring.
        ly = cy - 0.12 * ry
        half_w = rx * math.sqrt(1 - ((ly - cy) / ry) ** 2) - 4
        lid = [(cx + u * half_w, ly + 7 * (1 - u * u)) for u in np.linspace(-1, 1, 24)]
        half_lids.append(lid)
        ImageDraw.Draw(below).polygon([(cx - rx - 8, cy - ry - 8), (cx + rx + 8, cy - ry - 8)]
                                      + [(x, y + 3) for x, y in reversed(lid)], fill=0)
        round_pupils.append(_oval(cx, cy + 4, rx * 0.36, ry * 0.42, 30))
    pupil_a = np.clip(pupil_a, 0, 1)
    laugh = []
    for cx, cy, rx, ry in centers:
        laugh.append(_oval(cx, cy + 0.32 * ry, 0.62 * rx, 0.62 * ry, 28, math.pi * 1.08, math.pi * 1.92))
    ring_a = np.clip(eyes_a - pupil_a, 0, 1)
    bx0, by0, bx1, by1 = g["mouth_box"]
    return Sprites(
        plate=layer(head | nose, fill=nd.binary_fill_holes(head)),
        eyes_open=layer(eyes),
        eyes_closed=pen.draw(lids, seed=77),
        eyes_laugh=pen.draw(laugh, seed=81),
        mouths=mouths,
        mouth_box=(bx0 - X0, by0 - Y0, bx1 - X0, by1 - Y0),
        ink=ink_rgb,
        ring=ring_a,
        pupil=pupil_a,
        pupil_round=pen.draw(round_pupils, fills=round_pupils, seed=78)[..., 3] / 255.0,
        lid_half=pen.draw(half_lids, seed=79)[..., 3] / 255.0,
        below_lid=np.asarray(below, float) / 255.0,
        inside=inside,
        eye_centers=tuple(centers),
    )


def _ink_layer(alpha: np.ndarray, ink: tuple[int, int, int]) -> np.ndarray:
    out = np.zeros((*alpha.shape, 4), np.uint8)
    out[..., :3] = ink
    out[..., 3] = (np.clip(alpha, 0, 1) * 255).round().astype(np.uint8)
    return out


def _scale_eyes(a: np.ndarray, centers: tuple, scale: float) -> np.ndarray:
    """Each eye grown by ``scale`` around its own centre (the rest of ``a`` is eyes only)."""
    out = np.zeros_like(a)
    for cx, cy, rx, ry in centers:
        x0, x1 = int(max(0, cx - rx * 1.4)), int(min(a.shape[1], cx + rx * 1.4))
        y0, y1 = int(max(0, cy - ry * 1.4)), int(min(a.shape[0], cy + ry * 1.4))
        yy, xx = np.mgrid[y0:y1, x0:x1]
        src = nd.map_coordinates(a, [cy + (yy - cy) / scale, cx + (xx - cx) / scale], order=1)
        out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], src)
    return out


def face(s: Sprites, vis: str, lid: str = "open", gaze: float = 0.0, pupil: str = "slit",
         eye_scale: float = 1.0) -> np.ndarray:
    """The cat with this mouth and these eyes. ``gaze`` moves the pupils sideways (crop px),
    clipped inside the rings; "half" lowers a lid over them; "closed" is the blink drawing,
    "laugh" (^ ^) replaces the eyes the same way."""
    shut = {"closed": s.eyes_closed, "laugh": s.eyes_laugh}
    if lid in shut:
        eyes = shut[lid]
    else:
        p = s.pupil_round if pupil == "round" else s.pupil
        if gaze:
            p = nd.shift(p, (0, gaze), order=1)
        p = p * s.inside
        a = s.ring + p
        if lid == "half":
            a = np.maximum(s.ring + p * s.below_lid, s.lid_half)
        if eye_scale != 1.0:
            a = _scale_eyes(a, s.eye_centers, eye_scale)
        eyes = _ink_layer(a, s.ink)
    return _over(_over(s.plate, eyes), s.mouths[vis])


def registration_ok(s: Sprites) -> list[str]:
    """Visemes whose composite changes a pixel outside the mouth box (must be none)."""
    base = _over(s.plate, s.eyes_open)
    x0, y0, x1, y1 = s.mouth_box
    outside = np.ones(base.shape[:2], bool)
    outside[y0:y1, x0:x1] = False
    return [k for k, m in s.mouths.items() if not (_over(base, m)[outside] == base[outside]).all()]


# ── timing ────────────────────────────────────────────────────────────────────────────────

_LETTER = {"a": "D", "e": "C", "i": "B", "y": "B", "o": "E", "u": "F",
           "m": "A", "b": "A", "p": "A", "v": "A", "f": "G"}


def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


_UNITS = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis "
          "diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco "
          "veintiseis veintisiete veintiocho veintinueve").split()
_TENS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}
_HUNDREDS = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos",
             6: "seiscientos", 7: "setecientos", 8: "ochocientos", 9: "novecientos"}
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _spell_int(n: int) -> str:
    """Only the sounds matter here: the mouth does not need the gender or apocope of the real number."""
    if n >= 10 ** 15:
        return " ".join(_UNITS[int(d)] for d in str(n))  # a reference number, read digit by digit
    if n >= 10 ** 6:
        head = "un millon" if n // 10 ** 6 == 1 else f"{_spell_int(n // 10 ** 6)} millones"
        return f"{head} {_spell_int(n % 10 ** 6) if n % 10 ** 6 else ''}".strip()
    if n >= 1000:
        return f"{_spell_int(n // 1000)} mil {_spell_int(n % 1000) if n % 1000 else ''}".strip()
    if n == 100:
        return "cien"
    if n >= 100:
        return f"{_HUNDREDS[n // 100]} {_spell_int(n % 100) if n % 100 else ''}".strip()
    if n >= 30:
        return f"{_TENS[n // 10]} y {_UNITS[n % 10]}" if n % 10 else _TENS[n // 10]
    return _UNITS[n]


def _spell_numbers(word: str) -> str:
    """Digits -> the Spanish the voice says. Whisper writes «19,500» as one word however it was spoken."""
    def spell(m: re.Match) -> str:
        whole, _, decimals = m[0].replace(",", "").partition(".")
        said = _spell_int(int(whole))
        return f"{said} punto {_spell_int(int(decimals))}" if decimals else said
    return _NUMBER.sub(spell, word).replace("%", " por ciento")


def word_visemes(word: str) -> list[tuple[str, float]]:
    """Spanish spelling -> mouth shapes with relative weights (vowels hold twice as long).
    In Spanish v sounds like b (lips closed); h is silent; ch, ll, qu are one sound. A number is
    spelled first: it had no letters, so the cat stayed mute on it (Bernard, 2026-11-04)."""
    w = _fold(_spell_numbers(word)).replace("ch", "s").replace("ll", "i").replace("qu", "k").replace("h", "")
    seq: list[list] = []
    for ch in w:
        if not ch.isalpha():
            continue
        v = _LETTER.get(ch, "B")
        wt = 2.0 if ch in "aeiou" else 1.0
        if seq and seq[-1][0] == v:
            seq[-1][1] += wt
        else:
            seq.append([v, wt])
    return [(v, wt) for v, wt in seq]


def _runs(track: list[str]) -> list[list]:
    runs: list[list] = []
    for v in track:
        if runs and runs[-1][0] == v:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    return runs


def _bridge_pauses(track: list[str]) -> list[str]:
    """Rhubarb's pause rule: closing the mouth between every word is what reads as flapping.
    A pause up to HOLD_PAUSE frames keeps the last shape, up to RELAX_PAUSE relaxes it; a
    longer one (and the end of speech) relaxes for two frames, then closes: pop open, close slow."""
    out: list[str] = []
    runs = _runs(track)
    for i, (v, n) in enumerate(runs):
        prev = runs[i - 1][0] if i else None
        if v != "X" or prev is None:
            out += [v] * n
        elif i + 1 < len(runs) and n <= HOLD_PAUSE:
            out += [prev] * n
        elif i + 1 < len(runs) and n <= RELAX_PAUSE:
            out += [RELAX[prev]] * n
        else:
            k = min(2, n)
            out += [RELAX[prev]] * k + ["X"] * (n - k)
    return out


def _min_hold(track: list[str]) -> list[str]:
    """No shape shorter than MIN_HOLD frames: it goes to the longer neighbour (Rhubarb keeps the
    shape with the most time)."""
    for _ in range(4):
        runs = _runs(track)
        short = [i for i, (_, n) in enumerate(runs) if n < MIN_HOLD and 0 < i < len(runs) - 1]
        if not short:
            break
        for i in short:
            runs[i][0] = runs[i - 1][0] if runs[i - 1][1] >= runs[i + 1][1] else runs[i + 1][0]
        track = [v for v, n in runs for _ in range(n)]
    return track


def viseme_track(words: list[dict], script_words: list[str], frames: int, offset: float = 0.0,
                 fps: int = FPS, lead: int = LEAD_FRAMES) -> list[str]:
    """One viseme per frame. ``words`` are Whisper stamps (seconds from the phrase start),
    ``script_words`` the script's words, matched BY COUNT; on a count mismatch Whisper's own
    words are used (the timing is still Whisper's, only the letters change). The whole track
    runs ``lead`` frames ahead of the sound."""
    if len(script_words) != len(words):
        script_words = [w["word"] for w in words]
    track = ["X"] * frames
    offset -= lead / fps
    for w, sw in zip(words, script_words):
        s = offset + float(w["start"])
        e = offset + max(float(w["end"]), float(w["start"]) + 0.08)
        seq = word_visemes(sw)
        total = sum(wt for _, wt in seq) or 1.0
        t = s
        for v, wt in seq:
            t2 = t + (e - s) * wt / total
            for f in range(max(0, round(t * fps)), min(frames, round(t2 * fps))):
                track[f] = v
            t = t2
    return _min_hold(_bridge_pauses(track))


# ── show ──────────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Appearance:
    start: float            # on screen (s, video timeline)
    end: float
    side: str               # "right" | "left"
    phrases: tuple[int, ...]


def appearances(manifest: dict, groups: list[list[int]], lead_in: float = LEAD_IN,
                tail: float = TAIL, deadpan: frozenset[int] = frozenset(),
                until: dict[int, float] | None = None) -> list[Appearance]:
    """Each group of phrase ids is one appearance, sides alternating from the right. A group
    that ends on a ``deadpan`` phrase stays for the stare; ``until`` (phrase id -> seconds
    after that phrase starts, see ``gesture_end``) keeps it on screen for a laugh to finish. Both stay
    inside the last phrase's slot."""
    by_id = {int(p["id"]): p for p in manifest["phrases"]}
    out = []
    for i, ids in enumerate(groups):
        missing = [k for k in ids if k not in by_id]
        if missing:
            raise ValueError(f"mascot phrases {missing} are not in the voiceover manifest")
        first, last = by_id[ids[0]], by_id[ids[-1]]
        stay = max(tail, DEADPAN_S + tail) if int(last["id"]) in deadpan else tail
        end = float(last["start"]) + float(last["recordedDurationSeconds"]) + stay
        for k in ids:
            if k in (until or {}):
                end = max(end, float(by_id[k]["start"]) + until[k] + tail)
        # Never before 0: a negative start became phantom frames at the head of the overlay and
        # shifted every later cat frame (phrase 0 under a Short's cover, 2026-10-21).
        out.append(Appearance(max(0.0, float(first["start"]) - lead_in), min(end, float(last["end"])),
                              "right" if i % 2 == 0 else "left", tuple(ids)))
    merged: list[Appearance] = []
    for b in out:
        a = merged[-1] if merged else None
        if a and set(a.phrases) & set(b.phrases):
            raise ValueError(f"mascot groups {a.phrases} and {b.phrases} share a phrase")
        if a and b.start < a.end:
            # Neighbouring phrases overlap only by the lead-in: one appearance, as the old error
            # asked by hand after a full render round (vidrios [15] + [16], 2026-10-26).
            print(f"mascot: groups {a.phrases} and {b.phrases} touch; merged into one appearance")
            merged[-1] = replace(a, end=max(a.end, b.end), phrases=a.phrases + b.phrases)
        else:
            merged.append(b)
    return [replace(x, side="right" if i % 2 == 0 else "left") for i, x in enumerate(merged)]


# The cat never sits on the evidence (marcha Shorts, 2026-10-20: on a phone frame its rest spot,
# the left edge above the captions, covered the receipt panels and the diagrams' numbers).
MIN_PIECE_S = 1.0           # a piece of an appearance shorter than this is dropped, not flashed
SLOT_ROUNDING_S = 0.01      # manifest slots carry 3 decimals; the beat grid does not (regrid's tolerance)


def receipt_spans(shots: dict) -> list[tuple[float, float]]:
    """Seconds (video timeline) of every shot marked ``"receipt": true`` in shots/<id>.json
    (a document, a web receipt, a frame inset, a diagram) or carrying a ``"clip"`` (a
    politician's insert): the cat stays off them. Inserts were not blocked until 2026-10-26,
    when a group spanning the phrases on both sides of one (San Miguel [35, 36]) sat the cat
    on the mayor for the whole quote. A ``"broll": true`` clip is footage under the narration,
    not a voice or a document, so the cat may host over it (Zacatecas 30-oct: 10 of 12 cat
    lines sat on news b-roll and the render refused them all). A ``"video"`` shot is a
    rendered diagram and blocks like a receipt (zacatecas-short: the cat sprang in over the
    FesterGrout stamp 0.3 s before its phrase)."""
    beat = 60 / float(shots["bpm"])
    spans, t = [], 0.0
    for s in shots["shots"]:
        d = int(s["beats"]) * beat
        if s.get("receipt") or "video" in s or ("clip" in s and not s.get("broll")):
            if spans and abs(spans[-1][1] - t) < 1e-6:
                spans[-1] = (spans[-1][0], t + d)          # back to back: one span
            else:
                spans.append((t, t + d))
        t += d
    return spans


CAT_POS = ("below", "above")
WATCH_LEAD = 0.15           # the speaker is seen first; the cat slides in this long after the cut
WATCH_BLINK_AT = 0.45       # the one blink, as a fraction of the appearance (after it has settled)
WATCH_MARGIN = 0.01         # of the frame height, between the clip and the cat
WATCH_MIN_FIT = 0.4         # a band shorter than this fraction of the cat's canvas is no band


@dataclass(frozen=True)
class Watch:
    """The cat watching a meme: on screen ``start``..``end`` (video timeline), ``pos`` of the clip."""
    start: float
    end: float
    pos: str                # "below" | "above"
    src: Path               # the insert's source video (its aspect decides the free band)


def watch_spans(shots: dict) -> list[Watch]:
    """Every shot with ``"cat": "watch"`` in shots/<id>.json, in seconds of the video timeline.
    Only an insert may carry it (a b-roll or a still is not someone telling the cat off)."""
    beat = 60 / float(shots["bpm"])
    out, t = [], 0.0
    for s in shots["shots"]:
        d = int(s["beats"]) * beat
        if s.get("cat") is not None:
            if s["cat"] != "watch":
                raise ValueError(f"shot {s['name']}: \"cat\" must be \"watch\", got {s['cat']!r}")
            if "clip" not in s or s.get("broll"):
                raise ValueError(f"shot {s['name']}: \"cat\": \"watch\" goes on an insert (a clip that speaks)")
            pos = s.get("cat_pos", "below")
            if pos not in CAT_POS:
                raise ValueError(f"shot {s['name']}: \"cat_pos\" must be one of {CAT_POS}, got {pos!r}")
            out.append(Watch(t + WATCH_LEAD, t + d, pos, Path(s["clip"]["src"]).expanduser()))
        t += d
    return out


def watch_placement(vw: int, vh: int, pw: int, ph: int, pos: str, src_w: int, src_h: int,
                    cut_frac: float) -> dict:
    """Where the watching cat's canvas (pw x ph at scale 1) goes, at what ``scale``, and how it
    slides in. Portrait: in the black band ``pos`` the letterboxed clip (stills_to_clips pads a
    wider source to the frame's width, centred), from the left edge, scaled down if the band is
    short. The band below runs to the middle of the player's bottom UI strip (its title sits in
    the lowest eighth); the band above starts under TOP_SAFE. Landscape: the bottom-left corner,
    rising from the bottom like the talking cat (the credit is burned bottom-right)."""
    if vh <= vw:
        if pos != "below":
            raise ValueError("a 16:9 frame has no band above the speaker: the watching cat sits "
                             "in the bottom-left corner (cat_pos \"below\")")
        where = placement(vw, vh, pw, ph, cut_frac)
        return {"x": where["x_left"], "y": where["y"], "scale": 1.0, "axis": "y", "travel": ph}
    clip_h = vw * src_h / src_w if src_w * vh > src_h * vw else vh
    top, bottom = (vh - clip_h) / 2, (vh + clip_h) / 2
    margin = vh * WATCH_MARGIN
    if pos == "below":
        y0, y1 = bottom + margin, vh * (1 - BOTTOM_UI / 2)
    else:
        y0, y1 = vh * TOP_SAFE, top - margin
    room = y1 - y0
    if room < WATCH_MIN_FIT * ph:
        raise ValueError(f"no free band {pos} the clip for the watching cat ({room:.0f} px; the "
                         f"clip is {src_w}x{src_h} in a {vw}x{vh} frame)")
    k = min(1.0, room / ph)
    x = round(vw * 0.03)
    y = round(y0) if pos == "below" else round(y1 - ph * k)
    # Fully off the left edge when hidden: the canvas's right edge at x + pw*k must reach 0.
    return {"x": x, "y": y, "scale": round(k, 4), "axis": "x", "travel": math.ceil(pw + x / k)}


def watch_act(n: int, axis: str, travel: int, seed: float) -> Act:
    """The cat being told off: springs in and dips out like any appearance, mouth shut (X),
    lids half down, eyes on the speaker (toward the frame's centre), breathing and swaying a
    little, one blink once it has settled. No nods: it is not talking."""
    rnd = random.Random(round(seed * 1000))
    lid = ["half"] * n
    b = round(n * WATCH_BLINK_AT)
    for i, l in enumerate(BLINK):
        if 0 <= b + i < n:
            lid[b + i] = l
    p = presence(n, FPS)
    sq = squash_stretch(p, FPS)
    breath, sway = idle(n, FPS, rnd)
    poses = []
    for j in range(n):
        hide = 1 - p[j]
        if axis == "y":
            dx, dy, sx, sy = 0.0, hide * travel, sq.across[j], sq.along[j]
        else:
            dx, dy, sx, sy = -hide * travel, 0.0, sq.along[j], sq.across[j]
        sy *= 1 + BREATH * breath[j] * 0.6
        rot = -(LEAN_DEG - FOLLOW_DEG * sq.speed[j] + SWAY_DEG * 0.5 * sway[j])   # the left side's lean
        poses.append(Pose(dx, dy, rot, sx, sy).quantized())
    return Act(["X"] * n, lid, [1] * n, ["watch"] * n, poses, [bool(x > 0.002) for x in p])


def clear_of(shows: list[Appearance], blocked: list[tuple[float, float]],
             min_s: float = MIN_PIECE_S) -> list[Appearance]:
    """Cut each appearance around the blocked spans: the cat leaves as a receipt comes on and
    springs back when it goes (each piece gets its own entrance and exit). Pieces shorter than
    ``min_s`` are dropped."""
    out = []
    for a in shows:
        pieces = [(a.start, a.end)]
        for b0, b1 in blocked:
            nxt = []
            for s, e in pieces:
                if b1 <= s or b0 >= e:
                    nxt.append((s, e))
                    continue
                if b0 > s:
                    nxt.append((s, b0))
                if b1 < e:
                    nxt.append((b1, e))
            pieces = nxt
        out += [Appearance(s, e, a.side, a.phrases) for s, e in pieces if e - s >= min_s]
    return out


def faces_on_receipts(manifest: dict, faces: dict[int, tuple[str, int | None]],
                      words_of, blocked: list[tuple[float, float]]) -> list[str]:
    """The faces that would play while a receipt is on screen (so the cat is not): each one
    names its phrase and the second it lands. ``words_of(k)`` gives phrase k's Whisper words."""
    by_id = {int(p["id"]): p for p in manifest["phrases"]}
    bad = []
    for k, (name, at) in sorted(faces.items()):
        if k not in by_id:
            continue
        words = words_of(k)
        if not words:
            continue
        start = float(by_id[k]["start"])
        t = start + (float(words[-1]["end"]) if name == "deadpan"
                     else float(words[min(at or 0, len(words) - 1)]["start"]))
        # The manifest's slots are rounded to the millisecond while the spans are exact beats
        # (46 beats = 38.33333 s vs a slot at 38.333): a face on the first word of the phrase that
        # follows an insert fell 0.3 ms "inside" it (sanmiguel-2-short-2, 2026-10-31). A face
        # within the rounding of a span's END is after it, not on it.
        if any(b0 <= t < b1 - SLOT_ROUNDING_S for b0, b1 in blocked):
            bad.append(f"phrase {k} {name} at {t:.2f}s")
    return bad


def placement(vw: int, vh: int, pw: int, ph: int, cut_frac: float, caption_px: int = 0) -> dict:
    """Where the posed cat canvas (pw x ph) goes on a vw x vh frame.

    Landscape: bottom corners, a slice of the head past the frame edge, rising from the bottom
    (``axis`` "y"), sides alternating. Portrait: the left edge only, its bottom on top of the
    caption block that sits above the player's UI strip, sliding in from the left (``axis`` "x").
    """
    x_right = vw - round(pw * (1 - cut_frac * 0.6))
    x_left = -round(pw * cut_frac * 0.6)
    if vh > vw:
        ui = round(vh * BOTTOM_UI) + round(vh * 0.015)   # = the fill layout's caption MarginV
        return {"y": vh - ui - caption_px - ph, "x_right": x_right, "x_left": x_left,
                "sides": ("left",), "axis": "x"}
    return {"y": vh - round(ph * (1 - cut_frac)), "x_right": x_right, "x_left": x_left,
            "sides": ("right", "left"), "axis": "y"}


@dataclass(frozen=True)
class Pose:
    dx: float = 0.0         # output px from the rest position
    dy: float = 0.0
    rot: float = 0.0        # degrees counter-clockwise, the lean included
    sx: float = 1.0         # in the drawing's own axes
    sy: float = 1.0

    def quantized(self) -> Pose:
        """What a frame is drawn from, and hashed by: whole px, 0.1 degree, 0.2 % of scale."""
        return Pose(round(self.dx), round(self.dy), round(self.rot, 1),
                    round(self.sx * 500) / 500, round(self.sy * 500) / 500)


class _Stage:
    """A fixed transparent canvas per side; the cat is posed on it with ONE affine resample
    around its neck. At rest it sits exactly where the old fixed pose sat (scaled to ``height``,
    leaning LEAN_DEG, shadow PAD), so ``placement`` keeps working in ``legacy`` canvas terms."""

    def __init__(self, crop_w: int, crop_h: int, height: int, pivot_y: float = PIVOT_Y):
        self.pivot_y = pivot_y
        self.w0, self.h0 = round(crop_w * height / crop_h), height
        lw, lh = Image.new("L", (self.w0, self.h0)).rotate(LEAN_DEG, expand=True).size
        self.legacy = (lw + 2 * PAD, lh + 2 * PAD)
        # Room for the acting around the old canvas. Measured on nacer (16:9) and its Short: the
        # overshoot into the frame reaches 52 px past it at a 495 px head (~11 %).
        m = round(STAGE_MARGIN * self.h0)
        self.size = (self.legacy[0] + 2 * m, self.legacy[1] + 2 * m)
        self.shift = (-m, -m)        # the stage's top-left relative to the old canvas's

    def scaled(self, img: np.ndarray) -> Image.Image:
        return Image.fromarray(img, "RGBA").resize((self.w0, self.h0), Image.Resampling.LANCZOS)

    def pose(self, im: Image.Image, pose: Pose, rest_rot: float) -> Image.Image:
        W, H = self.size
        px, py = self.w0 / 2, self.h0 * self.pivot_y

        def rotate(deg: float, x: float, y: float) -> tuple[float, float]:   # ccw on screen
            t = math.radians(deg)
            return math.cos(t) * x + math.sin(t) * y, -math.sin(t) * x + math.cos(t) * y

        # The neck lands where it makes the image centre the stage centre at rest, plus the move.
        rx, ry = rotate(rest_rot, px - self.w0 / 2, py - self.h0 / 2)
        qx, qy = W / 2 + rx + pose.dx, H / 2 + ry + pose.dy
        t = math.radians(pose.rot)
        a, b = math.cos(t) / pose.sx, -math.sin(t) / pose.sx
        d, e = math.sin(t) / pose.sy, math.cos(t) / pose.sy
        cat = im.transform(self.size, Image.Transform.AFFINE,
                           (a, b, px - a * qx - b * qy, d, e, py - d * qx - e * qy),
                           resample=Image.Resampling.BICUBIC)
        shadow = Image.new("RGBA", self.size, (0, 0, 0, 0))
        shadow.paste((0, 0, 0, 110), (6, 8), cat.getchannel("A").crop((0, 0, W - 6, H - 8)))
        canvas = shadow.filter(ImageFilter.GaussianBlur(10))
        canvas.alpha_composite(cat)
        return canvas


def _phrase_audio(path: Path, sr: int) -> np.ndarray:
    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def _words(voiceover: Path, k: int) -> list[dict]:
    return json.loads((voiceover / f"phrase-{k:02d}.transcript.json").read_text())["words"]


def gesture_start(words: list[dict], at: int | None) -> float:
    """Seconds from the phrase start where a laugh begins: Whisper's start of word ``at``
    (clamped to the last word), or the phrase start when there is no ``@``. A word anchor
    survives a re-recorded take; a number of seconds would not."""
    if at is None or not words:
        return 0.0
    return float(words[min(at, len(words) - 1)]["start"])


@dataclass(frozen=True)
class Act:
    """What one appearance does, frame by frame."""
    vis: list[str]
    lid: list[str]
    gaze: list[int]
    face: list[str | None]
    poses: list[Pose]
    visible: list[bool]


def act(show: Appearance, manifest: dict, voiceover: Path, faces: dict[int, tuple[str, int | None]],
        n: int, side: str, axis: str, travel: int, head_h: int) -> Act:
    """Mouth, eyes and body of one appearance (seeded by its start: re-runs are identical)."""
    rnd = random.Random(round(show.start * 1000))
    words_of: dict[int, list[dict]] = {}
    by_id = {int(p["id"]): p for p in manifest["phrases"]}
    vis = ["X"] * n
    spans_of: dict[int, list[tuple[int, int]]] = {}
    nods: list[tuple[int, float]] = []
    for k in show.phrases:
        p = by_id[k]
        off = float(p["start"]) - show.start
        words = words_of[k] = _words(voiceover, k)
        spoken = re.findall(r"[\wÀ-ÿʻ']+", p.get("spoken") or p["text"])
        sub = viseme_track(words, spoken, n, offset=off)
        vis = [b if b != "X" else a for a, b in zip(vis, sub)]
        spans_of[k] = [(round((off + float(w["start"])) * FPS), round((off + float(w["end"])) * FPS))
                       for w in words]
        audio = voiceover / (p.get("audioFile") or f"phrase-{k:02d}.mp3")
        if audio.exists() and words:
            sr = 16000
            nods += [(round((off + t) * FPS), amp)
                     for t, amp in stress_peaks(_phrase_audio(audio, sr), sr, words)]
    spans = sorted(s for v in spans_of.values() for s in v)

    # Faces, chosen by hand: wide/squint from a word to the phrase's end, deadpan after it.
    fc: list[str | None] = [None] * n
    pops: list[int] = []
    for k in show.phrases:
        if k not in faces or not spans_of[k]:
            continue
        name, w = faces[k]
        sp = spans_of[k]
        if name in GESTURES:                      # timed acts, laid over everything below
            continue
        if name == "deadpan":
            f0 = sp[-1][1]
            f1 = next((s - LEAD_FRAMES for s, _ in spans if s > f0), n)
        else:
            f0, f1 = sp[min(w or 0, len(sp) - 1)][0] - LEAD_FRAMES, sp[-1][1]
            if name == "wide":                    # the double take: a squint, then the eyes pop
                for j in range(max(0, f0 - 3), min(n, max(0, f0))):   # the word may fall in another piece
                    fc[j] = "squint"
                if 0 <= f0 < n:
                    pops.append(f0)
        for j in range(max(0, f0), min(n, f1)):
            fc[j] = name

    # Eyes: glances mid-sentence, blinks at the pauses and on half the glances.
    gaze = gaze_track(n, spans, FPS, rnd)
    pause = round(PAUSE_S * FPS)
    cues = [e0 + 2 for (_, e0), (s1, _) in zip(spans, spans[1:]) if s1 - e0 >= pause]
    cues += [spans[-1][1] + 2] if spans else []
    cues += [j for j in range(1, n) if gaze[j] != gaze[j - 1] and rnd.random() < 0.5]
    lid = blink_track(n, cues, FPS, rnd)
    for j, f in enumerate(fc):
        if f:
            gaze[j] = 0
            lid[j] = "open" if f == "wide" else ("closed" if lid[j] == "closed" else "half")

    # Laugh: s seconds after the phrase starts, it owns the mouth (the voice-driven
    # visemes included), the eyes and the body until it ends.
    lift, gsy, tilt = np.zeros(n), np.ones(n), np.zeros(n)
    busy = np.zeros(n, bool)
    for k in show.phrases:
        if k not in faces or faces[k][0] not in GESTURES:
            continue
        name, at = faces[k]
        g = gesture(name)
        f0 = round((float(by_id[k]["start"]) - show.start + gesture_start(words_of[k], at)) * FPS)
        for i in range(len(g)):
            j = f0 + i
            if 0 <= j < n:
                vis[j], lid[j], gaze[j], fc[j] = g.mouth[i], g.lid[i], 0, name
                lift[j], gsy[j], tilt[j], busy[j] = g.lift[i], g.sy[i], g.tilt[i], True

    # Body.
    p = presence(n, FPS)
    sq = squash_stretch(p, FPS)
    breath, sway = idle(n, FPS, rnd)
    nod = nod_track(n, nods)
    nod[busy] = 0                                 # the gesture moves the head, not the voice
    pop = nod_track(n, [(f + NOD_LEAD, 1.0) for f in pops])
    for j in range(1, n):
        if fc[j] == "deadpan":                    # the stare is still: no nod, sway or breath
            nod[j], sway[j], breath[j] = nod[j - 1] * 0.8, sway[j - 1], breath[j - 1]
    sign = 1 if side == "right" else -1
    poses = []
    for j in range(n):
        hide = 1 - p[j]
        if axis == "y":
            dx, dy, sx, sy = 0.0, hide * travel, sq.across[j], sq.along[j]
        else:
            dx, dy, sx, sy = -hide * travel, 0.0, sq.along[j], sq.across[j]
        dy += NOD_DIP * head_h * nod[j] - lift[j] * head_h
        sy *= (1 + BREATH * breath[j]) * gsy[j]
        s = 1 + WIDE_POP * pop[j]
        rot = sign * (LEAN_DEG - FOLLOW_DEG * sq.speed[j] + SWAY_DEG * sway[j] + NOD_DEG * nod[j]
                      + tilt[j])
        poses.append(Pose(dx, dy, rot, sx * s, sy * s).quantized())
    return Act(vis, lid, gaze, fc, poses, [bool(x > 0.002) for x in p])


def bird_beak(a: Act, show: Appearance, manifest: dict, voiceover: Path) -> list[int]:
    """The budgie's mouth for an appearance staged by ``act``: 0 closed / 1 half / 2 wide, open
    only inside the words Whisper heard. The laugh keeps the mouth it owns on the cat, as beak
    levels; a deadpan stare is shut."""
    n = len(a.vis)
    beak = [0] * n
    by_id = {int(p["id"]): p for p in manifest["phrases"]}
    sr = 48000                                    # a whole number of samples per frame
    for k in show.phrases:
        p = by_id[k]
        audio = voiceover / (p.get("audioFile") or f"phrase-{k:02d}.mp3")
        sub = phrase_beak(_words(voiceover, k), _phrase_audio(audio, sr) if audio.exists() else None,
                          sr, n, round((float(p["start"]) - show.start) * FPS))
        beak = [max(x, y) for x, y in zip(beak, sub)]
    for j, f in enumerate(a.face):
        if f in GESTURES:
            beak[j] = BIRD_LAUGH[a.vis[j]]
        elif f == "deadpan":
            beak[j] = 0
    return beak


# Frames are rendered in worker processes, each with its own copy of the art (built once).
_ART: dict = {}


def _boil_fields(h: int, w: int) -> list[list[np.ndarray]]:
    rng = np.random.default_rng(5)
    fields = []
    for _ in range(BOIL_FRAMES):
        f = [nd.gaussian_filter(rng.normal(0, 1, (h, w)), 18) for _ in range(2)]
        fields.append([x * 1.6 / x.std() for x in f])
    return fields


def _art_init(geometry: str, height: int, character: str = "cat") -> None:
    if character == "parraleak":
        rig = load_rig(Path(geometry))
        _ART.update(rig=rig, stage=_Stage(*rig.base.size, height, BIRD_PIVOT_Y), draw=_drawn_bird)
        _drawn_bird.cache_clear()
        return
    sprites = build_sprites(Path(geometry))
    h, w = sprites.plate.shape[:2]
    _ART.update(sprites=sprites, fields=_boil_fields(h, w), grid=np.mgrid[0:h, 0:w],
                stage=_Stage(w, h, height), draw=_drawn)
    _drawn.cache_clear()


@lru_cache(maxsize=96)
def _drawn(vis: str, lid: str, gaze: float, pupil: str, scale: float, boil: int) -> Image.Image:
    img = face(_ART["sprites"], vis, lid, gaze, pupil, scale)
    dy, dx = _ART["fields"][boil]
    yy, xx = _ART["grid"]
    img = np.stack([nd.map_coordinates(img[..., c].astype(float), [yy + dy, xx + dx], order=1)
                    for c in range(4)], -1).clip(0, 255).astype(np.uint8)
    return _ART["stage"].scaled(img)


@lru_cache(maxsize=96)
def _drawn_bird(beak: int, lid: float, eye_scale: float, mirrored: bool) -> Image.Image:
    img = np.asarray(compose_bird(_ART["rig"], beak, lid, eye_scale, round_lid=True))
    return _ART["stage"].scaled(img[:, ::-1].copy() if mirrored else img)


def _render_batch(batch: list[tuple[str, str, tuple, Pose]], frames_dir: str) -> int:
    for name, side, key, pose in batch:
        rest = LEAN_DEG if side == "right" else -LEAN_DEG
        _ART["stage"].pose(_ART["draw"](*key), pose, rest).save(Path(frames_dir) / name, compress_level=1)
    return len(batch)


def render_mascot(*, video: Path, voiceover: Path, groups: list[list[int]], geometry: Path,
                  output: Path, height_frac: float = 0.42, cut_frac: float | None = None,
                  faces: dict | None = None,
                  blocked: list[tuple[float, float]] | None = None,
                  watch: list[Watch] | None = None, character: str = "cat") -> Path:
    """Overlay the talking mascot (``character``: the cat, or the budgie "parraleak") on ``video`` for each group of phrases. ``faces`` is the cards
    file's ``mascot.faces``: {"<phrase id>": "wide@<word>" | "squint@<word>" | "deadpan"
    | "laugh@<word>"}. ``watch`` (``watch_spans``): the meme shots the cat watches, quiet, in
    the frame's free band, on its own overlay stream.

    Plan first (every frame named by a hash of what it shows), then skip everything if the
    overlay is cached; otherwise render the frames in parallel, overlay, and drop the frames:
    they are derived, a few hundred MB per video, and cheap to make again."""
    if character not in CHARACTERS:
        raise ValueError(f"mascot character {character!r}: expected one of {tuple(CHARACTERS)}")
    bird = character == "parraleak"
    drawing_key = "sprite" if bird else "drawing"
    geo = json.loads(geometry.read_text())
    if drawing_key not in geo:
        raise ValueError(f"{geometry} is not the geometry of {character!r} (no \"{drawing_key}\")")
    manifest = json.loads((voiceover / "manifest.json").read_text())
    face_of = parse_faces(faces)
    watch = watch or []
    shows = appearances(manifest, groups,
                        deadpan=frozenset(k for k, (f, _) in face_of.items() if f == "deadpan"),
                        until={k: gesture_start(_words(voiceover, k), at) + len(gesture(f)) / FPS
                               for k, (f, at) in face_of.items() if f in GESTURES})
    mute = [k for k in sorted(face_of) if bird and k in {i for s in shows for i in s.phrases}
            and not _words(voiceover, k)]
    if mute:
        raise ValueError(f"mascot faces for phrases {mute}: their transcripts have no words to place them on")
    stray = set(face_of) - {k for s in shows for k in s.phrases}
    if stray:
        raise ValueError(f"mascot faces for phrases {sorted(stray)} the {'bird' if bird else 'cat'} does not speak")
    if blocked:
        on_receipt = faces_on_receipts(manifest, face_of, lambda k: _words(voiceover, k), blocked)
        if on_receipt:
            raise ValueError("mascot faces land on a receipt shot, where the cat is off: "
                             + "; ".join(on_receipt) + ". Move them to a phrase without one.")
        shows = clear_of(shows, blocked)
    work = output.parent / f".mascot-{output.stem}"
    frames_dir = work / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    v = probe_video(video)
    vw, vh = int(v["width"]), int(v["height"])
    height = round(min(vw, vh) * height_frac)
    if vh > vw:  # portrait: one side, see placement()
        shows = [replace(s, side="left") for s in shows]

    drawn_h = height                              # the whole drawing; ``height`` is the head's
    if bird:
        layout = BIRD["portrait" if vh > vw else "landscape"]
        drawn_h = round(height * layout.size)
        cut_frac = layout.cut_frac if cut_frac is None else cut_frac
        stage = _Stage(*load_rig(geometry).base.size, drawn_h, BIRD_PIVOT_Y)
    else:
        cut_frac = 0.16 if cut_frac is None else cut_frac
        sprites = build_sprites(geometry)
        bad = registration_ok(sprites)
        if bad:
            raise RuntimeError(f"mouths {bad} change pixels outside the mouth box")
        H, W = sprites.plate.shape[:2]
        stage = _Stage(W, H, height)
    pw, ph = stage.legacy
    # Two caption lines of the fill layout (Fontsize 0.055 w, 1.3 line height) stay clear.
    where = placement(vw, vh, pw, ph, cut_frac,
                      caption_px=SUBTITLE_LINES * round(round(vw * 0.055) * 1.3))
    axis = where["axis"]
    travel = ph if axis == "y" else pw
    if bird:
        where["x_right"] += round(pw * layout.aside)
        where["x_left"] -= round(pw * layout.aside)
        # Only the part inside the frame has to leave it; the spring overshoots in proportion.
        travel = vh - where["y"] if axis == "y" else pw + where["x_left"]
    drawing = geometry.parent / geo[drawing_key]
    art = hashlib.sha1(geometry.read_bytes() + drawing.read_bytes()
                       + repr((character, RENDER_VERSION, BIRD_VERSION, stage.size, drawn_h) if bird
                              else (RENDER_VERSION, stage.size, height)).encode()).hexdigest()[:12]

    todo: dict[str, tuple[str, tuple, Pose]] = {}

    def frame(side: str, key: tuple, pose: Pose) -> str:
        name = f"{side}-{hashlib.sha1(repr((art, side, key, pose)).encode()).hexdigest()[:16]}.png"
        todo.setdefault(name, (side, key, pose))
        return name

    blank = f"blank-{stage.size[0]}x{stage.size[1]}.png"
    total_frames = round(probe_duration(video) * FPS)
    for side in ("right", "left"):
        sign = 1 if side == "right" else -1
        seq: list[list] = []

        def put(name: str, count: int = 1) -> None:
            if seq and seq[-1][0] == name:
                seq[-1][1] += count
            else:
                seq.append([name, count])

        t_frames = 0
        for show in (s for s in shows if s.side == side):
            f0, f1 = round(show.start * FPS), round(show.end * FPS)
            if f0 > t_frames:
                put(blank, f0 - t_frames)
            n = f1 - f0
            a = act(show, manifest, voiceover, face_of, n, side, axis, travel, height)
            beak = bird_beak(a, show, manifest, voiceover) if bird else []
            for j in range(n):
                if not a.visible[j]:
                    put(blank)
                    continue
                wide = a.face[j] == "wide"
                if bird:
                    key = (beak[j], BIRD_LID[a.lid[j]], BIRD_WIDE_EYE if wide else 1.0, side == "left")
                    put(frame(side, key, a.poses[j]))
                    continue
                key = (a.vis[j], a.lid[j], -sign * GAZE_PX * a.gaze[j],
                       "round" if wide else "slit", WIDE_EYES if wide else 1.0,
                       (j // BOIL_EVERY) % BOIL_FRAMES)
                put(frame(side, key, a.poses[j]))
            t_frames = f1
        if total_frames > t_frames:
            put(blank, total_frames - t_frames)
        lines = ["ffconcat version 1.0"]
        for name, count in seq:
            lines += [f"file '{name}'", f"duration {count / FPS:.6f}"]
        lines.append(f"file '{seq[-1][0]}'")
        (frames_dir / f"{side}.ffconcat").write_text("\n".join(lines) + "\n")

    # The watching cat (memes aimed at it): its own stream, its own place and scale per meme.
    # One placement per video keeps it one overlay; memes of different clips/sides would need more.
    spots = []
    for w in watch:
        sv = probe_video(w.src)
        spots.append(watch_placement(vw, vh, pw, ph, w.pos, int(sv["width"]), int(sv["height"]),
                                     cut_frac))
        if bird and axis == "y":                  # 16:9: the same corner as its talking self
            spots[-1] |= {"x": where["x_left"], "travel": travel}
    if len({repr(sp) for sp in spots}) > 1:
        raise ValueError(f"the watched memes need different places for the cat {spots}: one per video for now")
    if watch:
        spot = spots[0]
        seq = []
        t_frames = 0

        def wput(name: str, count: int = 1) -> None:
            if seq and seq[-1][0] == name:
                seq[-1][1] += count
            else:
                seq.append([name, count])

        for w in sorted(watch, key=lambda x: x.start):
            f0, f1 = round(w.start * FPS), round(w.end * FPS)
            if f0 > t_frames:
                wput(blank, f0 - t_frames)
            n = f1 - f0
            a = watch_act(n, spot["axis"], spot["travel"], w.start)
            for j in range(n):
                if not a.visible[j]:
                    wput(blank)
                    continue
                key = ((0, BIRD_LID[a.lid[j]], 1.0, True) if bird else
                       (a.vis[j], a.lid[j], GAZE_PX * a.gaze[j], "slit", 1.0,
                        (j // BOIL_EVERY) % BOIL_FRAMES))
                wput(frame("left", key, a.poses[j]))
            t_frames = f1
        if total_frames > t_frames:
            wput(blank, total_frames - t_frames)
        lines = ["ffconcat version 1.0"]
        for name, count in seq:
            lines += [f"file '{name}'", f"duration {count / FPS:.6f}"]
        lines.append(f"file '{seq[-1][0]}'")
        (frames_dir / "watch.ffconcat").write_text("\n".join(lines) + "\n")

    # Past a frame edge ("recortado por los bordes"): bottom corners, or the left side on a phone.
    # The stage is larger than the old fixed canvas, centred on it.
    y = where["y"] + stage.shift[1]
    x_right, x_left = where["x_right"] + stage.shift[0], where["x_left"] + stage.shift[0]
    graph = (f"[1:v]fps={FPS},format=rgba[r];[2:v]fps={FPS},format=rgba[l];"
             f"[0:v][r]overlay=x={x_right}:y={y}:eof_action=pass:format=auto[a];"
             f"[a][l]overlay=x={x_left}:y={y}:eof_action=pass:format=auto,format=yuv420p[v]")
    watch_in = []
    if watch:
        k = spot["scale"]
        wx, wy = round(spot["x"] + stage.shift[0] * k), round(spot["y"] + stage.shift[1] * k)
        size = f",scale={round(stage.size[0] * k)}:{round(stage.size[1] * k)}:flags=lanczos" if k != 1.0 else ""
        graph = graph.replace(":format=auto,format=yuv420p[v]", ":format=auto[b]")
        graph += (f";[3:v]fps={FPS},format=rgba{size}[w];"
                  f"[b][w]overlay=x={wx}:y={wy}:eof_action=pass:format=auto,format=yuv420p[v]")
        watch_in = ["-f", "concat", "-safe", "0", "-i", str(frames_dir / "watch.ffconcat")]
    args = [ffmpeg_bin(), "-y", "-i", str(video),
            "-f", "concat", "-safe", "0", "-i", str(frames_dir / "right.ffconcat"),
            "-f", "concat", "-safe", "0", "-i", str(frames_dir / "left.ffconcat"),
            *watch_in,
            "-filter_complex", graph, "-map", "[v]", "-map", "0:a?",
            "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-c:a", "copy",
            "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", str(output)]
    # The concat lists name every frame by a hash of what it shows (drawing, geometry, pose),
    # so they, plus the video, decide whether the overlay re-runs.
    inputs = [video, geometry, drawing, frames_dir / "right.ffconcat", frames_dir / "left.ffconcat",
              *([frames_dir / "watch.ffconcat"] if watch else [])]
    if is_cached(args, inputs=inputs, output=output, cache_dir=work, cache_key="overlay"):
        return output

    Image.new("RGBA", stage.size, (0, 0, 0, 0)).save(frames_dir / blank)
    jobs = sorted(((name, *spec) for name, spec in todo.items() if not (frames_dir / name).exists()),
                  key=lambda job: job[2])        # same face together: the worker's cache hits
    workers = min(os.cpu_count() or 1, 8)
    if len(jobs) < 200 or workers == 1:
        _art_init(str(geometry), drawn_h, character)
        _render_batch(jobs, str(frames_dir))
    else:
        size = math.ceil(len(jobs) / (workers * 3))
        with ProcessPoolExecutor(workers, initializer=_art_init,
                                 initargs=(str(geometry), drawn_h, character)) as pool:
            list(pool.map(_render_batch, [jobs[i:i + size] for i in range(0, len(jobs), size)],
                          [str(frames_dir)] * math.ceil(len(jobs) / size)))
    cached_run(args, inputs=inputs, output=output, cache_dir=work, cache_key="overlay")
    for png in frames_dir.glob("*.png"):
        png.unlink()
    return output
