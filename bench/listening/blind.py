#!/usr/bin/env python3
"""Make a blind listening session from rendered arms.

    ../voice-engines/.venv/bin/python blind.py today smoothed [more arms...]

For each passage, every arm's clip is brought to the same loudness (-18 LUFS integrated,
peaks under -1 dBFS), given a random letter, and written to
out/sessions/<stamp>/clips/<passage>-<letter>.wav. The page lists only letters.
The letter-to-arm key is written to key.json in the session folder: don't open it
before rating. unblind.py joins the key with the saved ratings.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
TARGET_LUFS = -18.0
CEILING = 10 ** (-1 / 20)


def integrated_lufs(path: Path) -> float:
    err = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stderr
    values = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    if not values:
        raise SystemExit(f"no loudness reading for {path}")
    return float(values[-1])


def main() -> None:
    args = sys.argv[1:]
    only = None
    if args[:1] == ["--passages"]:
        only, args = set(args[1].split(",")), args[2:]
    arms = args
    if len(arms) < 2:
        raise SystemExit("usage: blind.py [--passages ID,ID] ARM ARM [ARM...]")
    book = json.loads((HERE / "passages.json").read_text())
    if only:
        book["passages"] = [p for p in book["passages"] if p["id"] in only]
    rng = random.SystemRandom()
    stamp = time.strftime("%Y%m%d-%H%M")
    session = OUT / "sessions" / stamp
    clips = session / "clips"
    clips.mkdir(parents=True, exist_ok=True)

    key: dict = {"session": stamp, "arms": {}, "passages": {}}
    manifest: dict = {"session": stamp, "source": book["source"], "passages": []}
    for arm in arms:
        info = OUT / "arms" / arm / "arm.json"
        if not info.exists():
            raise SystemExit(f"arm {arm} is not rendered; run render.py --arm {arm}")
        key["arms"][arm] = json.loads(info.read_text())

    for passage in book["passages"]:
        pid = passage["id"]
        letters = [chr(ord("A") + i) for i in range(len(arms))]
        order = arms[:]
        rng.shuffle(order)
        key["passages"][pid] = {}
        entry = {
            "id": pid,
            "title": passage["title"],
            "elevenreader": passage["elevenreader"],
            "clips": [],
        }
        for letter, arm in zip(letters, order):
            src = OUT / "arms" / arm / f"{pid}.wav"
            gain_db = TARGET_LUFS - integrated_lufs(src)
            x, rate = sf.read(str(src), dtype="float32")
            y = x * 10 ** (gain_db / 20)
            peak = float(np.max(np.abs(y)))
            if peak > CEILING:
                y *= CEILING / peak
            name = f"{pid}-{letter}.wav"
            sf.write(str(clips / name), y, rate, subtype="PCM_16")
            key["passages"][pid][letter] = {"arm": arm, "gain_db": round(gain_db, 2), "peak_limited": peak > CEILING}
            entry["clips"].append({"letter": letter, "file": f"clips/{name}", "seconds": round(len(y) / rate, 1)})
        manifest["passages"].append(entry)

    (session / "key.json").write_text(json.dumps(key, indent=2))
    page = (HERE / "page.html").read_text().replace("/*MANIFEST*/null", json.dumps(manifest, ensure_ascii=False))
    (session / "index.html").write_text(page)
    print(session / "index.html")


if __name__ == "__main__":
    main()
