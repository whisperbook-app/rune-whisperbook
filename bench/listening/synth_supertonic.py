#!/usr/bin/env python3
"""Engine adapter: Supertonic 3 through sherpa-onnx, with the app's settings.

Adapter contract (every engine follows it, so render.py can call any of them):

    <python> synth_<engine>.py --takes takes.json --out DIR

takes.json is {"language": "en", "takes": [{"id": "...", "text": "..."}, ...]}.
The adapter writes DIR/<id>.wav for every take (any sample rate, mono or stereo) and
DIR/engine.json describing the engine, voice, settings and timing.

Settings are Voice 1.4's supertonic3-v1 profile (whisperbook-voice src/lib.rs):
num_steps 5, speed 1.0, sherpa-onnx defaults for chunking and silence. Run with the
voice-engines benchmark venv, which has sherpa-onnx 2.0.1 (the version Voice pins):

    ../voice-engines/.venv/bin/python synth_supertonic.py --takes t.json --out DIR
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parent / "voice-engines/.cache/models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
VOICES = {f"F{i + 1}": i for i in range(5)} | {f"M{i + 1}": i + 5 for i in range(5)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--takes", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--voice", default="M1", choices=sorted(VOICES))
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args()

    import numpy as np
    import sherpa_onnx as so
    import soundfile as sf

    spec = json.loads(args.takes.read_text())
    d = PACK
    cfg = so.OfflineTtsConfig(
        model=so.OfflineTtsModelConfig(
            supertonic=so.OfflineTtsSupertonicModelConfig(
                duration_predictor=str(d / "duration_predictor.int8.onnx"),
                text_encoder=str(d / "text_encoder.int8.onnx"),
                vector_estimator=str(d / "vector_estimator.int8.onnx"),
                vocoder=str(d / "vocoder.int8.onnx"),
                tts_json=str(d / "tts.json"),
                unicode_indexer=str(d / "unicode_indexer.bin"),
                voice_style=str(d / "voice.bin"),
            ),
            num_threads=args.threads,
            provider="cpu",
        )
    )
    if not cfg.validate():
        raise SystemExit("invalid Supertonic configuration; is the pack under ../voice-engines/.cache/models?")
    tts = so.OfflineTts(cfg)
    g = so.GenerationConfig()
    g.sid = VOICES[args.voice]
    g.num_steps = 5
    g.speed = 1.0
    g.extra["lang"] = spec["language"]
    g.extra["seed"] = 42  # Voice passes {"lang", "seed": 42} (src/supertonic.rs)

    args.out.mkdir(parents=True, exist_ok=True)
    wall = audio_s = 0.0
    for take in spec["takes"]:
        t0 = time.perf_counter()
        audio = tts.generate(take["text"], g)
        wall += time.perf_counter() - t0
        x = np.asarray(audio.samples, dtype=np.float32)
        audio_s += len(x) / audio.sample_rate
        sf.write(str(args.out / f"{take['id']}.wav"), x, audio.sample_rate, subtype="FLOAT")
    (args.out / "engine.json").write_text(
        json.dumps(
            {
                "engine": "supertonic3 (sherpa-onnx int8 2026-05-11)",
                "runtime": "sherpa-onnx 2.0.1, CPU",
                "voice": args.voice,
                "settings": {"num_steps": 5, "speed": 1.0, "seed": 42, "threads": args.threads, "lang": spec["language"]},
                "takes": len(spec["takes"]),
                "synth_wall_s": round(wall, 2),
                "audio_s": round(audio_s, 2),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
