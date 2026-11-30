"""Diagram specs: parsing, beat rounding, idempotency keys (no browser needed)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from picturelock import diagram as dg
from picturelock.diagram import DiagramError, beats_for, frames_per_beat, parse_spec

FLOW = {"template": "flow", "beats": 8, "title": "T",
        "nodes": [{"label": "A"}, {"label": "B"}, {"label": "C"}], "highlight": {"node": 1, "badge": "X"}}


def spec(**over):
    return parse_spec({**FLOW, **over}, "t")


def test_frames_per_beat_whole_and_rejects_drift():
    assert frames_per_beat(72) == 25
    assert frames_per_beat(100) == 18
    with pytest.raises(DiagramError, match="whole frames"):
        frames_per_beat(96)


def test_beats_round_to_nearest_and_never_zero():
    assert beats_for(6.0, 72) == 7       # 7.2 beats
    assert beats_for(6.3, 72) == 8       # 7.56
    assert beats_for(0.1, 72) == 1


def test_seconds_become_whole_beats_of_25_frames():
    s = parse_spec({**{k: v for k, v in FLOW.items() if k != "beats"}, "seconds": 6.0}, "t")
    assert s.beats == 7 and s.frames == 175 and s.frames % 25 == 0
    assert s.duration == pytest.approx(175 / 30)


@pytest.mark.parametrize("over, msg", [
    ({"template": "nope"}, "unknown template"),
    ({"beats": 0}, "positive whole"),
    ({"beats": 2.5}, "positive whole"),
    ({"beats": 1}, "between"),            # 0.83 s
    ({"beats": 30}, "between"),           # 25 s
    ({"formats": ["vhs"]}, "unknown format"),
    ({"nodes": [{"label": "solo"}]}, "2-6 nodes"),
    ({"nodes": [{"label": "A"}, {"icon": "lake"}]}, "2-6 nodes"),
    ({"highlight": {"node": 9}}, "highlight.node"),
    ({"width": 10}, "set by the renderer"),
    ({"bpm": 96}, "whole frames"),
])
def test_bad_specs_fail_loudly(over, msg):
    with pytest.raises(DiagramError, match=msg):
        spec(**over)


def test_missing_duration():
    with pytest.raises(DiagramError, match="beats"):
        parse_spec({k: v for k, v in FLOW.items() if k != "beats"}, "t")


def test_defaults():
    s = spec()
    assert s.bpm == 72 and s.formats == ("youtube",)
    p = dg.page_spec(s, "short")
    assert (p["width"], p["height"], p["frames"], p["fps"]) == (1080, 1920, 200, 30)



def _load_real(path):
    """Load a committed spec; None when its backdrop is private media already deleted from this Mac
    (.claude/rules/private/disco.md: what is uploaded to YouTube gets deleted, so the spec outlives its footage)."""
    try:
        return dg.load_spec(path)
    except DiagramError as e:
        if "backdrop" in str(e) and "not found" in str(e):
            return None
        raise


def test_pilot_specs_parse():
    for path in sorted((dg.FONT_DIR.parent / "diagrams").glob("*.json")):
        s = _load_real(path)
        if s is not None:
            assert s.frames % frames_per_beat(s.bpm) == 0


def test_key_changes_with_spec_format_and_assets():
    s = spec()
    k = dg.render_key(s, "youtube", "assets-a")
    assert k == dg.render_key(spec(), "youtube", "assets-a")
    assert k != dg.render_key(s, "short", "assets-a")
    assert k != dg.render_key(spec(title="Otro"), "youtube", "assets-a")
    assert k != dg.render_key(spec(beats=9), "youtube", "assets-a")
    assert k != dg.render_key(s, "youtube", "assets-b")


def test_asset_digest_covers_templates_and_fonts():
    d = dg._asset_digest()
    assert len(d) == 64 and d == dg._asset_digest()
    assert (dg.TEMPLATE_DIR / "vendor" / "three-0.170.0.module.min.js").is_file()


def test_render_skips_current_output(tmp_path, monkeypatch):
    s = spec(formats=["youtube", "short"])
    calls = []
    monkeypatch.setattr(dg, "_encode", lambda sp, fmt, out: (calls.append(fmt), out.write_bytes(b"mp4")))
    dg.render_diagram(s, tmp_path, log=lambda *_: None)
    assert calls == ["youtube", "short"]
    dg.render_diagram(s, tmp_path, log=lambda *_: None)
    assert calls == ["youtube", "short"]                      # both skipped
    dg.render_diagram(spec(formats=["youtube", "short"], title="Nuevo"), tmp_path, log=lambda *_: None)
    assert calls == ["youtube", "short", "youtube", "short"]  # spec changed -> both re-rendered
    (tmp_path / "t-short.mp4").unlink()
    dg.render_diagram(spec(formats=["youtube", "short"], title="Nuevo"), tmp_path, log=lambda *_: None)
    assert calls[-1] == "short" and len(calls) == 5           # only the missing one
    dg.render_diagram(spec(formats=["youtube"], title="Nuevo"), tmp_path, force=True, log=lambda *_: None)
    assert len(calls) == 6


def test_load_spec_bad_json(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{nope")
    with pytest.raises(DiagramError, match="not valid JSON"):
        dg.load_spec(p)
    p.write_text(json.dumps(FLOW))
    assert dg.load_spec(p).name == "x"


# --- versus / bars / bandos: one valid spec each, and the typos that must fail -------------

VERSUS = {"template": "versus", "beats": 6, "stamp": "MISMO DÍA",
          "left": {"value": 10000, "who": "A"}, "right": {"value": 4500, "who": "B"}}
BARS = {"template": "bars", "beats": 8, "unit": "%",
        "bars": [{"label": "2010", "value": 52}, {"label": "2021", "value": 102}],
        "line": {"value": 100, "label": "100% = todo"}}
BANDOS = {"template": "bandos", "beats": 8,
          "left": {"who": "A", "blames": "X"}, "right": {"who": "B", "blames": "Y"},
          "center": {"label": "UN GOBIERNO", "sub": "Solo pelean por cuál"}}
PAREJAS = {"template": "parejas", "beats": 10,
           "pairs": [{"a": "Téllez", "b": "Noroña", "ab": "«Changoleón»", "ba": "«princesa»"},
                     {"a": "Vilchis", "b": "Maru Campos", "ab": "«la Virgen le habla»"},
                     {"a": "Rocha", "b": "la sombra", "ba": "«emboscada»"}],
           "center": {"label": "UN SISTEMA", "sub": "y nosotros pagamos la música"}}


@pytest.mark.parametrize("base", [VERSUS, BARS, BANDOS, PAREJAS], ids=["versus", "bars", "bandos", "parejas"])
def test_new_templates_parse_on_the_grid(base):
    s = parse_spec(base, "t")
    assert (dg.TEMPLATE_DIR / f"{s.template}.html").is_file()
    assert s.frames == s.beats * 25


@pytest.mark.parametrize("over, msg", [
    ({"left": {"value": 10000}}, "left"),                     # no who
    ({"right": {"value": "4,500", "who": "B"}}, "right"),     # a string is not a number
    ({"right": {"value": True, "who": "B"}}, "right"),
    ({"left": {"value": 0, "who": "A"}, "right": {"value": 0, "who": "B"}}, "above 0"),
    ({"stamp": ""}, "stamp"),
])
def test_versus_rejects(over, msg):
    with pytest.raises(DiagramError, match=msg):
        parse_spec({**VERSUS, **over}, "t")


@pytest.mark.parametrize("over, msg", [
    ({"bars": []}, "1-4 bars"),
    ({"bars": [{"label": str(i), "value": i} for i in range(5)]}, "1-4 bars"),
    ({"bars": [{"value": 3}]}, "1-4 bars"),
    ({"bars": [{"label": "a", "value": -1}]}, "1-4 bars"),
    ({"line": {"label": "sin valor"}}, "line"),
])
def test_bars_rejects(over, msg):
    with pytest.raises(DiagramError, match=msg):
        parse_spec({**BARS, **over}, "t")


@pytest.mark.parametrize("over, msg", [
    ({"left": {"who": "A"}}, "left"),
    ({"right": {"blames": "Y"}}, "right"),
    ({"center": {"sub": "x"}}, "center"),
    ({"center": None}, "center"),
])
def test_bandos_rejects(over, msg):
    with pytest.raises(DiagramError, match=msg):
        parse_spec({**BANDOS, **over}, "t")


@pytest.mark.parametrize("over, msg", [
    ({"pairs": []}, "2-10 pairs"),
    ({"pairs": [{"a": "A", "b": "B", "ab": "x"}]}, "2-10 pairs"),                       # one pair is not a list
    ({"pairs": [{"a": f"A{i}", "b": "B", "ab": "x"} for i in range(11)]}, "2-10 pairs"),
    ({"pairs": [{"a": "A", "b": "B"}, {"a": "C", "b": "D", "ab": "x"}]}, "2-10 pairs"),  # no action at all
    ({"pairs": [{"a": "A", "ab": "x"}, {"a": "C", "b": "D", "ab": "x"}]}, "2-10 pairs"),  # no b
    ({"center": {"sub": "x"}}, "center"),
])
def test_parejas_rejects(over, msg):
    with pytest.raises(DiagramError, match=msg):
        parse_spec({**PAREJAS, **over}, "t")


# --- in Chrome: each new template boots, draws its last frame, and no text leaves the frame ----

def _page_or_skip(s, fmt):
    pytest.importorskip("playwright.sync_api")
    try:
        return dg._Page(s, fmt)
    except DiagramError:
        raise
    except Exception as e:
        if "asyncio loop" in str(e):   # a page left open by the test, not a missing browser
            raise
        pytest.skip(f"no headless browser: {e}")  # no Chrome / Chromium on this machine


OVERFLOW_JS = """() => [...document.querySelectorAll('#stage *')]
  .filter(e => !(e instanceof SVGElement) && getComputedStyle(e).display !== 'none'
               && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())
               && +getComputedStyle(e).opacity > 0)
  .map(e => [e.textContent.trim().slice(0, 30), e.getBoundingClientRect()])
  .filter(([, r]) => r.left < -1 || r.top < -1 || r.right > innerWidth + 1 || r.bottom > innerHeight + 1)
  .map(([t]) => t)"""


@pytest.mark.parametrize("base", [VERSUS, BARS, BANDOS, PAREJAS], ids=["versus", "bars", "bandos", "parejas"])
@pytest.mark.parametrize("fmt", ["youtube", "short"])
def test_new_templates_render_inside_the_frame(base, fmt):
    s = parse_spec({**base, "title": "Un título de dos líneas en el formato vertical",
                    "source": "Fuente: un medio, 19-oct-2026"}, "t")
    page = _page_or_skip(s, fmt)
    try:
        png = page.frame(s.duration - 1 / 30)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert page.page.evaluate(OVERFLOW_JS) == []
    finally:
        page.close()


@pytest.mark.parametrize("fmt", ["youtube", "short"])
def test_bars_keep_the_decimals_and_never_overlap(fmt):
    """agua-mananera 30-oct: «16,947.9» showed as «16,948mdp» and the wide labels ran into the next bar."""
    s = parse_spec({**BARS, "unit": "mdp", "bars": [{"label": "aprobado", "value": 16947.9},
                    {"label": "modificado", "value": 13557.4}, {"label": "pagado a junio", "value": 3473.8}]}, "t")
    page = _page_or_skip(s, fmt)
    try:
        page.frame(s.duration - 1 / 30)
        vals = page.page.evaluate("""() => [...document.querySelectorAll('.val')]
          .map(e => [e.textContent, e.getBoundingClientRect().left, e.getBoundingClientRect().right])""")
        assert [v[0] for v in vals] == ["16,947.9 mdp", "13,557.4 mdp", "3,473.8 mdp"]
        assert all(a[2] <= b[1] for a, b in zip(vals, vals[1:]))
    finally:
        page.close()


@pytest.mark.parametrize("fmt", ["youtube", "short"])
def test_bars_category_labels_never_overlap(fmt):
    """tlajomulco-short 30-oct: «CONVENIO» and «ENTREGADAS» ran into each other under the bars."""
    s = parse_spec({**BARS, "unit": "viviendas", "bars": [{"label": "Vacías", "value": 77709},
                    {"label": "Convenio", "value": 10000}, {"label": "Entregadas", "value": 800}]}, "t")
    page = _page_or_skip(s, fmt)
    try:
        page.frame(s.duration - 1 / 30)
        cats = page.page.evaluate("""() => [...document.querySelectorAll('.cat')]
          .map(e => [e.textContent, e.getBoundingClientRect().left, e.getBoundingClientRect().right])""")
        assert [c[0] for c in cats] == ["Vacías", "Convenio", "Entregadas"]
        assert all(a[2] <= b[1] for a, b in zip(cats, cats[1:])), cats
    finally:
        page.close()


TEN_PAIRS = [{"a": a, "b": b, "ab": ab, "ba": ba} for a, b, ab, ba in [
    ("Téllez", "Noroña", "«Changoleón»", "«princesa»"), ("Loret", "Sheinbaum", "«la tapadera»", "«vámonos con Loret»"),
    ("Casillas", "Taddei", "«la reina»", "«¡Ay, cómo eres, Alfredo!»"), ("Alfaro", "Lemus", "«50 años de agua»", "«como usted mencionó»"),
    ("Vilchis", "Maru Campos", "«la Virgen le habla»", None), ("Blanco", "Carmona", "pidió destituirlo", "«me presionó para renunciar»"),
    ("Ebrard", "Gálvez", "«incongruencia vital»", "«te compró, te usó»"), ("Alito", "Harfuch", "votó en contra de sus leyes", None),
    ("Ochoa", "Andy", "fotos del Okura", "«espías»"), ("Rocha", "la sombra", "«No hay nada»", "«emboscada»")]]


@pytest.mark.parametrize("fmt", ["youtube", "short"])
@pytest.mark.parametrize("teaser", [False, True], ids=["full", "teaser"])
def test_parejas_ten_rows_keep_names_and_actions_apart(fmt, teaser):
    """amorr 31-oct: ten pairs on one shot — no action text may run into the name boxes of its
    row, and no row may run into the next one."""
    s = parse_spec({**PAREJAS, "pairs": [{k: v for k, v in p.items() if v} for p in TEN_PAIRS], "teaser": teaser,
                    "title": "10 parejas, 1 sistema", "source": "Fuentes: sources-amorr.md"}, "t")
    page = _page_or_skip(s, fmt)
    try:
        page.frame(s.duration - 1 / 30)
        assert page.page.evaluate(OVERFLOW_JS) == []
        rows = page.page.evaluate("""() => {
          const r = (e) => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
          const who = [...document.querySelectorAll('.who')].map(r);
          const act = [...document.querySelectorAll('.act')].map(r);
          return {who, act}; }""")
        who, act = rows["who"], rows["act"]
        assert len(who) == 20
        for ax, ay, bx, by in act:
            # Every action sits strictly between the two name boxes of a row, never on top of one.
            same_row = [w for w in who if w[1] < (ay + by) / 2 + 60 and w[3] > (ay + by) / 2 - 60]
            assert same_row, (ax, ay, bx, by)
            assert all(bx <= w[0] + 1 or ax >= w[2] - 1 for w in same_row), ((ax, ay, bx, by), same_row)
        # Rows never overlap vertically (compare by the centres of the name boxes).
        ys = sorted({round((w[1] + w[3]) / 2) for w in who})
        heights = [w[3] - w[1] for w in who]
        assert min(b - a for a, b in zip(ys, ys[1:])) >= max(heights) + 2 * 10 if len(ys) > 1 else True
        # No two action labels cover each other (the 9:16 column once stacked them illegibly).
        for i, (ax, ay, bx, by) in enumerate(act):
            for cx, cy, dx, dy in act[i + 1:]:
                assert min(bx, dx) <= max(ax, cx) or min(by, dy) <= max(ay, cy), ((ax, ay, bx, by), (cx, cy, dx, dy))
    finally:
        page.close()



# --- arrows connect: the tip lands on its target, never floats, never runs over other text ---

ARROWS_JS = """() => {
  const U = Math.min(innerWidth, innerHeight) / 100;
  const shown = (e) => { for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
    if (getComputedStyle(n).display === 'none' || +getComputedStyle(n).opacity < 0.05) return false;
    if (n.getAttribute('opacity') !== null && +n.getAttribute('opacity') < 0.05) return false; }
    return true; };
  const screen = (e, x, y) => new DOMPoint(x, y).matrixTransform(e.getScreenCTM());
  const off = (p, r) => Math.hypot(Math.max(r.left - p.x, 0, p.x - r.right), Math.max(r.top - p.y, 0, p.y - r.bottom));
  const texts = [...document.querySelectorAll('#stage div')].filter((e) => shown(e)
    && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()));
  return (window.__arrows || []).map((a) => {
    const out = { name: a.name, shown: shown(a.head), sourceShown: a.source ? shown(a.source) : true, targetShown: shown(a.target) };
    const tip = screen(a.head, 0, 0);
    out.gap = off(tip, a.target.getBoundingClientRect()) / U;
    const L = a.path.getTotalLength(), crossed = new Set();
    const skip = [a.source, a.target, ...(a.through || [])].filter(Boolean);
    for (let i = 1; i < 60; i++) {
      const q = a.path.getPointAtLength((L * i) / 60), p = screen(a.path, q.x, q.y);
      for (const t of texts) {
        if (skip.some((s) => s === t || s.contains(t))) continue;
        if (off(p, t.getBoundingClientRect()) === 0) crossed.add(t.textContent.trim().slice(0, 30));
      }
    }
    out.crossed = [...crossed];
    return out;
  });
}"""

_ARROW_SPECS = sorted(p for p in (Path(__file__).parents[1] / "diagrams").glob("*.json")
                      if json.loads(p.read_text()).get("template") in ("flow", "bandos", "parejas"))


def _audit_arrows(s, fmt):
    page = _page_or_skip(s, fmt)
    try:
        floating, last = [], []
        for i in range(13):
            t = s.duration * i / 12
            page.page.evaluate("t => window.renderFrame(t)", t)
            arrows = page.page.evaluate(ARROWS_JS)
            floating += [(round(t, 2), a["name"]) for a in arrows if a["shown"] and not a["sourceShown"]]
            last = arrows
        assert last, "the template registers no arrows"
        assert floating == [], f"tip on screen before its source: {floating}"
        assert [a["name"] for a in last if not a["shown"]] == [], "arrow never finished"
        assert [(a["name"], round(a["gap"], 1)) for a in last if a["gap"] > 2.6] == [], "tip away from its target"
        assert [(a["name"], a["crossed"]) for a in last if a["crossed"]] == [], "arrow runs over text"
    finally:
        page.close()


@pytest.mark.parametrize("path", _ARROW_SPECS, ids=lambda p: p.stem)
def test_real_specs_arrows_connect(path):
    s = _load_real(path)
    if s is None:
        pytest.skip("backdrop footage deleted after upload")
    for fmt in s.formats:
        if fmt != "phone":
            _audit_arrows(s, fmt)


@pytest.mark.parametrize("beats", [4, 5, 6, 7, 8, 10, 13])
@pytest.mark.parametrize("fmt", ["youtube", "short"])
def test_bandos_arrows_connect_at_any_length(beats, fmt):
    """fracaso-short-2, 4 beats: the converge leg got a negative duration, so the arrows sat
    drawn from frame 0 and then shrank back without ever reaching the centre."""
    _audit_arrows(parse_spec({**BANDOS, "beats": beats}, "t"), fmt)


def test_bandos_refuses_a_shot_too_short_for_its_plan():
    with pytest.raises(DiagramError, match="at least 4 beats"):
        parse_spec({**BANDOS, "beats": 3}, "t")


@pytest.mark.parametrize("path", sorted((Path(__file__).parents[1] / "diagrams").glob("*.json")), ids=lambda p: p.stem)
def test_every_real_spec_draws_every_frame(path):
    """seg() throws on a bad beat plan, so a template that hits one fails here, not on screen."""
    s = _load_real(path)
    if s is None:
        pytest.skip("backdrop footage deleted after upload")
    page = _page_or_skip(s, s.formats[0])
    try:
        for i in range(13):
            page.page.evaluate("t => window.renderFrame(t)", s.duration * i / 12)
    finally:
        page.close()


@pytest.mark.parametrize("path", _ARROW_SPECS, ids=lambda p: p.stem)
def test_real_specs_keep_text_off_the_source_line(path):
    """A two-line source used to sit on the last node's label on 9:16 (sanmiguel-2-ish)."""
    s = _load_real(path)
    if s is None:
        pytest.skip("backdrop footage deleted after upload")
    for fmt in s.formats:
        if fmt == "phone":
            continue
        page = _page_or_skip(s, fmt)
        try:
            page.frame(s.duration - 1 / 30)
            hits = page.page.evaluate("""() => {
              const src = document.querySelector('.source').getBoundingClientRect();
              return [...document.querySelectorAll('#stage .label, #stage .box, #stage .badge')].filter((e) => getComputedStyle(e).display !== 'none'
                && e.getBoundingClientRect().bottom > src.top && e.getBoundingClientRect().top < src.bottom
                && e.getBoundingClientRect().right > src.left && e.getBoundingClientRect().left < src.right)
                .map((e) => e.textContent.trim().slice(0, 30)); }""")
            assert hits == [], (fmt, hits)
        finally:
            page.close()


