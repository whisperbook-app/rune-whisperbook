# ADR 0030: Multi-Pack Model Library (Phone & Companion) and Phonon TTS

- **Status:** Proposed
- **Date:** 2026-12-15
- **Extends / Amends:** [ADR 0002](0002-permissive-licences-restricted-allowed-for-now.md), [ADR 0014](0014-the-engine-follows-the-voice.md), [ADR 0021](0021-processors-are-plug-and-play-and-a-book-pins-where-each-runs.md), [ADR 0024](0024-optional-plugin-apks-for-gpl-and-proprietary-runtimes.md), [ADR 0028](0028-companion-v2-stateless-compute-with-opt-in-encrypted-sync.md), [ADR 0029](0029-contracts-v2-1-document-splitting-and-dereferenced-budgets.md)

## Context

Whisperbook's Contracts v2.1 wire format already supports self-describing processor profiles (`capabilities.schema.json` `profiles[].pack`, `option_values`, and `licences`), and Android's `ModelsScreen.kt` already presents model packs as an extension list. However, adding a new TTS engine or checkpoint today still hits three structural bottlenecks:

1. **Single-pack host coupling on Android:** `ModelPacks.kt` keys packs by `module` (`assets/models/voice.json` → Supertonic 3 only) with a boolean toggle, and `VoiceRouting.kt` hardcodes a `when (profileId)` dispatch table. Listeners cannot keep multiple voice packs installed or pick per-language voice collections from a library.
2. **No pack management on Companion:** `whisperbook-companion` loads static `modules[].resident_assets` from `config.local.json` and has no built-in way to browse, install, verify, or remove model packs — either locally via CLI or from a paired phone.
3. **Phonon TTS evaluation and Stage 0 primary-source findings:** Mac M5 300-sentence roundtrip benchmarks (on branch `bench/phonon`) showed Gradium's Phonon (`phonon-31m-en`, `phonon-40m-fr`, `phonon-40m-multilingual`) running at 33–37× real time on CPU with 0 English failures and 7% French short-line garbling (`40m-fr`, vs. 29% for Supertonic 3). Stage 0 primary-source verification established:
   - **Runtime crate & license (`gradium-ai/xn-ptts`, `ptts 0.9.0`):** Pure Rust, dual-licensed **`MIT OR Apache-2.0`**, so it fits inside the pure-permissive Core APK (`whisperbook-voice`, [ADR 0024](0024-optional-plugin-apks-for-gpl-and-proprietary-runtimes.md)). With `default-features = false, features = ["hf"]`, `ptts` links **zero** networking crates (`hf-hub` is opt-in under `hub`), zero CLI crates, and zero C++/PyTorch/ONNX dependencies; `Synth::builder` accepts explicit local file paths directly from Whisperbook's CAS.
   - **Android `aarch64-linux-android` cross-compile probe (NDK `27.1.12297006`, API 26, `rustc` stable):** Built cleanly in `26.2 s` with zero patches; stripped `cdylib` size is **`7.8 MB`** (`11 MB` unstripped with symbol table for Play crash symbolication), with all 4 `LOAD` segments verified `0x4000` (16 KB Play page alignment).
   - **ARMv8.2 compile-time kernel trade-off:** `xn-ptts/android/build.sh` enables compile-time `-C target-feature=+dotprod,+fp16` for `xn`'s fast `q8_0` kernels (no runtime CPU dispatch in `xn` for those kernels). Enabling `+dotprod,+fp16` globally inside `libwhisperbook_voice.so` would crash with `SIGILL` on pre-2019 ARMv8.0 devices (`minSdk = 26`).
   - **Hugging Face weight licensing & gating (verified via HF API):**
     - `gradium/phonon-31m-en`: **`gated: False`**, **`apache-2.0`** (ungated, permissive for commercial use; includes `default-voice.safetensors`, `model.q4k.gguf`, `model.q8.gguf`, `tokenizer.json`, `config.json`).
     - `gradium/phonon-voices`: **`gated: False`**, **`apache-2.0`** (ungated speaker embeddings).
     - `gradium/phonon-40m-fr` and `gradium/phonon-40m-multilingual`: **`gated: auto`**, **`cc-by-nc-4.0`** (requires HF account/acceptance and non-commercial only).

