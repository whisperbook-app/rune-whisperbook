# Verification record

This records the original system-voice baseline. See [neural verification](verification-neural.md) for the subsequent offline model integration and current limitations.

Development baseline, 2026-11-14. This file records observed checks, not expected performance. [Final source and build identities](releases/development-2026-11-14.json) pin the seven independent repositories, native bundle and APK. Repositories are on unborn `main` branches, with local uncommitted changes and no remotes.

Final automated verification: **87 Rust tests, 11 integration tests, 58 schemas and 348 specification checks passed**. Rust formatting, strict Clippy and independent builds passed. Android build, lint, formatting and 16 KB ELF/APK alignment passed. System-speech integration ran separately from diagnostic tests.

| Acceptance group | Evidence | Boundary |
|---|---|---|
| Compatibility | Contracts self-checks, live schema validation, canonical EN/FR artifacts, unknown-feature rejection | Independent executable consumers; schemas alone do not prove semantics |
| Local pipeline | Authored EN/FR books traverse all 15 operations: two chapters, 11 utterances each | Diagnostic test audio is labelled and not narration quality |
| Actual speech | Both two-chapter books synthesize with macOS installed voices; final PCM equals durable chunk stream | No perceptual score, neural-model benchmark or latency promise |
| Remote execution | Real Document/Cast/Conductor/Voice CLIs run through verified HTTPS; all output bytes verified | Three-worker single-host pool; deployment-scale measurements not claimed |
| Recovery | Lost submission receipt, immutable duplicate conflict, completed execution/artifacts survive host restart | Abrupt in-flight recovery and fencing also covered by companion tests |
| Corrections | Actual EN/FR speech: 11 takes adopted, one nonzero-offset sentence corrected, obsolete take rejected, ten unaffected takes retained, replacement speech adopted | A separate conductor process handled every command; original anchor/history retained |
| Audio | Stream/final exact PCM, take-specific timing, UTF-8 offsets and frozen exports | Sentence timing only; synthesis adapters initially buffer before emitting chunks |
| Android | Physical native parsing, real offline speech, controlled Media3 playback and pinned HTTPS offload passed; final APK installed without foreground interaction | Final normalized playback, boundary waiting/resume and UI checks also passed on an ARM64 emulator |
| Isolation | Independent .git roots, no sibling processor Cargo dependencies, contracts without runtime implementation | Android and Companion intentionally compose public interfaces |

## Repeatable commands

Run `uv run pytest` here after independently building the five Rust executables. Each Rust repository owns `cargo test --locked`, formatting and Clippy checks. Contracts owns its specification validator. Android owns Gradle and instrumentation tests. The runners are not shared product libraries.

`uv run python scripts/verify.py` runs the independent Rust checks first, followed by specification and black-box integration checks, saving logs under `artifacts/checks/`.

For actual speech, run `uv run python scripts/pipeline.py --speech --output artifacts/speech`. On macOS the installed voice service must be accessible; an empty system audio result fails explicitly rather than counting as success.

After actual speech exists, use a fresh state directory:

```sh
uv run python scripts/authority_smoke.py \
  --source artifacts/speech/fr --output artifacts/authority/french-fresh
```

This smoke validates actual portable artifacts and regenerates one source-anchored, nonzero-offset French sentence. It saves every durable command receipt and confirms unrelated selected takes remain usable across process restarts. Simulated command tests do not claim a human listened to those samples.

## Final phone-host evidence

The complete French sample produces six legitimate sentence/speech passages. All six are ready at the same pinned 24,000 Hz output rate; preparation makes one initial profile change. Android's host adapter normalizes varying system-engine rates with a versioned bandlimited resampler before committing audio. Tests cover frame duration, identity PCM and downsampling alias attenuation. Closing guillemets remain attached to their sentence.

The final Android observation and **46-artifact transitive closure** pass the independent contracts, JCS, SHA-256 and byte-length checks. They are retained under `artifacts/android-conformance-final/`. The Media3 tests verify played tails, seeking without invented heard ranges, final heard completion and deferred regeneration after the current take finishes. The preparation worker refreshes conductor priorities between takes.

Visual review covered the library, French reader, sentence highlighting, character/voice sheet and the complete companion form. Changing the narrator through the actual interface regenerated all six selected recordings and retained six ready passages; the result is saved in `artifacts/android-ui/voice-change.json`. Screenshots are listed in the build-identity record. The companion form names the destination and limits consent to the selected import; narration remains local in this first phone client.

The native bundle was consumed into a clean directory with `install-native.py`, using its trusted manifest hash and no sibling source imports. The APK is `com.whisperbook.modular.debug`, 0.1.0, SHA-256 `cf8168f717002c69a04a1002a3f3728237ee5ead20288e4c834ac90e091a0dc4`. No production release, commit or push was made.

## Material limitations

The initial Cast implementation is rule based with uncalibrated uncertainty; it does not infer hidden identities or unsupported descriptions. Document text-based PDF extraction lacks OCR and robust geometric layout analysis. Neural model packs, trained classifiers, EPUB media overlays, compressed exports and word alignment require separate implementations/profiles. Platform/system voice licensing is recorded independently of the MIT project source license.

The Android application must respect audio focus, background-service limits and force-stop. Companion process isolation is an execution boundary, not an operating-system security sandbox. Deployment quotas and isolation remain host responsibilities. No throughput, battery or thermal claims follow from these correctness checks.
