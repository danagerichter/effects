/* effects (Dana's pack) core: springs, placement around the face, counting. Every effect's build() gets this as `A`.
   Everything is a function of timeline time (HyperFrames seeks frame by frame), so no clocks and no randomness
   except the seeded one here. */
window.FXA = (function () {
  const SAFE = { x0: 60, x1: 960, y0: 250, y1: 1545 }; // Instagram safe zone (RULES §9)
  const CX = 540; // frame centre

  // A closed-form spring as a GSAP ease. z = damping ratio (1 = no bounce, 0.8 premium, 0.4 physical swing),
  // T = response in seconds. Returns {ease, dur}: dur is when it has settled, so the tween ends at rest.
  function spring(z, T) {
    const w = (2 * Math.PI) / T;
    let x;
    if (z >= 1) x = (t) => 1 - (1 + w * t) * Math.exp(-w * t);
    else {
      const wd = w * Math.sqrt(1 - z * z);
      x = (t) => 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + ((z * w) / wd) * Math.sin(wd * t));
    }
    let dur = T;
    for (let t = 0; t < 12 * T; t += 0.004) if (Math.abs(1 - x(t)) > 0.003) dur = t + 0.004;
    return { dur, ease: (p) => (p >= 1 ? 1 : x(p * dur)) };
  }
  const SPR = { ui: spring(1, 0.42), soft: spring(1, 0.6), land: spring(0.82, 0.42), swing: spring(0.32, 0.95) };

  // A slide of dy px must not carry a placed box out of the safe zone: shorten it to the room there is.
  function room(el, dy) {
    const e = typeof el === "string" ? document.querySelector(el) : el;
    if (!dy || !e || !e.style || !e.style.top) return dy;
    const top = e.offsetTop, bottom = top + e.offsetHeight;
    const r = dy > 0 ? SAFE.y1 - bottom : top - SAFE.y0;
    return Math.sign(dy) * Math.max(0, Math.min(Math.abs(dy), r));
  }
  // Spring tween: position and size may bounce, opacity never (apple-design §4).
  function go(tl, el, from, to, at, s) {
    s = s || SPR.ui;
    const f = Object.assign({}, from), t = Object.assign({}, to), fa = {}, ta = {};
    if (typeof f.y === "number" && !Array.isArray(el)) f.y = room(el, f.y);
    for (const k of ["opacity", "filter"]) if (k in t) { fa[k] = k in f ? f[k] : (k === "opacity" ? 0 : "blur(0px)"); ta[k] = t[k]; delete f[k]; delete t[k]; }
    for (const k of ["opacity", "filter"]) delete f[k];
    if (Object.keys(t).length) tl.fromTo(el, f, Object.assign(t, { duration: s.dur, ease: s.ease, immediateRender: true }), at);
    if (Object.keys(ta).length) tl.fromTo(el, fa, Object.assign(ta, { duration: Math.min(0.32, s.dur), ease: "power2.out", immediateRender: true }), at);
  }
  // Materialize: blur + scale + opacity together, then rest (apple-design §12).
  function arrive(tl, el, at, extra, s) {
    const from = Object.assign({ opacity: 0, scale: 0.94, filter: "blur(10px)" }, (extra && extra.from) || {});
    const to = Object.assign({ opacity: 1, scale: 1, filter: "blur(0px)" }, (extra && extra.to) || {});
    go(tl, el, from, to, at, s || SPR.ui);
  }
  // Leave the way it came, 40-50% faster than the entrance, accelerating.
  function leave(tl, el, at, to, dur) {
    to = Object.assign({}, to || {});
    if (typeof to.y === "number") to.y = room(el, to.y);
    tl.to(el, Object.assign({ opacity: 0, filter: "blur(8px)", duration: dur || 0.28, ease: "power3.in" }, to), at);
  }

  // Put a box of w x h with its top-left at (x, y), pushed back inside the safe zone. Set once, at build time.
  function place(el, x, y, w, h) {
    const cx = Math.min(Math.max(x, SAFE.x0), SAFE.x1 - w);
    const cy = Math.min(Math.max(y, SAFE.y0), SAFE.y1 - h);
    Object.assign(el.style, { position: "absolute", left: cx + "px", top: cy + "px", width: w + "px", height: h + "px" });
    return { x: cx, y: cy, w, h };
  }
  // Where things can go, from the face measured over the effect's window (F.agg, pixels).
  function zones(F) {
    const a = F.agg, m = 28;
    return {
      above: { y0: SAFE.y0, y1: a.headTop - m },                       // band between the safe top and the hair
      below: { y0: a.chinMax + 36, y1: SAFE.y1 },                       // band under the lowest chin
      left: { x0: SAFE.x0, x1: a.faceX0 - m },                          // beside the face
      right: { x0: a.faceX1 + m, x1: SAFE.x1 },
      cx: a.cx, cy: a.cy, headTop: a.headTop, brow: a.brow, chin: a.chinMax,
    };
  }
  // Centre a box of width w on x, but keep it inside the safe zone.
  function centreX(x, w) { return Math.min(Math.max(x - w / 2, SAFE.x0), SAFE.x1 - w); }

  // Follow the face: move `el` with the smoothed head track (k = how much), clamped so `box` stays in the safe zone.
  function follow(tl, el, F, k, box, ky) {
    const tr = F.track; if (!tr || tr.length < 2) return;
    const ox = F.agg.cx, oy = F.agg.cy; ky = ky === undefined ? k : ky;
    const lim = (dx, dy) => [Math.min(Math.max(dx, SAFE.x0 - box.x), SAFE.x1 - (box.x + box.w)),
                             Math.min(Math.max(dy, SAFE.y0 - box.y), SAFE.y1 - (box.y + box.h))];
    let [px, py] = lim((tr[0].cx - ox) * k, (tr[0].cy - oy) * ky);
    tl.set(el, { x: px, y: py }, 0);
    for (let i = 1; i < tr.length; i++) {
      const [dx, dy] = lim((tr[i].cx - ox) * k, (tr[i].cy - oy) * ky);
      tl.to(el, { x: dx, y: dy, duration: tr[i].t - tr[i - 1].t, ease: "none" }, tr[i - 1].t);
    }
  }

  // Numbers: "₪12,400" -> {pre:"₪", n:12400, dec:0, suf:"", sep:true}
  function parseNum(s) {
    const m = String(s).match(/^(.*?)(-?[\d,]*\.?\d+)(.*)$/);
    if (!m) return { pre: String(s), n: 0, dec: 0, suf: "", sep: false };
    const raw = m[2];
    return { pre: m[1], n: parseFloat(raw.replace(/,/g, "")), dec: (raw.split(".")[1] || "").length, suf: m[3], sep: raw.includes(",") || Math.abs(parseFloat(raw.replace(/,/g, ""))) >= 10000 };
  }
  function fmt(p, v) {
    let s = Math.abs(v).toFixed(p.dec);
    if (p.sep) { const [i, d] = s.split("."); s = i.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (d ? "." + d : ""); }
    return p.pre + (v < 0 ? "-" : "") + s + p.suf;
  }
  // Count a text element from `from` to `to` (strings like "₪0", "₪12,400", "96%").
  function count(tl, el, from, to, at, dur, ease) {
    const a = parseNum(from), b = parseNum(to), o = { v: a.n };
    el.textContent = fmt(b, a.n);
    tl.fromTo(o, { v: a.n }, { v: b.n, duration: dur, ease: ease || "power3.out", immediateRender: true,
      onUpdate: () => { el.textContent = fmt(b, o.v); } }, at);
  }

  // Shrink an element's font until its text is no wider than maxW (measured once, at build time, on the text's own
  // width: a block element is measured as max-content, not as the width of its box).
  function fit(el, maxW, minPx) {
    const keep = el.style.width;
    el.style.width = "max-content";
    let fs = parseFloat(getComputedStyle(el).fontSize);
    while (el.offsetWidth > maxW && fs > (minPx || 20)) { fs -= 2; el.style.fontSize = fs + "px"; }
    el.style.width = keep;
    return fs;
  }
  // The real ink box of a line of text at a font (canvas metrics), relative to the top of a line-height:1 box.
  function ink(text, font, px) {
    const c = ink.c || (ink.c = document.createElement("canvas").getContext("2d"));
    c.font = font; c.textBaseline = "alphabetic";
    const m = c.measureText(text), fm = c.measureText("M");
    // a line-height:1 box puts the baseline at (ascent + (px - ascent - descent) / 2) from its top
    const asc = m.fontBoundingBoxAscent || px * 0.8, dsc = m.fontBoundingBoxDescent || px * 0.2;
    const base = asc + (px - asc - dsc) / 2;
    return { top: base - m.actualBoundingBoxAscent, bottom: base + m.actualBoundingBoxDescent, width: m.actualBoundingBoxLeft + m.actualBoundingBoxRight };
  }
  // Seeded random (same picture every render).
  function rng(seed) { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
  // Split "a|b|c" into a trimmed list.
  function list(s) { return String(s || "").split("|").map((x) => x.trim()).filter(Boolean); }
  function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }

  return { SAFE, CX, ink, room, spring, SPR, go, arrive, leave, place, zones, centreX, follow, parseNum, fmt, count, fit, rng, list, esc };
})();