# --- camera: any template, framed by what is on screen, never the receipt ---

CAMERA_BASE = {"template": "bars", "beats": 8, "title": "Un título", "source": "Fuente: un medio",
               "bars": [{"label": "uno", "value": 10}, {"label": "dos", "value": 40}]}


def _rect(page, text):
    return page.page.evaluate("""(text) => {
      const hits = [...document.querySelectorAll('#stage *')].filter((e) => e.textContent.toLowerCase().includes(text));
      const leaf = hits.find((e) => ![...e.children].some((c) => hits.includes(c)));
      const r = leaf.getBoundingClientRect();
      return [(r.left + r.right) / 2, (r.top + r.bottom) / 2, r.width, r.height]; }""", text)


@pytest.mark.parametrize("fmt", ["youtube", "short"])
def test_camera_frames_its_focus_and_leaves_the_source_alone(fmt):
    s = parse_spec({**CAMERA_BASE, "camera": [{"at": 4, "focus": "dos", "zoom": 1.5, "dur": 2}]}, "t")
    page = _page_or_skip(s, fmt)
    try:
        src = lambda: page.page.evaluate("JSON.stringify(document.querySelector('.source').getBoundingClientRect())")
        w, h = dg.FORMATS[fmt]
        page.frame(s.duration - 1 / 30)
        cx, cy, *_ = _rect(page, "dos")
        assert abs(cx - w / 2) < 2
        expected = h / 2 - (0.08 * h if h > w else 0)   # 9:16 frames above the Shorts UI
        assert abs(cy - expected) < 2
        held = src()
        page.frame(0)
        assert src() == held
    finally:
        page.close()


