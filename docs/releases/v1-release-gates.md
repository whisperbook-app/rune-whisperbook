# Android 1.0 release gates

The earlier 0.1.1 and 0.2 app checks used an ARM64 Android emulator with 16 KB pages. The owner subsequently deferred app testing, then explicitly authorized resuming it and installing the app on the phone. Both surfaces are now permitted. Expensive progressive interruption fixtures retain their explicit emulator guard; passing emulator tests does not constitute phone validation.

## Current verification scope

Local app end-to-end and UI acceptance is complete within the stated product bounds. The exact archived 1.0.2 APK is installed on the phone and was tested on the task emulator. The physical full-neural run used 1.0.1; 1.0.2 changes its test harness and version fields while retaining identical production source and processor/model artifacts. Both installed hashes and all per-test versions are recorded in the [1.0.2 acceptance record](v1.0.2.json).

Physical disconnected inference and playback used a detached on-device runner because the phone is connected over wireless ADB. The fixture repeatedly asserted no active network. A disabled mobile-data switch was not established; the exact observed conditions and collector correction remain in the evidence. Original network, screen and model settings were verified restored.

Existing logs for the exact archived 1.0.0 APK record successful French pack activation, offline English/French neural TTS with actual Media3 playback, and offline Qwen attribution plus neural TTS/playback in both languages. Both playback fixtures verified exact-take heard coverage, but contain only one chapter per language. They do not establish progressive handoffs, seek/replacement boundaries, visual highlighting or the complete UI journey. Their logs are retained under `artifacts/acceptance-1.0.0/`.

A separate 1.0.0 regression reproduced a stale worker overwriting a newer requested chapter. Its exact app-level rerun now passes on 1.0.1. The [1.0.1 candidate record](v1.0.1.md) retains the original creation-time scope; resumed acceptance evidence is recorded separately.

## Acceptance

1. Install the current pinned APK and verify its exact hash and version. Verify that the device has no active network, retain transport observations and check settings restoration. Run actual English and French Qwen attribution, English Supertonic and French Piper synthesis. Check explicit speaker expectations separately from schema validity; ambiguous speech may remain unknown.
2. Import authored two-chapter binary EPUB and wrapped/dehyphenated PDF fixtures. Preserve chapter order, reversible cleanup and source mappings. Exercise chapter inclusion, passage text/speaker corrections, skip/read-back and Undo through the accepted Conductor interface. Verify restart preserves decisions.
3. Produce distinct stable character voices. Check that a started book retains its selected profile when global model defaults change. Hide future cast by default; same-name evidence must not silently establish character identity.
4. Verify actual Media3 playback, sentence highlighting, cold resume, seek checkpoints, contiguous readiness and voice replacement while current audio is pinned. Kill an isolated worker and retry without losing the previous book or already adopted takes.
5. Build each repository independently; validate old/new contracts, explicit errors, Unicode ranges, immutable artifact bytes, retry/fencing, local/remote execution, correction isolation, exact audio timelines and source-free native assembly. Freeze source commits, model hashes, APK hash and test evidence for the accepted candidate and final regression.

## Storage decision

The first release provides library reopening, archival and accurate storage totals. Archive preserves sources, accepted decisions and audio. Automatic budget eviction and permanent book deletion are deferred: the current Conductor interface has no safe way to invalidate accepted takes and their undo dependencies. Deleting object bytes from Android would violate artifact ownership and corrupt accepted state. The interface must not call archival deletion or claim reclaimed space.

## Product bounds

Character suggestions remain editable and uncertainty is visible. A small authored corpus is evidence for those cases, not novel-level accuracy. Sentence/phrase timing is supported; word alignment, OCR, arbitrary PDF layouts, human-rated voice quality, uninterrupted generation after force-stop, automatic storage eviction and remote neural narration are outside this release. Optional Companion document execution remains independently tested.

## Evidence status

All targeted runtime and visible gates have passed: fourteen unique emulator cases; actual physical EN/FR model inference and playback; actual SAF imports; visible correction/Undo, independent language-default pinning, future-character reveal/cancel/reopen and inspected highlighting. Twenty-nine JVM tests and build/Lint checks pass. The [release record](v1.0.2.md) retains exact commits, artifact hashes, original failures and successful reruns. This is local acceptance, with no publication or general accuracy/voice-quality claim.
