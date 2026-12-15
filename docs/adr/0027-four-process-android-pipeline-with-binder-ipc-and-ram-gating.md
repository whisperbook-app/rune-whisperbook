---
status: accepted
date: 2026-12-04
amends: 0009, 0021
---

# Four-process Android pipeline architecture with Binder IPC and RAM/thermal gating

Decision record [0009](0009-heavy-models-in-a-separate-process.md) placed heavy models in separate processes so a model OOM never stops audio playback. Android currently runs four OS processes (`main` for UI + Media3 `PlaybackService`, `:import` for Document + Cast + Probe, `:preparation` for Voice + planning, and `:modelsetup` for pack installation).

The owner confirmed on 2026-12-04 that **all four OS processes stay**, because Whisperbook's roadmap depends on **pipelined, parallel stage execution and flexible per-stage offloading** (e.g., playing Chapter 1 in `main` while `:preparation` renders Chapter 2, `:import` analyzes Chapter 3 or handles a new book, and `:modelsetup` downloads a pack — or offloading any subset to plugin APKs or Companion).

However, the v1 implementation of those four processes introduced severe lifecycle, IPC, memory, and Android 15/16 compliance defects:

- **Screen rotation kills active imports:** `MainActivity.activityScope` launches `importOnWorker` and cancels it in `onDestroy()`, terminating `ImportService`.
- **File-polling IPC storm:** Cross-process state relied on polling JSON files (`preparation.json`, `active-import.json`, `status.json`, `playlist.json`) at 50–1,000 ms with `fd.sync()` on ephemeral progress files, driving 500 ms full recompositions of the 1,839-line `ReaderHost`.
- **Android 15/16 (`targetSdk = 36`) crash risk:** `ImportService`, `PreparationService`, and `ModelSetupService` all declare `foregroundServiceType="dataSync"` without overriding `Service.onTimeout(startId, fgsType)`, violating Android 15+'s 6-hour/24h quota.
- **Unchecked dual-process RAM peaks:** Overlapping `:import` (Cast ETTIN/Qwen) and `:preparation` (Supertonic/Piper) simultaneously without checking free RAM risks LMK kills on 4–6 GB devices (`:preparation` alone peaked at 1.26–2.13 GB).
- **Heavy JNI / main-thread friction:** `bridge.cpp` performed uncached `FindClass`/`GetMethodID` reflection on every call and created ~4 copies per payload; `MainActivity` and `ReaderHost` ran blocking Conductor/disk calls on `Dispatchers.Main`; `PlaybackService` trimmed `0..currentIndex` on every tick (breaking Bluetooth Previous) and ran `syncQueue()` at 1 Hz even when paused.

## Decision

1. **Preserve all 4 processes as an explicit staged pipeline:**
   - `main` (`MainActivity`, `PlaybackService` upgraded to `MediaLibraryService`): UI, Conductor playback/bookmarks, gapless Media3 Opus playback, Android Auto / Wear OS / Glance widget. Strictly zero blocking disk/JNI calls on `Dispatchers.Main`.
   - `:import` (`ImportService`, `ProbeService`): Streaming Document capture/extract/prepare + Cast analysis + hardware probing.
   - `:preparation` (`PreparationService`): Script window planning, local or remote Voice synthesis, Opus adoption, and lookahead scheduling.
   - `:modelsetup` (`ModelSetupService` + WorkManager / User-Initiated Data Transfer jobs): Queued, resumable, cancellable model pack downloads/imports and plugin verification.
2. **Replace file-polling IPC with typed Binder/AIDL streaming IPC:**
   - Internal worker services (`:import`, `:preparation`, `:modelsetup`) expose clean AIDL Binder interfaces (`IWhisperbookWorker` / `IWhisperbookProcessor`, sharing the exact event-streaming protocol used by external plugin APKs in ADR 0024).
   - Worker progress, artifact notifications, and cancellation travel over Binder callbacks into `StateFlow`s instead of 50–1,000 ms JSON file polls and `fd.sync()` writes.
