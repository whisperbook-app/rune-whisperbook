# Offline model integration — 2026-11-14

Supertonic neural narration is integrated. Qwen speaker inference is integrated as an **experimental opt-in**; its measured attribution quality does not justify making it the default. Seven independent product repositories share only contracts. Eight GPT-6.1 Sol agents handled research, implementations, contract review and independent audit.

## Models and boundaries

| Processor | Exact model/runtime | Model bytes | Scope |
| --- | --- | ---: | --- |
| Voice | Supertonic 3 INT8 export 2026-05-11; sherpa-onnx 2.0.1 C API and ONNX Runtime | 145,295,768 | EN/FR, ten presets, 44.1 kHz mono |
| Cast | Qwen3-4B-Instruct-2507 Q4_K_M; llama-cpp-2 0.1.161; profile `neural-qwen3-4b-instruct-q4-v2` | 2,497,280,736 | Candidate-name checking and speaker proposals |

[TTS research](research/2026-11-14-neural-tts.md) and [Cast research](research/2026-11-14-local-cast-model.md) provide primary sources, pinned revisions/checksums and alternatives. The speech export already had positive EN/FR phone evidence; the LLM has a working native GGUF route without requiring an unverified ONNX conversion. Licensing was recorded as provenance, not a selection blocker.

Android exposes verified downloads and local imports. Neural Voice defaults on; neural Cast defaults off unless explicitly enabled. Installing Cast does not enable it. Inference uses local native APIs without model downloads or hosted inference calls. When a companion is selected, Document can run remotely while enabled neural Cast and Voice stay local. The existing transfer client is not presented as supporting upload of a 2.5 GB model.

## Functional verification

The independent final run passed **100 Rust tests, 13 integration tests and 348 specification checks over 58 schemas**, plus formatting, strict Clippy, isolation and builds. Evidence: `artifacts/checks/report.json`. Tests cover pinning, ranges, corrections, settings mismatches, model-output validation, artifact corruption and native runtime tampering before installation.

`artifacts/neural-pipeline/` retains real public-CLI Document → neural Cast → Conductor → neural Voice → timing → export runs. Both authored EN/FR books contain two chapters and eleven utterances. Durable chunk PCM equals final WAV PCM. `artifacts/neural-final-authority/` retains adoption, source-anchored text correction, rejection of old audio, retained unaffected takes and real preset changes. Every Conductor command runs in a fresh process.

Android tests exercised actual EN/FR speech and the combined model pipeline on a 16 KB emulator with Wi-Fi and mobile data disabled. Separate checks cover local neural Cast despite an unusable companion, opt-in defaults, and resuming a pinned download from byte 4096 with HTTP 206. Model setup, missing/verified states, experimental disclosure and reader screenshots were visually inspected.

The physical phone completed a silent EN/FR v2 run without activity launch or playback; existing book/playlist/preparation files were restored. Instrumentation took 154.000 seconds, 156.493 including sampling. Sampled peak PSS was 2,914,050 KiB for import/LLM, 407,635 KiB for preparation/TTS and 182,334 KiB for the reader. This is one synthetic integration run, not sustained throughput or energy evidence. Its exact APK is pinned in `artifacts/neural-android/physical-silent-v2-apk.json`; it preceded the final wire-error/unsupported-citation robustness adjustment. The final APK is checked separately in [Android verification](https://github.com/whisperbook-app/whisperbook-android/blob/main/VERIFICATION.md) and the [release record](releases/neural-2026-11-14.json).

## Semantic quality

| Evaluation | Neural correct | Rules correct |
| --- | ---: | ---: |
| Qwen3-1.7B, ten authored targets | 3/10 | 4/10 |
| Qwen3-4B before name checking, same targets | 5/10 | 4/10 |
| Final Qwen3-4B v2, same targets | 5/10 | 4/10 |
| Separate contextual-name targets, final v2 | 2/2 | 2/2 |

The implementation agent's eight simpler development probes passed; the separate integration corpus still exposed incorrect pronoun/turn attribution and guesses on ambiguous passages. Name checking removed invalid candidate labels from these outputs without increasing the ten-target speaker score. The contextual-name cases preserve ordinary pronouns used explicitly as fictional names. These tiny diagnostics do not estimate novel-level accuracy.

Final exchanges passed schema, identity and source-range validation. Those checks cannot prove that evidence entails a speaker. Confidence remains null, results are reviewable proposals, and saved corrections override them. Unsupported entity citations exclude that candidate with a quality warning; invented IDs or malformed output produce normative failures, never a silent engine switch.

## Limits and reproduction

Mention generation and character descriptions remain rule based; no custom model was trained. The LLM uses bounded CPU inference and at most 32 candidate names per request. Whole-book analysis is not instant. Word alignment, human-rated narration quality, OCR, arbitrary PDF layout accuracy and uninterrupted execution after force-stop are not claimed. Warm models are private to worker stages. Hard cancellation terminates a worker because the speech graph cannot stop mid-generation.

Use `scripts/neural_eval.py`, `scripts/neural_book.py` and `scripts/authority_smoke.py` with explicit pinned local packs and optimized processor builds. `scripts/record_neural_release.py` records source identities, model/prompt metadata, APK/native hashes and report digests. Weights and generated evidence remain ignored artifacts. This evidence describes the pre-commit development build. The later local feature commits and Android version bump are pinned in [the commit manifest](releases/feature-commits-2026-11-14.json). Nothing was pushed or published.
