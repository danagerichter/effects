#!/usr/bin/env python3
"""effects: one command from a vertical talking-head clip to the same clip with an effect on it.

    python3 render.py <clip.mp4> <effect> [--text "..."] [--to ...] [--at 0.2] [--dur 3] [--out out.mp4]
    python3 render.py --list                       # the effects and their options
    python3 render.py <clip.mp4> price --text "בניית אתר" --from "₪4,000" --to "₪0"

Any --name value is passed to the effect as an option (see --list). Common ones:
    --at S       when the effect starts, seconds into the clip (default 0.15)
    --until E    when it ends (or --dur L: how long it stays; default: to the end of the clip)
    --on X       start it on the word X (finds when X is said; needs local whisper, see SKILL.md)
    --out PATH   the result (default: next to the clip, <clip>-<effect>.mp4; never overwrites, adds -2, -3)
    --quality    draft | looks (default) | delivery
    --still T    also save a PNG of the result at T seconds into the effect (for a quick look)
    --no-check   skip the face / safe-zone check

Steps: face track (where the head is, every frame) -> person cutout if the effect sits behind the person ->
a HyperFrames project from the effect template -> render (local, free) -> check (nothing on the face, all inside
the Instagram safe zone x 60-960, y 250-1545). Caches go to ~/.cache/dana-effects."""
import hashlib
import html
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
FXDIR = SKILL / "fx"
CACHE = Path(os.environ.get("DANA_FX_CACHE", Path.home() / ".cache/dana-effects"))
W, H = 1080, 1920
GSAP = "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"


def venv_python():
    for p in (os.environ.get("DANA_FX_PYTHON"), Path.home() / "video-tools/venv/bin/python", SKILL / ".venv/bin/python"):
        if p and Path(p).exists():
            return str(p)
    return sys.executable


def hf_bin():
    found = shutil.which("hyperframes")
    if found:
        return [found]
    import glob
    c = sorted(glob.glob(os.path.expanduser("~/.npm/_npx/*/node_modules/.bin/hyperframes")), key=os.path.getmtime)
    return [c[-1]] if c else ["npx", "--yes", "hyperframes"]


def run(cmd, quiet=False):
    r = subprocess.run(cmd, capture_output=quiet, text=True)
    if r.returncode:
        if quiet:
            sys.stderr.write((r.stdout or "")[-3000:] + (r.stderr or "")[-3000:])
        sys.exit(f"failed: {' '.join(map(str, cmd))[:300]}")
    return r


# ---------- effects ----------
def find_fx(name):
    """An effect by its English name (the file), its Hebrew name, or one of its aliases."""
    f = FXDIR / f"{name}.html"
    if f.exists():
        return f
    key = name.strip().replace("־", " ").replace("-", " ")
    for p in FXDIR.glob("*.html"):
        m = re.search(r"<!--fx\s*(\{.*?\})\s*-->", p.read_text(), re.S)
        meta = json.loads(m.group(1)) if m else {}
        names = [meta.get("name", "")] + meta.get("aliases", [])
        if any(key == n.strip().replace("־", " ").replace("-", " ") for n in names if n):
            return p
    sys.exit(f"no effect '{name}'. Run --list.")


def load_fx(fid):
    f = find_fx(fid)
    src = f.read_text()
    meta = json.loads(re.search(r"<!--fx\s*(\{.*?\})\s*-->", src, re.S).group(1))
    part = lambda tag, attr="": (re.search(rf"<{tag}{attr}>(.*?)</{tag}>", src, re.S) or [None, ""])[1]
    meta.update(style=part("style"), back=part("template", ' id="back"'), front=part("template", ' id="front"'),
                script=part("script"))
    return meta


def all_fx():
    return [load_fx(p.stem) for p in sorted(FXDIR.glob("*.html"))]


def print_list():
    for m in sorted(all_fx(), key=lambda m: m.get("order", 99)):
        opts = ", ".join(f"--{k} ({v.get('help', '')}; {v['default']!r})" for k, v in m["params"].items())
        print(f"{m['id']:14} {m['name']}: {m['what']}\n               {opts}\n")


