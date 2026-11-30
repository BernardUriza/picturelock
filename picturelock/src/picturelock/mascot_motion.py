"""How the cat moves: the curves and schedules that make one rigid drawing act.

Pure functions of time and of the voice: no pixels here, ``mascot.py`` turns them into frames.
Researched 2026-10-17; each number traces to a source:

- **Entrance**: a damped spring instead of an ease that stops dead, so the head overshoots and
  settles (Apple WWDC23 "duration + bounce": stiffness = (2π/d)², ζ = 1 − bounce). The exit is
  easeInBack (Penner): a ~10 % dip back in, then it zips out. Squash & stretch keep the area
  (sx·sy = 1): stretched while it travels fast, squashed at the top of the overshoot.
- **Nods**: head motion follows prosody (Munhall et al. 2004; Busso et al. 2007, r ≈ 0.7). A
  nod starts ~120 ms before the stressed syllable, moves fastest on it and peaks ~100 ms after
  (Carignan et al. 2024, JASA). Keep it small: doubling natural head motion hurt
  intelligibility below no motion at all (Munhall).
- **Breathing / sway**: sines whose periods never line up, so the loop never shows (the Live2D
  breath sample: 3.2, 5.5, 6.5 s).
- **Blinks**: close fast, open slow (Kwon et al. 2013: 76 / 58 / 438 ms), at the pauses of the
  speech (Nakano & Kitazawa 2010) and with big gaze shifts (Evinger et al. 1994), about 2.3 s
  apart while talking (Bentivoglio et al. 1997).
- **Gaze**: a speaker's eyes leave the listener about half the time and come back at pauses
  (Lee, Badler & Badler 2002 "Eyes Alive"; SmartBody: 41 % on the listener while talking). A
  saccade lasts 1–2 frames, so the pupil snaps.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np

ENTER_SECONDS = 0.45        # the spring's "duration"
ENTER_BOUNCE = 0.45         # ζ = 0.55: ~13 % overshoot, cartoon rather than UI
EXIT_FRAMES = 10
STRETCH = 0.12              # along the travel axis at full speed
OVERSHOOT_SQUASH = 0.6      # per unit of travel past the rest pose
V_REF = 5.0                 # travel units per second that count as "full speed"

NOD_LEAD = 4                # frames from a nod's onset to the stressed peak (~130 ms)
NOD_RISE = 7                # onset -> apex
NOD_KEEP = 0.4              # nod on the loudest 40 % of the words (~1 nod per 2-3 words)

BREATH_S, SWAY_S = 3.2345, (5.5345, 6.5345)

BLINK = ("half", "closed", "closed", "half", "half")   # 1 closing, 2 closed, 2 opening
BLINK_MIN_GAP, BLINK_MAX_GAP = 1.2, 4.0                # seconds between blinks
PAUSE_S = 0.25              # a gap between words that counts as a pause

GAZE_CAMERA_S = (1.1, 3.1)  # look at the viewer this long, then glance away
GAZE_AWAY_S = (0.5, 1.3)


# ── entrance and exit ─────────────────────────────────────────────────────────────────────

def spring(t: float, duration: float = ENTER_SECONDS, bounce: float = ENTER_BOUNCE) -> float:
    """Position 0 -> 1 of a damped spring released at rest at t = 0 (closed form)."""
    if t <= 0:
        return 0.0
    w = 2 * math.pi / duration
    z = 1 - bounce
    if z >= 1:
        return 1 - math.exp(-w * t) * (1 + w * t)
    wd = w * math.sqrt(1 - z * z)
    return 1 - math.exp(-z * w * t) * (math.cos(wd * t) + z * w / wd * math.sin(wd * t))


def ease_in_back(x: float, c1: float = 1.70158) -> float:
    return (c1 + 1) * x ** 3 - c1 * x ** 2


def presence(n: int, fps: int) -> np.ndarray:
    """Per frame, how far the cat is out of its edge: 0 hidden, 1 at rest, >1 overshooting.
    Springs in from frame 0; the last ``EXIT_FRAMES`` dip and leave (fewer on a short show)."""
    p = np.array([spring(j / fps) for j in range(n)])
    k = min(EXIT_FRAMES, n // 3)
    if k:
        x = np.arange(1, k + 1) / k
        p[n - k:] = p[n - k - 1] * (1 - np.array([ease_in_back(v) for v in x]))
    return p


@dataclass(frozen=True)
class Squash:
    along: np.ndarray       # scale along the travel axis
    across: np.ndarray      # = 1 / along: the area is kept
    speed: np.ndarray       # signed, -1..1 (+ coming out of the edge)


def squash_stretch(p: np.ndarray, fps: int) -> Squash:
    v = np.gradient(p) * fps / V_REF if len(p) > 1 else np.zeros_like(p)
    speed = np.clip(v, -1, 1)
    along = 1 + STRETCH * np.abs(speed) - OVERSHOOT_SQUASH * np.clip(p - 1, 0, None)
    return Squash(along, 1 / along, speed)


# ── nods from the voice ───────────────────────────────────────────────────────────────────

def rms_db(samples: np.ndarray, sr: int, win_s: float = 0.025, hop_s: float = 0.010) -> tuple[np.ndarray, float]:
    """Loudness envelope in dB (25 ms windows, 10 ms hop, 50 ms smoothing) and its hop."""
    win, hop = max(1, int(win_s * sr)), max(1, int(hop_s * sr))
    if len(samples) < win:
        return np.full(1, -120.0), hop_s
    c = np.concatenate([[0.0], np.cumsum(samples.astype(float) ** 2)])
    starts = np.arange(0, len(samples) - win + 1, hop)
    rms = np.sqrt((c[starts + win] - c[starts]) / win)
    db = 20 * np.log10(rms + 1e-9)
    return np.convolve(db, np.ones(5) / 5, mode="same"), hop_s


def stress_peaks(samples: np.ndarray, sr: int, words: list[dict],
                 keep: float = NOD_KEEP) -> list[tuple[float, float]]:
    """(seconds, strength 0.5..1) at the loudest instant of the most stressed words.
    One candidate per Whisper word, so a nod never lands between words."""
    env, hop = rms_db(samples, sr)
    cand = []
    for w in words:
        i0 = int(float(w["start"]) / hop)
        i1 = max(i0 + 1, int(float(w["end"]) / hop))
        seg = env[i0:i1]
        if len(seg):
            k = int(seg.argmax())
            cand.append(((i0 + k) * hop, float(seg[k])))
    if not cand:
        return []
    n = max(1, math.ceil(len(cand) * keep))
    top = sorted(cand, key=lambda c: c[1], reverse=True)[:n]
    lo, hi = min(c[1] for c in top), max(c[1] for c in top)
    return sorted((t, 0.5 + 0.5 * ((db - lo) / (hi - lo) if hi > lo else 1.0)) for t, db in top)


def nod_template() -> np.ndarray:
    """One nod, from its onset: a smooth dip to the apex, then a damped return with a rebound."""
    rise = 0.5 - 0.5 * np.cos(np.pi * np.arange(NOD_RISE + 1) / NOD_RISE)
    k = np.arange(1, 21)
    fall = np.exp(-k / 4) * np.cos(np.pi * k / 9)
    return np.concatenate([rise, fall])


def nod_track(n: int, events: list[tuple[int, float]]) -> np.ndarray:
    """Sum of nods; ``events`` = (frame of the stressed peak, strength)."""
    out = np.zeros(n)
    tpl = nod_template()
    for f, amp in events:
        s = f - NOD_LEAD
        for i, v in enumerate(tpl):
            if 0 <= s + i < n:
                out[s + i] += amp * v
    return np.clip(out, -0.5, 1.3)


def idle(n: int, fps: int, rnd: random.Random) -> tuple[np.ndarray, np.ndarray]:
    """(breath -1..1, sway -1..1) with a fresh phase per appearance, so no two look alike."""
    t = np.arange(n) / fps
    a, b, c = (rnd.uniform(0, 2 * math.pi) for _ in range(3))
    breath = np.sin(2 * math.pi * t / BREATH_S + a)
    sway = 0.6 * np.sin(2 * math.pi * t / SWAY_S[0] + b) + 0.4 * np.sin(2 * math.pi * t / SWAY_S[1] + c)
    return breath, sway


# ── eyes ──────────────────────────────────────────────────────────────────────────────────

def speech_spans(words: list[tuple[int, int]], fps: int) -> list[tuple[int, int]]:
    """Merge word spans (frames) closer than a pause into stretches of continuous speech."""
    out: list[list[int]] = []
    for s, e in sorted(words):
        if out and s - out[-1][1] < round(PAUSE_S * fps):
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [(s, e) for s, e in out]


def gaze_track(n: int, words: list[tuple[int, int]], fps: int, rnd: random.Random) -> list[int]:
    """0 = at the viewer, 1 = glancing at the video. Away only mid-speech, switching on a word
    onset; every pause brings the eyes back to the viewer."""
    g = [0] * n
    for s, e in speech_spans(words, fps):
        onsets = sorted(ws for ws, _ in words if s <= ws < e)
        t = s + round(rnd.uniform(*GAZE_CAMERA_S) * fps)
        while True:
            go = next((o for o in onsets if o >= t), None)
            if go is None:
                break
            back = next((o for o in onsets if o >= go + round(rnd.uniform(*GAZE_AWAY_S) * fps)), e)
            for j in range(max(go, 0), min(back, e, n)):   # a piece cut by a receipt starts mid-phrase
                g[j] = 1
            t = back + round(rnd.uniform(*GAZE_CAMERA_S) * fps)
    return g


def blink_track(n: int, cues: list[int], fps: int, rnd: random.Random, start: int = 0) -> list[str]:
    """Lid per frame ("open" | "half" | "closed"). Blinks land on ``cues`` (pauses, gaze shifts)
    when they are far enough apart; a stretch with no cue gets one anyway before it stares."""
    lids = ["open"] * n
    lo, hi = round(BLINK_MIN_GAP * fps), round(BLINK_MAX_GAP * fps)
    at: list[int] = []
    last = start - lo
    for c in sorted(set(cues)) + [n + hi]:
        while c - last > hi:                      # too long without one: fill it in
            last += round(rnd.uniform(BLINK_MIN_GAP + 0.6, BLINK_MAX_GAP) * fps)
            if last < n - len(BLINK):
                at.append(last)
        if c - last >= lo and c < n - len(BLINK):
            at.append(c)
            last = c
    for b in at:
        for i, lid in enumerate(BLINK):
            if 0 <= b + i < n:
                lids[b + i] = lid
    return lids


# ── faces (chosen by hand in the cards file) ─────────────────────────────────────────────

FACES = ("wide", "squint", "deadpan", "laugh")
GESTURES = ("laugh",)            # a fixed-length act; "@" is a word index like every face
# The yawn is gone (Bernard 2026-10-21: not a natural expression). The laugh is drawn here and
# HEARD from the voice take: its «jajaja» is written in the script, never a separate sound file.


def parse_faces(spec: dict | None) -> dict[int, tuple[str, int | None]]:
    """``{"7": "wide@3", "9": "deadpan", "4": "laugh@5"}`` ->
    {7: ("wide", 3), 9: ("deadpan", None), 4: ("laugh", 5)}.
    ``@k`` is always word k of that phrase's transcript (Whisper's words), so it survives a
    re-recorded take and a regrid. wide/squint start at word k (default its first word) and
    last to the phrase's end; deadpan is the stare AFTER the phrase's last word, to the end of
    the appearance; laugh is a fixed-length act (``gesture``) that starts where word k
    starts (default: where the phrase starts) and overrides the mouth, eyes and body."""
    out: dict[int, tuple[str, int | None]] = {}
    for k, v in (spec or {}).items():
        if k.startswith("_"):
            continue
        face, _, at = str(v).partition("@")
        if face not in FACES:
            raise ValueError(f"mascot face {v!r}: expected one of {FACES}, optionally @<word index>")
        try:
            when = int(at) if at else None
        except ValueError:
            raise ValueError(f"mascot face {v!r}: bad @{at}") from None
        if when is not None and when < 0:
            raise ValueError(f"mascot face {v!r}: @ must be >= 0")
        out[int(k)] = (face, when)
    return out


# ── gesture: the laugh ────────────────────────────────────────────────────────────────────
# Frame by frame at 30 fps. Mouths L1/L2 are the laugh open / half open; the "laugh" lid (^ ^)
# is drawn in mascot.py.

LAUGH_HOP = 4               # frames per hop: 7.5 Hz
LAUGH_HOPS = 5
LAUGH_HOLD = 22             # the grin stays, still giggling a little, after the hops
LAUGH_LIFT, LAUGH_SQUASH, LAUGH_TILT = 0.035, 0.03, 5.0


@dataclass(frozen=True)
class Gesture:
    mouth: list[str]        # a mouth sprite per frame
    lid: list[str]          # "open" | "half" | "closed" | "laugh"
    lift: np.ndarray        # head rise, fraction of the head height (+ up)
    sy: np.ndarray          # vertical scale
    tilt: np.ndarray        # degrees, + = leans further into the frame

    def __len__(self) -> int:
        return len(self.mouth)


def _smooth(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _laugh() -> Gesture:
    lead = 3                                   # the face breaks before the first hop
    hops = LAUGH_HOP * LAUGH_HOPS
    mouth = ["L2"] * lead
    for _ in range(LAUGH_HOPS):                # open on the way up, half on the way down
        mouth += ["L1"] * (LAUGH_HOP // 2) + ["L2"] * (LAUGH_HOP - LAUGH_HOP // 2)
    mouth += ["L1"] * 6 + ["L2"] * (LAUGH_HOLD - 6)
    mouth += ["D"] * 3 + ["C"] * 3 + ["X"] * 4 # winds down through the drawing's own open mouths
    n = len(mouth)
    lid = ["laugh"] * (lead + hops + LAUGH_HOLD) + ["closed"] * 2 + ["half"] * 3
    lid += ["open"] * (n - len(lid))
    t = np.arange(n, dtype=float)
    lift = np.zeros(n)
    sy = np.ones(n)
    for h in range(LAUGH_HOPS):
        amp = 1 - 0.12 * h                     # each hop a little lower
        k = np.arange(LAUGH_HOP + 1)
        f0 = lead + h * LAUGH_HOP
        lift[f0:f0 + LAUGH_HOP + 1] = np.maximum(lift[f0:f0 + LAUGH_HOP + 1],
                                                 amp * np.sin(np.pi * k / LAUGH_HOP))
        sy[f0] = 1 - LAUGH_SQUASH * amp        # squashed on the landing
    giggle = lead + hops                       # small leftover shakes while the grin holds
    k = np.arange(LAUGH_HOLD)
    lift[giggle:giggle + LAUGH_HOLD] = 0.25 * np.abs(np.sin(np.pi * k / LAUGH_HOP)) * np.exp(-k / 8)
    env = np.minimum(_smooth(t / 5), 1 - _smooth((t - lead - hops - LAUGH_HOLD + 4) / 10))
    return Gesture(mouth, lid[:n], LAUGH_LIFT * lift, sy, LAUGH_TILT * env)


def gesture(name: str) -> Gesture:
    """The laugh (~1.8 s), frame by frame at 30 fps."""
    if name == "laugh":
        return _laugh()
    raise ValueError(f"no gesture {name!r}: {GESTURES}")
