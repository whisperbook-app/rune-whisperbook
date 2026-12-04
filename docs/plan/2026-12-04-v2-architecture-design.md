# Whisperbook v2.0 Target Architecture & Cross-Repo Plan

Written 2026-12-04. Consolidates accepted Architecture Decision Records [0022](../adr/0022-clean-slate-contracts-v2-unified-book-model.md) through [0028](../adr/0028-companion-v2-stateless-compute-with-opt-in-encrypted-sync.md).

Because Whisperbook has no external users yet, v2.0 makes a **clean break** from v1.0/1.1/1.2 drafts — deleting all legacy compatibility shims, unifying the book model, separating GPL and proprietary runtimes into optional Binder-IPC plugin APKs, compressing audio takes to Ogg/Opus, normalizing Conductor's SQLite hot paths, upgrading Android's 4-process pipeline to Binder IPC + `ViewModel`/`StateFlow`, and overhauling Companion for high-throughput pipelined compute plus opt-in E2EE multi-device sync.

---

## 1. End-to-End System Topology

```mermaid
flowchart TB
    subgraph CoreAPK["Core Android APK (100% MIT/Apache-2.0, CI-Buildable)"]
        subgraph PMain["Process: main"]
            UI["Compose UI + Per-Screen ViewModels (StateFlow)"]
            PB["PlaybackService (MediaLibraryService, Gapless Opus)"]
            GOV["PipelineGovernor (RAM / Thermal / Battery Policy)"]
            COND["Conductor v2 (Normalized SQLite + Pooled Conns + Zero-Fsync Reads)"]
        end
        subgraph PImport["Process: :import"]
            IMP["ImportService + ProbeService (AIDL Binder + onTimeout)"]
            DOC["Document v2 (whisperbook-wire)"]
            CAST["Cast v2 CPU/Rules (whisperbook-wire)"]
        end
        subgraph PPrep["Process: :preparation"]
            PREP["PreparationService (AIDL Binder + onTimeout)"]
            VOICE["Voice v2 Supertonic/Opus/Master (whisperbook-wire)"]
        end
        subgraph PSetup["Process: :modelsetup"]
            SETUP["ModelSetupService + WorkManager UIDT Jobs (Queued, Cancellable)"]
        end
    end

    subgraph Plugins["Optional Signed Plugin APKs (IWhisperbookProcessor AIDL + Scoped FDs)"]
        PIPER["com.whisperbook.plugin.piper.fr (GPL-3.0: eSpeak-ng + Piper FR)"]
        QAIRT["com.whisperbook.plugin.qairt (Proprietary: Unified QAIRT HTP NPU)"]
    end

    subgraph Companion["Companion v2 Server (Rust, Axum HTTP/2 + zstd + SSE)"]
        COMP_API["Stateless Compute Plane (/v2/artifacts, /v2/executions)"]
        COMP_POOL["Seat-Aware Warm C Workers (Notify + 10s Lease + Idle Eviction)"]
        COMP_SYNC["Opt-In Blind E2EE Sync Plane (/v2/sync/vault)"]
    end

    UI <-->|"StateFlow"| PB
    UI <-->|"ViewModel"| COND
    PB <-->|"Coalesced 10-15s playback"| COND
    GOV -->|"Binder IPC"| IMP
    GOV -->|"Binder IPC"| PREP
    GOV -->|"Binder IPC"| SETUP
    IMP --> DOC
    IMP --> CAST
    PREP --> VOICE
    IMP -.->|"PluginBinderTransport"| QAIRT
    PREP -.->|"PluginBinderTransport"| PIPER
    IMP -.->|"CompanionHttpsTransport (HTTP/2)"| COMP_API
    PREP -.->|"CompanionHttpsTransport (4x parallel Opus)"| COMP_API
    COMP_API --> COMP_POOL
    COND -.->|"Opt-in AEAD Delta Sync"| COMP_SYNC
```

---

## 2. Contracts v2.0 & `whisperbook-wire` Crate (ADRs 0022, 0023)

