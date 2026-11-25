# Benchmark Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Benchmark screen under Settings → App that times each ranker pack on this phone, offers the fastest for new books, and opens an email draft asking for an NPU (or faster) model.

**Architecture:** Pure rules (which packs run, the recommendation, agreement, the request text) live in JVM-tested Kotlin objects. A runner imports one bundled single-chapter sample per pack through the existing `importOnWorker` (so Cast runs in the `:import` process), deletes it, and restores the listener's open book and pack selection; a marker file makes a crashed run recoverable at the next launch. A Compose screen drives it.

**Tech Stack:** Kotlin, Jetpack Compose, `org.json`, JUnit 4, AndroidX test. Worktree `wb-worktrees/android-benchmark`, branch `feature/benchmark` from `origin/develop` c795b9a (1.6.36).

**Spec:** `docs/plan/2026-11-25-benchmark-design.md` (same folder).

## Global Constraints

- Every commit bumps `versionName`/`versionCode` in `app/build.gradle.kts`: Task 1 → 1.7.0 (104), then +0.0.1 and +1 per commit.
- Build and test with `scripts/build-android.sh testDebugUnitTest lintDebug assembleDebug assembleDebugAndroidTest --offline` from the worktree. Lint must stay at 0 errors.
- Device work only on `emulator-5580` (`ANDROID_SERIAL=emulator-5580`). Never run on the owner's phone without their go-ahead.
- The NPU pack is never run unless `CastRouting.npuDevice(CastRouting.deviceSoc())`.
- The request carries no book text, title, character name or path. The owner's address comes only from `local.properties` key `npu.request.email`.
- Copy follows `res/values/strings.xml`'s tone: plain sentences, no exclamation marks, curly apostrophes (’).
- After each commit: `git push backup feature/benchmark` if a `backup` remote exists, else `git push origin feature/benchmark` (origin is private).

## Review Focus

1. The app is killed or `:import` crashes mid-run → on the next launch the sample book is gone, the selection and open book are back, and the crashed pack shows "Stopped unexpectedly" (Task 3, `recover_after_kill`).
2. No book was open when the run started → afterwards no book is open, not the sample (Task 3, `no_open_book_stays_none`).
3. A pack fails with `ProcessorFailure` or runs out of storage → it is recorded as failed, the next pack still runs, cleanup still runs (Task 3, `failed_pack_does_not_stop_the_others`; Task 1, `recommendation_skips_failed`).
4. `selection.json` did not exist before the run → it does not exist after (Task 3, assertion in `library_unchanged_after_run`).
5. Android < 12 (`SOC_MODEL` null) → CPU (and no GPU), and the request reads "Request a faster model", naming the SoC as "unknown" (Task 1 and Task 2 tests).

## Refinements of the design, made here

- **One chapter.** The sample is one chapter, so the import itself attributes all of it in `:import`; no `preparePendingChapter` runs in the UI process. The timed figure is the whole import.
- **Applying keeps slower fallbacks.** `CastRouting.module` prefers NPU, then GPU, then CPU among selected installed packs. "Use … for new books" turns off only the packs ranked above the recommended one and turns the recommended one on; slower ones stay as fallbacks.
- **No GPU renderer name** in the request (the design allowed dropping it).

---

### Task 1: Benchmark rules (1.7.0)

**Files:**
- Create: `app/src/main/java/com/whisperbook/modular/Benchmark.kt`
- Modify: `app/build.gradle.kts` (version 1.7.0 / 104)
- Test: `app/src/test/java/com/whisperbook/modular/BenchmarkTest.kt`