def _title_rect(spec, t):
    page = _page_or_skip(spec, "youtube")   # one page at a time: Playwright's sync API does not nest
    try:
        page.frame(t)
        return page.page.evaluate("(({left, top, width, height}) => [left, top, width, height])(document.querySelector('.title').getBoundingClientRect())")
    finally:
        page.close()


def test_camera_opens_wide_unless_a_key_says_otherwise():
    bare = parse_spec(CAMERA_BASE, "t")
    late = parse_spec({**CAMERA_BASE, "camera": [{"at": 4, "focus": "dos", "zoom": 1.5}]}, "t")
    pull = parse_spec({**CAMERA_BASE, "camera": [{"at": 0, "focus": "dos", "zoom": 2}, {"at": 4, "zoom": 1}]}, "t")
    end = bare.duration - 1 / 30
    assert _title_rect(late, 1.0) == _title_rect(bare, 1.0)
    assert _title_rect(pull, 1.0) != _title_rect(bare, 1.0)
    assert _title_rect(pull, end) == pytest.approx(_title_rect(bare, end), abs=0.5)   # the pull-back lands wide


def test_camera_draws_the_same_frame_twice():
    s = parse_spec({**CAMERA_BASE, "camera": [{"at": 1, "x": 0.3, "y": 0.4, "zoom": 2, "ry": 20, "dur": 3}, {"at": 5, "zoom": 1}]}, "t")
    page = _page_or_skip(s, "youtube")
    try:
        js = "document.getElementById('stage').style.transform"
        page.frame(2.0); first = page.page.evaluate(js)
        page.frame(5.0); page.frame(2.0)
        assert page.page.evaluate(js) == first
        assert "rotateY" in first
    finally:
        page.close()