### 2.1 `whisperbook-wire` Structure (`whisperbook-contracts/rust/whisperbook-wire`)

All five Rust repositories (`document`, `cast`, `voice`, `conductor`, `companion`) depend **only** on `whisperbook-wire` (never on each other).

```text
whisperbook-contracts/
├── VERSION                          # "2.0.0"
├── schemas/
│   ├── common.schema.json           # ArtifactRef, Limits, ExecutionProfile (semantic_settings + runtime_hints)
│   ├── operations-matrix.schema.json# Single $defs matrix shared by request + derivation-identity
│   ├── invocation.schema.json       # Mandatory Limits support
│   ├── pack-options.schema.json     # Unified pack / option_values / licences for describe()
│   ├── telemetry-record.schema.json # Content-free salted OTLP records
│   ├── artifacts/                   # Open top-level schemas (additionalProperties: true)
│   └── operations/                  # Strict per-operation payloads (incl. voice.preview, voice.render)
└── rust/
    └── whisperbook-wire/
        ├── Cargo.toml               # sha2 (features=["asm"]), serde, serde_json, serde_jcs, tempfile
        └── src/
            ├── lib.rs
            ├── dto.rs               # Typed v2 Invocation, Limits, ExecutionProfile, Event, Error, Capabilities
            ├── jcs.rs               # Single-pass JsonBudget + RFC 8785 canonical JSON encoder
            ├── strict_json.rs       # Duplicate-key & IEEE-754 safe-integer strict JSON parser
            ├── store.rs             # Unified CAS Store: HashSet grants, verify-once + per-call read cache,
            │                        # short-circuit no-op put, O_NOFOLLOW + renameat2(RENAME_NOREPLACE)
            ├── cabi.rs              # Uniform wb_<mod>_call, wb_<mod>_call_with_events, wb_<mod>_free
            └── cli.rs               # Uniform stdin Invocation -> stdout NDJSON Events + stderr diagnostics
```

### 2.2 Key Contracts v2.0 Deltas & Deleted v1 Shims

| Surface | Removed v1 Debt | Clean v2.0 Contract |
|---|---|---|
| **Book Model** | `script_windows` ↔ `character_identity` mutual exclusion; legacy non-identity cast; legacy whole-book script; dead sentence-plan path | Single canonical model: **bounded `script_fragment` windows + anchored character identity + passages (unmerged utterance 0) + block `language`/`read_as` + chapter-slice Cast** |
| **Execution Profile** | Flat `settings` mixing `num_threads` into `wanted_key`; OS `.dylib`/`.so` filenames in `engine_state_sha256` | `semantic_settings` (hashed into `derivation_key`/`wanted_key`) + `runtime_hints` (unhashed); logical engine/pack provenance |
| **Grants & Limits** | Transitive-closure over-granting; 1,024 `Vec` cap in Cast; `Invocation.limits` rejected by `deny_unknown_fields` | `grants.dereferenced` default with O(1) `HashSet` (no 1,024 cap); `Invocation.limits` enforced everywhere |
| **Audio & Voice** | 44.1 kHz PCM WAV takes (317.5 MB/hr); `PRIOR_VERSIONS` aliasing; `archive/voice-reading-v2` split; rejected `pronunciation_intents`; 10-min WAV export | **Ogg/Opus (`audio/ogg`, 48 kHz, 40 kbps VBR, -16 LUFS, 20 ms trim + 5 ms fades)**; `pronunciation_intents`; `voice.preview`; `voice.render` (inline timing); `granularity: "word"`; streaming **M4B / Opus** export |
| **Cast & Attribution** | Frozen `ADAPTER_VERSION = "1.0.0"`; whole-book-only ranker; empty `alternatives`/`evidence`; no `gender_hint` on `unknown` | Semver-bumped adapter/profile versions; slice-compatible ranker; populated top-K `alternatives` + `evidence` + optional `gender_hint` on `unknown` speech; real text-grounded `cast.describe` |
| **Document** | 6 `ENTRY_VERSIONS`, 4 `BEFORE_*` arrays, 24 `describe()` profiles, `deny_unknown_fields` on top-level artifacts | Single v2 profile; open top-level structs (supporting `projection_of`/`correction_map`); EPUB OPF metadata/TOC/cover extraction + PDF `/Outlines`; fixed `O(N)` `clean_gap` |