**Interfaces:**
- Produces:
  - `internal enum class PackState { Done, Failed, NotInstalled, NotOnThisPhone }`
  - `internal data class PackResult(val module: String, val state: PackState, val seconds: Double? = null, val agreement: Double? = null, val error: String? = null)`
  - `internal data class BenchmarkResult(val results: List<PackResult>, val appVersion: String, val finishedAt: Long)` with `fun json(): JSONObject` and `companion fun parse(json: JSONObject): BenchmarkResult`
  - `internal object Benchmark`:
    - `val ORDER = listOf(CastRouting.RANKER, CastRouting.RANKER_GPU, CastRouting.RANKER_NPU)` (CPU first: it is the reference)
    - `fun plan(socModel: String?, socMaker: String?, installed: (String) -> Boolean): List<PackResult>`: one entry per `ORDER` module; `NotOnThisPhone` when it does not fit (GPU needs `gpuDevice(socMaker)`, NPU needs `npuDevice(socModel)`), else `NotInstalled` when `!installed`, else `PackState.Done` with null seconds meaning "to run".
    - `fun toRun(plan: List<PackResult>): List<String>`: the modules whose state is `Done` with null seconds.
    - `fun agreement(reference: Map<String, String>, other: Map<String, String>): Double?`: share of `reference` keys whose value is equal in `other`; null when `reference` is empty.
    - `fun recommend(results: List<PackResult>): String?`: the `Done` module with the lowest `seconds`, ties to the earlier in `ORDER`; null when none.
    - `fun selectionFor(best: String): Map<String, Boolean>`: `best` → true; modules after `best` in `ORDER` (faster-preferred ones) → false; earlier ones absent from the map (left as they are).

- [ ] **Step 1: Write the failing tests** in `BenchmarkTest.kt`:
  - `plan_on_sm8735_runs_all_installed`: `plan("SM8735","QTI"){true}.map{it.state}` == `[Done, Done, Done]`, `toRun(...)` == `ORDER`.
  - `plan_on_other_qualcomm_skips_npu`: `plan("SM8650","QTI"){true}` → NPU `NotOnThisPhone`, GPU `Done`.
  - `plan_before_android_12_is_cpu_only`: `plan(null,null){true}` → CPU `Done`, GPU and NPU `NotOnThisPhone`.
  - `plan_marks_missing_packs`: installed only CPU on SM8735 → GPU and NPU `NotInstalled`.
  - `agreement_counts_equal_spans`: ref `{a:"x",b:"y",c:"z",d:"w"}`, other `{a:"x",b:"y",c:"q"}` → `0.5`; empty ref → `null`.
  - `recommendation_is_fastest_done`: CPU 40.0, GPU 18.0, NPU Failed → `RANKER_GPU`.
  - `recommendation_skips_failed`: all Failed → `null`.
  - `selection_keeps_slower_fallbacks`: `selectionFor(RANKER_GPU)` == `{RANKER_GPU:true, RANKER_NPU:false}`; `selectionFor(RANKER)` == `{RANKER:true, RANKER_GPU:false, RANKER_NPU:false}`.
  - `result_round_trips`: `BenchmarkResult.parse(r.json()) == r` for a mixed result.

- [ ] **Step 2: Run, expect FAIL** — `scripts/build-android.sh testDebugUnitTest --offline --tests '*BenchmarkTest'`: unresolved `Benchmark`.
- [ ] **Step 3: Implement** `Benchmark.kt` as in Interfaces; bump the version to 1.7.0 / 104.
- [ ] **Step 4: Run, expect PASS** (same command), then the full `testDebugUnitTest lintDebug`.
- [ ] **Step 5: Commit** `feat: benchmark rules: which ranker packs run, the fastest, and agreement; 1.7.0`, push.

### Task 2: The NPU request (1.7.1)

**Files:**
- Create: `app/src/main/java/com/whisperbook/modular/NpuRequest.kt`
- Modify: `app/build.gradle.kts` (BuildConfig field, release check, version)
- Test: `app/src/test/java/com/whisperbook/modular/NpuRequestTest.kt`

**Interfaces:**
- Consumes: `BenchmarkResult`, `PackResult`, `PackState` (Task 1).
- Produces:
  - `internal enum class RequestKind { Npu, Faster }`
  - `internal data class DeviceFacts(val manufacturer: String, val model: String, val socMaker: String?, val socModel: String?, val sdk: Int, val abis: List<String>, val appVersion: String, val appCode: Int)` with `companion fun read(): DeviceFacts` (from `Build` and `BuildConfig`)
  - `internal object NpuRequest`:
    - `fun shown(socModel: String?): Boolean = !CastRouting.npuDevice(socModel)`
    - `fun kind(socMaker: String?): RequestKind` — `Npu` iff `socMaker == "QTI"`
    - `fun subject(facts: DeviceFacts): String` — `"NPU model request: <socModel> (<socMaker>)"` for `Npu`, `"Faster model request: <socModel> (<socMaker>)"` for `Faster`; null fields print `unknown`
    - `fun body(facts: DeviceFacts, last: BenchmarkResult?): String` — lines `Phone: <manufacturer> <model>`, `SoC: <socModel> (<socMaker>)`, `Android SDK: <sdk>`, `ABIs: <comma list>`, `App: <appVersion> (<appCode>)`, then one line per pack `<module>: <seconds> s, <agreement %> same answers` / `failed` / `not installed` / `not on this phone`, or `No benchmark run yet.`; for `Faster` one line `This phone has no NPU or GPU support in Whisperbook yet.`; last line `You can add anything before sending.`
    - `fun intent(address: String, facts: DeviceFacts, last: BenchmarkResult?): android.content.Intent` — `ACTION_SENDTO`, `mailto:` + address (empty → bare `mailto:`), `EXTRA_EMAIL`, `EXTRA_SUBJECT`, `EXTRA_TEXT`
