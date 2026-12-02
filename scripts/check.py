"""Check a rendered effect against its source clip, frame by frame, without knowing anything about the effect:
whatever changed between the source and the result is the effect. Then:
  1. nothing of it lies on the face (the face box from face.json, every checked frame), and
  2. all of it is inside the Instagram safe zone x 60-960, y 250-1545 (so nothing is cut at an edge or hidden by the app).

    python check.py <result.mp4> <source.mp4> <face.json> <start> <length> [--sheet out.jpg]
Exit 0 = pass, 1 = fail. Runs in a Python with opencv + numpy."""
import json
import sys

import cv2
import numpy as np

SAFE = (60, 250, 960, 1545)


def frames(path, idx):
    """Frames by index, read in order: seeking by time is a frame off on clips whose first frame is not at 0."""
    cap, out, i, want = cv2.VideoCapture(path), {}, 0, set(idx)
    while len(out) < len(want):
        ok, fr = cap.read()
        if not ok:
            break
        if i in want:
            out[i] = fr
        i += 1
    return [out.get(k) for k in idx]


def main():
    res, src, facej, S, L = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
    track = json.load(open(facej))["frames"]
    fps = cv2.VideoCapture(src).get(cv2.CAP_PROP_FPS) or 30
    times = [S + L * k / 14 for k in range(1, 14)]
    idx = [int(round(t * fps)) for t in times]
    a, b = frames(res, idx), frames(src, idx)
    worst_face, worst_out, box = 0.0, 0, None
    rows = []
    for t, fa, fb in zip(times, a, b):
        if fa is None or fb is None:
            continue
        d = cv2.absdiff(cv2.GaussianBlur(fa, (5, 5), 0), cv2.GaussianBlur(fb, (5, 5), 0)).max(axis=2)
        m = (d > 38).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        # keep only real shapes: tiny specks are the cutout's own compression noise on fast fingers and hair edges
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        keep = np.zeros(n, np.uint8)
        keep[1:] = (st[1:, cv2.CC_STAT_AREA] >= 1500).astype(np.uint8)
        m = keep[lab]
        f = track[min(len(track) - 1, int(round(t * fps)))]
        on_face = 0.0
        if f.get("face"):
            x0, y0, x1, y1 = (int(f[k]) for k in ("x0", "y0", "x1", "y1"))
            on_face = float(m[y0:y1, x0:x1].mean()) if y1 > y0 and x1 > x0 else 0.0
        outside = int(m.sum() - m[SAFE[1]:SAFE[3], SAFE[0]:SAFE[2]].sum())
        ys, xs = np.nonzero(m)
        if len(xs):
            bb = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
            box = bb if box is None else (min(box[0], bb[0]), min(box[1], bb[1]), max(box[2], bb[2]), max(box[3], bb[3]))
        worst_face, worst_out = max(worst_face, on_face), max(worst_out, outside)
        rows.append((round(t, 2), round(on_face * 100, 2), outside))
    ok_face, ok_safe = worst_face <= 0.01, worst_out <= 600 or "--no-safe" in sys.argv  # --no-safe: the effect tints the whole frame on purpose
    print(f"check: on the face {worst_face * 100:.2f}% (max 1%) {'OK' if ok_face else 'FAIL'}; "
          f"outside the safe zone {worst_out}px (max 600) {'OK' if ok_safe else 'FAIL'}; "
          f"effect box x {box[0]}-{box[2]}, y {box[1]}-{box[3]}" if box else "check: the effect changed nothing on screen: FAIL")
    if not (ok_face and ok_safe) or box is None:
        for r in rows:
            print(f"  t={r[0]}s face {r[1]}% outside {r[2]}px")
        sys.exit(1)


main()