---

## 3. Unified 3-Transport Processor Interface & Plugin APK Binder IPC (ADR 0024)

Every processor stage (`Document`, `Cast`, `Voice`) in Android invokes a single Kotlin interface:

```kotlin
interface ProcessorTransport {
    val kind: TransportKind // IN_PROCESS_JNI, PLUGIN_BINDER, COMPANION_HTTPS
    suspend fun describe(module: ProcessorModule): CapabilitiesDto
    fun execute(
        module: ProcessorModule,
        invocation: InvocationDto,
        grantedStore: GrantedArtifactProvider,
    ): Flow<ProcessorEventDto> // streams progress, artifact, completed, failed, cancelled
    suspend fun cancel(executionId: String)
}
```

### 3.1 `IWhisperbookProcessor.aidl` (Shared by Internal Workers & External Plugin APKs)

```java
package com.whisperbook.ipc;

import android.os.ParcelFileDescriptor;
import com.whisperbook.ipc.IProcessorCallback;

interface IWhisperbookProcessor {
    // Returns v2 Capabilities JSON (includes pack, option_values, licences, languages)
    String describe();

    // Runs one v2 Invocation.
    // inputShas[i] maps 1:1 to read-only inputFds[i] (scoped strictly to declared input_artifacts).
    // outputDirOrPipe allows the plugin to write staged output artifacts back safely.
    void execute(
        in String invocationJson,
        in String[] inputShas,
        in ParcelFileDescriptor[] inputFds,
        in IProcessorCallback callback
    );

    void cancel(in String executionId);
}

oneway interface IProcessorCallback {
    void onEvent(in String eventJsonLine);
    void onArtifact(in String artifactRefJson, in ParcelFileDescriptor readFd);
}
```

### 3.2 Plugin Packaging & Security Rules

| Package | License | Bundled Native Code | Discovery & Trust |
|---|---|---|---|
| `com.whisperbook.modular` (Core APK) | MIT / Apache-2.0 | `document`, `cast` (rules + ORT CPU), `voice` (Supertonic + Opus + Android TTS), `conductor`, `libonnxruntime.so`, `libsherpa-onnx-c-api.so` | Base Play Store & GitHub Actions CI build (zero GPL, zero QAIRT) |
| `com.whisperbook.plugin.piper.fr` | **GPL-3.0-or-later** (eSpeak-ng) + CC-BY-4.0 (Siwis) + AGPL-3.0 (Tom) | `libwhisperbook_voice_piper.so`, `libsherpa-onnx-piper.so`, full GPL/AGPL/CC notices | Discovered via `com.whisperbook.action.PROCESSOR_PLUGIN`; verified by signing cert SHA-256 + explicit license acceptance |
| `com.whisperbook.plugin.qairt` | **Proprietary Qualcomm AI Stack License** | `libwhisperbook_cast_qairt.so`, unified **single-version QAIRT SDK** (`libQnnHtp*.so`, `libQnnSystem.so`, optional `libQnnGpu.so`), Qualcomm `LICENSE.pdf`/`NOTICE.txt`/`QNN_NOTICE.txt` | Discovered via `com.whisperbook.action.PROCESSOR_PLUGIN`; verified by signing cert SHA-256 + explicit license acceptance *(confirm Qualcomm "incorporated in Your software application" clause before public Play listing)* |

---

## 4. Conductor v2 SQLite Schema & Live-Book GC (ADRs 0025, 0026)

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;
PRAGMA auto_vacuum = INCREMENTAL;
PRAGMA busy_timeout = 5000;
PRAGMA user_version = 200;