- Gradle: read `npu.request.email` from `rootProject.file("local.properties")` (absent → empty) into `buildConfigField("String", "NPU_REQUEST_EMAIL", …)`; fail `preReleaseBuild` with "Set npu.request.email in local.properties before building a release." when blank.

- [ ] **Step 1: Write the failing tests:**
  - `request_shown_off_measured_npus`: `shown("SM8735")` false; `shown("SM8650")`, `shown(null)` true.
  - `kind_by_maker`: `"QTI"` → `Npu`; `"Google"`, `"Samsung"`, `null` → `Faster`.
  - `subject_names_soc`: Qualcomm facts → `"NPU model request: SM8650 (QTI)"`; null SoC, null maker → `"Faster model request: unknown (unknown)"`.
  - `body_lists_facts_and_results`: contains `"SoC: SM8650 (QTI)"`, `"cast-ranker: 41.2 s"`, `"cast-ranker-gpu: 18.7 s, 99 % same answers"`, `"cast-ranker-npu: not on this phone"`, ends with `"You can add anything before sending."`.
  - `body_without_benchmark`: `last = null` → contains `"No benchmark run yet."`.
  - `faster_body_says_no_support`: maker `"Google"` → contains `"no NPU or GPU support"`.
  - `body_has_no_book_fields`: body contains none of `"title"`, `"/data/"`, `"book"`.
- [ ] **Step 2: Run, expect FAIL** (`--tests '*NpuRequestTest'`).
- [ ] **Step 3: Implement** `NpuRequest.kt`, the Gradle field and release check; bump to 1.7.1 / 105. (`intent()` is not JVM-tested; it needs `android.net.Uri`.)
- [ ] **Step 4: Run, expect PASS**; also run `scripts/build-android.sh assembleRelease --offline` with no key and see the release check message, then confirm `assembleDebug` still builds.
- [ ] **Step 5: Commit** `feat: NPU or faster-model request as an email draft; 1.7.1`, push.

### Task 3: The runner, the sample, recovery (1.7.2)

**Files:**
- Create: `app/src/main/assets/benchmark/sample.txt` — one chapter of *Pride and Prejudice* (public domain; e.g. chapters 1–2 joined with no chapter heading, no Project Gutenberg header or footer). Check it imports as exactly one chapter plan.
- Create: `app/src/main/java/com/whisperbook/modular/BenchmarkRunner.kt`
- Test: `app/src/androidTest/java/com/whisperbook/modular/BenchmarkAcceptanceTest.kt`

