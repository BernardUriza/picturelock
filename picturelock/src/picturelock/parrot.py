"""Parraleak, the channel's budgie, speaking a voice file (cutout rig; approved 15-dic-2026).

One drawing, cut into two parts by its geometry file (``mascot/parraleak/parraleak.json``):

- **the whole beak** (warm pixels below ``beak_top``, with their ink outline) lifts as ONE piece
  about a hinge under the cere — the lower-mandible-only version read as a beak splitting, not
  opening (Bernard, 15-dic: «que se mueva el pico completo»). Under it the mouth is painted dark,
  so a closed beak is the original drawing pixel for pixel;
- **a lid** of the head's grey closes over the eye, fast down and slow up.

The beak has three levels from the per-frame loudness (fast attack, slow release, hysteresis,
a 2-frame minimum hold, 2 frames ahead of the sound, as Catbor), and it only moves inside a word
Whisper heard, so it shuts in the pauses. The bird springs in from the left (``mascot_motion.spring``),
breathes, and dips forward on loud syllables. Output: a vertical MP4 with the voice.

The same rig is the overlay mascot of a video (``picturelock mascot --character parraleak``):
``mascot.py`` stages it like the cat and takes the drawing (``compose_bird``) and the beak of each
phrase (``phrase_beak``) from here.
"""
from __future__ import annotations

import json
import math
import random
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from picturelock.mascot_motion import spring

FPS, W, H = 30, 1080, 1920
LEAD, HOLD = 2, 2
UP, DOWN = (0.22, 0.52), (0.14, 0.42)  # thresholds to open half / wide, and to fall back
BG = (20, 22, 28)


@dataclass(frozen=True)
class Rig:
    base: Image.Image    # the drawing with the mouth painted under the beak
    beak: Image.Image    # the beak alone, transparent elsewhere
    lid_rgb: tuple[int, int, int]
    hinge: tuple[float, float]
    open_deg: tuple[float, float, float]
    eye: tuple[float, float]
    eye_r: float
    scale: float


def load_rig(geometry: Path) -> Rig:
    g = json.loads(geometry.read_text())
    sprite = Image.open(geometry.parent / g["sprite"]).convert("RGBA")
    a = np.asarray(sprite).astype(int)
    r, gr, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    zone = (yy >= g["beak_top"]) & (xx < g["beak_max_x"])
    beak = (r > gr + 30) & (r > b + 40) & (al > 200) & zone & (yy < g["beak_max_y"])
    from scipy import ndimage as nd
    dark = np.maximum(np.maximum(r, gr), b) < 90
    beak |= nd.binary_dilation(beak, iterations=2) & dark & zone  # keep the ink outline
    piece = np.zeros_like(a)
    piece[beak] = a[beak]
    base = a.copy()
    base[beak, :3] = g["mouth_rgb"]
    y0, y1, x0, x1 = g["lid_sample"]
    m = np.median(a[y0:y1, x0:x1, :3].reshape(-1, 3), axis=0)
    lid = (int(m[0]), int(m[1]), int(m[2]))
    return Rig(Image.fromarray(base.astype(np.uint8), "RGBA"), Image.fromarray(piece.astype(np.uint8), "RGBA"),
               lid, tuple(g["hinge"]), tuple(g["open_deg"]), tuple(g["eye"]), g["eye_r"], g["scale"])


def envelope(samples: np.ndarray, sr: int, pad: int) -> np.ndarray:
    """Per-frame loudness 0..~1 (95th percentile = 1), fast attack / slow release, ``pad`` silent frames each side."""
    hop = sr // FPS
    n = len(samples) // hop + 1
    x = np.pad(samples, (0, n * hop + hop - len(samples)))
    env = np.array([math.sqrt(float(np.mean(x[i * hop:i * hop + 2 * hop] ** 2))) for i in range(n)])
    env /= max(float(np.percentile(env, 95)), 1e-6)
    out, e = [], 0.0
    for v in env:
        e += (0.65 if v > e else 0.3) * (v - e)
        out.append(e)
    return np.concatenate([np.zeros(pad), np.array(out), np.zeros(pad)])