-- Structural book state (cast register, chapters, active window index, corrections, voice choices).
-- Updated ONLY on structural commands (never on playback ticks).
CREATE TABLE books (
    book_id            TEXT PRIMARY KEY,
    revision           INTEGER NOT NULL,
    cast_revision      INTEGER NOT NULL,
    cast_snapshot_ref  TEXT,              -- Cached JSON ArtifactRef; head() reads this with 0 fsyncs!
    state_json         TEXT NOT NULL,
    updated_at         INTEGER NOT NULL
);

-- Hot playback state (updated in O(1) without touching books.state_json or structural revision).
CREATE TABLE book_playback (
    book_id              TEXT PRIMARY KEY REFERENCES books(book_id) ON DELETE CASCADE,
    playback_revision    INTEGER NOT NULL,
    intent               TEXT NOT NULL,
    logical_utterance_id TEXT,
    sample_frame         INTEGER NOT NULL DEFAULT 0,
    active_take_sha      TEXT,
    playback_speed       REAL NOT NULL DEFAULT 1.0,
    updated_at           INTEGER NOT NULL
);

-- Append/merge per-utterance heard sample intervals (replaces rewriting full BookState).
CREATE TABLE book_heard_ranges (
    book_id              TEXT NOT NULL REFERENCES books(book_id) ON DELETE CASCADE,
    logical_utterance_id TEXT NOT NULL,
    take_sha             TEXT NOT NULL,
    start_frame          INTEGER NOT NULL,
    end_frame            INTEGER NOT NULL,
    PRIMARY KEY (book_id, logical_utterance_id, take_sha, start_frame)
);

-- Source-anchored bookmarks, highlights, and listener notes.
CREATE TABLE book_bookmarks (
    bookmark_id  TEXT PRIMARY KEY,
    book_id      TEXT NOT NULL REFERENCES books(book_id) ON DELETE CASCADE,
    anchor_json  TEXT NOT NULL,
    note         TEXT,
    created_at   INTEGER NOT NULL
);
CREATE INDEX idx_bookmarks_book ON book_bookmarks(book_id, created_at);

-- Indexed idempotent receipts (eliminates full-table json_extract scan on forget_book / compact_book).
CREATE TABLE receipts (
    command_id   TEXT PRIMARY KEY,
    book_id      TEXT NOT NULL,
    created_at   INTEGER NOT NULL,
    command_hash TEXT NOT NULL,
    receipt_json TEXT NOT NULL
);
CREATE INDEX idx_receipts_book_created ON receipts(book_id, created_at);

-- Event stream split by kind ('structure' | 'playback') so UI only rebuilds reading views on structure changes.
CREATE TABLE book_events (
    book_id  TEXT NOT NULL REFERENCES books(book_id) ON DELETE CASCADE,
    cursor   INTEGER NOT NULL,
    kind     TEXT NOT NULL,
    event    TEXT NOT NULL,
    PRIMARY KEY (book_id, cursor)
);

