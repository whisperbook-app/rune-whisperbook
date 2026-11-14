# French Piper voices for the 1.0 candidate

Status: implemented candidate; app end-to-end acceptance deferred by the owner.

New French books use the pinned Piper Siwis and Tom models. New English books retain Supertonic 3. This replaces the provisional Supertonic French default in decision 0012 for new imports. Existing books retain their exact profiles, assignments and recordings; French Supertonic books display the known intelligibility limitation.

The [matched host comparison](../research/2026-11-14-french-tts-route.md) found fewer short-line transcription errors for Siwis and Tom than for the saved Supertonic run. Both retained all six tested numeric values. The control still performed better, and the comparison is a small authored/public-domain corpus with recognizer errors. It selects a stronger candidate; it does not establish perfect pronunciation or app qualification.

Voice owns both model archives, bounded extraction, phonemization, text realization and resampling. The native dependency is a separately loaded sherpa-onnx 1.13.8 C API because the 2.0.1 API no longer performs raw-text eSpeak phonemization. English keeps the 2.0.1 ABI. Both use the exact same ONNX Runtime bytes on Android. The old C API has a distinct filename and private ABI shim; no inference implementation is shared with Android or another processor.

The French profile is `piper-fr-v1` with adapter 1.1.0 and explicit `enfr-reading-v1` normalization. Siwis produces native 22,050 Hz audio, converted before publication by `linear-2x-v1` to 44,100 Hz. Tom produces 44,100 Hz directly. Published chunks, takes and timing share the resulting sample timeline. Legacy Voice 0.1/1.0 preparation and suggestions retain their prior behavior.

The price is two French presets, an extra pinned native library and two model archives. Runtime/model notices and source provenance remain in the native bundle. This local candidate is not a public distribution. Full French app routing, progressive handoff and the revised playback tracker await the deferred emulator acceptance checks; module tests, host inference and a successful APK build do not replace those checks.
