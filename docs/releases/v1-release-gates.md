# Android 1.0 release gates

The earlier 0.1.1 and 0.2 app checks used an ARM64 Android emulator with 16 KB pages. The owner requested emulator-only testing on 2026-11-14; the physical phone must not be used. Passing emulator tests does not constitute phone validation.

## Current verification scope

After the 0.2 checks, the owner deferred further app end-to-end testing. The task emulator is stopped. Implementation, focused module tests, JVM tests, native cross-compilation and APK builds may continue toward the 1.0.0 candidate. Progressive chapter handoff, the corrected full playback timeline, and the replacement French voice route require later app acceptance; they must not be reported as passing end-to-end checks now.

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
