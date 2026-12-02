#!/usr/bin/env python3
"""Engine adapter: Kyutai TTS 1.6B (en/fr) on MLX, through moshi-mlx's own runner.

    .venvs/kyutai/bin/python synth_kyutai.py --takes takes.json --out DIR [--voice NAME]

Same contract as synth_supertonic.py. Model kyutai/tts-1.6b-en_fr at revision
f65439609986c392cb12df63938abcc550c3fb15 (CC-BY 4.0). The voice is a pre-computed
embedding from kyutai/tts-voices at revision 323332d33f997de8394f24a193e1a76df720e01a.
Runner defaults: temperature 0.6, CFG 2.0, 32 codebooks, bf16, fixed seed. Output
is 24 kHz. Weights are read from the benchmark's Hugging Face cache, offline.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / "voice-engines/.cache/hf"
MODEL = "kyutai/tts-1.6b-en_fr"
MODEL_REV = "f65439609986c392cb12df63938abcc550c3fb15"
VOICES = "kyutai/tts-voices"
VOICES_REV = "323332d33f997de8394f24a193e1a76df720e01a"
DEFAULT_VOICE = "expresso/ex04-ex01_narration_001_channel2_686s.wav"
# The same speaker (Expresso ex01) in other recorded styles, for a take's "style".
STYLE_VOICES = {
    "whisper": "expresso/ex01-ex02_whisper_001_channel1_579s.wav",
    "projected": "expresso/ex01-ex02_projected_001_channel1_46s.wav",
    "fast": "expresso/ex01-ex02_fast_001_channel1_104s.wav",
    "confused": "expresso/ex03-ex01_confused_001_channel2_816s.wav",
    "calm": "expresso/ex03-ex01_calm_001_channel2_1081s.wav",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--takes", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    args = ap.parse_args()

    spec = json.loads(args.takes.read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    requests = args.out / "requests.jsonl"
    requests.write_text(
        "".join(
            json.dumps({"turns": [t["text"]], "voices": [STYLE_VOICES.get(t.get("style"), args.voice)], "id": t["id"]}) + "\n"
            for t in spec["takes"]
        )
    )
    env = dict(os.environ, HF_HUB_CACHE=str(CACHE), HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    t0 = time.perf_counter()
    subprocess.run(
        [sys.executable, "-m", "moshi_mlx.run_tts", "--out-folder", str(args.out), "--only-wav",
         "--hf-repo", MODEL, "--voice-repo", VOICES, str(requests)],
        check=True,
        env=env,
    )
    wall = time.perf_counter() - t0

    import soundfile as sf

    audio_s = sum(sf.info(str(args.out / f"{t['id']}.wav")).duration for t in spec["takes"])
    (args.out / "engine.json").write_text(
        json.dumps(
            {
                "engine": f"kyutai tts-1.6b-en_fr @ {MODEL_REV[:8]}",
                "runtime": "moshi-mlx 0.3.0, MLX GPU, bf16",
                "voice": f"{VOICES}@{VOICES_REV[:8]}: {args.voice}",
                "styles": {t["id"]: STYLE_VOICES[t["style"]] for t in spec["takes"] if t.get("style") in STYLE_VOICES},
                "settings": {"temp": 0.6, "cfg_coef": 2.0, "n_q": 32, "seed": "runner default"},
                "takes": len(spec["takes"]),
                "synth_wall_s": round(wall, 2),
                "audio_s": round(audio_s, 2),
                "note": "wall time includes loading the model once",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