**Interfaces:**
- Consumes: `Benchmark`, `PackResult`, `BenchmarkResult` (Task 1); `NativeComposition.importOnWorker`, `currentBookId()`, `savedBook(id)`, `openBook(id)`, `persist(book)`, `deleteBook(id)`, `workersRunning()`, `objectFile(ref)`; `ModelPacks.selected/select/installed`.
- Produces `internal class BenchmarkRunner(private val host: NativeComposition, private val packs: ModelPacks, private val importSample: suspend (module: String, bytes: ByteArray) -> String = { _, b -> host.importOnWorker("Benchmark sample", b, "text/plain", "en").getString("id") })` (the seam lets a test make one pack fail):
  - `val dir: File` = `files/benchmark/`; marker `running.json`; last result `last.json`
  - `fun last(): BenchmarkResult?`
  - `fun busyReason(playing: Boolean): String?` — `"Pause listening first."` when `playing`; `"Wait for the current preparation to finish."` when `host.workersRunning()`; else null
  - `suspend fun run(modules: List<String> = Benchmark.toRun(plan()), onProgress: (module: String) -> Unit = {}): BenchmarkResult`, with `fun plan(): List<PackResult>` = `Benchmark.plan(CastRouting.deviceSoc(), CastRouting.deviceSocManufacturer(), packs::installed)` — writes the marker (`open_book_id`, `opened_at`, `selection` as the raw file text or null, `samples` list, `running` module), then for each `Benchmark.toRun` module: select only that module among `Benchmark.ORDER`, time `importSample(module, bytes)` (the default leaves the route null: always local), record the sample id in the marker before deleting it, read its decisions, `host.deleteBook(id)`; a thrown exception other than `CancellationException` records `Failed` with its message. Agreement vs the CPU run's decisions. Cleanup in `finally` under `NonCancellable`: `restore()`. Writes `last.json`, deletes the marker.
  - `fun restore()` — deletes any listed sample still in the library, writes the saved selection back (deleting the file when it was absent), reopens the saved book via `openBook` then `persist(savedBook(id).put("opened_at", saved))`; when no book was open, leaves none open.
  - `fun recover(): Boolean` — if the marker exists: `restore()`, writes `last.json` with the `running` module `Failed` / `"Stopped unexpectedly"`, deletes the marker; returns true.
  - `internal fun decisions(bookId: String): Map<String, String>` — span id → `"<speaker_kind>|<candidate labels>"`, read as `RankerAcceptanceTest` reads them.
