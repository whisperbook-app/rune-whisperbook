# Android 1.0 release gates

The earlier 0.1.1 and 0.2 app checks used an ARM64 Android emulator with 16 KB pages. The owner requested emulator-only testing on 2026-11-14; the physical phone must not be used. Passing emulator tests does not constitute phone validation.

## Current verification scope

The owner has deferred further app end-to-end and UI testing. The app was force-stopped and the task emulator was shut down. Focused module tests, JVM tests, source review, compilation and APK assembly may continue; no further app installation or acceptance run is authorized by the current testing scope.

Existing logs for the exact archived 1.0.0 APK record successful French pack activation, offline English/French neural TTS with actual Media3 playback, and offline Qwen attribution plus neural TTS/playback in both languages. Both playback fixtures verified exact-take heard coverage, but contain only one chapter per language. They do not establish progressive handoffs, seek/replacement boundaries, visual highlighting or the complete UI journey. Their logs are retained under `artifacts/acceptance-1.0.0/`.

A separate 1.0.0 regression reproduced a stale worker overwriting a newer requested chapter. The subsequent 1.0.1 fix has focused JVM coverage; its app-level rerun remains deferred. The [1.0.1 candidate record](v1.0.1.md) separates this change from the earlier 1.0.0 runtime evidence.

## Acceptance

1. Install the committed 0.1.1 APK before modifying its behavior. With both network transports disabled, run actual English and French Qwen attribution and Supertonic synthesis. Check explicit speaker expectations separately from schema validity; ambiguous speech may remain unknown.
2. Import authored two-chapter binary EPUB and wrapped/dehyphenated PDF fixtures. Preserve chapter order, reversible cleanup and source mappings. Exercise chapter inclusion, passage text/speaker corrections, skip/read-back and Undo through the accepted Conductor interface. Verify restart preserves decisions.
3. Produce distinct stable character voices. Check that a started book retains its selected profile when global model defaults change. Hide future cast by default; same-name evidence must not silently establish character identity.
4. Verify actual Media3 playback, sentence highlighting, cold resume, seek checkpoints, contiguous readiness and voice replacement while current audio is pinned. Kill an isolated worker and retry without losing the previous book or already adopted takes.
5. Build each repository independently; validate old/new contracts, explicit errors, Unicode ranges, immutable artifact bytes, retry/fencing, local/remote execution, correction isolation, exact audio timelines and source-free native assembly. Freeze source commits, model hashes, APK hash and test evidence before the 1.0.0 version commit and final emulator regression.

## Storage decision

The first release provides library reopening, archival and accurate storage totals. Archive preserves sources, accepted decisions and audio. Automatic budget eviction and permanent book deletion are deferred: the current Conductor interface has no safe way to invalidate accepted takes and their undo dependencies. Deleting object bytes from Android would violate artifact ownership and corrupt accepted state. The interface must not call archival deletion or claim reclaimed space.

## Product bounds

Character suggestions remain editable and uncertainty is visible. A small authored corpus is evidence for those cases, not novel-level accuracy. Sentence/phrase timing is supported; word alignment, OCR, arbitrary PDF layouts, human-rated voice quality, uninterrupted generation after force-stop, automatic storage eviction and remote neural narration are outside this release. Optional Companion document execution remains independently tested.

## Evidence status

Implementation and focused verification are in progress. The final candidate record must identify exact commits and include failures as well as successful reruns. Deferred gates remain pending even after the version reaches 1.0.0; a version string alone does not satisfy these gates.