def beak_track(env: np.ndarray, hold: int = HOLD, lead: int = LEAD) -> list[int]:
    """0 closed / 1 half / 2 wide, with hysteresis and a minimum hold, shifted ``lead`` frames early."""
    state, held, track = 0, 0, []
    for v in env:
        want = state
        if state == 0 and v > UP[0]:
            want = 2 if v > UP[1] else 1
        elif state == 1:
            want = 2 if v > UP[1] else (0 if v < DOWN[0] else 1)
        elif state == 2 and v < DOWN[1]:
            want = 0 if v < DOWN[0] else 1
        if want != state and held >= hold:
            state, held = want, 0
        else:
            held += 1
        track.append(state)
    return track[lead:] + [0] * lead


def word_gate(words: list[dict], n: int, pad: int) -> np.ndarray:
    """True on the frames inside a heard word, one frame of margin each side."""
    gate = np.zeros(n, bool)
    for w in words:
        a, b = int(w["start"] * FPS) + pad - 1, int(math.ceil(w["end"] * FPS)) + pad + 1
        gate[max(a, 0):min(b, n)] = True
    return gate


def gated_beak(env: np.ndarray, gate: np.ndarray) -> list[int]:
    n = len(env)
    return [b if gate[min(i + LEAD, n - 1)] else 0 for i, b in enumerate(beak_track(env * gate))]


PHRASE_PAD = 8      # silent frames around a phrase: room for the lead and the word margin
NO_AUDIO_LEVEL = 0.4  # words but no audio file: half open on each word


def phrase_beak(words: list[dict], samples: np.ndarray | None, sr: int, n: int, start: int) -> list[int]:
    """Beak level per frame of an ``n``-frame appearance for ONE phrase that begins at frame
    ``start`` (negative when a receipt cut the phrase's head off). ``words`` are seconds from the
    phrase start; ``samples`` is the phrase's mono audio."""
    out = [0] * n
    if not words:
        return out
    if samples is None or not len(samples):
        env = np.full(math.ceil(max(float(w["end"]) for w in words) * FPS) + 2 * PHRASE_PAD, NO_AUDIO_LEVEL)
    else:
        env = envelope(samples, sr, PHRASE_PAD)
    for i, b in enumerate(gated_beak(env, word_gate(words, len(env), PHRASE_PAD))):
        j = start - PHRASE_PAD + i
        if 0 <= j < n:
            out[j] = b
    return out


def blink_track(n: int, seed: int = 7) -> np.ndarray:
    rnd, lid, f = random.Random(seed), np.zeros(n), int(FPS * 1.2)
    shape = [0.5, 1, 1, 0.75, 0.5, 0.25]  # close fast, open slow
    while f < n - len(shape):
        lid[f:f + len(shape)] = shape
        f += int(FPS * rnd.uniform(2.2, 4.5))
    return lid


def _grow_eye(bird: Image.Image, rig: Rig, scale: float) -> None:
    """The eye redrawn ``scale`` times larger around its own centre, in place."""
    (cx, cy), r = rig.eye, rig.eye_r + 1
    big = bird.resize((round(2 * r * scale), round(2 * r * scale)), Image.Resampling.LANCZOS,
                      box=(cx - r, cy - r, cx + r, cy + r))
    mask = Image.new("L", big.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, big.width - 1, big.height - 1], fill=255)
    bird.paste(big, (round(cx - big.width / 2), round(cy - big.height / 2)), mask)