-- Fast local cache of decompressed reading bytes.
CREATE TABLE book_readings (
    book_id  TEXT PRIMARY KEY REFERENCES books(book_id) ON DELETE CASCADE,
    sha256   TEXT NOT NULL,
    reading  BLOB NOT NULL
);
```

### Live-Book GC (`compact_book`)
1. Prunes `prior_takes` beyond the retained Undo horizon (default: active take + last 2 undo states per utterance).
2. Prunes superseded `windows.historical` snapshots and receipts older than the retention horizon (keeping idempotency hashes for recent commands).
3. Computes the exact live digest set across all books and returns `reclaimable_digests` (or lets the host sweep unreferenced objects in `STORE/objects/`).
4. Runs `PRAGMA incremental_vacuum` to shrink `conductor.sqlite` on disk.

---

## 5. Android 4-Process Pipeline & `PipelineGovernor` (ADR 0027)

### 5.1 Process Ownership & Lifecycle Guarantees

| Process | Components | Responsibilities | Android 15/16 & Lifecycle Rules |
|---|---|---|---|
| `main` | `MainActivity`, `WhisperbookAppGraph`, Per-Screen `ViewModel`s, `PlaybackService` (`MediaLibraryService`), `PipelineGovernor` | Compose UI, gapless Media3 Opus playback, 10–15 s coalesced playback checkpoints, Android Auto/Wear/Widget | Zero blocking disk/JNI on `Dispatchers.Main`; `ViewModel`/`AppGraph` survives rotation; `PlaybackService` keeps 10-item back history & stops `syncQueue()` when idle |
| `:import` | `ImportService`, `ProbeService` | Streaming Document extract/prepare, progressive Chapter-1 Cast unlock + background remaining-chapter Cast, hardware probes | Implements `onTimeout(startId, fgsType)`; exposes `IWhisperbookProcessor` Binder; streams files >20 MB; never killed by `MainActivity.onDestroy()` |
| `:preparation` | `PreparationService` | Windowed script planning, local/plugin/Companion Voice rendering, Opus take adoption, 1–4× concurrent remote passage lanes | Implements `onTimeout(startId, fgsType)`; exposes Binder `StateFlow` events; skips `voice.timing` remote round-trips; quarantines twice-flagged screening passages |
| `:modelsetup` | `ModelSetupService`, WorkManager / UIDT Jobs | Queued, resumable, cancellable pack downloads, SHA-256 verification (digests only, not URLs), pack uninstall | Implements `onTimeout(startId, fgsType)`; uses `JobInfo.setUserInitiated(true)` (API 34+) / WorkManager with Wi-Fi preference; never drops concurrent download requests |

### 5.2 `PipelineGovernor` Concurrency Matrix

| Device Condition | Local `:import` + `:preparation` | Remote Companion Lanes | Local ONNX `runtime_hints.num_threads` | Lookahead Buffer |
|---|---|---|---|---|
| **Charging + `availMem >= 2.5 GB` + `thermal < LIGHT`** | **Parallel overlap allowed** (Ch. 1 playing, Ch. 2 voicing, Ch. 3 analyzing) | Up to `min(server.max_workers, 4)` parallel passages | `4` | Full session / book (WorkManager overnight) |
| **Battery + `availMem >= 2.5 GB` + `thermal == LIGHT`** | Parallel only if remote-offloaded; otherwise prioritize active chapter | Up to `4` parallel passages (minimal phone heat!) | Downshift **`4 → 2`** before `HeatPace` pauses | **15 min ahead** (configurable; pause below 20% battery) |
| **Constrained RAM (`availMem < 2.0 GB`, e.g., 4–6 GB phones)** | **Strict serial local native models** (never load Cast + Voice ONNX simultaneously); remote offload still overlaps freely! | Up to `4` parallel passages | `2` | **10–15 min ahead** |
| **`thermal >= MODERATE`** | Pause local neural stages; `HeatPace` cooldown | Continue remote offload (zero local NPU/CPU heat) | `1–2` or paused | Drain existing buffer |

### 5.3 Progressive Chapter-1 TTFA Flow (<5 s Target)

1. User imports book (local file, HTTPS link, `ACTION_VIEW`, or `ACTION_SEND`) → `ImportService` extracts & prepares Chapter 1 first (or fast full-text extract) and runs Chapter-1 `cast.segment` → `cast.mentions` → `cast.reconcile(ch1)` → `cast.attribute(ch1)`.
2. Chapter 1 unlocks immediately in Conductor (`script_fragment` window 0, **utterance 0 kept unmerged** as sentence 1) while `:import` continues analyzing Chapters `2..N` in the background.
3. `:preparation` immediately renders utterance 0 (`voice.render` → Opus + inline timing) in ~0.5–1.5 s and notifies `PlaybackService` via Binder → audio starts playing in **<5 s** while remaining Chapter-1 passages and future chapters pipeline ahead!

---

## 6. Companion v2 API & Server Blueprint (ADR 0028)

### 6.1 Server Module Layout (Splitting 4,167-line `src/lib.rs`)

```text
whisperbook-companion/src/
├── main.rs          # CLI (serve, invite --endpoint --qr, revoke, health)
├── config.rs        # Strict typed config, idle_timeout_seconds, sync opt-in flag
├── tls.rs           # Rustls hot-reloadable certs + SPKI fingerprint computation
├── auth.rs          # Indexed token_sha256 lookup + PairThrottle + invite URI/QR generator
├── db.rs            # Pooled SQLite (secondary indexes, short transactions only, zero disk I/O under lock)
├── store.rs         # Streaming CAS backed by whisperbook-wire + async background GC sweep
├── routes.rs        # Axum HTTP/2 + tower-http zstd/gzip + SSE/long-poll + /healthz
├── scheduler.rs     # tokio::sync::Notify + seat-aware claiming + 10s leases + CancellationToken
├── pool.rs          # Warm C library worker pool (libloading cross-platform + idle eviction + wb_*_call_with_events)
├── sync.rs          # Opt-in blind E2EE /v2/sync/{vault_id} blob/delta ledger
├── discovery.rs     # Optional mDNS / DNS-SD (_whisperbook._tcp.local.)
└── telemetry.rs     # Content-free OTLP/HTTP+HTTPS (rustls) exporter
```

### 6.2 Endpoints Summary (`/v2/...`)

- **Compute Plane (Zero Book Retention Default):**
  - `GET /healthz` (unauthenticated liveness/readiness check)
  - `POST /v2/pair` (redeem one-time invite; returns SPKI/capabilities/license flags)
  - `GET /v2/capabilities` (advertises `max_workers` per module + processor `describe()` JSONs)
  - `POST /v2/artifacts/exists` (batch SHA-256 presence check for client `UploadJournal`)
  - `PUT /v2/artifacts/{sha256}` (streaming upload + incremental SHA-256, `zstd`/`gzip` decompression)
  - `GET /v2/artifacts/{sha256}` (streaming download + `Range` seek without double-read)
  - `POST /v2/executions` (idempotent submit; supports composite `voice.render` returning Opus + timing)
  - `GET /v2/executions/{id}/events?cursor=N&wait_ms=25000` (long-poll or `Accept: text/event-stream` SSE)
  - `POST /v2/executions/{id}/cancel` | `DELETE /v2/executions/{id}` (immediate release; async file GC)
- **Opt-In Blind E2EE Sync Plane (`/v2/sync/{vault_id}/...`):**
  - `GET /v2/sync/{vault_id}/deltas?since=CURSOR` — fetch ordered opaque AEAD ciphertext deltas
  - `POST /v2/sync/{vault_id}/deltas` — idempotent append of client-encrypted Conductor delta (`delta_id`, `expected_cursor`, `ciphertext_b64`, `nonce_b64`)
  - `DELETE /v2/sync/{vault_id}` — erase vault completely

---

## 7. Cross-Repository Execution Sequence

Every wave ends with green unit, conformance, and integration tests pinned in `rune-whisperbook/workspace.lock.json`.

| Wave | Repositories | Concrete Deliverables | Exit Gate |
|---|---|---|---|
| **Wave 0: Hygiene & Pinning** | `rune-whisperbook` | Move `whisperbook-upload.jks` outside repo; create `workspace.lock.json` (commit SHAs for all 8 repos including `speaker-model`); update `.github/workflows/ci.yml` + `apk.yml` to read lockfile and run all 9 pytest suites | Full CI green on pinned SHAs; zero keystores in workspace |
| **Wave 1: Contracts v2.0 + `whisperbook-wire`** | `whisperbook-contracts` | Author v2.0 JSON schemas (deduplicated ops matrix, `semantic_settings`/`runtime_hints`, Opus takes, `pronunciation_intents`, `gender_hint`, `pack-options`, `voice.preview`/`voice.render`); build & test `rust/whisperbook-wire` crate (JCS, strict JSON, hardware `sha2/asm` CAS store, C ABI event streaming) | `tooling/validate.py` + `cargo test` green for `whisperbook-wire` |
| **Wave 2: Processors v2** | `whisperbook-document`, `whisperbook-cast`, `whisperbook-voice` | Adopt `whisperbook-wire` (delete ~2,500 LOC duplicate store/C ABI code); **Document**: delete 6 legacy versions, fix `O(N²)` `clean_gap`, EPUB cover/budget crashes, PDF flipped-Y `NaN`, dehyphenation, EPUB metadata/TOC/covers, encoding fallback; **Cast**: bump adapter version, unify chapter-slice ranker, accept `reading_book` v2, fix French hyphenated incises (`dit-il`), UK single quotes, multi-paragraph quotes, NFC/Unicode names, populate `alternatives`/`evidence`/`gender_hint`, cache whole-book preprocessing, fix Qwen3 2.5 GB re-hash; **Voice**: delete `PRIOR_VERSIONS`/split, re-integrate `read_as`/dialogue dashes/speed guard, adopt **Ogg/Opus + -16 LUFS mastering + 20 ms trim**, implement `pronunciation_intents` + `voice.preview` + `voice.render` (inline timing) + streaming M4B/Opus export, fix Piper dual-voice cache & 359-file walk, separate Piper & QAIRT plugin native crates | All 3 processor `cargo test` + C ABI event-streaming + EN/FR fixture conformance green |
| **Wave 3: Conductor v2** | `whisperbook-conductor` | Adopt `whisperbook-wire`; implement normalized v2 SQLite DDL (`book_playback`, `book_heard_ranges`, `book_bookmarks`, indexed `receipts`), connection pool, 0-fsync `head()`, `O(page)` `page_of`, diff-only `windows::refresh`, unified windows+character_identity+passages+block_language, fix Supertonic retry seed (`>= 1.0.0`) & `awaited_index(s)`, add `compact_book` live CAS GC & oversized-span auto-split | `cargo test` + 100k-block / 10k-utterance latency & GC benchmarks green |
| **Wave 4: Companion v2** | `whisperbook-companion` | Adopt `whisperbook-wire`; modularize `lib.rs`; decouple SQLite mutex from disk I/O; add secondary indexes, `Notify` + 10 s leases + seat-aware claiming + idle worker eviction + `SIGTERM` + `/healthz` + `zstd` + SSE/long-poll + `POST /v2/artifacts/exists` + TLS telemetry + `libloading` + QR/mDNS pairing + opt-in E2EE `/v2/sync` | `cargo test` + `https_smoke.py` + multi-worker load & E2EE sync tests green |
| **Wave 5: Android v2 & Plugin APKs** | `whisperbook-android`, `whisperbook-plugin-piper-fr`, `whisperbook-plugin-qairt` | Strip GPL Piper & QAIRT out of base APK into signed Binder-IPC plugin APKs (`IWhisperbookProcessor.aidl`); upgrade `:import`/`:preparation`/`:modelsetup` to AIDL Binder IPC + `onTimeout()` + WorkManager UIDT + `PipelineGovernor`; migrate to App-scoped coordinators + `ViewModel`/`StateFlow` + `kotlinx.serialization` + cached `ByteArray` JNI + OkHttp HTTP/2; ship progressive Ch. 1 <5 s TTFA, `MediaLibraryService` (rolling back-history, skip-silence, 50 ms sleep fade), first-run onboarding, actionable errors, TalkBack fix, single-tap jump, `VoiceSheet` audition, Literata/Sepia/Atkinson themes, bookmarks/notes/search, M4B export, QR+mDNS pairing | Full unit + Compose UI + device/emulator E2E + CI Play bundle build green |
| **Wave 6: ML Leap (Parallel Track)** | `whisperbook-speaker-model` | Distill **Ettin-32M/68M with QAT + ±64 banded local attention** (fast CPU on all phones + monolithic HTP in `plugin.qairt`); iterative/Viterbi turn decoding + bare-surname/LitBank/Qwen3-silver retraining + multi-novel calibration; train French/multilingual speaker ranker; wire Conductor corrections back into Cast active learning; port **Kitten TTS 2 Mini + permissive French G2P** to offer native Apache-2.0 French inside core APK | Precision ≥0.95 with ≥65–70% EN coverage, FR ranker baseline, monolithic HTP & fast CPU verified on phone |
