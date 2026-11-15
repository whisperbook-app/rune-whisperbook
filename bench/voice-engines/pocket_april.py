#!/usr/bin/env python3
"""Synthesize sentences with the April 2026 Pocket TTS ONNX export (its own runner).

Runs in the separate environment .venv-pocket, because the runner uses the
onnxruntime Python package, which must not share a process with sherpa-onnx.
Writes one WAV per sentence plus meta.json; score_wavs.py then transcribes them.

    .venv-pocket/bin/python pocket_april.py --language french_24l \
        --voice .cache/build/fr10.wav --sentences sentences.json --out samples/pocket-april/fr
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER_DIR = HERE / ".cache" / "dl" / "pocket-april"


def load_runner():
    # Load the one reviewed file by path, without putting its folder on the import path.
    spec = importlib.util.spec_from_file_location("pocket_tts_onnx", RUNNER_DIR / "pocket_tts_onnx.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.PocketTTSOnnx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--language", default="french_24l")
    ap.add_argument("--voice", type=Path, required=True, help="reference clip (wav)")
    ap.add_argument("--sentences", type=Path, required=True, help="JSON list of strings, or of objects with a 'text' field")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--lsd-steps", type=int, default=1)
    ap.add_argument("--temperature", type=float, default=0.7)
    a = ap.parse_args()

    import soundfile as sf

    items = json.loads(a.sentences.read_text())
    texts = [x["text"] if isinstance(x, dict) else x for x in items]
    t0 = time.perf_counter()
    tts = load_runner()(models_dir=str(RUNNER_DIR / "onnx"), language=a.language, precision="int8",
                        device="cpu", temperature=a.temperature, lsd_steps=a.lsd_steps)
    load_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    tts.generate("Bonjour." if a.language.startswith("french") else "Hello.", str(a.voice))
    warm_s = time.perf_counter() - t0

    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, text in enumerate(texts, 1):
        t0 = time.perf_counter()
        audio = tts.generate(text, str(a.voice))
        wall = time.perf_counter() - t0
        dur = len(audio) / tts.sample_rate
        sf.write(str(a.out / f"{i:03d}.wav"), audio, tts.sample_rate, subtype="PCM_16")
        rows.append({"i": i, "text": text, "wall_s": round(wall, 3), "audio_s": round(dur, 3)})
        if i % 20 == 0:
            print(f"{i}/{len(texts)}", flush=True)
    total_w = sum(r["wall_s"] for r in rows)
    total_a = sum(r["audio_s"] for r in rows)
    meta = {"engine": f"pocket-april-{a.language}", "sample_rate": tts.sample_rate, "load_s": round(load_s, 2),
            "warmup_s": round(warm_s, 2), "rtf": round(total_w / total_a, 4) if total_a else None,
            "lsd_steps": a.lsd_steps, "temperature": a.temperature, "voice": a.voice.name, "rows": rows}
    (a.out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print(f"done: speed {meta['rtf']} (generation time / audio time), load {meta['load_s']} s, {total_a / 60:.1f} min of audio")


if __name__ == "__main__":
    main()
