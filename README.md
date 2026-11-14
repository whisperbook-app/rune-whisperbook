# Whisperbook integration workspace

Android-first, offline audiobook preparation with independently replaceable document, cast and voice processors. This repository owns architecture and integration tests. It contains **no shared product runtime**.

The integration workspace is version 0.1.0 and the Android app is version 0.1.1. The seven sibling repositories have independent Git histories, builds, tests and release boundaries. Initial feature commits are local; nothing has been published or pushed.

The [debug APK](../whisperbook-android/app/build/outputs/apk/debug/app-debug.apk) is assembled from independently built native processors. [Neural verification](docs/verification-neural.md) records actual offline inference and measured limitations; [baseline verification](docs/verification.md) retains the original system-voice slice.

| Project | Role |
|---|---|
| [Contracts](../whisperbook-contracts/README.md) | Language-neutral schemas, semantics, examples and conformance data |
| [Document](../whisperbook-document/README.md) | Text/HTML/EPUB/PDF extraction, reversible preparation and source mappings |
| [Cast](../whisperbook-cast/README.md) | EN/FR segmentation, evidence and conservative attribution proposals |
| [Voice](../whisperbook-voice/README.md) | Engine preparation, synthesis, exact audio timelines, timing and WAV export |
| [Conductor](../whisperbook-conductor/README.md) | Durable decisions, accepted cast/voices, scripts, readiness and take adoption |
| [Android](../whisperbook-android/README.md) | Kotlin reader, native composition, offline speech and platform playback |
| [Companion](../whisperbook-companion/README.md) | Pinned HTTPS execution, scoped artifacts, leases and worker pools |

Only contracts are common. Processors do not import sibling implementations. Android and Companion compose published interfaces. The Python utilities here are integration tooling, not a transport SDK for those products.

## Run the integration suite

Build each Rust repository independently with its own lockfile, then install this workspace's test dependencies:

```sh
for module in document cast voice conductor companion; do
  cargo build --locked --manifest-path ../whisperbook-$module/Cargo.toml
done
uv sync --group dev
uv run pytest
```

`workspace.json` locates the sibling checkouts. The suite requires their debug executables. It validates every exchanged event and artifact against the independent contracts, checks JCS bytes and SHA-256 references, verifies streamed PCM equals committed takes, and runs real processors over certificate-verified HTTPS. Diagnostic tones are intentionally used for repeatable protocol tests and do not count as narration quality.

To retain a complete English/French pipeline evidence set:

```sh
uv run python scripts/pipeline.py --output artifacts/pipeline
```

On macOS, `--speech --output artifacts/speech` selects the explicit installed-system speech baseline. The neural Voice processor now runs **Supertonic 3 INT8 through sherpa-onnx 2.0.1**, with English/French and ten preset voices. Cast adds **Qwen3-4B-Instruct-2507 Q4_K_M through llama.cpp** for speaker-attribution proposals. Segmentation, mention proposals and descriptions retain their explicit rule-based implementation; no custom classifier was trained.

The [TTS research](docs/research/2026-11-14-neural-tts.md) and [Cast research](docs/research/2026-11-14-local-cast-model.md) identify exact artifacts, runtime choices and limitations. Weights are installed separately and verified against pinned digests. Inference uses local native APIs. Android exposes Models setup, verified downloads or local imports, and an explicit baseline selection; missing models never silently switch engines. Neural speaker inference is an experimental opt-in and includes a model check of proposed character names. Selected neural Cast remains local when document processing is offloaded to a companion; the UI explains this route.

`scripts/neural_eval.py` compares actual Cast inference with the rules on authored English/French cases. `scripts/neural_book.py` exercises the real model processors through the same artifact contracts, and `scripts/authority_smoke.py` checks adoption and correction of their audio. These commands use release builds for model inference. Successful JSON validation is reported separately from correct speaker identification.

## Build the phone app from pinned native artifacts

Android's `scripts/build-native.sh` is a development source-build convenience. It compiles each independent processor with `--locked` and 16 KB page alignment. Production assembly consumes the resulting C ABI artifacts:

```sh
uv run python scripts/package_native.py
python ../whisperbook-android/scripts/install-native.py \
  artifacts/releases/android-arm64/0.1.0-dev/manifest.json \
  --sha256 MANIFEST_DIGEST_FROM_TRUSTED_RELEASE_METADATA
```

The installer verifies the manifest and every binary/header/license before replacing installed libraries. No sibling sources are needed to consume that bundle. The current development bundle records uncommitted source-tree identities and exact binary hashes; it is not presented as a published release.

The debug application ID is `com.whisperbook.modular.debug`, separate from the earlier application. See the Android README for SDK/NDK, Gradle, installation and device-test commands.

## Architecture and evidence

- [Accepted architecture](docs/plan/2026-11-14-architecture-plan.md) and [pipeline contract guide](docs/architecture/pipeline-contracts.md).
- [Repository-isolation decision](docs/adr/0007-independent-repositories-and-contracts.md) and [vocabulary](GLOSSARY.md).
- [Verification record](docs/verification.md), including actual checks and limitations.
- `scripts/authority_smoke.py` verifies real-speech take adoption, source-anchored text correction, rejection of obsolete audio and preservation of unaffected takes. Each command uses a new conductor process.
- `artifacts/` contains local test reports, stores, recordings and native bundles; it is ignored by Git. Authored fixtures are under `fixtures/`.

The app supports sentence/phrase boundaries. It does not claim word alignment, OCR, arbitrary PDF layout accuracy, human-rated neural speech quality, novel-level attribution accuracy or uninterrupted generation after Android force-stop. Unsupported semantics return explicit errors; output readiness never substitutes for an accepted conductor receipt.
