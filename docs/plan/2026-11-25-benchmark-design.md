# Benchmark: the best Cast pack for this phone, and an NPU request by email

Written 2026-11-25. Paths are relative to `/Users/chakib/Documents/code/ai/`. Each statement is marked **measured**, **decided** (by the owner), **proposed** (my call, open to correction), or **unknown**, as in `whisperbook-speaker-model/HANDOFF.md`.

Approved by the owner on 2026-11-25.

**Built** 2026-11-25 on whisperbook-android `feature/benchmark` (1.7.0–1.7.5, `f2b7551`..`494c55b`, from develop 1.6.36; 1.7.5 holds the whole-branch review fixes), checked on emulator-5580 (CPU pack only) and on the owner's A024 (1.7.6 record: CPU 8.9 s, NPU 4.6 s, 99.3 % same answers; GPU pack not installed there); see that branch's `VERIFICATION.md`. Not merged. The GPU pack has not run on a phone.

## Why

**Decided (owner):** a Benchmark feature in the Android app proposes the best settings for the phone it runs on, and gives the listener a button to ask for an NPU model for their phone. The owner receives that request.

Today the NPU pack runs only on SoCs listed in `CastRouting.NPU_SOCS` (`setOf("SM8735")`, **measured**), because its context binaries are built for the v73 HTP and QAIRT 2.44. Every other phone uses the GPU or CPU ranker without being told why it is slower, and the owner has no way to learn which phones people want supported. The benchmark tells the listener what is fastest on their phone. The request tells the owner which SoC to build context binaries for next.

## Goals

1. The listener can run a benchmark from Settings, see how long each ranker pack takes on this phone, and apply the fastest with one tap.
2. On a phone whose SoC is not in `NPU_SOCS`, the listener can ask for an NPU model, and the owner receives the phone's facts and its benchmark results.
3. The numbers come from the same code path an import uses, so they predict real imports.

## Non-goals

- Voice settings. The app offers no accelerator choice for Voice. **Proposed.**
- Benchmarking on a paired Companion server.
- Running the NPU pack on a SoC that is not in `NPU_SOCS`. Its v73 context binaries may fail or crash on another HTP.
- Building the requested NPU model. That stays a manual job for the owner in `whisperbook-speaker-model/bench/htp` and Cast.

## Anti-goals

The work fails, even if it runs, if any of these happens:

- The benchmark leaves a book, a reading position or a selection change in the listener's library that they did not ask for.
- The request sends anything without the listener pressing Send in their own mail app, or carries book text, titles or character names.
- The owner's address is written into the public source.
- The NPU pack is tried on an unmeasured SoC.

## Approaches

**Decided (owner):** approach 1.

1. **Run Cast on a short bundled passage (chosen).** Import a bundled public-domain passage through the real import under each pack that is installed and fits this phone, timing it. This measures exactly what an import does and reuses `NativeComposition.importOnWorker` and `preparePendingChapter`, which `RankerAcceptanceTest` already drives this way. Cost: it covers only installed packs and takes tens of seconds.
2. Recommend from device facts only (`NPU_SOCS`, Qualcomm means GPU). It is instant, but it cannot tell whether the GPU beats the CPU on a given phone. Rejected.
3. A standalone native timing test in the app, based on `bench/htp`. It gives pure encoder numbers, but adds native code that loads models differently from Cast, so results can disagree with imports. Rejected.

**Decided (owner):** the request is an **email draft**. The app opens the phone's mail app with the report filled in and the owner's address in To, and the listener presses Send. Rejected: a prefilled GitHub issue (needs a public repository and an account) and a hosted endpoint (needs a service and a privacy notice).

## The design

### 1. Where it lives

**Proposed:** a new **Benchmark** row on Settings → App, below "Offline models", opening a Benchmark screen. Its note: "Find the fastest way to understand characters on this phone."

```
Benchmark
  This phone: Snapdragon SM8650 (QTI) · Android 15

  [ Run benchmark ]            ~1 minute, keeps the screen on

  Results                                   seconds   same answers
  English speaker ranker (CPU)              41.2      reference
  English speaker ranker (GPU)              18.7      99 %
  English speaker ranker (NPU)              not available on this phone
  ─────────────────────────────────────────
  Fastest: GPU                           [ Use GPU for new books ]

  NPU model for this phone
  This phone's NPU has no model yet. Ask for one and we will
  look into building it.          [ Request an NPU model ]
```

### 2. Running the benchmark

**Proposed:**

