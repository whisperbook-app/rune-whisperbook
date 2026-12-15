#!/usr/bin/env python3
"""Generate an ambience bed from a cue file's prompt with Stable Audio 3 Small SFX (MLX).

    .venvs/mlxaudio/bin/python gen_ambience.py ambience/door.cues.json --seeds 1 2 3

Model mlx-community/stable-audio-3-small-sfx at revision ca6c3871 (Stability AI
Community Licence: non-commercial use allowed; outputs belong to the user). Writes
out/ambience/beds/<passage>-seed<N>.wav (44.1 kHz) and a JSON line per bed.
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
MODEL = "mlx-community/stable-audio-3-small-sfx"
MODEL_REV = "ca6c38718d27cd2b446a4661c8851f1f3d0a3870"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cues", type=Path)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1])
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--cfg", type=float, default=1.0)
    ap.add_argument("--layer", help="generate the cue file's layer with this id instead of its bed")
    args = ap.parse_args()

    import numpy as np
    import soundfile as sf
    from huggingface_hub import snapshot_download
    from mlx_audio.music.utils import load_model

    cues = json.loads(args.cues.read_text())
    bed = cues["bed"]
    name = cues["passage"]
    if args.layer:
        bed = next(layer for layer in cues["layers"] if layer["id"] == args.layer)
        name = f"{cues['passage']}-{args.layer}"
    out = HERE / "out" / "ambience" / "beds"
    out.mkdir(parents=True, exist_ok=True)
    model = load_model(snapshot_download(MODEL, revision=MODEL_REV))
    seconds = min(float(bed["seconds"]), float(model.max_duration))
    for seed in args.seeds:
        t0 = time.perf_counter()
        r = next(
            model.generate(
                bed["prompt"],
                duration=seconds,
                steps=args.steps,
                seed=seed,
                cfg_scale=args.cfg,
                negative_prompt=bed.get("negative_prompt") if args.cfg != 1.0 else None,
            )
        )
        x = np.asarray(r.audio, dtype=np.float32)
        x = x.T if x.ndim == 2 and x.shape[0] in (1, 2) else x
        path = out / f"{name}-seed{seed}.wav"
        sf.write(str(path), x, r.sample_rate, subtype="FLOAT")
        print(json.dumps({
            "file": str(path.relative_to(HERE)), "seed": seed, "steps": args.steps, "cfg": args.cfg,
            "seconds": round(len(x) / r.sample_rate, 2), "wall_s": round(time.perf_counter() - t0, 1),
            "peak_gb": round(r.peak_memory_usage, 1), "model": f"{MODEL}@{MODEL_REV[:8]}",
        }), flush=True)


if __name__ == "__main__":
    main()
