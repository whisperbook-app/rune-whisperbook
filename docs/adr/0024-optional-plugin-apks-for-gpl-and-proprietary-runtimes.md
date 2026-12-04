---
status: accepted
date: 2026-12-04
amends: 0017, 0019, 0021
---

# Isolate both GPL Piper and proprietary QAIRT into optional plugin APKs over Binder IPC

Shipping Whisperbook publicly on Google Play while retaining both French Piper neural synthesis (ADR 0017) and Qualcomm Hexagon HTP NPU speaker attribution (ADR 0019) uncovered three compounding problems:

1. **Direct license collision inside the base APK:** `scripts/package_native.py` bundled `libsherpa-onnx-piper.so` (embedding eSpeak-ng under **GPL-3.0-or-later**) in the same `jniLibs/arm64-v8a/` directory as proprietary, revocable, no-reverse-engineering **Qualcomm QAIRT** runtime libraries (`libQnnHtp*.so`, `libQnnGpu.so`, `libQnnSystem.so`).
2. **CI vs. local build split-brain and APK bloat:** GitHub Actions cannot obtain the proprietary QAIRT SDK, so CI Play builds stripped QAIRT silently while still bundling ~10.7 MB `probe_T1024.dlc` and ~40 MB of mixed QAIRT 2.44/2.52 `.so` binaries on local builds for every Android device — even though `CastRouting.NPU_SOCS` supported only one chip (`SM8735`). Meanwhile, cross-vendor LiteRT OpenCL benchmarks (`docs/cross-vendor-gpu.md`) ran ~2× slower than compiled QAIRT HTP NPU with higher memory and thermal load, confirming that QAIRT HTP NPU must remain a first-class accelerated backend rather than being discarded for LiteRT.
3. **Incomplete license notices:** Only `supertonic3-openrail-m.txt` shipped in APK assets; Qualcomm `LICENSE.pdf`/`NOTICE.txt`/`QNN_NOTICE.txt` and Piper/eSpeak-ng notices were absent.

The owner decided on 2026-12-04 to **isolate BOTH GPL-3.0 Piper and proprietary Qualcomm QAIRT into separate optional plugin APKs communicating with the core app over Android Binder IPC**.

## Decision

1. **Pure permissive core APK (`com.whisperbook.modular`):**
   - Contains **zero GPL/AGPL code** and **zero proprietary Qualcomm QAIRT binaries** (no `libsherpa-onnx-piper.so`, no `libQnn*.so`, no `probe_T1024.dlc`).
   - Ships MIT/Apache-2.0 native libraries only: `libwhisperbook_document.so`, `libwhisperbook_cast.so` (rules + ONNX Runtime CPU), `libwhisperbook_voice.so` (Supertonic 3 runtime + Android system TTS + diagnostic), `libwhisperbook_conductor.so`, `libonnxruntime.so`, and `libsherpa-onnx-c-api.so`.
   - Builds identically and reproducibly on GitHub Actions CI and local workstations.
2. **Separate optional plugin APKs over Android Binder IPC:**
   - **`com.whisperbook.plugin.piper.fr` (GPL-3.0-or-later):** Standalone open-source plugin APK containing `libsherpa-onnx-piper.so`, `libwhisperbook_voice_piper.so`, eSpeak-ng `COPYING`, Piper Siwis (CC-BY-4.0) / Tom (AGPL-3.0) notices, and full corresponding source link. Runs in its own Android UID/process, establishing a clean separate-program OS boundary from the MIT core app.
   - **`com.whisperbook.plugin.qairt` (Proprietary Qualcomm QAIRT add-on):** Standalone optional plugin APK containing a **single unified QAIRT SDK release** (eliminating the mixed 2.44 + 2.52 runtime pin), `libwhisperbook_cast_qairt.so` (`htp` + optional `gpu`), Qualcomm `LICENSE.pdf` / `NOTICE.txt` / `QNN_NOTICE.txt`, and device-specific compiled NPU probes/profiles.
   - Future plugins (e.g., an Apache-2.0 **Kitten TTS 2 Mini + permissive French G2P** pack, or a **distilled Ettin-32M/68M QAT** fast-CPU/monolithic-HTP model) drop straight into the core app or the same plugin discovery interface with zero UI changes.
