"""Animated explainer diagrams -> MP4 shots on the beat grid.

A diagram is a small JSON spec that names an HTML template (``diagrams/<template>.html``)
plus its params. The template draws every frame from a time argument
(``window.renderFrame(t)``); this module loads it in headless Chrome (Playwright),
steps ``t`` frame by frame, screenshots each frame and pipes the PNGs to ffmpeg. Nothing
is captured in real time, so a frame is the same picture on every run and the clip has
exactly ``beats * frames_per_beat`` frames.

Spec (``picturelock/diagrams/<name>.json``)::

    {"template": "flow", "beats": 7, "bpm": 72, "formats": ["youtube", "short"],
     "title": "...", "source": "Fuente: ...", ...template params...}

``seconds`` may replace ``beats``: it is rounded to the nearest whole beat. Idempotent: each
MP4 has a ``.hash`` sidecar (spec + every template/runtime/vendor/font file + format), and a
clip whose key matches is skipped.

Templates load only local files: the page is served from ``http://diagram.local/`` through
Playwright's request routing (no server, no CDN), ``/fonts/`` maps to ``picturelock/fonts``
and ``vendor/`` holds pinned libraries (three.js 0.170.0).
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

FPS = 30
DEFAULT_BPM = 72
FORMATS = {"youtube": (1920, 1080), "short": (1080, 1920), "phone": (1178, 2556)}
MIN_SECONDS, MAX_SECONDS = 1.5, 12.0
GLOBE_MAX_SECONDS = 30.0   # a globe tours several stops in one shot
TEMPLATE_DIR = Path(__file__).parent / "diagrams"
FONT_DIR = Path(__file__).resolve().parents[2] / "fonts"
HOST = "http://diagram.local/"
# Same tags as stills_to_clips.py: a concat that changes colour tags mid-stream breaks mix-audio.
COLOR_TAGS = ["-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
RENDERER_VERSION = "1"


class DiagramError(ValueError):
    pass


@dataclass(frozen=True)
class DiagramSpec:
    name: str
    template: str
    bpm: int
    beats: int
    formats: tuple[str, ...]
    params: dict = field(hash=False)

    @property
    def frames(self) -> int:
        return self.beats * frames_per_beat(self.bpm)

    @property
    def duration(self) -> float:
        return self.frames / FPS


def frames_per_beat(bpm: float, fps: int = FPS) -> int:
    fpb = fps * 60 / bpm
    if abs(fpb - round(fpb)) > 1e-9:
        raise DiagramError(f"{bpm} BPM = {fpb:g} frames/beat at {fps} fps: pick a tempo whose beat is whole frames")
    return round(fpb)


def beats_for(seconds: float, bpm: float) -> int:
    """Nearest whole number of beats to `seconds` (at least one)."""
    return max(1, round(seconds * bpm / 60))


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_flow(data: dict, name: str) -> None:
    nodes = data.get("nodes") or []
    if not 2 <= len(nodes) <= 6 or not all(isinstance(n, dict) and n.get("label") for n in nodes):
        raise DiagramError(f"{name}: flow needs 2-6 nodes, each with a label")
    hl = data.get("highlight")
    if hl is not None and not (isinstance(hl.get("node"), int) and 0 <= hl["node"] < len(nodes)):
        raise DiagramError(f"{name}: highlight.node must index one of the {len(nodes)} nodes")
    if hl is not None and "at" in hl and not (_is_num(hl["at"]) and 0 <= hl["at"] < data.get("beats", float("inf"))):
        raise DiagramError(f"{name}: highlight.at must be a beat inside the shot")


def _check_versus(data: dict, name: str) -> None:
    for side in ("left", "right"):
        s = data.get(side)
        if not (isinstance(s, dict) and _is_num(s.get("value")) and s["value"] >= 0 and s.get("who")):
            raise DiagramError(f"{name}: versus needs {side} {{value >= 0, who}}")
    if max(data["left"]["value"], data["right"]["value"]) <= 0:
        raise DiagramError(f"{name}: versus needs at least one value above 0")
    if not data.get("stamp"):
        raise DiagramError(f"{name}: versus needs a stamp (the one-line verdict)")


def _check_bars(data: dict, name: str) -> None:
    bars = data.get("bars") or []
    if not 1 <= len(bars) <= 4 or not all(
            isinstance(b, dict) and b.get("label") and _is_num(b.get("value")) and b["value"] >= 0 for b in bars):
        raise DiagramError(f"{name}: bars needs 1-4 bars, each {{label, value >= 0}}")
    line = data.get("line")
    if line is not None and not (isinstance(line, dict) and _is_num(line.get("value")) and line["value"] > 0):
        raise DiagramError(f"{name}: line needs a value > 0")
    if max(b["value"] for b in bars) <= 0 and line is None:
        raise DiagramError(f"{name}: bars needs a value above 0 (or a line)")


def _check_bandos(data: dict, name: str) -> None:
    for side in ("left", "right"):
        s = data.get(side)
        if not (isinstance(s, dict) and s.get("who") and s.get("blames")):
            raise DiagramError(f"{name}: bandos needs {side} {{who, blames}}")
    c = data.get("center")
    if not (isinstance(c, dict) and c.get("label")):
        raise DiagramError(f"{name}: bandos needs center {{label}}")


def _check_range(data: dict, name: str) -> None:
    ax = data.get("axis")
    if not (isinstance(ax, dict) and _is_num(ax.get("min")) and _is_num(ax.get("max")) and ax["min"] < ax["max"]):
        raise DiagramError(f"{name}: range needs axis {{min, max}} with min < max")
    inside = lambda v: _is_num(v) and ax["min"] <= v <= ax["max"]
    band = data.get("band")
    if band is not None and not (isinstance(band, dict) and band.get("label") and inside(band.get("from"))
                                 and inside(band.get("to")) and band["from"] < band["to"]):
        raise DiagramError(f"{name}: band needs {{from, to, label}} inside the axis, from < to")
    marks = data.get("marks") or []
    if not 1 <= len(marks) <= 4 or not all(isinstance(m, dict) and m.get("label") and inside(m.get("value")) for m in marks):
        raise DiagramError(f"{name}: range needs 1-4 marks, each {{value, label}} inside the axis")
    ats = [m.get("at") for m in marks]
    if any(a is not None for a in ats) and not (
            all(_is_num(a) for a in ats) and ats == sorted(set(ats)) and 0 <= ats[0] and ats[-1] < data.get("beats", 0)):
        raise DiagramError(f"{name}: range mark at: on every mark or none, rising, inside the shot")


def _check_waffle(data: dict, name: str) -> None:
    of = data.get("of", 100)
    per_row = data.get("perRow", 10)
    whole = lambda v: isinstance(v, int) and not isinstance(v, bool) and v > 0
    if not (whole(of) and whole(per_row) and of <= 400 and per_row <= of):
        raise DiagramError(f"{name}: waffle of must be a whole 1-400 and perRow a whole <= of")
    groups = data.get("groups") or []
    if not 1 <= len(groups) <= 4 or not all(isinstance(g, dict) and g.get("label") and whole(g.get("count")) for g in groups):
        raise DiagramError(f"{name}: waffle needs 1-4 groups, each {{count (whole), label}}")
    if sum(g["count"] for g in groups) > of:
        raise DiagramError(f"{name}: the groups add up to more than {of} squares")
    ats = [g.get("at") for g in groups]
    if any(a is not None for a in ats) and not (
            all(_is_num(a) for a in ats) and ats == sorted(set(ats)) and 0 <= ats[0] and ats[-1] < data.get("beats", 0)):
        raise DiagramError(f"{name}: waffle group at: on every group or none, rising, inside the shot")


def _check_line(data: dict, name: str) -> None:
    series = data.get("series") or []
    if not 1 <= len(series) <= 3:
        raise DiagramError(f"{name}: line needs 1-3 series")
    for s in series:
        pts = s.get("points") if isinstance(s, dict) else None
        ok = isinstance(pts, list) and len(pts) >= 2 and s.get("name") and all(
            isinstance(p, list) and len(p) == 2 and _is_num(p[0]) and _is_num(p[1]) for p in pts)
        if not ok:
            raise DiagramError(f"{name}: each series needs {{name, points: [[x, y], ...]}} with at least 2 points")
        xs = [p[0] for p in pts]
        if xs != sorted(set(xs)):
            raise DiagramError(f"{name}: series {s['name']!r}: x must go up, no repeats")
    if "ymin" in data and not (_is_num(data["ymin"]) and data["ymin"] <= min(p[1] for s in series for p in s["points"])):
        raise DiagramError(f"{name}: ymin must be a number at or below every point")
    notes = data.get("notes") or []
    if len(notes) > 3 or not all(isinstance(n, dict) and n.get("label") and _is_num(n.get("x")) for n in notes):
        raise DiagramError(f"{name}: line takes up to 3 notes, each {{x, label}}")


def _check_parejas(data: dict, name: str) -> None:
    pairs = data.get("pairs") or []
    ok = 2 <= len(pairs) <= 10 and all(
        isinstance(p, dict) and p.get("a") and p.get("b") and (p.get("ab") or p.get("ba")) for p in pairs)
    if not ok:
        raise DiagramError(f"{name}: parejas needs 2-10 pairs, each {{a, b}} plus ab (a -> b) and/or ba (b -> a)")
    c = data.get("center")
    if not (isinstance(c, dict) and c.get("label")):
        raise DiagramError(f"{name}: parejas needs center {{label}}")


def _check_camera(data: dict, name: str, beats: int) -> None:
    keys = data.get("camera")
    if keys is None:
        return
    if not isinstance(keys, list) or not keys:
        raise DiagramError(f"{name}: camera must be a non-empty list of keys")
    end = 0.0
    for i, k in enumerate(keys):
        if not (isinstance(k, dict) and _is_num(k.get("at")) and 0 <= k["at"] < beats):
            raise DiagramError(f"{name}: camera[{i}].at must be a beat inside the shot (0-{beats})")
        if k["at"] < end:
            raise DiagramError(f"{name}: camera[{i}] starts at beat {k['at']}, the move before it ends at {end}")
        dur = k.get("dur", 1)
        if not (_is_num(dur) and dur > 0) or k["at"] + dur > beats:
            raise DiagramError(f"{name}: camera[{i}].dur must be > 0 and end by beat {beats}")
        end = k["at"] + (dur if k["at"] > 0 else 0)
        if "focus" in k and ("x" in k or "y" in k):
            raise DiagramError(f"{name}: camera[{i}] gives focus and x/y; pick one")
        if "zoom" in k and not (_is_num(k["zoom"]) and 0.5 <= k["zoom"] <= 4):
            raise DiagramError(f"{name}: camera[{i}].zoom must be 0.5-4")
        for axis in ("rx", "ry", "rz"):
            if axis in k and not (_is_num(k[axis]) and abs(k[axis]) <= 40):
                raise DiagramError(f"{name}: camera[{i}].{axis} must be within ±40 degrees (past that the type is unreadable)")


def _check_globe(data: dict, name: str) -> None:
    maps = {"countries": (2, "ISO_A2"), "mx-states": (3, "state code like JAL, CMX"),
            "cdmx-alcaldias": (3, "alcaldía code like XOC, IZT")}
    if data.get("map", "countries") not in maps:
        raise DiagramError(f"{name}: globe map is one of {', '.join(maps)}")
    size, what = maps[data.get("map", "countries")]
    values = data.get("values")
    if not (isinstance(values, dict) and values and all(
            isinstance(k, str) and len(k) == size and k.isupper() and _is_num(v) and v >= 0 for k, v in values.items())):
        raise DiagramError(f"{name}: globe needs values {{{what}: number >= 0}}")
    if data.get("scale", "log") not in ("log", "linear"):
        raise DiagramError(f"{name}: globe scale is log or linear")
    if data.get("scale", "log") == "log" and not any(v > 0 for v in values.values()):
        raise DiagramError(f"{name}: a log globe needs at least one value above 0")
    stops = data.get("stops") or []
    if not 1 <= len(stops) <= 5:
        raise DiagramError(f"{name}: globe needs 1-5 stops (one country per stop)")
    end = 0.0
    for i, s in enumerate(stops):
        isos = s.get("iso") if isinstance(s, dict) else None
        isos = [isos] if isinstance(isos, str) else isos
        if not (isinstance(isos, list) and 1 <= len(isos) <= 4 and all(isinstance(x, str) for x in isos)
                and _is_num(s.get("at"))):
            raise DiagramError(f"{name}: stops[{i}] needs {{at (beat), iso (one ISO or a list of 1-4)}}")
        dur = s.get("dur", 1.5)
        if s["at"] < end or not (_is_num(dur) and dur > 0) or s["at"] + dur > data.get("beats", 0):
            raise DiagramError(f"{name}: stops[{i}] must start after the previous flight lands and land inside the shot")
        if missing := [x for x in isos if x not in values]:
            raise DiagramError(f"{name}: stops[{i}] {missing} have no value (a card would say «sin dato»)")
        end = s["at"] + dur + 1   # a beat on the card before the next flight
    if not data.get("source"):
        raise DiagramError(f"{name}: globe needs a source line (a map of numbers is a receipt)")


# Per-template param checks: a typo should fail here, not as a blank frame in Chrome.
_CHECKS = {"flow": _check_flow, "versus": _check_versus, "bars": _check_bars, "bandos": _check_bandos,
           "parejas": _check_parejas, "range": _check_range, "waffle": _check_waffle, "line": _check_line,
           "globe": _check_globe}


# Backdrop: an illustrative picture behind any diagram, blurred and dimmed (Bernard, 25-nov: «al fondo
# poner imágenes ilustrativas con desenfoque o blur, no solo un azul plano»). It is b-roll, so its credit
# rides the source line. {"src": video or image path (~ ok), "from"?: seconds into a video, "credit",
# "blur"?: gaussian sigma at 1080 p (default 14), "dim"?: 0-1 brightness kept (default 0.45)}
BACKDROP_IMAGE = {".jpg", ".jpeg", ".png", ".webp"}


def backdrop_path(spec_or_data) -> Path | None:
    params = spec_or_data.params if isinstance(spec_or_data, DiagramSpec) else spec_or_data
    b = params.get("backdrop")
    return Path(b["src"]).expanduser() if b else None


def _check_backdrop(data: dict, name: str) -> None:
    b = data.get("backdrop")
    if b is None:
        return
    if not isinstance(b, dict) or not b.get("src") or not str(b.get("credit", "")).strip():
        raise DiagramError(f"{name}: backdrop needs 'src' and 'credit' (b-roll carries its credit on screen)")
    if not backdrop_path(data).is_file():
        raise DiagramError(f"{name}: backdrop {b['src']} not found")
    if not 0 < float(b.get("dim", 0.45)) <= 1 or float(b.get("blur", 14)) < 0 or float(b.get("from", 0)) < 0:
        raise DiagramError(f"{name}: backdrop dim must be in (0, 1], blur and from >= 0")


def parse_spec(data: dict, name: str) -> DiagramSpec:
    template = data.get("template")
    if not template or not (TEMPLATE_DIR / f"{template}.html").is_file():
        known = sorted(p.stem for p in TEMPLATE_DIR.glob("*.html"))
        raise DiagramError(f"{name}: unknown template {template!r} (have: {', '.join(known)})")
    bpm = data.get("bpm", DEFAULT_BPM)
    frames_per_beat(bpm)
    if "beats" in data:
        beats = data["beats"]
        if not isinstance(beats, int) or isinstance(beats, bool) or beats < 1:
            raise DiagramError(f"{name}: beats must be a positive whole number, got {beats!r}")
    elif "seconds" in data:
        beats = beats_for(float(data["seconds"]), bpm)
    else:
        raise DiagramError(f"{name}: give 'beats' (or 'seconds', rounded to the beat)")
    seconds = beats * 60 / bpm
    longest = GLOBE_MAX_SECONDS if template == "globe" else MAX_SECONDS
    if not MIN_SECONDS <= seconds <= longest:
        raise DiagramError(f"{name}: {beats} beats = {seconds:.2f} s; keep a diagram between "
                           f"{MIN_SECONDS} and {longest} s (one idea per shot)")
    formats = tuple(data.get("formats", ["youtube"]))
    bad = [f for f in formats if f not in FORMATS]
    if bad or not formats:
        raise DiagramError(f"{name}: unknown format(s) {bad} (have: {', '.join(FORMATS)})")
    check = _CHECKS.get(template)
    if check:
        check(data, name)
    _check_camera(data, name, beats)
    _check_backdrop(data, name)
    if template == "bandos" and beats < 4:   # side A, side B and the converge each need their own beat
        raise DiagramError(f"{name}: bandos needs at least 4 beats, got {beats}")
    reserved = {"width", "height", "fps", "frames", "duration"} & data.keys()
    if reserved:
        raise DiagramError(f"{name}: {sorted(reserved)} are set by the renderer, not the spec")
    return DiagramSpec(name=name, template=template, bpm=bpm, beats=beats, formats=formats, params=data)


def load_spec(path: Path) -> DiagramSpec:
    try:
        data = json.loads(Path(path).read_text())
    except json.JSONDecodeError as e:
        raise DiagramError(f"{path}: not valid JSON ({e})") from e
    return parse_spec(data, Path(path).stem)


def page_spec(spec: DiagramSpec, fmt: str) -> dict:
    """What the template sees as window.SPEC."""
    w, h = FORMATS[fmt]
    page = {**spec.params, "bpm": spec.bpm, "beats": spec.beats, "format": fmt, "width": w, "height": h,
            "fps": FPS, "frames": spec.frames, "duration": spec.duration}
    if b := spec.params.get("backdrop"):
        src = backdrop_path(spec)
        st = src.stat()
        # The template only learns there IS a backdrop (transparent ground); ffmpeg lays the picture.
        # Size + mtime stand in for the file in the render key.
        page["backdrop"] = {**b, "src": src.name, "file": [st.st_size, int(st.st_mtime)]}
        page["source"] = " · ".join(x for x in (spec.params.get("source"), f"Fondo: {b['credit']}") if x)
    return page


def _asset_digest() -> str:
    """Every file a template can load: templates, runtime, vendored libs, fonts."""
    h = hashlib.sha256()
    for root in (TEMPLATE_DIR, FONT_DIR):
        for p in sorted(root.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def render_key(spec: DiagramSpec, fmt: str, assets: str | None = None) -> str:
    payload = json.dumps({"v": RENDERER_VERSION, "spec": page_spec(spec, fmt)}, sort_keys=True)
    return hashlib.sha256((payload + "\0" + (assets or _asset_digest())).encode()).hexdigest()


def output_path(out_dir: Path, spec: DiagramSpec, fmt: str) -> Path:
    return Path(out_dir) / f"{spec.name}-{fmt}.mp4"


def is_current(out: Path, key: str) -> bool:
    sidecar = out.with_name(out.name + ".hash")
    return out.exists() and sidecar.exists() and sidecar.read_text().strip() == key


def _serve(route) -> None:
    rel = route.request.url.removeprefix(HOST).split("?")[0]
    base, rel = (FONT_DIR, rel.removeprefix("fonts/")) if rel.startswith("fonts/") else (TEMPLATE_DIR, rel)
    path = (base / rel).resolve()
    if not path.is_file() or base.resolve() not in path.parents:
        route.fulfill(status=404, body="not found")
        return
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if path.suffix == ".js":
        ctype = "text/javascript"
    route.fulfill(status=200, body=path.read_bytes(), headers={"content-type": ctype})


class _Page:
    """A headless page showing one template at one format; .frame(t) -> PNG bytes."""

    def __init__(self, spec: DiagramSpec, fmt: str):
        self._clear = bool(spec.params.get("backdrop"))
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        try:
            # The installed Chrome first: Playwright's own Chromium is often not downloaded.
            self._browser = self._pw.chromium.launch(channel="chrome", args=["--hide-scrollbars"])
        except Exception:
            self._browser = self._pw.chromium.launch(args=["--hide-scrollbars"])
        w, h = FORMATS[fmt]
        self.page = self._browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        errors: list[str] = []
        self.page.on("pageerror", lambda e: errors.append(str(e)))
        self.page.route(f"{HOST}**", _serve)
        self.page.add_init_script(f"window.SPEC = {json.dumps(page_spec(spec, fmt))};")
        try:
            self.page.goto(f"{HOST}{spec.template}.html")
            try:
                self.page.wait_for_function("window.diagramReady !== undefined", timeout=15000)
            except Exception as e:
                raise DiagramError(f"{spec.template}.html never booted: {errors or e}") from e
            try:
                self.page.evaluate("() => window.diagramReady")
            except Exception as e:  # the template threw while drawing its first frame
                raise DiagramError(f"{spec.template}.html: {errors or e}") from e
            if errors:
                raise DiagramError(f"{spec.template}.html: {errors}")
        except BaseException:
            self.close()   # a browser left open makes every later Playwright call in the process fail
            raise

    def frame(self, t: float) -> bytes:
        self.page.evaluate("t => window.renderFrame(t)", t)
        return self.page.screenshot(type="png", omit_background=self._clear)

    def close(self) -> None:
        self._browser.close()
        self._pw.stop()


def _backdrop_input(spec: DiagramSpec, t0: float = 0.0) -> list[str]:
    b, src = spec.params["backdrop"], backdrop_path(spec)
    if src.suffix.lower() in BACKDROP_IMAGE:
        return ["-loop", "1", "-framerate", str(FPS), "-i", str(src)]
    return ["-ss", f"{float(b.get('from', 0)) + t0:.3f}", "-stream_loop", "-1", "-i", str(src)]


def _backdrop_graph(spec: DiagramSpec, fmt: str, fg: str) -> str:
    """[0:v] the backdrop, `fg` the transparent diagram frames -> [out]."""
    b, (w, h) = spec.params["backdrop"], FORMATS[fmt]
    sigma, dim = float(b.get("blur", 14)) * min(w, h) / 1080, float(b.get("dim", 0.45))
    return (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={FPS},"
            f"gblur=sigma={sigma:.1f},eq=saturation=0.85,colorchannelmixer=rr={dim}:gg={dim}:bb={dim},format=rgb24[bg];"
            f"[{fg}]format=rgba[fg];[bg][fg]overlay=0:0:format=auto,"
            f"scale=out_range=tv:out_color_matrix=bt709,format=yuv420p[out]")


def render_still(spec: DiagramSpec, fmt: str, t: float, out: Path) -> Path:
    """One frame as PNG — for looking at a diagram without encoding it."""
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    page = _Page(spec, fmt)
    try:
        png = page.frame(t)
    finally:
        page.close()
    if not spec.params.get("backdrop"):
        Path(out).write_bytes(png)
        return Path(out)
    graph = _backdrop_graph(spec, fmt, "1:v").replace(",scale=out_range=tv:out_color_matrix=bt709,format=yuv420p", "")
    subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-y", *_backdrop_input(spec, t),
                    "-f", "image2pipe", "-c:v", "png", "-i", "-", "-filter_complex", graph, "-map", "[out]",
                    "-frames:v", "1", str(out)], input=png, check=True)
    return Path(out)


def render_diagram(spec: DiagramSpec, out_dir: Path, formats: list[str] | None = None,
                   force: bool = False, log=print) -> list[Path]:
    """Render each format to <out_dir>/<name>-<format>.mp4, skipping unchanged ones."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets = _asset_digest()
    done = []
    for fmt in formats or spec.formats:
        if fmt not in FORMATS:
            raise DiagramError(f"unknown format {fmt!r}")
        out = output_path(out_dir, spec, fmt)
        key = render_key(spec, fmt, assets)
        if not force and is_current(out, key):
            out.with_name(out.name + ".hash").touch()
            log(f"{out}  {spec.frames} frames  unchanged, skipped")
            done.append(out)
            continue
        _encode(spec, fmt, out)
        out.with_name(out.name + ".hash").write_text(key + "\n")
        log(f"{out}  {spec.frames} frames = {spec.beats} beats @ {spec.bpm} BPM")
        done.append(out)
    return done


def _encode(spec: DiagramSpec, fmt: str, out: Path) -> None:
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    tmp = out.with_name(out.stem + ".part.mp4")
    pipe = ["-f", "image2pipe", "-framerate", str(FPS), "-c:v", "png", "-i", "-"]
    video = (["-vf", "scale=out_range=tv:out_color_matrix=bt709,format=yuv420p"] if not spec.params.get("backdrop")
             else ["-filter_complex", _backdrop_graph(spec, fmt, "1:v"), "-map", "[out]"])
    inputs = pipe if not spec.params.get("backdrop") else [*_backdrop_input(spec), *pipe]
    cmd = [ffmpeg, "-v", "error", "-y", *inputs, *video,
           "-frames:v", str(spec.frames), "-an", "-c:v", "libx264", "-crf", "16", "-preset", "slow",
           "-r", str(FPS), *COLOR_TAGS, "-movflags", "+faststart", str(tmp)]
    page = _Page(spec, fmt)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(spec.frames):
            proc.stdin.write(page.frame(i / FPS))
        proc.stdin.close()
        if proc.wait() != 0:
            raise DiagramError(f"ffmpeg failed encoding {out}")
    finally:
        page.close()
        if proc.poll() is None:
            proc.kill()
    tmp.replace(out)
