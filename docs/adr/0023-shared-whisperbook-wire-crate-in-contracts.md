---
status: accepted
date: 2026-12-04
amends: 0007
---

# Processors share a thin `whisperbook-wire` crate in `whisperbook-contracts`

Decision record [0007](0007-independent-repositories-and-contracts.md) prohibited any shared authored Rust runtime/store/transport code across sibling repositories, permitting only schema-generated DTOs. In practice, five repositories (`document`, `cast`, `voice`, `conductor`, `companion`) independently re-implemented identical content-addressed storage, SHA-256 hashing, RFC 8785 JCS canonicalization, strict duplicate-key JSON parsing, grant checking, and C ABI event framing.

Auditing those five independent implementations uncovered systematic divergence and real production bugs:

- `whisperbook-document/src/store.rs` lacked a per-invocation verified read cache, causing triple reads that exhausted its 128 MiB read budget on >18–20 MiB books.
- `whisperbook-cast/src/store.rs` stored grants in a `Vec` with a hardcoded 1,024-grant ceiling (failing books with >340 chapters), skipped strict duplicate-key JSON parsing, and used `hard_link` instead of `renameat2` on Linux.
- `whisperbook-voice/src/lib.rs` re-wrote temp files and ran 2× `fsync` even when an identical CAS object already existed.
- `whisperbook-cast` and `whisperbook-voice` omitted the streaming progress & cancellation C ABI callback (`wb_*_call_with_events`) that `whisperbook-document` implemented, and pre-execution C ABI error handling differed across all three processors (`NULL` vs. bare `{"error":...}` vs. terminal `failed` event).
- Software SHA-256 without `sha2`'s ARMv8 `asm` crypto feature consumed 33.5% of baseline phone CPU cycles.

The owner decided on 2026-12-04 to introduce one thin, pure-protocol support crate **`whisperbook-wire`** hosted inside `whisperbook-contracts`.

## Decision

1. **Strict scope boundary of `whisperbook-wire`:** The crate lives in `whisperbook-contracts/rust/whisperbook-wire` and contains **only** wire-contract and CAS primitives:
   - Strongly typed v2.0 DTOs (`Invocation`, `Limits`, `Request`, `ExecutionProfile`, `ArtifactRef`, `Event`, `Error`, `Capabilities`, `PackOptions`, `TelemetryRecord`).
   - RFC 8785 JCS canonicalization and strict duplicate-key / safe-integer JSON decoding.
   - Unified content-addressed `Store`:
     - `sha2` with `asm` feature enabled on `aarch64` / `x86_64` for hardware SHA-256 acceleration.
     - `HashSet<ArtifactRef>` O(1) grant verification with no artificial 1,024-item cap.
     - Process-local verify-once cache (`PROCESS_VERIFIED` with settled-mtime guard) **and** per-invocation verified read cache (eliminating redundant disk reads and budget blowups).
     - Short-circuit no-op writes when target digest already exists and matches (0 temp files, 0 redundant `fsync`s), plus atomic `renameat2(RENAME_NOREPLACE)` / symlink-safe `O_NOFOLLOW` publication.
     - Single-pass size-bounded JCS serialization (`JsonBudget` + streaming writer).
   - Uniform C ABI & CLI framing helper: `wb_<module>_call`, `wb_<module>_call_with_events` (progress + cooperative cancellation callback), and `wb_<module>_free`, guaranteeing that every refusal after reading an invocation emits a contract-compliant terminal `failed` event.
2. **Preserved ADR 0007 invariants:**
   - Processors (`document`, `cast`, `voice`, `conductor`, `companion`) **still never depend on each other**.
   - `whisperbook-wire` contains **zero** SQLite code, **zero** scheduling/workflow logic, **zero** ML/TTS runtime wrappers, and **zero** domain business logic.
   - Any non-Rust processor (Kotlin, Python, C++) remains 100% conformant by implementing the JSON Schema 2020-12 wire spec alone.

## Considered options

- **Keep strict ADR 0007 (zero shared Rust crate) and fix all 5 stores separately.** Rejected. Maintaining five copies of subtle filesystem atomicity, symlink security, JCS canonicalization, and C ABI event framing creates guaranteed drift and wastes engineering effort.
- **Create a full shared Rust core crate including Conductor and schedulers.** Rejected. That would re-couple processor deployment, plugin separation (ADR 0024), and Companion offloading.

## Consequences

- Roughly 2,500 lines of duplicated store, hashing, JCS, and C ABI boilerplate are deleted across the five Rust repositories.
- Hardware SHA-256 (`sha2/asm`), strict JSON parsing, `Invocation.limits`, streaming progress/cancellation, and zero-redundant-fsync CAS writes become uniform across every processor immediately.
- Versioning of `whisperbook-wire` tracks `whisperbook-contracts` (`2.0.x`), pinned via `workspace.lock.json` and Cargo lockfiles.
