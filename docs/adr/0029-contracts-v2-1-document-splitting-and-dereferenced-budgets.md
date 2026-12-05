# ADR 0029: Contracts v2.1 — Document Splitting, Dereferenced Grants, and Model-Asset Byte Budgets

- **Status:** Accepted
- **Date:** 2026-12-05
- **Supersedes / Extends:** [ADR 0022](0022-clean-slate-contracts-v2-unified-book-model.md), [ADR 0023](0023-shared-whisperbook-wire-crate-in-contracts.md), [ADR 0024](0024-optional-plugin-apks-for-gpl-and-proprietary-runtimes.md), [ADR 0026](0026-conductor-normalized-hot-tables-and-zero-fsync-reads.md), [ADR 0027](0027-four-process-android-pipeline-with-binder-ipc-and-ram-gating.md)

## Context

Field testing Contracts v2.0.0 on a large omnibus book (*The Chronicles of Amber*, 201 chapters, Supertonic 3 ONNX neural voices) surfaced two independent production failures:

1. **Deterministic crash during narration preparation (`store input byte budget exceeded (163705056 > 134217728 bytes)`):**
   - `whisperbook-wire::DEFAULT_MAX_INPUT_BYTES` was 128 MiB (`134,217,728` bytes), smaller than `DEFAULT_MAX_STREAM_BYTES` (512 MiB) and smaller than Supertonic 3's 7 ONNX `model_assets` alone (`145,295,768` bytes).
   - `whisperbook-voice` ran a recursive `verify_closure` over every transitively reachable artifact in `payload` and `execution_profile.model_assets`, violating its own advertised `grants.dereferenced` capability. On a 201-chapter omnibus, `voice.suggest` traversed 201 `mention_sets` -> 201 `segmentations` -> 201 `chapter_slices` (~45.2 MB) and streamed unused Supertonic 3 ONNX weights (~118.5 MB before aborting at 163,705,056 bytes).
   - `whisperbook-voice`'s `supertonic::install()` and `piper::install()` called `store.put_bytes` (capped at `DEFAULT_MAX_OBJECT_BYTES = 32 MiB`) on 78.4 MB `vector_estimator.int8.onnx` and 36.4 MB `text_encoder.int8.onnx`.
   - `whisperbook-conductor/src/grants.rs` omitted `voice.suggest` (falling back to full transitive closure) and read singular `payload["script"]` on `voice.export` instead of v2's plural `payload["scripts"]`.
   - Android (`PreparationService.kt` and `NativeComposition.kt`) still passed full transitive closures (400–600+ artifacts) to `voice.*` and `cast.*`, and `PluginDiscovery.kt` sent all granted files as `ParcelFileDescriptor` handles inside a single Binder transaction.

2. **Chapter and passage splitting defects on real-world EPUB and PDF omnibuses:**
   - PDF `/Outlines` extraction walked only top-level sibling nodes (dropping nested book/chapter outline trees) and ignored PDF 1.2+ `/Names -> /Dests` name trees.
   - EPUB TOC parsing stripped `#fragment` anchors (collapsing multi-chapter XHTML files into one chapter), failed to prioritize `<nav epub:type="toc">` over `landmarks`/`page-list`, and dropped nested EPUB 2 NCX `<navPoint>` entries.
   - HTML extraction marked `<header>` as hard `"furniture"`, turning EPUB 3 / HTML5 `<header><h1>Chapter …</h1></header>` headings into furniture, and selected only the single largest `<article>` element even in multi-`<article>` EPUB spine files.
   - `chapter_structure` suppressed unit-start TOC entries whenever *any* heading appeared anywhere later in the same unit, collapsed multi-spine unheaded EPUBs into a single `"Document"` chapter, and lacked a deterministic oversized-chapter safety split.
   - `heading_form` missed non-breaking spaces (`Chapter\u{00a0}1`), `### ` headings, `Book`/`Livre`/`Act`/`Volume`/`Tome`/`Section`/`Interlude`/`Afterword`/`Foreword`/`Introduction`, colon/dash-subtitled `Prologue:`/`Epilogue:`, and standalone uppercase Roman numerals (`II`–`L`, `I.`–`L.`).
   - Conductor's oversized-span splitter (`passages.rs`) omitted curly closing-quote sentence boundaries (`.” `, `!” `, `?” `).

3. **Rigid `wire_version == "2.0.0"` checks** in Android (`NativeComposition.kt`, `PluginDiscovery.kt`) and Companion mDNS/config blocked minor-version interoperability across `2.x.y` components (including independently built plugin APKs).

## Decision

Move the Whisperbook workspace to **Contracts v2.1.0** (`wire_version = "2.1.0"`, `schema_version = 2`, `operation_version = 2`, `telemetry_version = 2`) with backwards-compatible SemVer major-2 wire interoperability:

