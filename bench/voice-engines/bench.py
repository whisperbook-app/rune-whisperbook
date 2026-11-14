#!/usr/bin/env python3
"""Desktop voice-engine benchmark.

Synthesizes the sentences in texts.json one at a time with each engine through
the sherpa-onnx Python API and records load time, per-sentence latency, speed
against real time, time to the first audio callback and peak memory.

Each (engine, language, threads) combination runs in its own process so that
peak memory is attributable to it.

    .venv/bin/python bench.py --models .cache/models --out results/mac.json --samples samples/mac
"""
from __future__ import annotations

import argparse
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

POCKET = "sherpa-onnx-pocket-tts-int8-2026-01-26"
KOKORO = "kokoro-int8-multi-lang-v1_1"
KOKORO10 = "kokoro-int8-multi-lang-v1_0"
SUPERTONIC = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"

# engine -> languages it is run on, and the per-language voice
PLAN = {
    "pocket-steps5": {"en": "bria.wav", "fr": "sample_fr_hibiki_crepes.wav"},
    "pocket-steps2": {"en": "bria.wav", "fr": "sample_fr_hibiki_crepes.wav"},
    "kokoro-v1.1": {"en": 0},
    # v1.0 speaker ids: 3 = af_heart (English), 30 = ff_siwis (French)
    "kokoro-v1.0": {"en": 3, "fr": 30},
    "supertonic3-steps5": {"en": 0, "fr": 0},
}


def build(engine: str, models: Path, threads: int):
    import sherpa_onnx as so

    if engine.startswith("pocket"):
        d = models / POCKET
        model = so.OfflineTtsModelConfig(
            pocket=so.OfflineTtsPocketModelConfig(
                lm_flow=str(d / "lm_flow.int8.onnx"),
                lm_main=str(d / "lm_main.int8.onnx"),
                encoder=str(d / "encoder.onnx"),
                decoder=str(d / "decoder.int8.onnx"),
                text_conditioner=str(d / "text_conditioner.onnx"),
                vocab_json=str(d / "vocab.json"),
                token_scores_json=str(d / "token_scores.json"),
            ),
            num_threads=threads,
            provider="cpu",
        )
    elif engine.startswith("kokoro"):
        d = models / (KOKORO10 if engine == "kokoro-v1.0" else KOKORO)
        model = so.OfflineTtsModelConfig(
            kokoro=so.OfflineTtsKokoroModelConfig(
                model=str(d / "model.int8.onnx"),
                voices=str(d / "voices.bin"),
                tokens=str(d / "tokens.txt"),
                lexicon=f"{d / 'lexicon-us-en.txt'},{d / 'lexicon-zh.txt'}",
                data_dir=str(d / "espeak-ng-data"),
                dict_dir=str(d / "dict"),
            ),
            num_threads=threads,
            provider="cpu",
        )
    elif engine.startswith("supertonic"):
        d = models / SUPERTONIC
        model = so.OfflineTtsModelConfig(
            supertonic=so.OfflineTtsSupertonicModelConfig(
                duration_predictor=str(d / "duration_predictor.int8.onnx"),
                text_encoder=str(d / "text_encoder.int8.onnx"),
                vector_estimator=str(d / "vector_estimator.int8.onnx"),
                vocoder=str(d / "vocoder.int8.onnx"),
                tts_json=str(d / "tts.json"),
                unicode_indexer=str(d / "unicode_indexer.bin"),
                voice_style=str(d / "voice.bin"),
            ),
            num_threads=threads,
            provider="cpu",
        )
    else:
        raise SystemExit(f"unknown engine {engine}")
    cfg = so.OfflineTtsConfig(model=model)
    if not cfg.validate():
        raise SystemExit("invalid engine configuration")
    return so, so.OfflineTts(cfg)


def gen_config(so, engine: str, lang: str, voice, models: Path):
    import soundfile as sf

    g = so.GenerationConfig()
    if engine.startswith("pocket"):
        ref, sr = sf.read(str(models / POCKET / "test_wavs" / voice), dtype="float32")
        if ref.ndim > 1:
            ref = ref[:, 0]
        ref = ref[: sr * 10]  # first ten seconds of the reference clip
        g.reference_audio = ref
        g.reference_sample_rate = sr
        g.num_steps = 5 if engine.endswith("steps5") else 2
    elif engine.startswith("kokoro"):
        g.sid = int(voice)
    elif engine.startswith("supertonic"):
        g.sid = int(voice)
        g.num_steps = 5
        g.extra["lang"] = lang
    return g


def strip_marks(text: str) -> str:
    """What a text normaliser would do before synthesis: drop quotation marks and turn dashes."""
    for ch in '"“”«»':
        text = text.replace(ch, "")
    text = text.replace("— ", "").replace("—", ", ")
    return " ".join(text.split())


