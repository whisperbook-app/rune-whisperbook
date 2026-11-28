# Benchmark part 2 Implementation Plan: quick estimate and voice

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Benchmark screen gains a **Quick estimate** (about 15 s, no download, no book imported) that estimates each ranker pack and each voice engine on this phone and suggests what to download and which voice to use. The **Full benchmark** keeps its measurements and gains a voice step.

**Architecture:** Two small **probe** graphs, cut from the real ranker export (first encoder layer, 1,024-token bucket): a weightless ONNX graph for the CPU and an fp16 DLC for the GPU. Cast gets one new C entry point, `wb_cast_probe`, that times a probe through the same ONNX Runtime session builder and QNN GPU bridge the packs use. Android runs it in the `:import` process, times the system voice with `TextToSpeech`, and turns the probe times into estimates with a shipped **calibration table** (full time ÷ probe time, per path, from the owner's A024 and OnePlus 6T). The rules that turn numbers into estimates and suggestions are pure, JVM-tested Kotlin.

**Tech Stack:** Python and `onnx` (probe export), QAIRT 2.52 `qairt-converter` in the owner's Docker image (DLC), Rust and `ort` (Cast), Kotlin, Compose, JNI (`app/src/main/cpp/bridge.cpp`), JUnit 4, AndroidX test.

**Spec:** [2026-11-27-quick-estimate-design.md](2026-11-27-quick-estimate-design.md) (approved 2026-11-27), on top of [part 1](2026-11-25-benchmark-design.md).

## Branches and worktrees

| Repository | Worktree | Branch | From |
| --- | --- | --- | --- |
| `whisperbook-speaker-model` | `wb-worktrees/speaker-probe` | `feature/probe` | `develop` (`ff46b08`) |
| `whisperbook-cast` | `wb-worktrees/cast-probe` | `feature/probe` | `develop` (`f901562`, 1.6.0) |
| `whisperbook-android` | `wb-worktrees/android-quick-estimate` | `feature/quick-estimate` | `main` (`21a86c6`, 1.7.9; `develop` is behind at 1.7.8) |
| `rune-whisperbook` | `wb-worktrees/rune-benchmark` | `design/benchmark` | as now |

Main checkouts are never written. Nothing is merged without the owner's go-ahead.

## Global Constraints

- **Android:** every commit bumps `versionName`/`versionCode` in `app/build.gradle.kts`: the first → 1.8.0 (114), then +0.0.1 and +1 per commit. Build with `scripts/build-android.sh testDebugUnitTest lintDebug assembleDebug assembleDebugAndroidTest --offline`; lint stays at 0 errors.
- **Cast:** the first commit bumps `Cargo.toml` to 1.7.0. `cargo test --offline --locked` with `CARGO_HOME=wb-worktrees/.cargo-homes/cast`. The Android library is built as in the memory note (official toolchain under `whisperbook-android/.toolchain`, `--features gpu,htp`, `aarch64-linux-android`). Before swapping the app's `libwhisperbook_cast.so`, compare with `strings` that the bundled one is not newer than `develop`.
- **Device work only on `emulator-5580`** (`ANDROID_SERIAL=emulator-5580`, every `adb` call pinned through a wrapper). The owner's A024 and 6T only with the owner's go-ahead per session.
- **No download** by any step of the quick estimate. A test asserts no network call and no new file under `library/models/`.
- **The GPU probe runs only where `CastRouting.gpuDevice(socMaker)`**; there is no NPU probe at all.
- **The probe DLC follows the GPU pack's licence decision** (`whisperbook-speaker-model` `ff46b08`): it is published as the pack's DLC was, with the same notice, and bundled in `app/src/main/assets/benchmark/`. Nothing else from QAIRT is committed.
- Copy follows `res/values/strings.xml`: plain sentences, curly apostrophes, "about" before every estimate, "estimate" or "measured" on every figure.
- After each commit, push the branch to `origin`: all four repositories reported PRIVATE on 2026-11-27.

## Review Focus

1. The quick estimate leaves the library, the open book, `selection.json` and every setting byte-for-byte unchanged, and makes no network call (Task 6, `quick_estimate_changes_nothing`).
2. The GPU probe crashes the `:import` process → the screen survives, the GPU row reads "Failed (stopped unexpectedly)", the CPU and voice estimates still show (Task 5, `probe_crash_is_recorded`).
3. A phone with no calibration for a path (e.g. a non-Qualcomm GPU) shows no number for it, never an extrapolation (Task 4, `no_ratio_no_estimate`).
4. A full result for a pack or voice always replaces that row's estimate, and an estimate from an older calibration version reads "Out of date" (Task 4, `measured_replaces_estimate`, `old_calibration_is_stale`).
5. The full benchmark's voice step deletes its sample books and takes, including after a kill (Task 7, `voice_step_recovers_after_kill`).

## Refinements of the design, made here

- **The probe is the real export, cut.** It is `compress/htp_encoder.py`'s static encoder truncated to its first layer (a global-attention layer: Ettin attends globally every third layer from layer 0), with the embedding table cut to 256 rows (changed in Task 1 from 1,024: a lookup costs the same and the DLC is 1.2 MB smaller). The GPU probe also drops the final norm and its graph is named `encoder_T1024`, as the GPU pack's graphs are; the CPU probe keeps the norm, as the CPU pack does. Same operators and shapes as the pack, so no hand-written graph. Input and output match the GPU bridge (`input_ids` int32 and `key_bias` f32 of 1,024; `hidden` 1,024 × 768), so `Bridge::execute` runs it unchanged.
- **The CPU probe's weights are graph inputs.** The Python export moves every initializer to an input; Cast fills them from a fixed-seed generator. The file stays a few KB. ONNX Runtime cannot pre-pack weights that are inputs, so the probe is slower per layer than the pack: the calibration ratio absorbs that, since it is the same on every phone.
- **Range:** with ratios r₁ (A024) and r₂ (6T) for a path, the estimate is probe × mean(r), and the range is probe × [0.85 × min(r), 1.15 × max(r)]. Recomputed when a phone is added to the table.
- **Voice estimates use the CPU probe at the voice engine's thread count**, read from Voice's sherpa-onnx configuration (the builder looks it up in `whisperbook-voice`), since Cast uses 4.
- **The full benchmark's voice step uses the import path** that `NeuralIntegrationTest.neuralVoiceEnglishAndFrenchProducesAdoptedWav` drives: import a short bundled text with the voice pack selected, start `PreparationService`, wait for `preparation.json` to read `ready`. The time reported is `voice.synthesize`'s, from the preparation's own timing (Task 7 adds a per-run counter; `NativeTiming` is debug-only), and the audio seconds come from the adopted takes.

---

### Task 1: The probes (`whisperbook-speaker-model`) — done 2026-11-28, `feature/probe` `0a8fcbc`, `cd04e79`

**Files:**
- Create: `compress/probe.py` — `export_cpu_probe(out: Path, layers: int = 1, vocab: int = 1024, bucket: int = 1024)` and `export_gpu_probe_onnx(out: Path, …)` (same graph, weights kept, for the converter)
- Create: `bench/gpu/convert_probe.sh` — `qairt-converter` on the probe ONNX, fp16 weights (`--float_bitwidth 16` or the 2.52 equivalent; the builder checks the 2.52 flag name in the SDK's help), writes `work/gpu/probe/encoder_T1024.dlc` and checks its graph name
- Create: `tests/test_probe.py`
- Modify: `docs/journal.md` (one entry: sizes, Mac timings, verdict)

**Produces:** `work/probe/probe-cpu.onnx` (weightless), `work/gpu/probe/encoder_T1024.dlc`, `work/probe/probe.json`: `{ "version": 1, "layers": 1, "bucket": 1024, "hidden": 768, "vocab": 256, "seed": 20261127, "cpu_sha256": …, "gpu_sha256": …, "gpu_graph": … }`.

- [ ] **Step 1: Write the failing tests:**
  - `cpu_probe_has_no_weights`: every initializer is a graph input; the file is under 200 KB.
  - `cpu_probe_matches_the_real_layer`: with the real layer-0 weights fed as inputs, the probe's `hidden` equals the full static export's output after layer 0 (hooked from `htp_encoder.py`), max abs diff < 1e-4, on one scene from `export_scenes.py`.
  - `probe_io_matches_the_bridge`: inputs `input_ids` int32 [1024], `key_bias` f32 [1024]; output `hidden` f32 [1024, 768].
- [ ] **Step 2: Run, expect FAIL** — `.venv/bin/python -m pytest tests/test_probe.py`.
- [ ] **Step 3: Implement** `compress/probe.py`; then `bench/gpu/convert_probe.sh`.
- [ ] **Step 4: Run, expect PASS**; run the converter; record the DLC size. **Stop and tell the owner if it exceeds 12 MB** (the approved design said about 10 MB).
- [ ] **Step 5: On the Mac**, time the CPU probe with `onnxruntime` at 4 threads, 20 runs after 3 warm-ups, next to the full CPU ranker on the same 1,024-token input; write both into the journal entry. Commit `probe: one-layer CPU and GPU probes for the app's quick estimate`, push.

### Task 2: `wb_cast_probe` (`whisperbook-cast` 1.7.0) — done 2026-11-28, `feature/probe` `3f684d4`

**As built (differs from the plan below):** the request carries no `bucket`, `hidden` or `vocab`, since both probes are pinned by hash and those are fixed by the pin; a missing graph is `artifact_io` (Cast's I/O code), a wrong one `integrity_failure`; unknown fields are refused; the FFI tests live in `src/probe.rs`, as `wb_cast_warm`'s do in `src`; the two timing tests are `#[ignore = "needs ORT_DYLIB_PATH"]`, the repository's convention for external assets; the release is recorded in Cast's README, which has no journal on `develop`. `examples/probe.rs` ends with `_exit`: ONNX Runtime's static teardown aborts on Android, as `ranker_replay` already notes. Measured, median of 10 runs: 17.8 ms on the Mac, 36.6–37.6 ms on `emulator-5580`. The Android library (`gpu,htp`) builds and exports `wb_cast_probe`; the GPU probe has not run on an Adreno.

**Files:**
- Create: `src/probe.rs`
- Modify: `src/lib.rs` (`pub mod probe;`), `src/ffi.rs` (the C entry), `src/ranker.rs` (factor the session builder into `pub(crate) fn cpu_session_builder() -> Result<SessionBuilder, Error>` and use it in `load`), `Cargo.toml` (1.7.0), `include/` header if the crate ships one
- Test: `tests/probe.rs`

**Interfaces:**
- `#[no_mangle] pub unsafe extern "C" fn wb_cast_probe(request_json: *const c_char) -> *mut c_char`, released with `wb_cast_free`.
- Request: `{"path":"cpu"|"gpu","graph":"<abs path>","bucket":1024,"hidden":768,"vocab":256,"seed":20261127,"warmups":2,"runs":5, "gpu":{"qnn_gpu":"<abs>","qnn_system":"<abs>","kernel_dir":"<abs>","precision":"fp16"}}` (`gpu` only for `"gpu"`).
- Answer: `{"ok":true,"path":"cpu","first_ms":…,"median_ms":…,"runs_ms":[…],"load_ms":…}` or `{"ok":false,"error":{"code":…,"message":…}}`. Codes: `invalid_request`, `unsupported` (GPU feature not compiled, library pin mismatch), `model_error`.
- The CPU path builds its session with `ranker::cpu_session_builder()` (same device policy, optimisation level, `THREADS`), fills each weight input from an in-crate SplitMix64 stream seeded with `seed`, turned normal (σ = 0.02) by Box–Muller (no new dependency: `rand` is not in Cast's lockfile and builds are offline), and fills `input_ids` with ids in `[0, vocab)`.
- The GPU path opens `ranker_adreno::Bridge` with the same pins the GPU pack checks (QAIRT 2.52's `libQnnGpu.so` and `libQnnSystem.so`), `load`s the DLC at fp16 (`load_ms` is the kernel build), and `execute`s. No pack files are needed.

- [ ] **Step 1: Write the failing tests** (Mac, CPU path, probe from Task 1 copied into `tests/data/probe-cpu.onnx` with its SHA-256 checked):
  - `cpu_probe_times_runs`: `ok`, `runs_ms.len() == 5`, every value > 0.
  - `same_seed_same_inputs`: two calls give identical first output checksum (exposed with `"debug_checksum": true`).
  - `bad_requests_are_refused`: null pointer → null; unknown `path` → `invalid_request`; missing file → `model_error`; `"gpu"` on the Mac → `unsupported`.
  - `ranker_still_loads`: the existing ranker tests pass after the session builder is factored out.
- [ ] **Step 2: Run, expect FAIL** — `cargo test --offline --locked probe`.
- [ ] **Step 3: Implement**; bump to 1.7.0.
- [ ] **Step 4: Run, expect PASS**, then the whole `cargo test`; build the Android library with `gpu,htp`; on `emulator-5580` run the CPU probe through a tiny `examples/probe.rs` pushed with `adb` and record the times in `docs/journal.md`.
- [ ] **Step 5: Commit** `feat[probe]: wb_cast_probe times a one-layer probe through the ranker's CPU session or GPU bridge (1.7.0)`, push.

### Task 3: The JNI entry and the worker (`whisperbook-android` 1.8.0) — done 2026-11-28, `feature/quick-estimate` `46c1b94`

**As built (differs from the plan below):** a separate `ProbeService` declared in the `:import` process, not a probe mode in `ImportService`, so the import's own code and records are untouched; `probeOnWorker` sits in `ImportService.kt` to share `importRequests`, so imports and probes never share the process. The marker is `files/benchmark/estimate-running.json`, apart from part 1's `running.json` (Task 5 reads it). The probe files are not in git (the repository ignores `*.onnx` and native libraries): `assets/benchmark/probe.json` pins them and `scripts/install-probes.sh` copies them in. No stub-library test for a Cast without the symbol; the JNI fallback is the same shape as `warm`'s. On the emulator: 5 of 5, the CPU probe 37.8 ms, and the GPU probe refused by QNN without a crash. The APK is 67.7 MB (57.3 MB at 1.7.9): the DLC.

**Files:**
- Modify: `app/src/main/cpp/bridge.cpp` — `Java_com_whisperbook_modular_NativeBridge_probe(env, obj, jstring request)`: `dlsym("wb_cast_probe")`; absent → `{"ok":false,"error":{"code":"unsupported",…}}`, as `warm` does
- Modify: `NativeComposition.kt` — `external fun probe(request: String): String` on `NativeBridge`
- Modify: `ImportService.kt` — a `mode=probe` intent: runs the given probe requests one by one, writes `files/benchmark/probe-<id>.json` after each (so a crash leaves the finished ones), exits
- Create: `ProbeOnWorker.kt` — `suspend fun NativeComposition.probeOnWorker(requests: List<JSONObject>): List<JSONObject>`: writes `files/benchmark/running.json` `{ "kind":"estimate", "id", "running": <path> }`, starts the worker, waits for exit (`ChapterPipeline.awaitExit(context, "import")`), reads the file; a path with no answer → `{"ok":false,"error":{"code":"crashed"}}`
- Create: `app/src/main/assets/benchmark/probe-cpu.onnx`, `probe_T1024.dlc`, `probe.json` (from Task 1, SHA-256 checked at load)
- Modify: `app/src/main/jniLibs/arm64-v8a/libwhisperbook_cast.so` (Cast 1.7.0, Task 2)
- Modify: `app/build.gradle.kts` (1.8.0 / 114)
- Test: `app/src/androidTest/java/com/whisperbook/modular/ProbeAcceptanceTest.kt`

- [ ] **Step 1: Write the failing device tests:**
  - `cpu_probe_runs_in_the_import_process`: answer `ok`, `median_ms` > 0, the worker's pid differs from the test's.
  - `missing_library_symbol_is_unsupported`: with a stub library lacking the symbol (test-only `dlopen` path), the answer is `unsupported`, no crash.
  - `probe_crash_is_recorded`: a request flagged `"debug_abort": true` (debug builds only) kills the worker; the answer reads `crashed`; `running.json` is gone.
- [ ] **Step 2: Run, expect FAIL** (`ANDROID_SERIAL=emulator-5580`, `-Pandroid.testInstrumentationRunnerArguments.class=…ProbeAcceptanceTest`).
- [ ] **Step 3: Implement**; copy the assets; swap the Cast library.
- [ ] **Step 4: Run, expect PASS**, and the full JVM suite and lint.
- [ ] **Step 5: Commit** `feat: run Cast's one-layer probe in the import worker; 1.8.0`, push.

### Task 4: Estimate rules and the calibration table (1.8.1) — done 2026-11-28, `feature/quick-estimate` `def4055`

**As built (differs from the plan below):** `suggestRanker(rows, downloads)` takes the download sizes; `merge(estimates, full, voices)` takes measured voices as `Measured` rows, since `VoiceResult` comes in Task 7; `stale` takes the saved `EstimateResult`; `Source` gains `NotOnThisPhone`; the JSON tests (`calibration_parses`, `estimate_round_trips`, and the bundled placeholder) are the device test `EstimateJsonTest`, since the JVM tests have no `org.json` and adding it is a download. **The CPU probe runs at Cast's 4 threads for voices too:** the voice ratio carries the thread difference, as long as it holds across phones; Task 8 shows whether it does, and if not, Cast's probe gains a thread count. JVM 440 tests, 0 failures; `EstimateJsonTest` 3 of 3 on the emulator.

**Files:**
- Create: `Estimate.kt`, `app/src/main/assets/benchmark/calibration.json`
- Test: `app/src/test/java/com/whisperbook/modular/EstimateTest.kt`

**Interfaces:**
- `calibration.json`: `{ "version": 1, "probe_version": 1, "paths": { "cast-ranker": {"A024": r, "SDM845": r}, "cast-ranker-gpu": {...}, "voice": {...}, "voice-fr": {...} }, "npu_measured": {"SM8735": 4.6} }`. Version 1 ships with **placeholder ratios marked `"calibrated": false`** until Task 8 fills them; the screen then shows "Not calibrated yet" and no number.
- `internal data class Estimate(val module: String, val seconds: Double?, val low: Double?, val high: Double?, val rtf: Double?, val source: Source, val note: String? = null)`; `enum class Source { Estimated, Measured, NoModel, NotCalibrated, Failed }`
- `internal object Estimates`:
  - `fun ranker(module: String, probeMs: Double?, socModel: String?, table: Calibration): Estimate` — CPU/GPU: probe × ratios as in the refinements; NPU: `npu_measured[socModel]` as `Estimated` with `low == high`, else `NoModel`.
  - `fun voice(module: String, probeMs: Double?, table: Calibration): Estimate` — gives `rtf`.
  - `fun systemVoice(generationS: Double, audioS: Double): Estimate` — `Measured`.
  - `fun merge(estimates: List<Estimate>, full: BenchmarkResult?, voices: VoiceResult?): List<Estimate>` — a measured row replaces its estimate.
  - `fun suggestRanker(rows: List<Estimate>): Suggestion?` — the lowest `seconds`; when its range overlaps the next one's, the smaller download of the two with "about the same".
  - `fun suggestVoice(rtf: Double?): VoiceAdvice` — `≤ 0.5` `Neural`, `≤ 1.0` `NeuralPrepareAhead`, else `SystemVoice`; null → `Unknown`.
  - `fun stale(saved: JSONObject, table: Calibration): Boolean` — `calibration_version` differs.

- [ ] **Step 1: Write the failing tests:** `cpu_estimate_uses_mean_ratio_and_widened_range`, `gpu_on_sdm845_loses_to_cpu` (6T-shaped numbers → CPU suggested), `npu_on_sm8735_is_the_measurement`, `npu_elsewhere_is_no_model`, `no_ratio_no_estimate`, `uncalibrated_shows_no_number`, `measured_replaces_estimate`, `overlap_prefers_smaller_download` (GPU 325 MB vs CPU 605 MB), `voice_thresholds` (0.5 → Neural, 0.51 → PrepareAhead, 1.0 → PrepareAhead, 1.01 → SystemVoice), `old_calibration_is_stale`, `estimate_round_trips` (JSON).
- [ ] **Step 2: Run, expect FAIL** (`--tests '*EstimateTest'`).
- [ ] **Step 3: Implement**; bump.
- [ ] **Step 4: Run, expect PASS**, full JVM suite and lint.
- [ ] **Step 5: Commit** `feat: quick estimate rules: probe times to estimates, ranges and suggestions; 1.8.1`, push.

### Task 5: The quick estimate runner (1.8.2) — done 2026-11-28, `feature/quick-estimate` `1a53d00`

**As built (differs from the plan below):** no speech seam (the device tests use the phone's engine), and the probe call is the one seam, so a test can crash the worker; the system voice is one row over the languages the engine speaks offline, a first take per language uncounted, its seconds in the note; `EstimateResult` keeps each probe's median ms (`probe_ms`), which Task 8's calibration and Task 6's request need while the table is a placeholder; `QuickEstimate.recover` is separate from `BenchmarkRunner.recover` and only clears files, since nothing in the library changed. On the emulator: CPU probe 37.1 ms; system voice 0.30 s for 41.9 s of audio (real-time factor 0.008).

**Files:**
- Create: `QuickEstimate.kt` — `internal class QuickEstimate(host: NativeComposition, packs: ModelPacks, tts: suspend (String, File) -> Unit = …)` with `suspend fun run(onProgress: (String) -> Unit): EstimateResult` and `fun last(): EstimateResult?` (`files/benchmark/estimate.json`, with app version, calibration version, time)
- Modify: `BenchmarkRunner.kt` — `recover()` also handles `running.json` of kind `estimate` (marks the running path `Failed`, deletes the file; there is nothing else to restore)
- Modify: `PreparationService.kt` only if the system-voice `synthesize` helper must be shared; otherwise copy its 15 lines into `QuickEstimate` with `KEY_FEATURE_NETWORK_SYNTHESIS = "false"`
- Create: `app/src/main/assets/benchmark/voice-sentences.json` — three English and three French sentences from `bench/voice-engines/texts.json` (public domain)
- Test: `app/src/androidTest/java/com/whisperbook/modular/QuickEstimateAcceptanceTest.kt`

**Steps of a run:** refuse when `busyReason` is non-null (part 1's rule) → CPU probe and, where `gpuDevice(socMaker)`, GPU probe in one `probeOnWorker` call → the system voice on the three sentences of each language the phone's engine supports (`isLanguageAvailable`), timed, audio length read from the WAV header, files deleted → `Estimates` → save.

- [ ] **Step 1: Write the failing device tests:**
  - `quick_estimate_changes_nothing`: snapshot `library/` (names, sizes, mtimes), `selection.json`, the open book and `opened_at`, then run; all equal afterwards; no file added under `library/models/`; `TrafficStats.getUidTxBytes` unchanged within 1 KB.
  - `estimate_is_saved_and_reloaded`.
  - `system_voice_is_measured`: the emulator's engine gives a `Measured` row with `rtf` > 0 for English.
  - `refuses_while_preparing`.
  - `probe_crash_is_recorded` (as in Task 3, through the runner: CPU and voice rows still present).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**; bump.
- [ ] **Step 4: Run, expect PASS**; full suite and lint.
- [ ] **Step 5: Commit** `feat: quick estimate runner: probes in the worker, system voice timed, nothing changed; 1.8.2`, push.

### Task 6: The screen and the request (1.8.3) — done 2026-11-28, `feature/quick-estimate` `0bb0a55`

**As built:** as planned, plus `EstimateSession` (the process-wide run, as `BenchmarkSession`; the two refuse each other) and a "while estimating" line instead of a cancel button, since a run takes seconds. An NPU with no model reads "No model for this phone yet" even when not installed. Previews: `benchmark-estimate`, `benchmark-estimate-gpu-loses`, `benchmark-mixed`, `benchmark-estimating`. Looked at on the emulator in light and night, and one real run through Settings. 455 JVM tests; device tests as before.

**Files:**
- Modify: `ui/BenchmarkScreen.kt`, `BenchmarkSession.kt`, `NpuRequest.kt`, `res/values/strings.xml`, `debug/…/PreviewActivity.kt` (previews `benchmark-estimate`, `benchmark-estimate-gpu-loses`, `benchmark-mixed`)
- Test: `app/src/test/java/com/whisperbook/modular/ui/BenchmarkScreenTest.kt`, `NpuRequestTest.kt`

**What changes:** two buttons ("Quick estimate", "about 15 s · no download"; "Full benchmark", "installed packs only · a few minutes", which also fixes part 1's "about a minute" note); the results list grows a **Voice** group; every figure carries "estimate" or "measured"; a **Suggested** block with one action per line: "Open Offline models" (scrolls to the pack), "Use the system voice for new books" / "Use neural voices for new books" (`ModelPacks.select("voice"…)`, `("voice-fr"…)`, only after the tap). The request body adds the estimate lines, each ending "(estimate)".

- [ ] **Step 1: Write the failing tests:** `rows_label_estimate_and_measured`, `uncalibrated_row_has_no_number`, `suggestion_offers_download_not_install`, `voice_advice_wording` (three thresholds), `request_body_marks_estimates` (and still no book fields), `full_button_note_is_not_a_minute`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**; bump.
- [ ] **Step 4: Run, expect PASS**; look at the three previews on `emulator-5580`, light and night, and a real run there (screenshots in `VERIFICATION.md`).
- [ ] **Step 5: Commit** `feat: Benchmark screen: quick estimate, voice rows, suggestions; 1.8.3`, push.

### Task 7: Voice in the full benchmark (1.8.4) — done 2026-11-28, `feature/quick-estimate` `d354ba1`

**As built:** as planned; the tally is `synthesis_ms` and `audio_ms` in `preparation.json`; the JSON tests are device tests (`BenchmarkVoiceAcceptanceTest`). On the emulator the phone's own voice made 51.7 s of audio in 0.72 s. **English neural voice, checked (1.8.5, owner's "Yes, use them"):** the old project's files installed on `emulator-5580`; Supertonic 3 made 62.9 s of audio in 8.04 s (0.128). **Open:** the French voices (a 134 MB download, not asked for yet).

**Files:**
- Modify: `BenchmarkRunner.kt` — after the ranker packs, for each installed voice pack among `voice`, `voice-fr`: import `assets/benchmark/voice-sample-<lang>.txt` with that pack selected and Cast set to rules (as `NeuralIntegrationTest` does), run `PreparationService` to `ready` (timeout 5 min), read the synthesis time and the takes' audio seconds, delete the book with `LibraryDeletion.delete`. The system voice is always run the same way with both packs off. The marker records each voice sample's book id as it appears, as part 1 does for ranker samples.
- Modify: `PreparationService.kt` — a per-run tally of `voice.synthesize` milliseconds written into `preparation.json` as `"synthesis_ms"` (release builds too; no text, no ids)
- Create: `assets/benchmark/voice-sample-en.txt`, `voice-sample-fr.txt` — about ten sentences each (*Pride and Prejudice*, *Le Comte de Monte-Cristo*), no Gutenberg header
- Modify: `Benchmark.kt` — `VoiceResult(module, generationS, audioS, state)` in `BenchmarkResult` (JSON keeps reading part 1's `last.json`)
- Test: `BenchmarkTest.kt` (JVM), `BenchmarkAcceptanceTest.kt` (device)

- [ ] **Step 1: Write the failing tests:** JVM `old_last_json_still_parses`, `voice_result_round_trips`; device `voice_step_measures_the_system_voice`, `voice_step_leaves_no_book` (library and selection unchanged), `voice_step_recovers_after_kill` (kill during preparation → next launch: no sample, selection back), `voice_packs_run_after_rankers`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**; bump.
- [ ] **Step 4: Run, expect PASS** (the neural voice cases need the voice packs on the emulator; ask the owner before importing them, per the standing rule on packs).
- [ ] **Step 5: Commit** `feat: the full benchmark times voice generation with each installed voice and the system voice; 1.8.4`, push.

### Task 8: Calibration on the owner's phones (1.8.6; 1.8.5 went to Task 7's record) — done 2026-11-28 on the A024 only, `feature/quick-estimate` `2f30fac`

**As built (differs from the plan below):** the owner chose the A024 alone ("use only the a024"), so one ratio per path and no check on a second phone. "Cold" was the app force-stopped and the phone idle 10 minutes, not a reboot, which would turn wireless debugging off; the phone ran on battery. The table is version 2, not 1, so an estimate saved with the placeholder reads as stale. `npu_measured` became 4.3 s, the median of these rounds. No `voice-fr` ratio (pack not on the phone). The GPU pack had to be imported again, its marker having been written by the unmerged `feature/gpu-pack-download` build. Ratios: CPU 0.072095, GPU 0.55681, Supertonic 3 0.002472. Acceptance passes on the A024: worst error 6.7 % leaving one round out (NPU −23 % against its slowest round), same suggestions from estimate and measurement. 455 JVM tests; `EstimateJsonTest` 3 of 3 and `QuickEstimateAcceptanceTest` 7 of 7 on the emulator. Record: Android `VERIFICATION.md` 1.8.6; the design's "Built" and "Left after the build".

**Needs:** the A024 and the 6T, unlocked, charging, no story preparing; on each, the CPU ranker pack, the GPU pack where it fits, and both voice packs installed (the 6T has the CPU pack; the GPU pack goes in by `ModelPacks.import` as on 2026-11-26; the voice packs need the owner's approval to download or import).

- [ ] **Step 1:** On each phone, from cold (rebooted, 10 min idle), three times: Quick estimate, then Full benchmark. Pull `estimate.json` and `last.json` each time.
- [ ] **Step 2:** Compute per path r = full ÷ probe (median of three) per phone; write `calibration.json` version 1 with `"calibrated": true`; bump.
- [ ] **Step 3: Acceptance** (design): on each phone, every estimate within ±30 % of the full result, and the same suggested ranker pack and voice advice. If not, **stop and report to the owner** with the numbers; do not tune the ratios to pass.
- [ ] **Step 4:** Record in `VERIFICATION.md` and in rune `docs/plan/2026-11-27-quick-estimate-design.md` ("Built" and "Left after the build"), with what is not shown: the error on a third phone.
- [ ] **Step 5: Commit** `docs: quick estimate calibrated on the A024 and the 6T; 1.8.5`, push.

## After the plan

Merging Cast 1.7.0 and Android 1.8.x into their `develop`/`main` waits for the owner, as part 1 did.