1. **Separated Model-Asset vs Payload Budgets (`whisperbook-wire` 2.1.0):**
   - Add `DEFAULT_MAX_MODEL_BYTES = 8 GiB` and `StoreLimits.max_model_bytes`, raise `DEFAULT_MAX_INPUT_BYTES` / `DEFAULT_MAX_OUTPUT_BYTES` to `512 MiB`, and raise `DEFAULT_MAX_STREAM_BYTES` to `1 GiB` (keeping `DEFAULT_MAX_OBJECT_BYTES = 32 MiB` for in-memory objects).
   - Route `whisperbook.model_asset` stream verification in `Store::verify_binary_stream()` through `model_bytes_read` against `max_model_bytes` (still capped by explicit `Invocation.limits.max_input_bytes` when provided).
   - Add `Store::put_binary_file()` for O(1)-RAM streaming CAS commits of large neural weights and archives, used by `supertonic::install()` and `piper::install()`.
   - Export `is_compatible_wire_version()` accepting SemVer `2.x.y` (with optional pre-release/build suffixes).

2. **True Operation-Specific Dereferenced Grants Everywhere:**
   - Move `voice.suggest` out of `CLOSURE_OPERATIONS` in `whisperbook-contracts/tooling/validate.py` into direct dereferenced grants (`[cast_candidates, voice_library]` + `model_assets`).
   - Replace recursive `verify_closure` in `whisperbook-voice` with `verify_operation_inputs`, checking only the artifacts actually dereferenced by each operation and avoiding streaming SHA-256 of unused `model_assets` on non-synthesis operations (`voice.suggest`, `voice.prepare`, `voice.timing`, `voice.export`).
   - Cache verified `(byte_length, mtime, inode)` signatures for large (`>= 1 MiB`) verified model assets under default limits in `whisperbook-voice` so multi-hundred-utterance preparation does not re-hash 145+ MB on every utterance while still catching on-disk modification immediately.
   - Fix `whisperbook-conductor/src/grants.rs` for `voice.suggest`, `voice.preview`, and v2 plural `voice.export` (`scripts[]`).
   - Add `DereferencedGrants.kt` in `whisperbook-android` and wire it through `PreparationService.kt` and `NativeComposition.kt`.
   - Append `stageInputArtifact(executionId, sha256, fd)` to `IWhisperbookProcessor.aidl` so external plugin invocations with >32 core-held files (e.g. omnibus `cast.attribute`) stage FDs sequentially without overflowing Binder FD limits, preserving zero book-data retention via `finally` cleanup in `QairtProcessorService`.

3. **Document & Passage Splitting Fixes (`whisperbook-document` 2.1.0, `whisperbook-conductor` 2.1.0):**
   - Bounded recursive PDF `/Outlines` DFS (cap 4,096 nodes, cycle-protected) and PDF 1.2+ `/Names -> /Dests` name-tree traversal.
   - Preserve `#fragment` anchors in EPUB 3 NAV (`<nav epub:type="toc">` / `role="doc-toc"` prioritized over landmarks) and nested EPUB 2 NCX `<navMap>`, resolving HTML `id` / `a[name]` byte offsets into optional `TocEntry.byte_offset`.
   - Preserve `h1`–`h6` headings inside `<header>` (while keeping `frontmatter`/`toc`/`nav`/`footer`/`aside`/`table` as hard furniture) and walk full `<body>` on EPUB spine files so sibling `<article>` chapters are never dropped.
   - Resolve `TocEntry` targets per block index (never suppressing unit-start TOC breaks due to later subheadings), add multi-spine unheaded EPUB fallback splitting, expand `heading_form` (NBSP normalization, `### `, Book/Livre/Act/Volume/Tome/Section/Interlude/Afterword/Foreword/Introduction, Roman numerals `II`–`L` / `I.`–`L.`), and add deterministic auto-splitting for genuinely oversized (>64 KiB spoken text) unheaded chapters on scene-break / paragraph boundaries (`"{title} (Part N)"`).
   - Add curly closing-quote sentence boundaries (`.” `, `!” `, `?” `, newline variants) to `whisperbook-conductor/src/passages.rs`.

## Consequences

- **Positive:**
  - Omnibuses with hundreds of chapters and 145+ MB neural TTS packs no longer exceed store input byte budgets or Binder FD limits.
  - Per-utterance narration avoids traversing hundreds of unused mention/slice artifacts and avoids repeatedly hashing 145 MB ONNX weights.
  - EPUB 3, EPUB 2, PDF omnibuses, and unheaded long texts produce accurate, bounded chapters and clean dialogue splits.
  - SemVer major-2 compatibility (`2.x.y`) allows Core Android v2.1.0 to interoperate cleanly with both v2.0.x and v2.1.x plugin APKs and Companion servers without breaking `schema_version = 2` artifacts.
- **Trade-offs:**
  - `whisperbook-document` 2.1.0 changes chapter boundaries for documents affected by the splitting fixes; because `adapter_version` is bumped to `2.1.0`, derivation keys change cleanly for newly imported books while existing books remain valid under their pinned `reading_book` artifacts.
  - Adding `stageInputArtifact` at the end of `IWhisperbookProcessor.aidl` preserves binary transaction-code compatibility for existing methods (`describe`, `execute`, `cancel`, `releaseModels`); staging is only invoked when core-held input FDs exceed 32.
