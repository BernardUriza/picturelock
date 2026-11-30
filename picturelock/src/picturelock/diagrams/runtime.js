// Shared runtime for diagram templates: time is a parameter, never a clock.
//
// The renderer (picturelock/diagram.py) loads a template page, waits for
// `window.diagramReady`, then calls `window.renderFrame(t)` once per frame and
// screenshots it. A template draws EVERYTHING from `t` (seconds) — no CSS
// animations, no requestAnimationFrame, no Math.random — so frame 137 is the
// same picture on every run.

export const SPEC = window.SPEC;            // injected by the renderer before load
export const W = SPEC.width;
export const H = SPEC.height;
export const T = SPEC.duration;             // seconds, a whole number of beats
export const BEAT = 60 / SPEC.bpm;          // seconds per beat
export const PORTRAIT = H > W;
export const U = Math.min(W, H) / 100;      // 1 type unit: same size on 16:9 and 9:16

export const COLORS = {
  bg: "#101216",
  panel: "#1b2029",
  track: "#2b3340",
  white: "#ffffff",
  dim: "rgba(255,255,255,0.62)",
  red: "#e52c2c",       // brand red (thumbnail.py)
  yellow: "#ffe500",    // highlight yellow (thumbnail.py)
  water: "#38a8ff",
  dirty: "#8c6a35",
  ok: "#2fbf71",
};

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, k) => a + (b - a) * k;
// 0..1 progress of t through [start, start + dur].
// A timeline that hands it no positive duration is a bug in the beat plan: clamping it would
// return 1 before `start` and 0 after it, the arrow that plays backwards (fracaso-short-2).
export const seg = (t, start, dur) => {
  if (!(dur > 0)) throw new RangeError(`seg: duration ${dur} at start ${start}`);
  return clamp((t - start) / dur);
};

export const ease = {
  linear: (k) => k,
  outCubic: (k) => 1 - (1 - k) ** 3,
  inOutCubic: (k) => (k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2),
  outBack: (k) => {
    const c1 = 1.5, c3 = c1 + 1;
    return 1 + c3 * (k - 1) ** 3 + c1 * (k - 1) ** 2;
  },
};

export function mixColor(a, b, k) {
  const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const [x, y] = [p(a), p(b)];
  return "#" + x.map((v, i) => Math.round(lerp(v, y[i], k)).toString(16).padStart(2, "0")).join("");
}

// Title + source line shared by every template (HTML, so the type stays crisp).
export function chrome(root) {
  const title = document.createElement("div");
  title.className = "title";
  title.textContent = SPEC.title || "";
  const source = document.createElement("div");
  source.className = "source";
  source.textContent = SPEC.source || "";
  root.append(title);
  document.body.append(source);   // outside #stage: the camera moves the world, never the receipt
  return (t) => {
    const k = ease.outCubic(seg(t, 0.1, 0.6));
    title.style.opacity = k;
    title.style.transform = `translate(-50%, ${(1 - k) * 3 * U}px)`;
    source.style.opacity = 0.9 * ease.outCubic(seg(t, 0.5, 0.6));
  };
}

// Register the frame function and resolve `window.diagramReady` once fonts
// (and whatever `ready` the template passes) are loaded.
export function boot(render, ready = Promise.resolve()) {
  document.documentElement.style.setProperty("--u", `${U}px`);
  document.documentElement.style.setProperty("--w", `${W}px`);
  document.documentElement.style.setProperty("--h", `${H}px`);
  document.body.classList.toggle("portrait", PORTRAIT);
  document.body.classList.toggle("backdrop", !!SPEC.backdrop);   // the renderer lays a blurred picture under a transparent page
  let shoot = null;
  const draw = (t) => {
    if (SPEC.camera && !shoot) shoot = camera(SPEC.camera, document.getElementById("stage"), render);
    render(t);
    if (shoot) shoot(t);
  };
  window.renderFrame = (t) => draw(Math.min(t, T));
  const fonts = Promise.all(["Anton", "Barlow Condensed"].map((f) => document.fonts.load(`700 40px "${f}"`)));
  window.diagramReady = Promise.all([fonts, ready]).then(() => draw(0));
}

// Van Wijk & Nuij's smooth zoom-and-pan (the formula behind d3.interpolateZoom): between two
// views the path pulls back just enough that the move reads as one gesture.
function zoomPath(a, b) {
  const rho = Math.SQRT2, rho2 = 2, rho4 = 4;
  const dx = b.cx - a.cx, dy = b.cy - a.cy, d2 = dx * dx + dy * dy;
  if (d2 < 1e-6) {
    const S = Math.log(b.w / a.w) / rho;
    return (k) => [a.cx + k * dx, a.cy + k * dy, a.w * Math.exp(rho * k * S)];
  }
  const d1 = Math.sqrt(d2);
  const b0 = (b.w ** 2 - a.w ** 2 + rho4 * d2) / (2 * a.w * rho2 * d1);
  const b1 = (b.w ** 2 - a.w ** 2 - rho4 * d2) / (2 * b.w * rho2 * d1);
  const r0 = Math.log(Math.sqrt(b0 * b0 + 1) - b0), r1 = Math.log(Math.sqrt(b1 * b1 + 1) - b1);
  const S = (r1 - r0) / rho, c0 = Math.cosh(r0);
  return (k) => {
    const s = k * S, u = (a.w / (rho2 * d1)) * (c0 * Math.tanh(rho * s + r0) - Math.sinh(r0));
    return [a.cx + u * dx, a.cy + u * dy, (a.w * c0) / Math.cosh(rho * s + r0)];
  };
}

