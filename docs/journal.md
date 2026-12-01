# Journal

Dated project notes and superseded documentation, newest at the end.

## 2026-11-27: former README

### Whisperbook integration workspace

Android-first, offline audiobook preparation with independently replaceable document, cast and voice processors. This repository owns architecture and integration tests. It contains **no shared product runtime**.

The Android app has passed **local acceptance as 1.0.2** and is installed on the phone. The seven sibling repositories retain independent Git histories, builds, tests and release boundaries. Feature commits and artifacts are local; nothing has been published or pushed. Offline English/French inference and playback, fourteen targeted emulator cases, and the visible import/correction/voice/spoiler controls have passed within the documented bounds.

The 1.0.2 debug APK (`artifacts/releases/android-app/1.0.2/Whisperbook-Modular-1.0.2-debug.apk`, a local build, not in Git, not distributed) contains independently built native processors. [Acceptance notes](../docs/releases/v1.0.2.md) and the [pinned manifest](../docs/releases/v1.0.2.json) identify exact sources, installed hashes, test versions and retained failures. The physical full-neural run used 1.0.1; 1.0.2 preserves its production code and processor/model artifacts and adds tested acceptance tooling plus a version bump. [Earlier neural verification](../docs/verification-neural.md) and [baseline verification](../docs/verification.md) retain historical evidence at their stated versions.

| Project | Role |
|---|---|
| [Contracts](https://github.com/whisperbook-app/whisperbook-contracts/blob/main/README.md) | Language-neutral schemas, semantics, examples and conformance data |
| [Document](https://github.com/whisperbook-app/whisperbook-document/blob/main/README.md) | Text/HTML/EPUB/PDF extraction, reversible preparation and source mappings |
| [Cast](https://github.com/whisperbook-app/whisperbook-cast/blob/main/README.md) | EN/FR segmentation, evidence and conservative attribution proposals |
| [Voice](https://github.com/whisperbook-app/whisperbook-voice/blob/main/README.md) | Engine preparation, synthesis, exact audio timelines, timing and WAV export |
| [Conductor](https://github.com/whisperbook-app/whisperbook-conductor/blob/main/README.md) | Durable decisions, accepted cast/voices, scripts, readiness and take adoption |
| [Android](https://github.com/whisperbook-app/whisperbook-android/blob/main/README.md) | Kotlin reader, native composition, offline speech and platform playback |
| [Companion](https://github.com/whisperbook-app/whisperbook-companion/blob/main/README.md) | Pinned HTTPS execution, scoped artifacts, leases and worker pools |

Only contracts are common. Processors do not import sibling implementations. Android and Companion compose published interfaces. The Python utilities here are integration tooling, not a transport SDK for those products.

#### Run the integration suite

Build each Rust repository independently with its own lockfile, then install this workspace's test dependencies:

```sh
for module in document cast voice conductor companion; do
  cargo build --locked --manifest-path ../whisperbook-$module/Cargo.toml
done
uv sync --group dev
uv run pytest tests/test_model_artifacts.py tests/test_pipeline.py::test_independent_repositories
```

`workspace.json` locates the sibling checkouts. The focused command above checks artifact integrity and repository isolation. The full `uv run pytest` suite additionally requires processor debug executables and exercises exchanged contracts, JCS bytes, PCM timelines and certificate-verified HTTPS. Current local runtime acceptance is recorded separately from this diagnostic suite. Diagnostic tones test protocol behavior and do not count as narration quality.

An explicit diagnostic English/French evidence run is also available:

```sh
uv run python scripts/pipeline.py --output artifacts/pipeline
```

On macOS, `--speech --output artifacts/speech` selects the explicit installed-system baseline. New English app books use **Supertonic 3 INT8 through sherpa-onnx 2.0.1**, with ten presets. New French books use **Piper Siwis and Tom through a separately loaded 1.13.8 C API**, sharing the same pinned ONNX Runtime bytes. [French model research](../docs/research/2026-11-14-french-tts-route.md) records the matched host comparison and its limits. Voice 1.1 explicitly realizes supported numbers/abbreviations while preserving old profiles. Cast uses **Qwen3-4B-Instruct-2507 Q4_K_M through llama.cpp** for constrained speaker proposals; segmentation, mentions and descriptions remain rule based. No custom classifier weights were trained.

The [initial TTS research](../docs/research/2026-11-14-neural-tts.md), [current French decision](../docs/adr/0015-french-piper-candidate.md) and [Cast research](../docs/research/2026-11-14-local-cast-model.md) identify artifacts and limitations. Weights are separate verified downloads/imports. Android exposes model setup and explicit alternatives; missing packs never silently switch engines. Existing books retain their profiles and takes. Neural Cast v3 remains experimental and opt-in, with evidence/identity guards and editable Unknown results. Its authored development results are 8/10 core cases and 8/8 safety cases, with two valid speakers left Unknown; these are not a novel-level accuracy estimate. Selected neural Cast stays local when Document work is offloaded.

`scripts/neural_eval.py` compares actual Cast inference with the rules on authored English/French cases. `scripts/neural_book.py` exercises the real model processors through the same artifact contracts, and `scripts/authority_smoke.py` checks adoption and correction of their audio. These commands use release builds for model inference. Successful JSON validation is reported separately from correct speaker identification.

#### Build the phone app from pinned native artifacts

Android's `scripts/build-native.sh` is a development source-build convenience. It compiles each independent processor with `--locked` and 16 KB page alignment. Production assembly consumes the resulting C ABI artifacts:

```sh
uv run python scripts/package_native.py
python ../whisperbook-android/scripts/install-native.py \
  artifacts/releases/android-arm64/1.0.0/manifest.json \
  --sha256 MANIFEST_DIGEST_FROM_TRUSTED_RELEASE_METADATA
```

The installer verifies the manifest, binaries, headers and notices before replacing installed libraries. No sibling sources are needed to consume the bundle. The unchanged 1.0.0 native bundle pins clean committed processor sources and seven exact binary artifacts, all retained byte-for-byte in the locally accepted 1.0.2 APK. Nothing has been published.

The debug application ID is `com.whisperbook.modular.debug`, separate from the earlier application. See the Android README for SDK/NDK, Gradle, installation and device-test commands.

#### Architecture and evidence

- [Accepted architecture](../docs/plan/2026-11-14-architecture-plan.md) and [pipeline contract guide](../docs/architecture/pipeline-contracts.md).
- [Repository-isolation decision](../docs/adr/0007-independent-repositories-and-contracts.md) and [vocabulary](../GLOSSARY.md).
- [Verification record](../docs/verification.md), including actual checks and limitations.
- `scripts/authority_smoke.py` verifies real-speech take adoption, source-anchored text correction, rejection of obsolete audio and preservation of unaffected takes. Each command uses a new conductor process.
- `artifacts/` contains local test reports, stores, recordings and native bundles; it is ignored by Git. Authored fixtures are under `fixtures/`.

The reader implements chapter selection, source-mapped text/speaker/voice corrections and Undo, per-book profile pins, progressive chapter work, saved-position playback, conservative signal screening and reversible archival. Sentence/phrase boundaries are supported. Word alignment, OCR, arbitrary PDF layouts, general voice/attribution quality, uninterrupted generation after force-stop, automatic storage eviction and remote neural narration remain outside this release. The [acceptance gates](../docs/releases/v1-release-gates.md) and exact versioned evidence describe what was tested.
