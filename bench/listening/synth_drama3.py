#!/usr/bin/env python3
"""Engine adapter: Fish Audio Drama 3, 4-bit MLX community conversion, through mlx-audio.

    .venvs/mlxaudio/bin/python synth_drama3.py --takes takes.json --out DIR \
        --ref-audio voice.wav --ref-text-file voice.txt

Same contract as synth_supertonic.py. Model mlx-community/fish-audio-drama-3-4bit at
revision 2b0c8028998533972e77359cce56b8bf1c5d6d4a (Fish Audio Community License:
personal use; no hosted service for third parties; "Built with Fish Audio"). The
voice is cloned from a reference clip and its transcript. Sampling uses mlx-audio's
defaults (SGLang-Omni's), with a fixed seed per take. No inline delivery cues are
added: every engine gets the same plain text. Output is 44.1 kHz.
About 26 GB of peak memory: close other heavy apps first.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.setdefault("HF_HUB_CACHE", str(HERE.parent / "voice-engines/.cache/hf"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
MODEL = "mlx-community/fish-audio-drama-3-4bit"
MODEL_REV = "2b0c8028998533972e77359cce56b8bf1c5d6d4a"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--takes", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ref-audio", type=Path, required=True)
    ap.add_argument("--ref-text-file", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    import mlx.core as mx
    import numpy as np
    import soundfile as sf
    from huggingface_hub import snapshot_download
    from mlx_audio.tts.utils import load_model

    spec = json.loads(args.takes.read_text())
    ref_text = args.ref_text_file.read_text().strip()
    args.out.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    model = load_model(snapshot_download(MODEL, revision=MODEL_REV))
    load_s = time.perf_counter() - t0

    wall = audio_s = peak = 0.0
    for take in spec["takes"]:
        mx.random.seed(args.seed)
        t0 = time.perf_counter()
        pieces = []
        rate = None
        for r in model.generate(take["text"], ref_audio=str(args.ref_audio), ref_text=ref_text):
            pieces.append(np.asarray(r.audio, dtype=np.float32))
            rate = r.sample_rate
            peak = max(peak, r.peak_memory_usage)
        wall += time.perf_counter() - t0
        x = np.concatenate(pieces) if pieces else np.zeros(0, np.float32)
        audio_s += len(x) / rate
        sf.write(str(args.out / f"{take['id']}.wav"), x, rate, subtype="FLOAT")
        print(f"{take['id']}: {len(x) / rate:.1f}s audio", flush=True)

    (args.out / "engine.json").write_text(
        json.dumps(
            {
                "engine": f"fish-audio drama-3, mlx 4-bit @ {MODEL_REV[:8]}",
                "runtime": "mlx-audio 0.6.9, MLX GPU",
                "voice": f"cloned from {args.ref_audio.name}",
                "settings": {"sampling": "mlx-audio defaults", "seed": args.seed},
                "takes": len(spec["takes"]),
                "load_s": round(load_s, 1),
                "synth_wall_s": round(wall, 2),
                "audio_s": round(audio_s, 2),
                "peak_memory_gb": round(peak, 1),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