@pytest.mark.parametrize("key, match", [({"at": 1, "focus": "no existe"}, "no existe"), ({"at": 1, "focus": "Un título", "zoom": 4}, "out of the frame")])
def test_camera_refuses_what_it_cannot_frame(key, match):
    s = parse_spec({**CAMERA_BASE, "camera": [key]}, "t")
    with pytest.raises(DiagramError, match=match):
        _page_or_skip(s, "youtube").close()


@pytest.mark.parametrize("cam, match", [
    ("x", "non-empty list"), ([], "non-empty list"), ([{"at": 8}], "inside the shot"),
    ([{"at": 1, "dur": 3}, {"at": 2}], "ends at"), ([{"at": 7, "dur": 2}], "end by beat"),
    ([{"at": 1, "zoom": 9}], "zoom"), ([{"at": 1, "ry": 80}], "ry"), ([{"at": 1, "focus": "a", "x": 0.1}], "pick one"),
])
def test_camera_bad_keys_fail_at_parse(cam, match):
    with pytest.raises(DiagramError, match=match):
        parse_spec({**CAMERA_BASE, "camera": cam}, "t")


# --- range, waffle, line ---

RANGE = {"template": "range", "beats": 7, "title": "Percepción de inseguridad", "source": "Fuente: un medio", "unit": "%",
         "axis": {"min": 0, "max": 100}, "band": {"from": 20, "to": 40, "label": "lo normal"},
         "marks": [{"value": 26.8, "label": "Querétaro"}, {"value": 27.5, "label": "Vecino"}, {"value": 58.1, "label": "Nacional"}]}
