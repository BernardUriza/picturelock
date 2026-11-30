"""pa-01: build the silent 1920x1080 timeline from the terminal takes + cards, and the retimed voice manifest.

Each segment holds one or more phrases. A phrase starts LEAD s into its segment (or GAP s after the previous
phrase ends); the segment lasts until its last phrase ends + tail, or longer when its picture needs it.
"""
import json, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

REPO = Path.home() / "Documents/videopipe"
BUNDLE = REPO / "picturelock/voiceover/pa-01"
CUT = REPO / "picturelock/voiceover/pa-01-cut"
OUT = Path("/tmp/pa01")
SEG = OUT / "seg"; SEG.mkdir(exist_ok=True)
FPS, W, H, CH = 30, 1920, 1080, 920
BG = "0x0B0B0D"
GAP = 0.35
MENLO = "/System/Library/Fonts/Menlo.ttc"

man = json.loads((BUNDLE / "manifest.json").read_text())
dur = {p["id"]: p["recordedDurationSeconds"] for p in man["phrases"]}

# Terminal geometry (VHS, FontSize 34, LineHeight 1.25, Padding 36) measured on the takes.
ROW0, ROWH, COLW, X0 = 36, 42.5, 20.47, 36

S = [  # name, kind, phrases, lead, tail, extra
    ("hook", "hook", [1], 0.3, 0.5, {}),
    ("b1a", "vhs", [2, 3], 0.4, 0.4, {}),
    ("b1b", "vhs", [4, 5, 6], 0.3, 1.0, {}),
    ("b2a", "stages", [7], 0.3, 0.4, {"stages": [("chat-1", 0), ("chat-2", 1.5), ("chat-3", 3.0), ("chat-4", 4.4)]}),
    ("b2b", "vhs", [8], 0.3, 0.4, {}),
    ("b2c", "clip", [9, 10], 0.8, 1.0, {"src": "/tmp/pa01-diag/pa-01-piezas-youtube.mp4", "ss": 0}),
    ("b3a", "vhs", [11], 0.3, 0.4, {}),
    ("b3b", "vhs", [12], 1.6, 0.4, {}),
    ("b3c", "focus", [13, 14, 15, 16, 17], 0.2, 1.0, {"still": "b3b", "rows": (9, 16), "mark": (10, 3, 25, 14), "font": 30, "geom": (44, 44.0)}),
    ("b4a", "vhs", [18, 19], 0.3, 0.4, {}),
    ("b4b", "vhs", [20, 21], 0.3, 0.4, {}),
    ("b4c", "vhs", [22], 0.3, 0.6, {"min": 8.9}),
    ("b4d", "vhs", [23], 0.3, 0.4, {}),
    ("b4e", "vhs", [24], 3.6, 1.2, {}),
    ("b4f", "stages", [], 0, 0, {"stages": [("lesson", 0)], "min": 2.8}),
    ("b5a", "vhs", [25, 26], 0.3, 0.4, {}),
    ("b5b", "vhs", [27, 28], 0.3, 0.4, {}),
    ("b5c", "focus", [29, 30], 0.2, 1.0, {"still": "b5b", "rows": (1, 1), "mark": None, "font": 34, "geom": (51, 51.25)}),
    ("b6a", "vhs", [31, 32], 0.3, 0.4, {}),
    ("b6b", "timelapse", [33], 0.3, 0.4, {}),
    ("b6c", "clip", [34], 0.3, 1.0, {"src": "/tmp/pa01-demo/pa-01-piezas-youtube.mp4", "ss": 5.5}),
    ("b7a", "vhs", [35, 36], 0.3, 0.4, {}),
    ("b7b", "vhs", [37, 38, 39], 0.6, 1.0, {}),
    ("b8", "stages", [40, 41, 42, 43, 44], 0.4, 2.2, {"stages": "phrases"}),
]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"FAILED: {' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")


def probe(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))