## Decision

Introduce a shared, manifest-driven **Model Library** across Android and Companion, and integrate Phonon (`ptts`) as a pure-permissive voice runtime alongside Supertonic 3:

### 1. Runtime vs. Data Separation (Pinned `pack_id` Catalog)
- **Runtimes stay compiled code; packs stay verified data ([ADR 0021](0021-processors-are-plug-and-play-and-a-book-pins-where-each-runs.md), [ADR 0024](0024-optional-plugin-apks-for-gpl-and-proprietary-runtimes.md)):** New engine families (like `ptts`) still ship once as compiled native code (inside `whisperbook-voice` when permissive, or as a signed Binder plugin APK when GPL/proprietary). Once a runtime is shipped, additional checkpoints and voice collections are pure catalog data requiring zero code changes.
- **Unified `pack_id`-keyed catalog schema:** Both Android and Companion consume a pinned catalog manifest where each entry declares:
  - `pack_id`, `module` (`"voice"` | `"cast"`), `engine_id`, `profile_id`, `runtime_min_version`,
  - `title`, `description`, `languages[]`, `voices[]` (voice IDs, labels, gender, language, optional sample metadata),
  - `license`, `license_url`, `requires_acceptance` (`bool`), `commercial_use` (`bool`),
  - `distribution`: `"direct_url"` (ungated HTTPS) or `"local_import"` (gated/user-supplied),
  - `files[]`: `{ role, filename, artifact: ArtifactRef(sha256, byte_length), url? }`,
  - `semantic_settings` (sample rate, quant, seed/temperature defaults).
- **ADR 0014 UX invariant preserved:** The listener still picks voices, not raw engines. The Model Library presents voice collections by language, footprint, speed/quality summary, and license; multiple packs may be installed concurrently, each language maintains an explicit default voice, and uninstalling a pack names any started books that depend on it.

### 2. Distribution Rules for Ungated vs. Gated / Restricted Weights
- **Direct one-tap download (`distribution: "direct_url"`):** Allowed only for ungated, checksum-pinned assets (`supertonic3-int8`, `phonon-31m-en`, curated `phonon-voices` embeddings). Downloads support resume, atomic SHA-256 verification, and explicit license acceptance whenever `requires_acceptance: true`.
- **Gated or CC BY-NC packs (`distribution: "local_import"`):** `phonon-40m-fr` and `phonon-40m-multilingual` (`gated: auto`, `cc-by-nc-4.0`) are **never** anonymously rehosted and never fetched with embedded app credentials. Listeners install them by importing local files/archives on the phone (or via Companion CLI `pack import` / user-configured `HF_TOKEN` on their own Companion server), verified against the exact pinned SHA-256 manifest and gated behind an explicit CC BY-NC 4.0 license screen ([ADR 0002](0002-permissive-licences-restricted-allowed-for-now.md)).

### 3. Phonon Runtime in `whisperbook-voice`
- Add `src/phonon.rs` depending on `ptts = { version = "0.9.0", default-features = false, features = ["hf"] }`.
- Read all model files (`config.json`, `model.q8.gguf` / `model.q4k.gguf`, `tokenizer.json`, and voice `.safetensors`) strictly from grant-scoped CAS (`whisperbook-wire::Store`) using ADR 0029 streaming installs and verified-stat caching; `whisperbook-voice` makes zero network calls.
- Compile `libwhisperbook_voice.so` with baseline ARMv8.0 (`generic`) first so every `minSdk = 26` device runs without `SIGILL`. Measure real phone latency, RAM, and thermals on the target Android test device before deciding whether to add a runtime-detected ARMv8.2 (`+dotprod,+fp16`) helper library (`dlopen` gated on `/proc/cpuinfo` `asimddp` + `fphp`).
- Keep Supertonic 3 as the qualified English default until Phonon passes all four parts of [ADR 0014](0014-the-engine-follows-the-voice.md) qualification (including on-phone benchmarks and French number probes).

