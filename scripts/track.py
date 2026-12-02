"""Where is the person in the clip: the face per frame, the top of the head, and (on request) a cutout.
Runs in a Python that has mediapipe + opencv (Dana: ~/video-tools/venv). render.py calls it; you rarely run it by hand.

    python track.py face <clip.mp4> <out.json>      # face box + chin + head top, every frame
    python track.py cut  <clip.mp4> <out.webm>      # the person cut out of the room (VP9 with alpha), for "behind me"

Models (free, local): face_landmarker.task and selfie_multiclass_256x256.tflite, looked up in
$DANA_FX_MODELS, then ~/video-tools/models, then the skill's models/ folder."""
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

HERE = Path(__file__).resolve().parent


def model(name):
    for d in (os.environ.get("DANA_FX_MODELS"), Path.home() / "video-tools/models", HERE.parent / "models"):
        if d and (Path(d) / name).exists():
            return str(Path(d) / name)
    sys.exit(f"missing model {name}: put it in ~/video-tools/models or {HERE.parent / 'models'} (see SKILL.md, setup)")


def segmenter():
    return vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
        base_options=BaseOptions(model_asset_path=model("selfie_multiclass_256x256.tflite")), output_confidence_masks=True))


def person_mask(seg, frame, prev, smooth=0.6, feather=21):
    """0..1 person mask, feathered and smoothed over time so hair does not flicker."""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    bg = seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).confidence_masks[0].numpy_view()
    m = 1.0 - cv2.resize(bg, (frame.shape[1], frame.shape[0]), interpolation=cv2.INTER_LINEAR)
    m = cv2.GaussianBlur(m, (feather, feather), 0)
    return m if prev is None else smooth * prev + (1 - smooth) * m


def face(src, out):
    lm = vision.FaceLandmarker.create_from_options(
        vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=model("face_landmarker.task"))))
    seg = segmenter()
    cap = cv2.VideoCapture(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    rows, i, prev = [], 0, None
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        t = round(i / fps, 4)
        r = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)))
        row = {"t": t, "face": bool(r.face_landmarks)}
        if r.face_landmarks:
            p = r.face_landmarks[0]
            xs = [q.x * w for q in p]
            ys = [q.y * h for q in p]
            row.update(x0=min(xs), x1=max(xs), y0=min(ys), y1=max(ys),
                       cx=(p[234].x + p[454].x) / 2 * w, cy=(p[10].y + p[152].y) / 2 * h,
                       brow=p[10].y * h, chin=p[152].y * h)
        if i % 3 == 0:  # the top of the hair, from the person mask (every 3rd frame is plenty)
            prev = person_mask(seg, fr, prev, smooth=0.0)
            if row["face"]:
                a, b = int(max(0, row["x0"])), int(min(w, row["x1"]))
                col = (prev[:, a:b] > 0.5).any(axis=1)
                top = int(np.argmax(col)) if col.any() else int(row["y0"])
                row["head"] = float(min(top, row["y0"]))
        rows.append(row)
        i += 1
    json.dump({"w": w, "h": h, "fps": fps, "frames": rows}, open(out, "w"))
    print(f"{len(rows)} frames, face in {sum(r['face'] for r in rows)}")


def cut(src, out):
    """Same idea as pipeline/matte.py: the colour comes from the source itself (ffmpeg alphamerge), only the mask from here.
    Both streams start at 0 so frame i gets mask i; render.py then starts the cutout at the clip's own first-frame time."""
    seg = segmenter()
    cap = cv2.VideoCapture(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-i", src, "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", f"{fps}", "-i", "-",
         "-filter_complex", "[0:v]setpts=PTS-STARTPTS,format=yuv420p[v];[1:v]setpts=PTS-STARTPTS,format=gray[a];[v][a]alphamerge,format=yuva420p[o]",
         "-map", "[o]", "-shortest", "-an", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "20",
         "-row-mt", "1", "-deadline", "good", "-cpu-used", "4", "-auto-alt-ref", "0", "-g", str(round(fps)),
         "-metadata:s:v:0", "alpha_mode=1", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out],
        stdin=subprocess.PIPE)
    prev, last, n = None, None, 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        small = cv2.cvtColor(cv2.resize(fr, (96, 170)), cv2.COLOR_BGR2GRAY).astype(np.float32)
        if last is not None and float(np.mean(np.abs(small - last))) > 14.0:  # a hard cut: start the mask fresh
            prev = None
        last = small
        prev = person_mask(seg, fr, prev)
        a = (np.clip((prev - 0.15) / 0.7, 0, 1) * 255).astype(np.uint8)
        enc.stdin.write(np.ascontiguousarray(a).tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    print(f"{n} frames -> {out}")


if __name__ == "__main__":
    {"face": face, "cut": cut}[sys.argv[1]](sys.argv[2], sys.argv[3])