def one(engine: str, lang: str, threads: int, models: Path, texts: Path, samples: Path | None, normalize: bool = False):
    import numpy as np
    import soundfile as sf

    sentences = json.loads(texts.read_text())[lang]
    if normalize:
        sentences = [strip_marks(s) for s in sentences]
    voice = PLAN[engine][lang]

    t0 = time.perf_counter()
    so, tts = build(engine, models, threads)
    load_s = time.perf_counter() - t0

    g = gen_config(so, engine, lang, voice, models)

    # Warm-up: pays one-off costs (voice embedding, first-run allocation).
    t0 = time.perf_counter()
    tts.generate("Hello." if lang == "en" else "Bonjour.", g)
    warm_s = time.perf_counter() - t0

    rows = []
    for i, text in enumerate(sentences, 1):
        first = {"t": None}
        start = time.perf_counter()

        def cb(_samples, _progress, first=first, start=start):
            if first["t"] is None:
                first["t"] = time.perf_counter() - start
            return 1

        audio = tts.generate(text, g, callback=cb)
        wall = time.perf_counter() - start
        x = np.asarray(audio.samples, dtype=np.float32)
        dur = len(x) / audio.sample_rate if len(x) else 0.0
        peak = float(np.max(np.abs(x))) if len(x) else 0.0
        win = max(1, audio.sample_rate // 100)
        if len(x) >= win:
            frames = x[: len(x) // win * win].reshape(-1, win)
            silent = float(np.mean(np.sqrt(np.mean(frames**2, axis=1)) < 10 ** (-45 / 20)))
        else:
            silent = 1.0
        rows.append(
            {
                "i": i,
                "chars": len(text),
                "wall_s": round(wall, 4),
                "audio_s": round(dur, 4),
                "rtf": round(wall / dur, 4) if dur else None,
                "first_audio_s": round(first["t"], 4) if first["t"] is not None else None,
                "chars_per_audio_s": round(len(text) / dur, 2) if dur else None,
                "peak": round(peak, 3),
                "silent_share": round(silent, 3),
            }
        )
        if samples is not None and dur:
            out = samples / engine / lang
            out.mkdir(parents=True, exist_ok=True)
            sf.write(str(out / f"{i:02d}.wav"), x, audio.sample_rate, subtype="PCM_16")

    total_wall = sum(r["wall_s"] for r in rows)
    total_audio = sum(r["audio_s"] for r in rows)
    print(
        json.dumps(
            {
                "engine": engine,
                "lang": lang,
                "threads": threads,
                "voice": str(voice),
                "sample_rate": tts.sample_rate,
                "load_s": round(load_s, 3),
                "warmup_s": round(warm_s, 3),
                "total_wall_s": round(total_wall, 3),
                "total_audio_s": round(total_audio, 3),
                "rtf": round(total_wall / total_audio, 4) if total_audio else None,
                "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 1),
                "rows": rows,
            }
        )
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", type=Path, default=HERE / ".cache" / "models")
    ap.add_argument("--texts", type=Path, default=HERE / "texts.json")
    ap.add_argument("--out", type=Path, default=HERE / "results" / "mac.json")
    ap.add_argument("--samples", type=Path, default=HERE / "samples" / "mac")
    ap.add_argument("--threads", default="1,2,4")
    ap.add_argument("--one", nargs=3, metavar=("ENGINE", "LANG", "THREADS"))
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--normalize", action="store_true", help="strip quotation marks and turn dashes first")
    a = ap.parse_args()

    if a.one:
        engine, lang, threads = a.one[0], a.one[1], int(a.one[2])
        one(engine, lang, threads, a.models, a.texts, a.samples if a.save else None, a.normalize)
        return

    results = []
    for engine, langs in PLAN.items():
        for lang in langs:
            for threads in [int(t) for t in a.threads.split(",")]:
                cmd = [sys.executable, __file__, "--models", str(a.models), "--texts", str(a.texts),
                       "--samples", str(a.samples), "--one", engine, lang, str(threads)]
                if threads == 2:
                    cmd.append("--save")
                p = subprocess.run(cmd, capture_output=True, text=True)
                line = [l for l in p.stdout.splitlines() if l.startswith("{")]
                if p.returncode != 0 or not line:
                    results.append({"engine": engine, "lang": lang, "threads": threads,
                                    "error": (p.stderr or p.stdout)[-600:]})
                    print(f"FAILED {engine} {lang} t={threads}", file=sys.stderr)
                    continue
                r = json.loads(line[-1])
                results.append(r)
                print(f"{engine:20s} {lang} t={threads}  rtf={r['rtf']}  load={r['load_s']}s  "
                      f"rss={r['peak_rss_mb']}MB  audio={r['total_audio_s']}s", file=sys.stderr)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
