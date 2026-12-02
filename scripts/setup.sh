#!/bin/bash
# effects setup: run once. Everything is free and stays on this computer.
# Checks ffmpeg, Node.js and Python 3; makes a private Python folder (.venv) inside the skill with the face and
# person-cutout tools (mediapipe, opencv); downloads the two small free models from Google (about 20 MB).
# Optional, for "on the word X": whisper.cpp (brew install whisper-cpp) and a Hebrew ggml model in models/.
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
ok=1
for c in ffmpeg node python3; do
  if ! command -v $c >/dev/null 2>&1; then echo "missing: $c"; ok=0; fi
done
if [ $ok = 0 ]; then
  echo "Install the missing tools first. On a Mac with Homebrew: brew install ffmpeg node python"
  exit 1
fi
if [ -x "$HOME/video-tools/venv/bin/python" ] && [ -f "$HOME/video-tools/models/face_landmarker.task" ]; then
  echo "found an existing setup in ~/video-tools: nothing to install"; exit 0
fi
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install --quiet --upgrade pip
"$DIR/.venv/bin/pip" install --quiet mediapipe opencv-python numpy
mkdir -p "$DIR/models"
cd "$DIR/models"
[ -f face_landmarker.task ] || curl -sSLo face_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
[ -f selfie_multiclass_256x256.tflite ] || curl -sSLo selfie_multiclass_256x256.tflite \
  https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite
echo "effects is ready"