# ---------- probing and tracking ----------
def probe(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate,start_time",
             "-show_entries", "format=duration", "-of", "json", str(path)], quiet=True)
    j = json.loads(r.stdout)
    s = j["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    a = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)], quiet=True)
    st = float(s.get("start_time") or 0)
    return int(s["width"]), int(s["height"]), float(num) / float(den), float(j["format"]["duration"]), bool(a.stdout.strip()), st


def key_of(path):
    st = Path(path).stat()
    return hashlib.sha1(f"{Path(path).resolve()}|{st.st_size}|{st.st_mtime}".encode()).hexdigest()[:12]


def face_track(clip, cdir):
    out = cdir / "face.json"
    if not out.exists():
        print("· measuring the face, every frame")
        run([venv_python(), str(SKILL / "scripts/track.py"), "face", str(clip), str(out)], quiet=True)
    return json.loads(out.read_text())


def cutout(clip, cdir):
    out = cdir / "cut.webm"
    if not out.exists():
        print("· cutting the person out of the room (for 'behind me')")
        run([venv_python(), str(SKILL / "scripts/track.py"), "cut", str(clip), str(out)], quiet=True)
    return out


def face_agg(track, S, L):
    """The face over the effect's window, in pixels: the extremes things must clear, plus a smoothed head path."""
    fr = [r for r in track["frames"] if r["face"] and S - 0.05 <= r["t"] <= S + L + 0.05]
    if not fr:
        sys.exit("no face found in the effect's window: the effects are placed around a face")
    heads = [r["head"] for r in fr if "head" in r] or [r["y0"] for r in fr]
    med = lambda k: statistics.median(r[k] for r in fr)
    agg = dict(cx=med("cx"), cy=med("cy"), brow=med("brow"), headTop=min(heads), chinMax=max(r["chin"] for r in fr),
               faceX0=min(r["x0"] for r in fr), faceX1=max(r["x1"] for r in fr), faceY0=min(r["y0"] for r in fr),
               faceW=med("x1") - med("x0"))
    # smoothed head path, ~15 per second, time relative to the effect's start
    k = 5
    tr = []
    for i, r in enumerate(fr):
        win = fr[max(0, i - k): i + k + 1]
        if i % 2 == 0 or i == len(fr) - 1:
            tr.append({"t": round(max(0.0, r["t"] - S), 3), "cx": round(sum(w["cx"] for w in win) / len(win), 1),
                       "cy": round(sum(w["cy"] for w in win) / len(win), 1)})
    return {"agg": {k2: round(v, 1) for k2, v in agg.items()}, "track": tr}


# ---------- the HyperFrames project ----------
def build_project(clip, meta, P, F, S, L, D, cut, pdir, has_audio=True, vstart=0.0):
    if pdir.exists():
        shutil.rmtree(pdir)
    (pdir / "assets").mkdir(parents=True)
    if vstart > 0.001:
        # the first frame sits after 0 (0.033 on some exports): a copy that starts at 0, so the clip and the cutout
        # change frame at the same instants (else a fast hand shows twice on some frames, clipG 02.12). Sound copied as is.
        run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-map", "0:v:0", "-map", "0:a?", "-vf", "setpts=PTS-STARTPTS",
             "-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "copy",
             str(pdir / "assets/clip.mp4")], quiet=True)
    elif os.stat(clip).st_dev == os.stat(pdir).st_dev:
        os.link(clip, pdir / "assets/clip.mp4")
    else:
        shutil.copy(clip, pdir / "assets/clip.mp4")
    shutil.copy(SKILL / "assets/fonts/Heebo.ttf", pdir / "assets/Heebo.ttf")
    shutil.copy(SKILL / "assets/av-default.svg", pdir / "assets/av-default.svg")  # the grey avatar for made-up commenters
    if cut:
        shutil.copy(cut, pdir / "assets/cut.webm")
    # options that are files or folders (a logo, a folder of covers): copied into the project, the option becomes the path
    for k, kind in meta.get("files", {}).items():
        v = str(P.get(k) or "")
        if not v:
            continue  # optional and not given
        if kind == "files":
            src = None
        else:
            src = Path(v).expanduser()
        if src is not None and not src.exists():
            src = SKILL / "assets" / v
        if src is not None and not src.exists():
            sys.exit(f"--{k}: '{v}' not found")
        if kind == "files":
            # a list of files with |, each one copied
            names = []
            for i, one in enumerate(x.strip() for x in v.split("|") if x.strip()):
                src = Path(one).expanduser()
                src = src if src.exists() else SKILL / "assets" / one
                if not src.exists():
                    sys.exit(f"--{k}: '{one}' not found")
                shutil.copy(src, pdir / f"assets/fx-{k}-{i}{src.suffix.lower()}")
                names.append(f"assets/fx-{k}-{i}{src.suffix.lower()}")
            P[k] = "|".join(names)
            continue
        if kind == "folder":
            imgs = sorted(x for x in src.iterdir() if x.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
            if not imgs:
                sys.exit(f"--{k}: no images in {src}")
            (pdir / f"assets/fx-{k}").mkdir()
            names = []
            for i, x in enumerate(imgs):
                shutil.copy(x, pdir / f"assets/fx-{k}/{i:02d}{x.suffix.lower()}")
                names.append(f"assets/fx-{k}/{i:02d}{x.suffix.lower()}")
            P[k] = "|".join(names)
        else:
            shutil.copy(src, pdir / f"assets/fx-{k}{src.suffix.lower()}")
            P[k] = f"assets/fx-{k}{src.suffix.lower()}"

    def fill(markup):
        return re.sub(r"\{\{(\w+)\}\}", lambda m: html.escape(str(P.get(m.group(1), ""))), markup)

    core_css = (SKILL / "core/fx.css").read_text()
    core_js = (SKILL / "core/fx.js").read_text()
    t = lambda x: f"{x:.3f}"
    vid = f'position:absolute;left:0;top:0;width:{W}px;height:{H}px;object-fit:cover;'
    back = (f'<div id="fx-back" class="clip fx-layer" data-start="{t(S)}" data-duration="{t(L)}" data-track-index="1" '
            f'data-track-kind="graphics" data-layout-allow-overlap>{fill(meta["back"])}</div>') if meta["back"].strip() else ""
    # HyperFrames shows the clip's first frame at 0 even when its start_time is 0.033; the cutout's frames start at
    # 0 too (track.py), so both start together and fast hands never show twice (measured on clipG, 02.12)
    cutv = (f'<video id="cut" class="clip" src="assets/cut.webm" data-start="0" data-duration="{t(D)}" data-track-index="2" '
            f'muted playsinline data-layout-allow-occlusion style="{vid}z-index:3"></video>') if cut else ""
    front = (f'<div id="fx-front" class="clip fx-layer" data-start="{t(S)}" data-duration="{t(L)}" data-track-index="3" '
             f'data-track-kind="graphics" data-layout-allow-overlap style="z-index:4">{fill(meta["front"])}</div>') if meta["front"].strip() else ""
    aud = 'data-has-audio="true"' if has_audio else "muted"
    base = (f'<video id="base" class="clip" src="assets/clip.mp4" data-start="0" data-duration="{t(D)}" data-track-index="0" '
            f'playsinline {aud} style="{vid}z-index:0"></video>')
    if meta.get("frame"):
        # the effect moves the whole picture (into a card, onto a cube face): the clip sits in two wrappers it can animate
        twin = (f'<video id="base2" class="clip" src="assets/clip.mp4" data-start="0" data-duration="{t(D)}" data-track-index="4" '
                f'muted playsinline style="{vid}"></video>') if meta.get("twin") else ""  # a second, silent copy (a cube side)
        base = (f'<div id="vwrap" style="position:absolute;inset:0;z-index:3;overflow:hidden"><div id="vmove" '
                f'style="position:absolute;inset:0;transform-origin:0 0">{base}{twin}</div></div>')
    doc = f"""<!doctype html>
<!-- effects: {meta['id']} ({meta['name']}). Made by .claude/skills/effects/scripts/render.py -->
<html dir="rtl" lang="he">
<head>
<meta charset="utf-8">
<script src="{GSAP}"></script>
<style>
{core_css}
{meta['style']}
</style>
</head>
<body style="margin:0;background:#000">
<div id="root" data-composition-id="main" data-start="0" data-duration="{t(D)}" data-width="{W}" data-height="{H}"
     style="position:relative;width:{W}px;height:{H}px;overflow:hidden;background:#000">
  {base}
  {back}
  {cutv}
  {front}
</div>
<script>
{core_js}
window.FX = {{}};
</script>
<script>
{meta['script']}
</script>
<script>
const P = {json.dumps(P, ensure_ascii=False)};
const F = {json.dumps(F)};
// build only once the font is in, so every measurement is of the real letters; register at the end of the callback
document.fonts.load("800 60px Heebo").then(() => {{
  const tl = gsap.timeline({{ paused: true }});
  const fxTl = gsap.timeline();
  FX.build(fxTl, P, F, FXA, {L:.3f});
  tl.add(fxTl, {S:.3f});
  tl.set({{}}, {{}}, {D:.3f});
  window.__timelines = window.__timelines || {{}};
  window.__timelines["main"] = tl;
}});
</script>
</body>
</html>
"""
    (pdir / "index.html").write_text(doc)
    return pdir


def free_path(p):
    p = Path(p)
    if not p.exists():
        return p
    i = 2
    while (q := p.with_name(f"{p.stem}-{i}{p.suffix}")).exists():
        i += 1
    return q


def parse_args(argv):
    pos, opts, i = [], {}, 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            k = a[2:].replace("-", "_")
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                opts[k] = argv[i + 1]
                i += 2
            else:
                opts[k] = True
                i += 1
        else:
            pos.append(a)
            i += 1
    return pos, opts


def main(argv):
    pos, o = parse_args(argv)
    if o.get("list") or len(pos) < 2:
        print(__doc__ if len(pos) < 2 and not o.get("list") else "")
        print_list()
        return
    clip, fid = Path(pos[0]).resolve(), pos[1]
    meta = load_fx(fid)
    fid = meta["id"]
    w, h, fps, D, has_audio, vstart = probe(clip)
    if (w, h) != (W, H):
        sys.exit(f"the clip is {w}x{h}; the effects are made for vertical 1080x1920 (re-export or scale it first)")
    word = o.pop("on", None)   # "on the word X" (not --word: that is an option of some effects)
    until = o.pop("until", None)
    if word:
        # "on the word X": the effect starts a beat before she says it (words.py, local whisper)
        sys.path.insert(0, str(SKILL / "scripts"))
        import words as wordsmod
        cdir0 = CACHE / key_of(clip)
        cdir0.mkdir(parents=True, exist_ok=True)
        t = wordsmod.find(wordsmod.words(clip, cdir0 / "words.json"), word)
        if t is None:
            sys.exit(f"the word '{word}' was not found in the clip: give the seconds instead (--at)")
        o.setdefault("at", max(0.0, t - 0.15))
    S = float(o.pop("at", 0.15))
    L = float(o.pop("dur", (float(until) - S) if until else D - S))
    L = min(L, D - S)
    if L < 1.2:
        sys.exit("the effect needs at least 1.2 seconds")
    quality = o.pop("quality", "looks")
    still = o.pop("still", None)
    check = not o.pop("no_check", False)
    out = o.pop("out", None)
    P = {k: v["default"] for k, v in meta["params"].items()}
    import datetime
    P["_today"] = datetime.date.today().isoformat()  # fixed into the file: the render never reads a clock
    for k, v in o.items():
        if k not in P or k.startswith("_"):
            sys.exit(f"'{fid}' has no option --{k}. Options: {', '.join('--' + x for x in P)}")
        P[k] = v

    cdir = CACHE / key_of(clip)
    cdir.mkdir(parents=True, exist_ok=True)
    track = face_track(clip, cdir)
    F = face_agg(track, S, L)
    cut = cutout(clip, cdir) if meta.get("behind") else None
    phash = hashlib.sha1(json.dumps([fid, P, S, L], ensure_ascii=False).encode()).hexdigest()[:8]
    pdir = build_project(clip, meta, P, F, S, L, D, cut, cdir / f"proj-{fid}-{phash}", has_audio, vstart)

    out = free_path(out or clip.with_name(f"{clip.stem}-{fid}.mp4"))
    print(f"· rendering {meta['name']} ({fid}), {S:.2f}-{S + L:.2f}s -> {out}")
    run(hf_bin() + ["render", str(pdir), "-o", str(out), "--quality", quality, "--quiet"], quiet=True)
    if still is not None:
        st = float(still) if still is not True else meta.get("still", 0.7) * L
        png = out.with_suffix(".png")
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{S + st:.3f}", "-i", str(out), "-frames:v", "1", str(png)], quiet=True)
        print(f"· still: {png}")
    if check and meta.get("frame"):
        print("· check skipped: this effect moves the whole picture (its layout is built inside the safe zone)")
    elif check:
        r = subprocess.run([venv_python(), str(SKILL / "scripts/check.py"), str(out), str(clip), str(cdir / "face.json"),
                            f"{S:.3f}", f"{L:.3f}"] + (["--no-safe"] if meta.get("fullframe") else []), text=True, capture_output=True)
        print(r.stdout.strip())
        if r.returncode:
            print("! the check failed: see above", file=sys.stderr)
            sys.exit(2)
    print(f"done: {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