def compose_bird(rig: Rig, beak: int, lid: float, eye_scale: float = 1.0, round_lid: bool = False) -> Image.Image:
    """The drawing with this beak level and this much lid, at its own size, unposed. ``round_lid``
    clips the lid to the eye's disc: a blink passes as a square, a held stare does not."""
    bird = rig.base.copy()
    piece = rig.beak
    if beak:  # rotate premultiplied so the edge does not drag a dark fringe
        piece = piece.convert("RGBa").rotate(rig.open_deg[beak], resample=Image.Resampling.BICUBIC, center=rig.hinge).convert("RGBA")
    bird.alpha_composite(piece)
    if eye_scale != 1.0:
        _grow_eye(bird, rig, eye_scale)
    if lid > 0:
        lidded = bird.copy() if round_lid else bird
        d = ImageDraw.Draw(lidded)
        (cx, cy), r = rig.eye, rig.eye_r
        top = cy - r - 1
        bottom = top + (2 * r + 2) * lid
        d.rectangle([cx - r - 1, top, cx + r + 1, bottom], fill=rig.lid_rgb + (255,))
        d.line([cx - r, bottom, cx + r, bottom], fill=(25, 25, 25, 255), width=2)
        if round_lid:
            disc = Image.new("L", (bird.width * 4, bird.height * 4), 0)
            ImageDraw.Draw(disc).ellipse([4 * (v + s * (r + 1)) for s in (-1, 1) for v in (cx + 0.5, cy + 0.5)], fill=255)
            bird.paste(lidded, (0, 0), disc.resize(bird.size, Image.Resampling.LANCZOS))
            if lid >= 1:  # the lash line, which the disc cut off: a shut eye, not a grey dot
                ImageDraw.Draw(bird).arc([cx - r, cy - r, cx + r, cy + r], 15, 165, fill=(25, 25, 25, 255), width=2)
    return bird


def draw_bird(rig: Rig, beak: int, lid: float, breathe: float, tilt: float) -> Image.Image:
    bird = compose_bird(rig, beak, lid)
    w, h = bird.size
    big = bird.resize((int(w * rig.scale * (1 - breathe / 2)), int(h * rig.scale * (1 + breathe))), Image.Resampling.LANCZOS)
    return big.convert("RGBa").rotate(tilt, resample=Image.Resampling.BICUBIC, expand=True,
                                     center=(big.width * 0.45, big.height * 0.9)).convert("RGBA")


def _pcm(voice: Path, sr: int = 48000) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(voice), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def render_parrot(voice: Path, geometry: Path, output: Path, words: list[dict] | None = None) -> dict:
    """Render the budgie speaking ``voice``. ``words`` = Whisper word stamps; fetched via escucha when None."""
    rig = load_rig(geometry)
    pad = int(FPS * 0.7)
    env = envelope(_pcm(voice), 48000, pad)
    n = len(env)
    if words is None:
        from escucha.archivo import transcribir_archivo  # pyright: ignore[reportMissingImports]
        words = transcribir_archivo(voice, "es", palabras=True, avisar=lambda *_: None,
                                    archivo_token=Path.home() / ".secrets/susurro-key-picturelock.txt")["words"]
    heard: list[dict] = words
    beaks = gated_beak(env, word_gate(heard, n, pad))
    lids = blink_track(n)
    output.parent.mkdir(parents=True, exist_ok=True)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-itsoffset", f"{pad / FPS:.3f}", "-i", str(voice),
                           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                           "-c:a", "aac", "-af", "apad", "-t", f"{n / FPS:.3f}", str(output)], stdin=subprocess.PIPE)
    assert ff.stdin
    for i in range(n):
        t = i / FPS
        slide = spring(t, 0.55, 0.35) * (1 - spring(t - (n / FPS - 0.45), 0.45, 0.0))
        sprite = draw_bird(rig, beaks[i], float(lids[i]), 0.012 * math.sin(2 * math.pi * t / 2.6),
                           4.0 * float(env[min(i + 1, n - 1)]) - 1.0)
        canvas = Image.new("RGBA", (W, H), BG + (255,))
        x = int(-sprite.width + (sprite.width + 60) * slide)
        if x > -sprite.width:
            canvas.alpha_composite(sprite, (x, H - sprite.height - 380)) if x >= 0 else \
                canvas.alpha_composite(sprite.crop((-x, 0, sprite.width, sprite.height)), (0, H - sprite.height - 380))
        ff.stdin.write(canvas.convert("RGB").tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError(f"ffmpeg failed writing {output}")
    return {"frames": n, "seconds": n / FPS, "beak_open": sum(1 for b in beaks if b), "words": len(heard)}