### 4. Companion Model Library & Security Boundary
- **Local CLI (always available on Companion):** Add `whisperbook-companion pack list | install <pack_id> | import <pack_id> <path> | remove <pack_id>` reading the same pinned catalog manifest, storing verified assets in Companion's CAS, and automatically exposing installed packs as `resident_assets` in `GET /v2/capabilities`.
- **Opt-in phone-triggered management (OFF by default):** Add `GET /v2/packs`, `POST /v2/packs/{pack_id}/install`, and `DELETE /v2/packs/{pack_id}` behind an explicit `config.local.json` flag (`packs.allow_remote_management = false` by default) with a hard `packs.max_disk_bytes` cap:
  - Clients pass **only a `pack_id`** from the server's pinned catalog — **never** arbitrary URLs (eliminates SSRF and untrusted-file writes).
  - Removal refuses packs currently referenced by active/running jobs.
- **Unified Android UI:** `ModelsScreen` adds a **This phone / Companion** selector so listeners can inspect installed/available packs on both devices and trigger downloads where permitted.

## Considered Options

- **Download native `.so` runtimes dynamically from the Model Library.** Rejected ([ADR 0021](0021-processors-are-plug-and-play-and-a-book-pins-where-each-runs.md), [ADR 0024](0024-optional-plugin-apks-for-gpl-and-proprietary-runtimes.md)): violates Google Play policy and iOS rules; native code must ship in the Core APK or a signed plugin APK.
- **Ship Phonon inside a separate plugin APK instead of Core `whisperbook-voice`.** Deferred: because `ptts 0.9.0` is `MIT OR Apache-2.0` and adds only `7.8 MB` stripped with zero GPL/proprietary dependencies, shipping it in Core avoids install friction while keeping the Core APK 100% permissive. A separate plugin remains viable only if an ARMv8.2-specific binary split is later needed.
- **Allow paired phones to trigger Companion downloads by default or pass custom model URLs.** Rejected: widens Companion's trust surface from stateless compute ([ADR 0028](0028-companion-v2-stateless-compute-with-opt-in-encrypted-sync.md)) into an open downloader/disk-exhaustion vector. Keeping remote management opt-in and catalog-ID-only preserves safety.
- **Integrate Hugging Face OAuth inside Android for gated `40m-fr` / `40m-multilingual`.** Deferred: adds OAuth UX and token storage overhead for CC BY-NC weights; local import + Companion CLI cover gated weights cleanly in v1.

## Rollout Plan

1. **Stage 1 (`whisperbook-android`):** Generalize `ModelPacks.kt` to `pack_id`-keyed multi-pack catalog + per-language defaults + local ZIP/file import, and make `VoiceRouting.kt` capability-driven across local JNI, Plugin Binder, and Companion HTTPS.
2. **Stage 2 (`whisperbook-voice` + `whisperbook-android`):** Implement `src/phonon.rs` (`ptts 0.9.0`, baseline ARMv8.0), run on-phone Android speed/RAM/thermal + French number probes, and add `phonon-31m-en` (`direct_url`) and `phonon-40m-fr`/`multilingual` (`local_import`) to the catalog.
3. **Stage 3 (`whisperbook-companion` + `whisperbook-android`):** Implement `whisperbook-companion pack` CLI, opt-in `/v2/packs` admin endpoints, and the **This phone / Companion** switcher in `ModelsScreen`.

## Consequences

- **Positive:**
  - Adding new voices or quantized checkpoints for Supertonic 3, Phonon, or future runtimes becomes a data-only catalog entry across both Android and Companion.
  - Core APK stays 100% pure-permissive (`MIT` / `Apache-2.0`) while gaining a fast, compact (`7.8 MB` stripped, `75 MB` `q8_0` weights) G2P-free TTS runtime.
  - Listeners explicitly choose whether to store and run heavy packs on their phone or on their Companion host.
- **Trade-offs & Open Verifications:**
  - Core APK native size increases by ~`7.8 MB` stripped (`libwhisperbook_voice.so` delta) once `ptts` is linked in Stage 2.
  - On-phone ARMv8.0 vs. ARMv8.2 (`+dotprod,+fp16`) throughput on real Android hardware is still unmeasured and must be benchmarked in Stage 2 before qualifying Phonon as a default ([ADR 0014](0014-the-engine-follows-the-voice.md)).
  - Exact curated voice subset and pinned SHA-256 digests from `gradium/phonon-voices` remain to be selected during Stage 2.
