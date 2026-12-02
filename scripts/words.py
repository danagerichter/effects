#!/usr/bin/env python3
"""When is each word said in the clip: local whisper.cpp (`whisper-cli`), Hebrew, free. render.py uses it for
--word ("on the word X"); you can run it by hand to see the times.

    python3 words.py <clip.mp4>            # prints: start end word, one per line
    python3 words.py <clip.mp4> <word>     # prints the start second of the first time <word> is said

Needs `whisper-cli` (brew install whisper-cpp) and a ggml model: $DANA_FX_WHISPER, or the first ggml/.bin model in
~/video-tools/models or the skill's models/ folder (see SKILL.md, setup). Results are cached next to the face data."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent


def model():
    if os.environ.get("DANA_FX_WHISPER") and Path(os.environ["DANA_FX_WHISPER"]).exists():
        return os.environ["DANA_FX_WHISPER"]
    for d in (Path.home() / "video-tools/models", SKILL / "models"):
        for m in sorted(d.glob("*.bin")) if d.exists() else []:
            if "ivrit" in m.name or "ggml" in m.name:
                return str(m)
    return None


def words(clip, cache=None):
    if cache and Path(cache).exists():
        return json.loads(Path(cache).read_text())
    cli, mdl = shutil.which("whisper-cli"), model()
    if not cli or not mdl:
        sys.exit("no transcriber here (whisper-cli and a model): give the seconds instead, e.g. --at 3 --dur 2")
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-vn", "-ac", "1", "-ar", "16000", str(wav)], check=True)
        subprocess.run([cli, "-m", mdl, "-l", "he", "-f", str(wav), "-np", "-ml", "1", "-sow", "-ojf", "-of", str(Path(td) / "w")],
                       check=True, capture_output=True)
        d = json.loads((Path(td) / "w.json").read_bytes().decode("utf-8", errors="replace"))
    out = []
    for seg in d["transcription"]:
        t = seg["text"].strip()
        if t and not t.startswith("["):
            out.append({"w": t, "s": seg["offsets"]["from"] / 1000, "e": seg["offsets"]["to"] / 1000})
    if cache:
        Path(cache).write_text(json.dumps(out, ensure_ascii=False))
    return out


def norm(s):
    return re.sub(r"[֑-ׇ\"'׳״.,!?\-־:;]", "", s).strip().lower()


def find(ws, word):
    """The start of the first match: the whole phrase in a row, or a word that contains it."""
    parts = [norm(p) for p in word.split() if norm(p)]
    for i in range(len(ws)):
        if all(i + k < len(ws) and parts[k] in norm(ws[i + k]["w"]) for k in range(len(parts))):
            return ws[i]["s"]
    return None


if __name__ == "__main__":
    ws = words(sys.argv[1])
    if len(sys.argv) > 2:
        t = find(ws, " ".join(sys.argv[2:]))
        print(t if t is not None else "not found")
    else:
        for w in ws:
            print(f"{w['s']:6.2f} {w['e']:6.2f} {w['w']}")
