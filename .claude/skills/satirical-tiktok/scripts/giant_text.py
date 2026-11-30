"""Dramatic growing word over a clip, one beat per time the word is said.

giant_text.py SRC OUT WORD "s1-e1,s2-e2,..." [--hold-end T]
Each span is when the word is spoken (clip-local seconds). The word appears at s_i and grows
(ease-out) until the next span; every repetition starts bigger than the last and the final one
grows past the frame (covers the screen) with a shake, until --hold-end (default last e + 0.6).
The background darkens meanwhile. Audio is copied.
The word is drawn ONCE as a big RGBA PNG and scaled per frame (drawtext with an animated
fontsize segfaults ffmpeg 8 at large sizes).
Bernard, 16-nov-2026: «que se vea cada vez más grande la palabra hasta que cubra toda la pantalla».
"""
import os, subprocess, sys, tempfile

FONT = "/System/Library/Fonts/Supplemental/Impact.ttf"
BASE = 600  # font size of the PNG

def main(a):
    src, out, word, spans = a[:4]
    spans = [tuple(map(float, s.split("-"))) for s in spans.split(",")]
    end = float(a[a.index("--hold-end") + 1]) if "--hold-end" in a else spans[-1][1] + 0.6
    png = os.path.join(tempfile.mkdtemp(), "word.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black@0.0:s=3000x800,format=rgba",
                    "-vf", f"drawtext=fontfile={FONT}:text='{word}':fontsize={BASE}:fontcolor=0xF5C542:borderw=10:"
                           f"bordercolor=black:x=(w-tw)/2:y=(h-th)/2", "-frames:v", "1", png], check=True)
    n = len(spans)
    s0, s1 = 0.08, 1.5                       # scale of the PNG: first and final (1.5 overflows 1920)
    k = [s0 * (s1 / s0) ** (i / n) for i in range(n + 1)]
    inputs = ["-i", src]
    for _ in spans:
        inputs += ["-loop", "1", "-i", png]
    g = [f"[0:v]drawbox=x=0:y=0:w=iw:h=ih:color=black@0.55:t=fill:enable='between(t,{spans[0][0]},{end})'[v0]"]
    for i, (s, e) in enumerate(spans):
        stop = spans[i + 1][0] if i + 1 < n else end
        d = max(stop - s, 0.05)
        p = f"min(1,max(0,(t-{s})/{d}))"
        sc = f"({k[i]:.4f}+({k[i+1]-k[i]:.4f})*(1-pow(1-{p},3)))"
        shake = f"14*sin(t*70)*{p}" if i == n - 1 else "0"
        g.append(f"[{i+1}:v]scale=w='max(2,3000*{sc})':h='max(2,800*{sc})':eval=frame[w{i}]")
        g.append(f"[v{i}][w{i}]overlay=x='(W-w)/2+{shake}':y='(H-h)/2+{shake}':shortest=1:eval=frame:"
                 f"enable='between(t,{s},{stop})'[v{i+1}]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(g), "-map", f"[v{n}]",
                    "-map", "0:a", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", out],
                   check=True)

if __name__ == "__main__":
    main(sys.argv[1:])