3. **Uniform 3-transport processor architecture:**
   - Android routes every processor invocation (`Document`, `Cast`, `Voice`) through one unified `ProcessorTransport` interface with three interchangeable backends:
     1. `InProcessJniTransport` (core app `:import` / `:preparation` worker processes via `wb_*_call_with_events`),
     2. `PluginBinderTransport` (external signed plugin APK via `IWhisperbookProcessor.aidl`),
     3. `CompanionHttpsTransport` (paired remote Companion server over HTTPS).
   - Plugin discovery uses Android `<queries>` for intent action `com.whisperbook.action.PROCESSOR_PLUGIN` (returning `describe()` JSON with `pack`, `option_values`, and `licences` per Contracts v2.0).
4. **Plugin IPC security & data-minimization contract (`IWhisperbookProcessor.aidl`):**
   - **Signature pinning:** Core app checks each plugin APK's signing certificate SHA-256 against an allowlist of official release signing keys (plus explicit user-confirmed trust for side-loaded local developer plugins).
   - **Grant-scoped `ParcelFileDescriptor` handoff:** Core app never exposes Conductor's SQLite DB or its full CAS directory to a plugin. Each call grants read-only `ParcelFileDescriptor`s strictly for declared `input_artifacts` + a dedicated output staging FD/pipe, plus a `IProcessorCallback` Binder interface streaming v2 NDJSON events (`progress`, `artifact`, `completed`, `failed`, `cancelled`) and a `cancel(executionId)` method.
   - **License acceptance gate:** Before activating any plugin whose `describe().licences` marks `requires_acceptance: true`, the core app displays the plugin's bundled license text and records explicit listener acceptance.

## Considered options

- **Replace QAIRT NPU with LiteRT 2.3.0 OpenCL in the base APK.** Rejected based on real phone measurements: LiteRT OpenCL ran ~2× slower than compiled QAIRT HTP NPU (312/562/758 ms vs. 159/287/570 ms), consumed more RAM, and reached thermal status 3 unpaced.
- **Play Feature Delivery dynamic modules for Piper and QAIRT.** Rejected. Dynamic feature modules load into the same OS process and belong to the same Play App Bundle, leaving GPL-3.0 vs. proprietary QAIRT linkage unresolved whenever a user installs both.
- **Keep QAIRT inside the core APK and isolate only GPL Piper.** Rejected by the owner in favor of keeping the core Play Store APK 100% permissive, compact, and CI-buildable.

## Open legal verification before public Play release of `plugin.qairt`

- **Qualcomm AI Stack License ("incorporated in Your software application"):** Verify before publishing `com.whisperbook.plugin.qairt` publicly on Play Store whether a separate companion plugin APK satisfies Qualcomm's "incorporated in Your software application" redistribution clause (ADR 0019 §Not settled). Until confirmed legally, distribute `plugin.qairt` for direct/side-loaded or tester installs (or evaluate Maven Central `com.qualcomm.qti:qnn-runtime`).
- **Strategic follow-up (`whisperbook-speaker-model`):** Distilling Ettin-150M → **Ettin-32M/68M with QAT + ±64 banded local attention** benefits *both* paths simultaneously: it enables monolithic single-graph HTP compilation inside `plugin.qairt` (eliminating the 44-graph CPU-residual split and 1.7 s bucket reloads) *and* gives non-Qualcomm phones fast ~10–15 ms/line ONNX CPU inference in the core APK without needing any plugin.

## Consequences

- Core Android APK size drops by >50 MB (removing QAIRT `.so`s, `probe_T1024.dlc`, and `libsherpa-onnx-piper.so`) and no longer blocks CI release builds on `NPU_REQUEST_EMAIL`.
- GPL-3.0 Piper and proprietary QAIRT never share a binary, bundle, or OS process.
- Settings → Model Packs cleanly displays built-in packs, installed plugin APKs, and downloadable Companion/plugin providers using one unified `describe()` schema.