PADV = f"pad={W}:{H}:0:0:color={BG}"
ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]


def fit(vf_in, D, out, inputs, pre=""):
    vf = f"{pre}fps={FPS},tpad=stop_mode=clone:stop_duration=120,trim=duration={D:.3f},setpts=PTS-STARTPTS"
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-vf", f"{vf},{vf_in}", *ENC, str(out)])


def focus_frames(still, D, rows, mark, out, fs, mark_t, geom):
    """Dim everything but the rule's rows, frame them in green, ease in a slight zoom; optional orange mark."""
    ROW0, ROWH = geom; COLW = fs * 0.602
    base = Image.open(OUT / f"out/last/{still}.png").convert("RGB")
    r0, r1 = rows
    y0, y1 = ROW0 + r0 * ROWH - 6, ROW0 + (r1 + 1) * ROWH + 4
    dim = Image.blend(base, Image.new("RGB", base.size, (11, 11, 13)), 0.72)
    lit = dim.copy(); lit.paste(base.crop((0, int(y0), W, int(y1))), (0, int(y0)))
    d = ImageDraw.Draw(lit)
    d.rounded_rectangle([14, y0 - 4, W - 14, y1 + 4], 10, outline="#6BFF45", width=4)
    marked = lit.copy()
    if mark:
        row, c0, c1, _ = mark
        dm = ImageDraw.Draw(marked)
        dm.rounded_rectangle([X0 + c0 * COLW - 8, ROW0 + row * ROWH - 4, X0 + c1 * COLW + 8, ROW0 + (row + 1) * ROWH],
                             8, outline="#FF9A3C", width=4)
    cy = (y0 + y1) / 2
    n = round(D * FPS)
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{CH}",
                          "-r", str(FPS), "-i", "-", "-vf", PADV, *ENC, str(out)], stdin=subprocess.PIPE)
    for i in range(n):
        t = i / FPS
        k = min(1, t / 1.0); k = k * k * (3 - 2 * k)
        z = 1 + 0.10 * k + 0.02 * (t / D)
        src = base if t < 0.25 else (marked if (mark and mark_t <= t <= mark_t + 5.4) else lit)
        w, h = W / z, CH / z
        top = min(max(cy - h / 2, 0), CH - h)
        left = (W - w) / 2 * 0.0  # anchor left: terminal text starts at the left edge
        fr = src.crop((int(left), int(top), int(left + w), int(top + h))).resize((W, CH), Image.LANCZOS)
        p.stdin.write(fr.tobytes())
    p.stdin.close(); p.wait()


def badge(text, path):
    img = Image.new("RGBA", (260, 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, 259, 79], 12, fill=(11, 11, 13, 230), outline="#FF9A3C", width=4)
    f = ImageFont.truetype(MENLO, 38, index=1)
    tw = d.textlength(text, font=f)
    d.text(((260 - tw) / 2, 16), text, font=f, fill="#FF9A3C")
    img.save(path)