WAFFLE = {"template": "waffle", "beats": 8, "title": "De cada 100 pesos aprobados para transmisión eléctrica en todo el país",
          "source": "Fuente: un medio", "groups": [{"count": 89, "label": "sin ejecutar"}, {"count": 11, "label": "ejecutados", "show": "11 %"}]}
LINE = {"template": "line", "beats": 8, "title": "Ingreso por hogar", "source": "Fuente: un medio", "unit": "%",
        "series": [{"name": "Ingreso", "points": [[2018, 10], [2020, 12.5], [2026, 40]]}, {"name": "Gasto", "points": [[2018, 8], [2026, 20]]}],
        "notes": [{"x": 2020, "label": "pandemia"}]}

TEXT_RECTS = """() => [...document.querySelectorAll(%r)].filter((e) => +getComputedStyle(e).opacity > 0).map((e) => {
  const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom, e.textContent.trim().slice(0, 20)]; })"""


def _assert_apart(rects):
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            assert min(a[2], b[2]) <= max(a[0], b[0]) or min(a[3], b[3]) <= max(a[1], b[1]), (a, b)


@pytest.mark.parametrize("base", [RANGE, WAFFLE, LINE], ids=["range", "waffle", "line"])
@pytest.mark.parametrize("fmt", ["youtube", "short"])
def test_data_templates_stay_in_frame_and_apart(base, fmt):
    s = parse_spec(base, "t")
    page = _page_or_skip(s, fmt)
    try:
        page.frame(s.duration - 1 / 30)
        assert page.page.evaluate(OVERFLOW_JS) == []
        selector = {"range": ".mark, .title", "waffle": ".group, .title", "line": ".note, .xl, .title"}[base["template"]]
        _assert_apart(page.page.evaluate(TEXT_RECTS % selector))
    finally:
        page.close()