- Call `BenchmarkRunner(...).recover()` off the main thread at app start, before the library is first read (`ReaderHost`'s startup `LaunchedEffect`).

- [ ] **Step 1: Write the device tests** (assume the CPU pack is installed; skip otherwise):
  - `library_unchanged_after_run`: open a small book first (import any short text); record book ids, open id, its `opened_at`, `selection.json` bytes or absence; `run{}`; assert all four are unchanged and `last()` has CPU `Done` with seconds > 0.
  - `no_open_book_stays_none`: archive-free state with no open book → after `run{}`, `currentBookId()` is null.
  - `recover_after_kill`: write a marker naming a just-imported sample and `running = cast-ranker`; `recover()` → sample gone, open book restored, `last()` CPU `Failed` with `"Stopped unexpectedly"`.
  - `failed_pack_does_not_stop_the_others`: a runner whose `importSample` throws `IllegalStateException("forced")` for `cast-ranker-gpu` and delegates otherwise; `run(listOf(RANKER, RANKER_GPU))` → GPU `Failed` with `"forced"`, CPU `Done`; library unchanged.
  - `sample_is_one_chapter`: the imported sample's `chapter_plans` length is 1.
- [ ] **Step 2: Run, expect FAIL** — `ANDROID_SERIAL=emulator-5580 scripts/build-android.sh connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=com.whisperbook.modular.BenchmarkAcceptanceTest`.
- [ ] **Step 3: Implement** the runner, the asset and the startup `recover()` call; bump to 1.7.2 / 106.
- [ ] **Step 4: Run, expect PASS**; note the CPU seconds on the emulator.
- [ ] **Step 5: Commit** `feat: benchmark runner: one sample per pack in the import worker, library restored, crash recovery; 1.7.2`, push.

### Task 4: The Benchmark screen (1.7.3)

**Files:**
- Create: `app/src/main/java/com/whisperbook/modular/ui/BenchmarkScreen.kt`
- Modify: `ui/Navigation.kt` (`Screen.Benchmark`, stack `Home, Settings, Benchmark`, in `appScreens`), `ui/SettingsScreen.kt` (row below Offline models; `SettingsActions.onBenchmark`), `ui/ReaderHost.kt` (state, wiring, mail intent), `res/values/strings.xml`
- Test: `app/src/test/java/com/whisperbook/modular/ui/BenchmarkScreenTest.kt`, extend the existing navigation test in `ui/SettingsAndWorkTest.kt`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces:
  - `internal data class BenchmarkModel(val phone: String, val running: String?, val busy: String?, val rows: List<BenchmarkRow>, val best: String?, val request: RequestKind?, val noMailApp: Boolean)`
  - `internal data class BenchmarkRow(val title: String, val value: String, val agreement: String?)`
  - `internal object BenchmarkRows { fun build(plan: List<PackResult>, last: BenchmarkResult?, titles: (String) -> String): List<BenchmarkRow> }` — `value`: `"41.2 s"`, `"Failed"`, `"Not installed"`, `"Not on this phone"`, or `"Not run yet"`; `agreement`: `"reference"` for CPU, `"99 % same answers"` otherwise, null when absent
  - `internal class BenchmarkActions(val onBack: () -> Unit, val onRun: () -> Unit, val onCancel: () -> Unit, val onUse: (String) -> Unit, val onRequest: () -> Unit, val onCopy: () -> Unit)`
- Copy (strings.xml): `settings_benchmark` "Benchmark"; `settings_benchmark_note` "Find the fastest way to understand characters on this phone."; `benchmark_run` "Run benchmark"; `benchmark_run_note` "About a minute. Your open story closes and reopens where you were."; `benchmark_use` "Use %1$s for new books"; `benchmark_request_npu` "Request an NPU model"; `benchmark_request_faster` "Request a faster model for this phone"; `benchmark_request_note_npu` "This phone’s NPU has no model yet. Ask for one and we will look into building it."; `benchmark_request_note_faster` "This phone has no faster model yet. Ask for one and we will look into it."; `benchmark_no_mail` "No mail app can send this. Copy the report instead."; `benchmark_copy` "Copy report"; `benchmark_no_address` "Add an address before sending."
- Behaviour in `ReaderHost`: Run refuses with `busyReason(playing)` shown on the screen; runs in a coroutine on `Dispatchers.IO` holding `KeepAwake.of(context, "benchmark")`; Cancel cancels that job; Use applies `Benchmark.selectionFor(best)` through `modelPacks.select` and bumps `packsChanged`; Request starts `NpuRequest.intent(BuildConfig.NPU_REQUEST_EMAIL, DeviceFacts.read(), runner.last())`, catching `ActivityNotFoundException` → `noMailApp = true`; Copy puts `NpuRequest.body(...)` on the clipboard.

- [ ] **Step 1: Write the failing JVM tests:**
  - `rows_before_any_run`: plan CPU Done-to-run, GPU NotInstalled, NPU NotOnThisPhone, `last = null` → values `["Not run yet","Not installed","Not on this phone"]`.
  - `rows_after_run`: last CPU 41.2, GPU 18.7 @ 0.99 → `"41.2 s"` / `"reference"`, `"18.7 s"` / `"99 % same answers"`.
  - `benchmark_sits_under_settings`: `Navigation.stackFor(Screen.Benchmark) == listOf(Home, Settings, Benchmark)`; `Navigation.without(stack, story = false)` keeps it.
- [ ] **Step 2: Run, expect FAIL** (`--tests '*BenchmarkScreenTest' --tests '*SettingsAndWorkTest'`).
- [ ] **Step 3: Implement** the screen (reuse `PageHeader`, `Hairline`, `Type`, `Measure`, `wb` like `ModelsScreen`), the row, navigation and wiring; bump to 1.7.3 / 107.
- [ ] **Step 4: Run** the full `testDebugUnitTest lintDebug assembleDebug assembleDebugAndroidTest --offline`, expect 0 failures, 0 lint errors.
- [ ] **Step 5: Commit** `feat: Benchmark screen under Settings with the request button; 1.7.3`, push.

### Task 5: Check on the emulator and record it

- [ ] **Step 1:** Install the 1.7.3 debug APK on `emulator-5580`; open Settings → Benchmark; screenshot before a run, during it, after it, the Use tap, and the Request tap (a mail app or the no-mail message). Inspect each screenshot.
- [ ] **Step 2:** Confirm the library and open story are as before the run.
- [ ] **Step 3:** Add a dated 1.7.0–1.7.3 entry to `VERIFICATION.md` (commands, JVM count, lint, device tests run, what was not checked: GPU and NPU runs need the owner's phone). Bump to 1.7.4 / 108, commit `docs: verification of the benchmark (1.7.0–1.7.3); 1.7.4`, push.
- [ ] **Step 4:** Record the step in the rune design (a "Built" line under the design's Why), commit on `design/benchmark`, push.