def build():
    t = 0.0
    starts = {}
    listing = []
    for idx, (name, kind, ph, lead, tail, ex) in enumerate(S):
        off, local = lead, {}
        for i, pid in enumerate(ph):
            local[pid] = off
            off = off + dur[pid] + GAP
        D = (off - GAP + tail) if ph else 0
        D = max(D, ex.get("min", 0))
        out = SEG / f"{idx:02d}-{name}.mp4"
        if kind == "vhs":
            fit(PADV, D, out, ["-i", str(OUT / f"out/{name}.mp4")])
        elif kind == "hook":
            g = 3.4
            run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{g}",
                 "-i", str(REPO / "picturelock/build_pa-01/grid-full.png"),
                 "-vf", f"crop=2640:1265:840:'min(3935,3935*pow(t/{g},0.8))',scale={W}:{CH},{PADV}", *ENC, str(SEG / "hook-grid.mp4")])
            fit(PADV, D - g, SEG / "hook-term.mp4", ["-i", str(OUT / "out/hook_term.mp4")])
            (SEG / "hook.txt").write_text(f"file '{SEG}/hook-grid.mp4'\nfile '{SEG}/hook-term.mp4'\n")
            run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(SEG / "hook.txt"), *ENC, str(out)])
        elif kind == "stages":
            st = ex["stages"]
            if st == "phrases":
                st = [(f"homework-{i+1}", max(0, local[pid] - 0.2)) for i, pid in enumerate(ph)]
            lines = []
            for j, (png, at) in enumerate(st):
                nxt = st[j + 1][1] if j + 1 < len(st) else D
                lines += [f"file '{OUT}/cards/{png}.png'", f"duration {nxt - at:.3f}"]
            lines.append(f"file '{OUT}/cards/{st[-1][0]}.png'")
            (SEG / f"{name}.txt").write_text("\n".join(lines) + "\n")
            run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(SEG / f"{name}.txt"),
                 "-vf", f"fps={FPS},trim=duration={D:.3f},{PADV}", *ENC, str(out)])
        elif kind == "clip":
            fit(f"scale=1636:{CH},pad={W}:{H}:142:0:color={BG}", D, out, ["-ss", str(ex["ss"]), "-i", ex["src"]])
        elif kind == "focus":
            mt = local[ex["mark"][3]] - 0.2 if ex["mark"] else 0
            focus_frames(ex["still"], D, ex["rows"], ex["mark"], out, ex["font"], mt, ex["geom"])
        elif kind == "timelapse":
            src = OUT / "out/b6b.mp4"
            real, done = TL["real"], TL["done"]
            fast = D - real - 1.0
            k = (done - real) / fast
            badge(f">> x{k:.0f}", SEG / "badge.png")
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-i", str(SEG / "badge.png"), "-filter_complex",
                 f"[0:v]fps={FPS},split[a][b];[a]trim=0:{real},setpts=PTS-STARTPTS[a1];"
                 f"[b]trim={real}:{done + 0.3},setpts=(PTS-STARTPTS)/{k:.4f},fps={FPS}[b0];[b0][1:v]overlay=W-w-40:H-h-40[b1];"
                 f"[a1][b1]concat=n=2:v=1,tpad=stop_mode=clone:stop_duration=10,trim=duration={D:.3f},{PADV}",
                 *ENC, str(out)])
        real_d = probe(out)
        for pid, o in local.items():
            starts[pid] = t + o
        listing.append(f"file '{out}'")
        print(f"{idx:02d} {name:6s} t={t:7.2f} D={D:6.2f} file={real_d:6.2f} phrases={ph}")
        t += round(D * FPS) / FPS
    (SEG / "all.txt").write_text("\n".join(listing) + "\n")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(SEG / "all.txt"), "-c", "copy",
         str(OUT / "silent.mp4")])
    total = probe(OUT / "silent.mp4")
    # retimed manifest: slot i runs from its start to the next phrase's start (never shorter than the take)
    ids = sorted(starts)
    m2 = json.loads(json.dumps(man))
    for p in m2["phrases"]:
        i = ids.index(p["id"])
        p["start"] = round(starts[p["id"]], 3)
        p["end"] = round(starts[ids[i + 1]] if i + 1 < len(ids) else total, 3)
        assert p["end"] - p["start"] >= p["recordedDurationSeconds"], p["id"]
    m2["videoDuration"] = round(total, 3)
    m2["videoFile"] = "pa-01-silent.mp4"
    (CUT / "manifest.json").write_text(json.dumps(m2, ensure_ascii=False, indent=2))
    json.dump({"starts": starts, "total": total}, open(OUT / "timeline.json", "w"), indent=1)
    print("total", total)


TL = json.loads((OUT / "gen/timelapse.json").read_text()) if (OUT / "gen/timelapse.json").exists() else {}
if __name__ == "__main__":
    build()