@pytest.mark.parametrize("fmt", ["youtube", "short"])
def test_waffle_grid_stays_under_a_long_title_and_counts_true(fmt):
    s = parse_spec(WAFFLE, "t")
    page = _page_or_skip(s, fmt)
    try:
        page.frame(s.duration - 1 / 30)
        r = page.page.evaluate("""() => ({
          title: document.querySelector('.title').getBoundingClientRect().bottom,
          top: Math.min(...[...document.querySelectorAll('#stage svg rect')].map((e) => e.getBoundingClientRect().top)),
          fills: [...document.querySelectorAll('#stage svg rect')].map((e) => e.getAttribute('fill')) })""")
        assert r["top"] >= r["title"]
        assert r["fills"].count("#e52c2c") == 11 and r["fills"].count("#e8ebf0") == 89
    finally:
        page.close()


def test_line_head_only_shows_real_points():
    s = parse_spec(LINE, "t")
    page = _page_or_skip(s, "youtube")
    try:
        real = {"10%", "12.5%", "40%", "8%", "20%", "10.0%", "40.0%", "8.0%", "20.0%"}
        seen = set()
        for i in range(30):
            page.frame(s.duration * i / 30)
            seen |= set(page.page.evaluate("[...document.querySelectorAll('.val:not(.first) span:not(.name)')].filter((e) => e.textContent).map((e) => e.textContent)"))
        assert seen and seen <= real, seen
    finally:
        page.close()


