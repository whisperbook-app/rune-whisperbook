# Offline neural TTS for English and French

Checked 2026-11-14. Recommendation: retain [ADR 0012](../adr/0012-supertonic-3-first-neural-engine.md) and integrate **Supertonic 3, sherpa-onnx INT8 export dated 2026-05-11, through the sherpa-onnx 2.0.1 C API inside the isolated worker**. Use CPU, two threads, five denoising steps, explicit `en`/`fr`, and preset speakers. This is an executable offline engine with locally present weights and measured phone synthesis, rather than an adapter awaiting an unspecified model.

The choice rests on the existing [benchmark](../../bench/voice-engines/README.md), not a claim that Supertonic has the best subjective voice quality. Licensing is recorded for provenance and is not a selection blocker for this integration.

## Exact model and runtime

The [sherpa model documentation](https://k2-fsa.github.io/sherpa/onnx/tts/supertonic.html) identifies this multilingual export, its seven files, speaker selection and language selection. Download the [model archive](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2). The [publisher's release metadata](https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/tags/tts-models), queried today, reports asset ID `418881054`, size `128774318` bytes, updated `2026-05-13T01:37:35Z`, SHA-256:

```text
82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427
```

The cached unpacked pack already exists at `bench/voice-engines/.cache/models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11/`. Its seven runtime files total **145,295,768 bytes, 138.56 MiB**. These are locally calculated hashes, suitable for pinning the provisioned objects; the compressed archive itself was not downloaded again or independently hashed in this research.

| File | Bytes | Local SHA-256 |
| --- | ---: | --- |
| `duration_predictor.int8.onnx` | 3700147 | `c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db` |
| `text_encoder.int8.onnx` | 36416150 | `c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff` |
| `vector_estimator.int8.onnx` | 78400833 | `20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd` |
| `vocoder.int8.onnx` | 25991073 | `e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152` |
| `tts.json` | 8253 | `42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09` |
| `unicode_indexer.bin` | 262144 | `8402ca48e5189a8950138580b0fff64db6f072f24ac07cd54ba8b2fbb9883b30` |
| `voice.bin` | 517168 | `67d5209b0ee8ce6c74105ffbe12fe6a7628aea3b4ba2fcb308a4a67938a93ce8` |

The `int8` filename does not imply every graph was quantized: duration predictor and text encoder match the FP32 originals' SHA-256 in the [archived upstream file metadata](https://huggingface.co/api/models/supertone-oss-archive/supertonic-3?blobs=true). Preserve the exact tested pack. The [conversion source](https://github.com/k2-fsa/sherpa-onnx/blob/af2d8d81dbfa61c4cea4c568da78f3982edca005/scripts/supertonic/convert.py) explicitly permits fallback copies when dynamic quantization fails.

Pin native ABI to release **v2.0.1**, commit `af2d8d81dbfa61c4cea4c568da78f3982edca005`, using its [C header](https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/af2d8d81dbfa61c4cea4c568da78f3982edca005/sherpa-onnx/c-api/c-api.h). The [release API](https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/tags/v2.0.1) reports these downloads and digests:

| Target | Artifact | Bytes | Published SHA-256 |
| --- | --- | ---: | --- |
| macOS ARM64 | [shared library](https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.1/sherpa-onnx-v2.0.1-osx-arm64-shared-lib.tar.bz2) | 8730600 | `e2d57ad9c83803d6c48f259caa66e44879bd4c4724c61f0d51a277b411bffb1d` |
| Android, including ARM64 | [Android libraries](https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.1/sherpa-onnx-v2.0.1-android.tar.bz2) | 45300379 | `39003753ec293425ed56723ea9b972b98841a490af3311670c3060548d654330` |
| Android, alternative with ORT linked statically | [Android libraries](https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.1/sherpa-onnx-v2.0.1-android-static-link-onnxruntime.tar.bz2) | 34937656 | `fe1c9ceffd86770218a1d4bba6b410d6f726b2b8dda6a5488499b05250b53aea` |

For Android package the `arm64-v8a` native dependencies and call the C API from the Rust worker loaded in the isolated service process. Do not launch the benchmark's Termux executable from the app. The Termux ARM64 CLI has demonstrated model execution; the app's native-library loading, linker namespace and isolated-process provisioning require separate integration validation. No NPU/QNN benefit is established.

## API and presets

Configure only `config.model.supertonic`: `duration_predictor`, `text_encoder`, `vector_estimator`, `vocoder`, `tts_json`, `unicode_indexer`, `voice_style`, each pointing to its validated local file. Set `num_threads=2`, provider `cpu`, and create the engine once with `SherpaOnnxCreateOfflineTts`. Call `SherpaOnnxOfflineTtsGenerateWithConfig`, copy its float samples, then destroy the returned audio and eventually the engine. The [pinned official C example](https://github.com/k2-fsa/sherpa-onnx/blob/af2d8d81dbfa61c4cea4c568da78f3982edca005/c-api-examples/supertonic-tts-en-c-api.c) demonstrates this complete lifecycle; mirror its exact ABI structure, including unused fields.

Generation settings: `sid=0..9`, `num_steps=5`, `speed=1.0`, `extra="{\"lang\":\"fr\"}"` or `en`. Optionally include a seed for repeatable probes; do not promise bit-identical audio across runtimes. The known-working [benchmark](../../bench/voice-engines/bench.py) uses these model paths and explicit language. Output is **44,100 Hz mono**, confirmed by local `tts.json` and benchmark output.

Voice IDs were independently checked today: fetch the ten preset JSONs from the [official archived snapshot](https://huggingface.co/supertone-oss-archive/supertonic-3/tree/aafc6e32416a594460b32413efc49d7fe4ce6d46/voice_styles), assemble using the [publisher's binary format/order](https://github.com/k2-fsa/sherpa-onnx/blob/af2d8d81dbfa61c4cea4c568da78f3982edca005/scripts/supertonic/generate_voices_bin.py), and compare SHA-256 with local `voice.bin`. The resulting bytes match exactly: **0–4 = F1–F5; 5–9 = M1–M5**. These are fixed embeddings shared across languages. No reference-audio style encoder is provided in this pack, so it supplies ten preset voices, not arbitrary local voice cloning.

The [pinned generation implementation](https://github.com/k2-fsa/sherpa-onnx/blob/af2d8d81dbfa61c4cea4c568da78f3982edca005/sherpa-onnx/csrc/offline-tts-supertonic-impl.cc) defaults EN/FR chunk length to 300 and interchunk silence to 0.3 seconds; explicit language avoids the English default. It generates an entire chunk before invoking the callback. **It ignores the callback's return value in its chunk loop**, despite the general C API callback contract describing early stop. A single-sentence request therefore delivers first audio only after that sentence's synthesis. Do not claim token streaming, cooperative per-chunk cancellation or interruption during denoising. Stop scheduling at the application boundary; discard stale results, or terminate/recreate the isolated worker when hard interruption is required.

## Evidence and limits

These are existing project measurements, not fresh reruns: [method](../../bench/voice-engines/README.md), [summary](../../bench/voice-engines/results/summary.md), [phone verification raw data](../../bench/voice-engines/results/phone-verify-raw.txt). The quiet verification run on Nothing A024 / Snapdragon 8s Gen 4 / Android 17 used CPU and two threads:

| Language | Generation p50 / p90 | Generation time / audio time | Peak process memory | Flagged / 12 takes |
| --- | --- | --- | --- | --- |
| English | 1.57 / 2.62 s | 0.28 | 325 MB as reported | 0 |
| French | 1.98 / 3.00 s | 0.28 | 333 MB as reported | 0 |

The headline English 325 MB must not become a universal memory budget: French reached 333 MB, and longer requests/app overhead can add memory. Four threads did not improve measured speed. The process-per-sentence CLI adds roughly 0.9 seconds of startup; persistent application loading should amortize this, but that is a deployment inference. Four sustained passes retained approximately 0.30–0.35 RTF while battery temperature rose 37→39 °C with thermal status 1. The phone is a high-end device, not proof for a mid-range target. Energy was not measured.

The duration/loudness checks show plausible length and non-silent output, not transcription correctness, speaker identity or listening preference. The benchmark preserves audio for owner listening. Upstream advertises reading-accuracy improvements and CPU deployment, but its claims do not establish this quantized pack's subjective audiobook quality. Long-book stability and sustained app performance remain unverified.

## Current challengers and provenance

**Pocket TTS remains the challenger.** The January export's run-ons and French failures in the local sherpa benchmark concern that export/runtime combination. They must not be generalized to current Pocket TTS. [Kyutai v4.0.1](https://github.com/kyutai-labs/pocket-tts/releases/tag/v4.0.1), released October 21, updates English weights and small English models. Current [French configuration](https://github.com/kyutai-labs/pocket-tts/blob/9e8413ebc128dcbef682cce1906c7135f5b1e281/pocket_tts/config/french.yaml) now specifies a **six-layer** transformer, plus a separate 24-layer alternative; the older ADR's large-French comparison describes the earlier candidate only. Its French weights are pinned by upstream to `kyutai/pocket-tts`, revision `3e82814a68665eec246ff649b14c71331f955c06`, `languages/french/model.safetensors`; tokenizer is separately pinned in that config. The [current English config](https://github.com/kyutai-labs/pocket-tts/blob/9e8413ebc128dcbef682cce1906c7135f5b1e281/pocket_tts/config/english.yaml) points to October weights, revision `db04f0e653473e5c7333c69686ac92b7460b0c1d`. These are current source findings, not new phone/ONNX measurements. The latest release assets list desktop/Linux binaries, not an Android library. Reconsider after a pinned newer export/native runtime demonstrates EN/FR reliability and phone performance.

**Kokoro v1.0** supports many voices, but the tested sherpa path dropped out-of-dictionary names and French words and reached 1.07 RTF on the phone. This is a runtime/frontend finding, not proof that the [original 82M model](https://huggingface.co/hexgrad/Kokoro-82M) cannot speak French. Fixing/replacing phonemization and rebenchmarking is more work than integrating the already working Supertonic path.

The [Supertonic source archive](https://github.com/supertone-oss-archive/supertonic) is read-only and says development/support have ended. Its official weight snapshot is `supertone-oss-archive/supertonic-3@aafc6e32416a594460b32413efc49d7fe4ce6d46`. The [weight license](https://huggingface.co/supertone-oss-archive/supertonic-3/blob/aafc6e32416a594460b32413efc49d7fe4ce6d46/LICENSE) is BigScience Open RAIL-M; the locally cached pack's `LICENSE` contains the separate MIT source-code license. Preserve actual weight terms and attribution in the distributable pack; do not relabel weights MIT. This provenance correction does not change the selection.

Research scope: one documentation file, no model replacement, no large model downloads, no implementation edits, no commits or pushes. Next validation: exercise the same pinned assets through the application's native worker in both languages, then listen to its generated samples.