// The text a key points at, measured on the template's LAST frame (everything is on screen
// by then): the smallest element holding it. An arrow aimed at a guess is how they miss.
function measure(stage, wanted) {
  const norm = (x) => x.toLowerCase().replace(/\s+/g, " ").trim();
  const rects = wanted.map((text) => {
    const hits = [...stage.querySelectorAll("*")].filter((e) => norm(e.textContent).includes(norm(text)));
    const leaf = hits.find((e) => ![...e.children].some((c) => hits.includes(c)));
    if (!leaf) throw new RangeError(`camera: no text ${JSON.stringify(text)} on screen`);
    return leaf.getBoundingClientRect();
  });
  const l = Math.min(...rects.map((r) => r.left)), r = Math.max(...rects.map((x) => x.right));
  const t = Math.min(...rects.map((x) => x.top)), b = Math.max(...rects.map((x) => x.bottom));
  return { l, r, t, b };
}

// A camera over #stage. Keys: {at (beat it starts moving), dur? (beats, default 1), focus?
// (text or [texts] to frame) | x?, y? (0-1 of the frame), zoom?, rx?, ry?, rz? (degrees)}. With
// `focus` and no zoom, the tightest zoom that holds it (up to 3×). The ground stays put and
// the source line lives outside #stage. A key at beat 0 is the opening view (a pull-back
// starts on one); otherwise the shot opens wide.
export function camera(keys, stage, render) {
  stage.style.transformOrigin = "0 0";
  stage.style.transform = "none";
  render(T);
  const wide = { cx: W / 2, cy: H / 2, w: W, rx: 0, ry: 0, rz: 0 };
  const pose = (k) => {
    let zoom = k.zoom, cx = (k.x ?? 0.5) * W, cy = (k.y ?? 0.5) * H;
    if (k.focus) {
      const f = measure(stage, [k.focus].flat()), fw = f.r - f.l, fh = f.b - f.t;
      zoom ??= Math.min(3, (0.84 * W) / fw, (0.62 * H) / fh);
      if (fw * zoom > W || fh * zoom > H) throw new RangeError(`camera: zoom ${zoom} pushes ${JSON.stringify(k.focus)} out of the frame`);
      cx = (f.l + f.r) / 2;
      // 9:16: the Shorts UI covers the bottom fifth, so the focus sits above the true centre.
      cy = (f.t + f.b) / 2 + (PORTRAIT ? (0.08 * H) / zoom : 0);
    }
    return { cx, cy, w: W / (zoom ?? 1), rx: k.rx ?? 0, ry: k.ry ?? 0, rz: k.rz ?? 0 };
  };
  let from = keys[0].at === 0 ? pose(keys[0]) : wide;
  const moves = keys.filter((k) => k.at > 0).map((k) => {
    const to = pose(k), m = { start: k.at * BEAT, dur: (k.dur ?? 1) * BEAT, from, to, path: zoomPath(from, to) };
    from = to;
    return m;
  });
  const opening = keys[0].at === 0 ? pose(keys[0]) : wide;
  return (t) => {
    const m = moves.findLast((x) => t >= x.start);
    const k = m ? ease.inOutCubic(seg(t, m.start, m.dur)) : 0;
    const [cx, cy, w] = m ? m.path(k) : [opening.cx, opening.cy, opening.w];
    const [a, b] = m ? [m.from, m.to] : [opening, opening];
    const rx = lerp(a.rx, b.rx, k), ry = lerp(a.ry, b.ry, k), rz = lerp(a.rz, b.rz, k);
    const tilt = rx || ry || rz ? `perspective(${2.2 * Math.max(W, H)}px) rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg) ` : "";
    stage.style.transform = `translate(${W / 2}px, ${H / 2}px) ${tilt}scale(${W / w}) translate(${-cx}px, ${-cy}px)`;
  };
}

// 10000 -> "10,000" (the channel writes thousands with a comma, like the narration's cards).
// `decimals` keeps a receipt's cents: 15.27 drawn as "15" put a number on screen that no
// document says (Zacatecas FesterGrout, 30-oct).
export const fmtNum = (v, decimals = 0) => {
  const [int, frac] = v.toFixed(decimals).split(".");
  return int.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (frac ? "." + frac : "");
};
export const decimalsOf = (v) => (String(v).split(".")[1] || "").length;

// SVG element helper for templates that draw shapes.
export function svgEl(tag, attrs = {}, parent) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.append(e);
  return e;
}

// HTML element helper: div.<cls> with text, appended to parent.
export function div(cls, text = "", parent) {
  const e = document.createElement("div");
  e.className = cls;
  e.textContent = text;
  if (parent) parent.append(e);
  return e;
}

// Arrows the tests can check: {name, path, head (tip at its local origin), source?, target,
// through? (boxes it may pass under)}.
window.__arrows = [];
export const registerArrow = (a) => window.__arrows.push(a);

// A beat-aligned time: beat k of the shot, in seconds.
export const beat = (k) => k * BEAT;