def test_line_x_is_proportional():
    s = parse_spec(LINE, "t")
    page = _page_or_skip(s, "youtube")
    try:
        page.frame(s.duration - 1 / 30)
        d = page.page.evaluate("document.querySelector('#stage svg path').getAttribute('d')")
        xs = [float(p.split()[0]) for p in d.replace("M", "L").split("L") if p.strip()]
        assert (xs[1] - xs[0]) * 3 == pytest.approx(xs[2] - xs[1], abs=0.5)   # 2 years vs 6 years
    finally:
        page.close()


@pytest.mark.parametrize("data, match", [
    ({**RANGE, "axis": {"min": 5, "max": 1}}, "min < max"), ({**RANGE, "marks": []}, "1-4 marks"),
    ({**RANGE, "marks": [{"value": 200, "label": "x"}]}, "inside the axis"), ({**RANGE, "band": {"from": 50, "to": 40, "label": "x"}}, "from < to"),
    ({**RANGE, "marks": [{"value": 1, "label": "a", "at": 3}, {"value": 2, "label": "b"}]}, "every mark or none"),
    ({**WAFFLE, "groups": [{"count": 99, "label": "a"}, {"count": 2, "label": "b"}]}, "more than 100"),
    ({**WAFFLE, "groups": [{"count": 17.5, "label": "a"}]}, "whole"), ({**WAFFLE, "of": 1000}, "1-400"),
    ({**WAFFLE, "groups": [{"count": 9, "label": "a", "at": 3}, {"count": 2, "label": "b"}]}, "every group or none"),
    ({**WAFFLE, "groups": [{"count": 9, "label": "a", "at": 3}, {"count": 2, "label": "b", "at": 1}]}, "rising"),
    ({**LINE, "series": []}, "1-3 series"), ({**LINE, "series": [{"name": "a", "points": [[2020, 1], [2018, 2]]}]}, "must go up"),
    ({**LINE, "series": [{"name": "a", "points": [[2020, 1]]}]}, "at least 2"), ({**LINE, "ymin": 50}, "ymin"),
])
def test_data_templates_bad_params_fail_at_parse(data, match):
    with pytest.raises(DiagramError, match=match):
        parse_spec(data, "t")


def test_line_note_off_its_series_fails():
    s = parse_spec({**LINE, "notes": [{"x": 2030, "label": "futuro"}]}, "t")
    with pytest.raises(DiagramError, match="off its series"):
        _page_or_skip(s, "youtube").close()


def test_waffle_group_lands_on_its_beat():
    s = parse_spec({**WAFFLE, "groups": [{"count": 89, "label": "a", "at": 0.5}, {"count": 11, "label": "b", "at": 5}]}, "t")
    page = _page_or_skip(s, "short")
    reds = "[...document.querySelectorAll('#stage svg rect')].filter((e) => e.getAttribute('fill') === '#e52c2c').length"
    try:
        page.frame(5 * 60 / 72 - 0.05)
        assert page.page.evaluate(reds) == 0
        page.frame(s.duration - 1 / 30)
        assert page.page.evaluate(reds) == 11
    finally:
        page.close()


def test_range_mark_lands_on_its_beat():
    marks = [{"value": 1, "label": "a", "at": 1}, {"value": 50, "label": "b", "at": 5}]
    s = parse_spec({**RANGE, "marks": marks}, "t")
    page = _page_or_skip(s, "short")
    shown = "[...document.querySelectorAll('.mark')].filter((e) => +getComputedStyle(e).opacity > 0).length"
    try:
        page.frame(5 * 60 / 72 - 0.05)
        assert page.page.evaluate(shown) == 1
        page.frame(5 * 60 / 72 + 60 / 72)  # the box is readable within a beat of its word
        assert page.page.evaluate(shown) == 2
    finally:
        page.close()