- The sample is a few short public-domain chapters bundled in `assets/benchmark/sample.txt`, sized so the CPU pack takes about 30 s on the reference phone (SM8735). The builder measures and trims it. The plain text carries no Project Gutenberg licence header.
- The packs run are those that are installed and fit this phone: CPU always; GPU when `gpuDevice(SOC_MANUFACTURER)`; NPU only when `npuDevice(SOC_MODEL)`. A pack that is not installed is listed as "Not installed. Install it from Offline models to include it."
- Each pack's run imports the sample once, with that pack selected, then prepares its remaining chapters, as `RankerAcceptanceTest.importAnEnglishBookUnderOnePath` does. The time reported is the whole run, import and chapters, wall-clock.
- **Library isolation (anti-goal 1). Decided (owner): close and reopen.** `preparePendingChapter` only prepares the open book, and `NativeComposition.persist` makes an import the open book. So the benchmark records which book is open and its `opened_at`, runs, deletes each sample book with `LibraryDeletion.delete` as soon as its run ends (including on failure or cancel), then reopens the listener's book with `openBook` and puts its `opened_at` back, so the library order does not change. The listener's pack selection (`library/models/selection.json`) is restored, as the test does. **Accepted cost:** reopening clears that book's playlist and preparation record, so voice preparation for its next chapters starts again. Rejected: a separate library home, because `files/library` is fixed and the import worker, preparation, playback, model packs and `conductor.sqlite` all depend on it.
- The benchmark refuses to start during playback, an import or preparation, saying which. **Proposed.**
- **Where it runs. Proposed:** the import and the timed chapters both run in the `:import` worker process, not the UI process, so a native crash on an unmeasured Qualcomm GPU (`gpuDevice` lets any QTI phone through; measured on SM8735 only) cannot take the screen down. Before starting, the benchmark writes `files/benchmark/running.json` (open book id, its `opened_at`, the original selection, sample book ids as they appear). On the next launch, if that file exists, the app deletes the sample books, restores the selection, reopens the book, records the pack that was running as "failed (crashed)", and deletes the file. The screen also shows the sample book's title as "Benchmark sample" if the listener opens the library mid-run.
- The NPU run sets `ADSP_LIBRARY_PATH` as the import worker does.
- **Same answers:** each pack's attribution decisions are compared with the CPU run's, by candidate label as in the test, and shown as a percentage. **Proposed:** information only. The recommendation is the fastest pack that finished without error. The NPU pack note already says answers differ on about one line in a hundred.
- The run happens in a foreground coroutine with the screen kept on (`KeepAwake`) and can be cancelled. It refuses to start while an import or preparation is running, saying so.
- The last result is kept in `files/benchmark/last.json` (pack, seconds, agreement, app version, time) and shown when the screen reopens.

### 3. Applying the recommendation

**Proposed:** "Use … for new books" turns the recommended pack on and the other ranker packs off through `ModelPacks.select`, the same switches as the Offline models screen. Existing books keep their profile, as `CastRouting` already guarantees. Nothing is applied without the tap.

### 4. The NPU request

**Decided (owner):** an email draft. **Proposed** details:

- The section shows when `!npuDevice(SOC_MODEL)`, for any SoC maker. **Decided (owner):** its wording depends on the maker.
  - Qualcomm (`SOC_MANUFACTURER == "QTI"`) not in `NPU_SOCS`: "Request an NPU model". The owner would build context binaries for its HTP.
  - Any other maker: "Request a faster model for this phone". The body says the phone has neither NPU nor GPU support today. The likely route is a cross-vendor GPU pack on LiteRT (`.tflite`) or MNN (`.mnn`), each needing its own converted file; neither reads ONNX directly. This is unmeasured; a separate spike in whisperbook-speaker-model checks it.
- The body also carries the GPU renderer name when the screen can read it cheaply (e.g. from a `GLES20.glGetString(GL_RENDERER)` on an offscreen context), so the owner knows Mali vs Xclipse vs Adreno. **Proposed;** the builder may drop it if it costs more than a few lines.
- The button builds an `Intent.ACTION_SENDTO` with `mailto:`, the owner's address, and subject `NPU model request: <SOC_MODEL> (<SOC_MANUFACTURER>)`. The body is plain text:
  - `Build.MANUFACTURER`, `Build.MODEL`, `SOC_MANUFACTURER`, `SOC_MODEL`, `Build.VERSION.SDK_INT`, `Build.SUPPORTED_ABIS`
  - app version name and code
  - the last benchmark result per pack (seconds, agreement), or "no benchmark run yet"
  - a line saying the listener can add anything before sending
- No book text, title, character name or path. The listener sees the whole body in their mail app before sending.
- If no app handles `mailto:`, the screen says so and offers to copy the report to the clipboard.
- **The owner's address** comes from `local.properties` key `npu.request.email` into `BuildConfig.NPU_REQUEST_EMAIL` at build time, never from the source. When it is empty, the draft opens with no recipient and the screen says "Add an address before sending". **Proposed:** a release build with an empty key fails, so no shipped build lacks a recipient. The address is readable inside the APK, as it is in any email a listener sends; the anti-goal is only that it stays out of the source.

### 5. Versions and tests

- Each commit bumps the app version (1.6.36 today). The feature bumps the minor: 1.7.0. **Proposed.**
- JVM tests: which packs run for a given SoC model and maker; the recommendation from a set of results; the email subject and body (no forbidden fields, empty address case); restoring the selection.
- Device test: a benchmark run on emulator-5580 with the CPU pack, checking the library has no extra book and the same selection afterwards. The GPU and NPU runs need the owner's phone and the owner's go-ahead.
- Screens checked visually on emulator-5580.

## Left to the builder

- Sample size and which chapters.
- Whether isolation uses deletion or a separate store (section 2).
- Exact copy, checked against `strings.xml`'s existing tone.

## Left after the build (2026-11-26)

Merged into whisperbook-android `develop` at 1.7.8 (`8e266b1`). Still open:

- `npu.request.email` is unset in `local.properties`; release builds refuse to build without it.
- The email draft has not been seen in a signed-in mail app.
- Minor: a failed pack's row shows "Failed" without its reason (the record holds it, e.g. "Stopped unexpectedly").
- Minor: the busy message says "preparation" for an import too.
- Minor: a sample left by a crash is found by its name, not by its import attempt.
- Minor: the CPU pack always runs first, on cold caches, which flatters the packs after it.
- Minor: "Run benchmark" is offered with no pack installed, and "About a minute" understates older phones (about three minutes on a OnePlus 6T).
- Measured: on the OnePlus 6T (SDM845, Adreno 630) the GPU pack is about 5.8 times slower than the CPU, warm.
