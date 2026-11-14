#!/usr/bin/env python3
"""Run real model processors across the full public pipeline, without network access."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from neural_eval import NeuralPipeline, QWEN_PROFILE, QWEN_REF, provision
from pipeline import ROOT, run_book


def run(directory: Path, language: str, models: Path, runtime: Path,
        dependencies: list[Path], cast_model: Path | None) -> dict:
    pipeline = NeuralPipeline(directory)
    command = [str(pipeline.binary("voice")), "install-supertonic3", "--store", str(pipeline.store),
               "--models", str(models), "--runtime", str(runtime)]
    for dependency in dependencies:
        command.extend(["--dependency", str(dependency)])
    install = subprocess.run(command, check=True, text=True, capture_output=True, timeout=90)
    descriptor = json.loads(install.stdout)
    (directory / "voice-install.json").write_text(json.dumps(descriptor, indent=2) + "\n")
    profile = descriptor["profile"]
    pipeline.references(profile["model_assets"])
    library = pipeline.put("voice_library", {"voices": [
        {"voice_id": f"supertonic3-{language}-{preset}", "engine_id": "supertonic3",
         "preset_id": str(preset), "language": language, "license": descriptor["license"],
         "model_assets": profile["model_assets"]}
        for preset in [0, 5]]})
    cast_profile = None
    if cast_model is not None:
        provision(pipeline, cast_model, QWEN_REF)
        cast_profile = QWEN_PROFILE
    return run_book(directory, language, pipeline=pipeline, voice_profile=profile,
                    voice_library=library, cast_profile=cast_profile)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tts-models", type=Path, required=True)
    parser.add_argument("--tts-runtime", type=Path, required=True)
    parser.add_argument("--tts-dependency", type=Path, required=True, action="append")
    parser.add_argument("--cast-model", type=Path, help="Pinned local GGUF; otherwise explicit rule-based Cast")
    parser.add_argument("--language", choices=["en", "fr", "both"], default="both")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/neural-pipeline")
    args = parser.parse_args()
    for language in ["en", "fr"] if args.language == "both" else [args.language]:
        directory = args.output.resolve() / language
        if (directory / "report.json").exists():
            raise SystemExit("Choose a fresh output directory to retain the prior evidence")
        report = run(directory, language, args.tts_models.resolve(), args.tts_runtime.resolve(),
                     [p.resolve() for p in args.tts_dependency], args.cast_model.resolve() if args.cast_model else None)
        print(json.dumps({key: report[key] for key in ["language", "audio_profile", "chapters", "utterances", "sample_frames"]}), flush=True)