GLOBE = {"template": "globe", "beats": 14, "title": "T", "source": "Fuente: X",
         "values": {"MX": 130, "IN": 1450, "NG": 232}, "stops": [{"at": 2, "iso": "IN"}, {"at": 5.5, "iso": "MX"}]}


def test_globe_spec_accepts_stops_on_the_map():
    assert parse_spec(GLOBE, "g").template == "globe"
    group = {**GLOBE, "beats": 28, "stops": [{"at": 2, "iso": "MX"}, {"at": 6, "iso": ["IN", "NG"]}]}
    assert parse_spec(group, "g").beats == 28   # a globe tour may run past the 12 s diagram cap


@pytest.mark.parametrize("over, msg", [
    ({"values": {"mex": 1}}, "ISO_A2"),
    ({"stops": [{"at": 2, "iso": "FR"}]}, "no value"),
    ({"stops": [{"at": 2, "iso": "IN"}, {"at": 3, "iso": "MX"}]}, "previous flight"),
    ({"stops": [{"at": 13, "iso": "IN"}]}, "inside the shot"),
    ({"source": ""}, "source"),
    ({"stops": [{"at": 2, "iso": ["IN", "FR"]}]}, "no value"),
    ({"stops": [{"at": 2, "iso": ["IN", "MX", "NG", "IN", "MX"]}]}, "list of 1-4"),
    ({"scale": "sqrt"}, "log or linear"),
    ({"map": "mx-states"}, "state code"),
    ({"map": "europe"}, "map is one of"),
])
def test_globe_spec_rejects(over, msg):
    with pytest.raises(DiagramError, match=msg):
        parse_spec({**GLOBE, **over}, "g")


def test_globe_cdmx_alcaldias_takes_three_letter_codes_and_every_key_is_on_the_map():
    city = {**GLOBE, "map": "cdmx-alcaldias", "values": {"IZT": 1835486, "XOC": 442178},
            "stops": [{"at": 2, "iso": "IZT"}, {"at": 6, "iso": "XOC"}]}
    assert parse_spec(city, "g").params["map"] == "cdmx-alcaldias"
    feats = json.loads((dg.TEMPLATE_DIR / "vendor" / "cdmx-alcaldias.json").read_text())
    assert len(feats) == 16 and {"IZT", "XOC", "TLH", "MIL"} <= {f["iso"] for f in feats}
    # Detailed outlines, not boxes: the smallest (Azcapotzalco) keeps ~40 points after simplification.
    assert all(len(f["iso"]) == 3 and f["p"] and len(f["p"][0][0]) > 30 for f in feats)
    assert sum(len(f["p"][0][0]) for f in feats) > 2000


def test_globe_mx_states_takes_three_letter_codes():
    mx = {**GLOBE, "map": "mx-states", "values": {"JAL": 8348151, "CMX": 9209944},
          "stops": [{"at": 2, "iso": ["JAL", "CMX"]}]}
    assert parse_spec(mx, "g").params["map"] == "mx-states"


def test_backdrop_needs_a_credit_and_rides_the_source_line(tmp_path):
    pic = tmp_path / "dron.jpg"
    pic.write_bytes(b"x")
    base = {**GLOBE, "source": "Fuente: INEGI"}
    with pytest.raises(DiagramError, match="credit"):
        parse_spec({**base, "backdrop": {"src": str(pic)}}, "g")
    with pytest.raises(DiagramError, match="not found"):
        parse_spec({**base, "backdrop": {"src": str(tmp_path / "nope.mp4"), "credit": "X"}}, "g")
    spec = parse_spec({**base, "backdrop": {"src": str(pic), "credit": "Postandfly · YouTube · 2025"}}, "g")
    page = dg.page_spec(spec, "youtube")
    assert page["source"] == "Fuente: INEGI · Fondo: Postandfly · YouTube · 2025"
    assert page["backdrop"]["src"] == "dron.jpg"   # the page never sees a local path
    key = dg.render_key(spec, "youtube", "a")
    pic.write_bytes(b"xy")   # another picture under the same name re-renders
    assert dg.render_key(spec, "youtube", "a") != key


def test_flow_badge_lands_on_its_beat():
    s = parse_spec({**FLOW, "beats": 12, "highlight": {"node": 2, "badge": "X", "taint": False, "at": 9}}, "t")
    page = _page_or_skip(s, "short")
    shown = "+getComputedStyle(document.querySelector('.badge')).opacity"
    try:
        page.frame(9 * 60 / 72 - 0.05)
        assert page.page.evaluate(shown) == 0
        page.frame(10 * 60 / 72)
        assert page.page.evaluate(shown) == 1
    finally:
        page.close()


@pytest.mark.parametrize("at", [-1, 8, "x"])
def test_flow_badge_beat_outside_the_shot_fails(at):
    with pytest.raises(DiagramError, match="highlight.at"):
        parse_spec({**FLOW, "highlight": {"node": 1, "badge": "X", "at": at}}, "t")
