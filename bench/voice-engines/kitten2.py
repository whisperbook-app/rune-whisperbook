#!/usr/bin/env python3
"""Synthesize sentences with Kitten TTS 2 (the 1.7B model or the small Mini) through the kittenml package.

Runs in the separate environment .venv-kitten (kittenml 0.9.8, PyTorch, MLX, ONNX Runtime), with the
Hugging Face files pinned and cached under .cache/hf and network access to the Hub switched off.
Writes one WAV per sentence plus meta.json; score_wavs.py then transcribes and scores them.

    .venv-kitten/bin/python kitten2.py --model mini --lang fr --voice Camille \
        --sentences .cache/build/kitten-fr-300.json --out samples/kitten2/mini-fr
    .venv-kitten/bin/python kitten2.py --model big --backend mlx --lang en --voice Bruno \
        --sentences .cache/build/kitten-en-300.json --out samples/kitten2/big-en
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache" / "hf"
REPOS = {  # pinned revisions, downloaded once with an explicit go-ahead
    "mini": ("KittenML/kitten-tts-2-mini", "8e89ae2a718ee4bb893c67d67657e520e6112faf"),
    "big": ("KittenML/kitten-tts-2", "c93cb7c271baa51d9ae8204d5277988906f235a2"),
}
S3_REVISION = "749d1c1a46eb10492095d68fbcf55691ccf137cd"  # ResembleAI/chatterbox-turbo, s3gen_meanflow.safetensors


def snapshot(model: str) -> Path:
    repo, rev = REPOS[model]
    return CACHE / f"models--{repo.replace('/', '--')}" / "snapshots" / rev


def load(a):
    from kittenml import KittenTTS

    if a.model == "mini":
        # The KittenTTS factory does not pass `threads` on; the Mini's own class takes it.
        from kittenml.kittentts2_tiny import KittenTTS2Tiny
        backend = None if a.backend == "default" else a.backend
        m = KittenTTS2Tiny(str(snapshot("mini")), backend=backend, threads=a.threads)
        if a.weights:
            # kittenml 0.9.8 always loads "model_file"; the config lists the other graphs under "model_files".
            for entry in m.config["languages"].values():
                entry["model_file"] = entry["model_files"][a.weights]
        return m
    backend = None if a.backend == "default" else a.backend
    kw = {"backend": backend, "cache_dir": str(CACHE)}
    if a.device:
        kw["device"] = a.device
    if a.decoder:
        kw["decoder"] = a.decoder
    return KittenTTS(str(snapshot("big")), **kw)


def say(m, a, text: str, seed: int):
    if a.model == "mini":
        return m.generate(text, voice=a.voice, language=a.lang, speed=a.speed)
    return m.generate(text, voice=a.voice, normalize=(a.lang == "en"), preset=a.preset,
                      advanced={"seed": seed})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(REPOS), required=True)
    ap.add_argument("--lang", required=True)
    ap.add_argument("--voice", required=True)
    ap.add_argument("--sentences", type=Path, required=True, help="JSON list of strings, or of objects with 'text'")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--first", type=int, default=0, help="only the first N sentences (0: all)")
    ap.add_argument("--backend", default="default", help="mini: default (ONNX int8) or torch; big: default (torch), mlx")
    ap.add_argument("--device", default=None, help="big: torch device for decoding (cpu, mps)")
    ap.add_argument("--decoder", default=None, help="big: default or student_w4")
    ap.add_argument("--weights", default=None, help="mini: int8 (default) or int4")
    ap.add_argument("--preset", default="stable")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--threads", type=int, default=None)
    a = ap.parse_args()

    os.environ["HF_HUB_OFFLINE"] = "1"  # every file is already in .cache/hf; never fetch silently
    if a.threads:
        import torch
        torch.set_num_threads(a.threads)
    import soundfile as sf

    items = json.loads(a.sentences.read_text())
    texts = [x["text"] if isinstance(x, dict) else x for x in items]
    if a.first:
        texts = texts[:a.first]
    t0 = time.perf_counter()
    m = load(a)
    load_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    say(m, a, "Bonjour à tous." if a.lang == "fr" else "Hello there.", 0)
    warm_s = time.perf_counter() - t0

    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, text in enumerate(texts, 1):
        t0 = time.perf_counter()
        audio = say(m, a, text, 1000 + i)
        wall = time.perf_counter() - t0
        dur = len(audio) / m.sample_rate
        sf.write(str(a.out / f"{i:03d}.wav"), audio, m.sample_rate, subtype="PCM_16")
        rows.append({"i": i, "text": text, "wall_s": round(wall, 3), "audio_s": round(dur, 3)})
        if i % 25 == 0:
            done_w, done_a = sum(r["wall_s"] for r in rows), sum(r["audio_s"] for r in rows)
            print(f"{i}/{len(texts)}  speed so far {done_w / done_a:.3f}", flush=True)
    total_w = sum(r["wall_s"] for r in rows)
    total_a = sum(r["audio_s"] for r in rows)
    repo, rev = REPOS[a.model]
    meta = {"engine": f"kitten2-{a.model}-{a.backend}" + (f"-{a.decoder}" if a.decoder else "")
                      + (f"-{a.weights}" if a.weights else ""),
            "repo": repo, "revision": rev, "s3_revision": S3_REVISION if a.model == "big" else None,
            "sample_rate": m.sample_rate, "load_s": round(load_s, 2), "warmup_s": round(warm_s, 2),
            "rtf": round(total_w / total_a, 4) if total_a else None, "voice": a.voice, "lang": a.lang,
            "preset": a.preset if a.model == "big" else None, "threads": a.threads, "device": a.device,
            "rows": rows}
    (a.out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print(f"done: speed {meta['rtf']} (generation time / audio time), load {meta['load_s']} s, "
          f"{total_a / 60:.1f} min of audio")


if __name__ == "__main__":
    main()
