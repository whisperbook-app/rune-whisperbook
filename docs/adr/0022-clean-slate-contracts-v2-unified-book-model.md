---
status: accepted
date: 2026-12-04
amends: 0006, 0016, 0018, 0021
supersedes: v1.1 and v1.2 compatibility shims across processors
---

# Clean-slate Contracts v2.0 and one unified book model

Whisperbook has no external users yet. Maintaining wire compatibility with pre-release 1.0/1.1/1.2 drafts has created severe structural deadlocks and duplicated code paths across every repository:

- `conductor.script_windows.v1` and `conductor.character_identity.v1` are mutually exclusive, leaving ADR 0006/0018's anchored, spoiler-free character identity register unused on every windowed Android book.
- `whisperbook-cast` restricts `en-speaker-ranker-v1*` to whole-book mode (`Mode::Book`), rejects `reading_book` v2 (`reading.block_language.v1`), and froze `ADAPTER_VERSION = "1.0.0"` across semantic changes in `1.8.0`–`1.10.1`.
- `whisperbook-voice` 1.5.0 dropped six features into `archive/voice-reading-v2` (Script v2 / `read_as`, per-profile `languages`, `grants.dereferenced.v1`, C ABI `describe`, dialogue dashes, speed-scaled duration guard), breaking compatibility with `whisperbook-conductor` 1.5.1.
- `whisperbook-document` carries 6 `ENTRY_VERSIONS`, 4 `BEFORE_*` arrays, and 24 profiles in `describe()` solely to preserve historical draft bytes.
- `whisperbook-android`'s `PreparationService.kt` duplicates ~500 lines for the retired non-windowed whole-script loop (`628–1138`) beside the windowed loop (`1146–1611`).
- Runtime hardware knobs (`num_threads`, OS-specific `.dylib`/`.so` `engine_state_sha256`) are hashed into `wanted_key`, invalidating audio caches when thread counts change under thermal pressure or when takes are generated on a macOS Companion for an Android phone.

The owner decided on 2026-12-04 to drop backward compatibility with pre-release v1 artifacts and establish a clean-slate **Contracts v2.0 (`wire_version: "2.0.0"`)** baseline.

## Decision

1. **One canonical book model:** Every book in Whisperbook v2 uses one unified pipeline model with no feature-flag dualities:
   - **Bounded script windows** (`script_fragment`) for scalable playback and preparation of arbitrarily long books.
   - **Anchored character identity** (ADR 0006) enabled unconditionally on every book, operating smoothly across chapter slices and bounded script windows (retiring ADR 0018's two-model per-book opt-in switch).
   - **Merged passages** (`<= 400` UTF-8 bytes per same-speaker run, keeping utterance 0 of a newly opened chapter unmerged for fast Time-to-First-Audio) as the sole planning unit (retiring the dead sentence-plan path).
   - **Per-block & per-utterance language (`language` + `read_as`)** natively supported across Document, Cast, Conductor, and Voice (ADR 0016).
   - **Chapter-slice Cast analysis** (`chapter_slice` + prefix `cast.reconcile`) supported by all Cast profiles, including the English speaker ranker (`en-speaker-ranker-v2*`) and future French/multilingual rankers.
2. **Clean separation of semantic identity vs. runtime hints:**
   - `ExecutionProfile` splits into `semantic_settings` (canonicalized and hashed into `derivation_key` / `wanted_key`: e.g., `speed`, `num_steps`, `seed`, `reading_policy`, `pronunciation_lexicon`) and `runtime_hints` (excluded from cache identity: e.g., `num_threads`, `accelerator`, `batch_size`).
   - Synthesis provenance pins logical engine version + pinned model asset digests, never OS-specific shared library filenames (`.dylib` vs. `.so`), restoring cross-host cache compatibility between Android and Companion.
   - Processors must bump their profile or adapter version whenever semantic outputs change (eliminating Cast's frozen `1.0.0` drift and Conductor's hardcoded `matches!(adapter_version, "1.0.0" | "1.1.0")` seed checks).
3. **First-class v2 contract capabilities (non-optional baseline):**
   - `grants.dereferenced` is the single grant model (no transitive-closure over-granting).
   - `Invocation.limits` (`max_input_bytes`, `max_output_bytes`, `max_wall_ms`, `max_memory_bytes`) is accepted and enforced by every processor.
   - Top-level artifact schemas stay open (`additionalProperties: true`) for safe host projections (`projection_of`, `correction_map`), while operation payloads remain strictly validated.
   - `describe()` carries `pack`, `option_values`, `languages` (per profile entry), and `licences` across Document, Cast, and Voice so client settings UIs derive from one source of truth (ADR 0021).
   - `script` natively carries `pronunciations` (`pronunciation_intents`) implemented by Voice without mutating displayed text.
   - `attribution` supports optional `gender_hint` (`female` | `male`) on `unknown` speech spans, plus populated top-K `alternatives` and `evidence` spans on ranker decisions.
   - `timing` supports `granularity: "word"` (alongside `"sentence"`) with calibrated confidence, and `voice.preview` provides a lightweight ephemeral audition operation.
   - `request.schema.json` and `derivation-identity.schema.json` share a single `$defs` operation matrix rather than duplicating 520 lines.
4. **Commit-pinned multi-repo integration:**
   - `rune-whisperbook/workspace.lock.json` pins exact Git commit SHAs and semver versions for all sibling repositories (including `whisperbook-speaker-model`). CI workflows (`apk.yml`, `ci.yml`) read this lockfile by default and run the full integration and ABI conformance test suite.

## Considered options

- **Keep layering additive v1.2/v1.3 feature flags.** Rejected. Without external users, preserving 1.0/1.1/1.2 byte-identity costs thousands of lines of dead code, blocks unifying windows with character identity, and was the direct cause of the Voice 1.5 ↔ Conductor 1.5.1 fracture.
- **Collapse all processors into a single monolithic crate.** Rejected. Independent processor repositories and clean contract boundaries remain essential for plug-and-play swapping, offloading, and separate-APK plugin isolation (ADR 0024).

## Consequences

- Existing pre-release local SQLite databases and v1 CAS stores on developer devices are reset when upgrading to v2.0.
- Hundreds of lines of version-shim code are deleted across `whisperbook-document`, `whisperbook-cast`, `whisperbook-voice`, `whisperbook-conductor`, and `whisperbook-android`.
- Every book gets bounded memory usage, cross-chapter character identity, block-language support, and pronunciation overrides out of the box.
- Conformance fixtures in `whisperbook-contracts` are regenerated cleanly against v2.0 schemas.