3. **Application-scoped coordinators + `ViewModel` + `StateFlow`:**
   - Hoist import, preparation, playback, library, and model orchestration out of `MainActivity.activityScope` into an `Application`-scoped `WhisperbookAppGraph` observed by per-screen AndroidX `ViewModel`s (`HomeViewModel`, `ReadingViewModel`, `CastViewModel`, `BookViewModel`, `ModelsViewModel`, `CompanionViewModel`).
   - Screen rotation, dark-mode toggles, and multi-window resizes never interrupt active imports or preparation.
   - Decompose the 1,839-line `ReaderHost` and 2,659-line `NativeComposition`; isolate live playback position into a leaf `PlayerBar` composable so text paragraphs never recompose at 1–2 Hz.
   - Stop embedding the multi-megabyte `reading.blocks` array inside `current-book.json` / `books/<id>.json`; load chapter blocks lazily from Conductor/CAS and cache `blockId -> role` per `reading_ref.sha256`.
4. **RAM, Thermal & Battery `PipelineGovernor`:**
   - Centralize concurrency gating in a `PipelineGovernor` that queries `ActivityManager.MemoryInfo`, `PowerManager.getThermalHeadroom` / thermal status, and battery/charging state:
     - **Parallel local overlap (`:import` + `:preparation` concurrently):** Allowed only when device available RAM exceeds the combined stage footprint budget (e.g., `availMem >= 2.5 GB` on ≥8 GB devices). On constrained devices (4–6 GB), the governor serializes local native model stages cleanly while still allowing **offloaded stages** (Companion HTTPS) and `:modelsetup` downloads to run in parallel!
     - **Thermal & battery discipline:** Downshift local ONNX `runtime_hints.num_threads` (4 → 2) at `THERMAL_STATUS_LIGHT` before falling back to `HeatPace` cooling pauses; cap lookahead buffer on battery (~15 min ahead, configurable "Pause below 20% battery") and run deep lookahead / overnight full-book prep while charging via WorkManager.
     - Feed live thermal/power status to Conductor `set_conditions`.
5. **Android 15/16 foreground service compliance & fast JNI:**
   - Every `dataSync` foreground service overrides `onTimeout(startId, fgsType)` to checkpoint cleanly, emit a paused notice, and call `stopSelf()`.
   - Multi-hundred-MB model pack downloads use `JobInfo.Builder.setUserInitiated(true)` (API 34+) / WorkManager with Wi-Fi preference and a sequential download queue (never silently dropping concurrent requests).
   - `bridge.cpp` caches `jclass`/`jmethodID` in `JNI_OnLoad` and exchanges UTF-8 `ByteArray` / direct `ByteBuffer` with Kotlin `kotlinx.serialization` DTOs instead of quadruple-copied `String` + untyped `JSONObject` clones.
   - Progressive Chapter-1 unlock: `ImportService` unlocks Chapter 1 as soon as Chapter 1 extraction + Cast complete (continuing remaining chapters asynchronously in `:import` while `:preparation` renders Chapter 1's unmerged first sentence in parallel for <5 s TTFA!).
   - `PlaybackService` triggers `syncQueue()` only when playing or notified of new adopted takes, keeps a rolling 10-item back-history window (restoring Bluetooth/lockscreen Previous), sets `setSessionActivity` + cover artwork + chapter subtitle, supports skip-silence, and ramps sleep fade at 50 ms intervals.

## Considered options

- **Consolidate into 2 processes (`main` + single `:worker`).** Rejected by the owner: keeping 4 processes enables true stage pipelining (`:import` analyzing future chapters while `:preparation` synthesizes the current chapter and `:modelsetup` fetches packs) and cleanly separates local vs. offloaded execution lanes.
- **Keep file-polling IPC and patch individual bugs.** Rejected: file-polling creates `fsync` overhead, 500 ms recomposition jitter, and duplicated state synchronization across every screen.

## Consequences

- High-RAM phones and Companion-offloaded setups achieve full multi-stage pipelining and <5 s Chapter-1 TTFA; 4–6 GB phones stay protected from LMK OOM kills via `PipelineGovernor`.
- Configuration changes never abort imports, and Android 15/16 6-hour `dataSync` quotas never crash the app.
- Internal worker IPC and external plugin APK IPC (ADR 0024) share one Binder contract, minimizing surface area and testing overhead.
