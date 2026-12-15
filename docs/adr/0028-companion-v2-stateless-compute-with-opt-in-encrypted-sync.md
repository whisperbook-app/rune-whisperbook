---
status: accepted
date: 2026-12-04
amends: 0008, 0020, 0021
---

# Companion v2: high-throughput stateless compute with opt-in encrypted multi-device sync

Decision records [0020](0020-companion-runs-cast-and-voice-for-phones-that-cannot.md) and [0021](0021-processors-are-plug-and-play-and-a-book-pins-where-each-runs.md) established Companion as a private HTTPS job host that holds no book state beyond active job collection (24 h TTL).

Auditing `whisperbook-companion` 0.5.0 and `CompanionClient.kt` uncovered major throughput, deployment, and capability gaps:

- **SQLite mutex held across disk I/O & fsyncs:** A single global `std::sync::Mutex<rusqlite::Connection>` blocked Tokio async workers across 64 MiB uploads, SHA-256 disk re-hashing, JSON parsing, `fsync`, and full `objects/` directory scans (`put_artifact`, `submit_for`, `publish_inner`, `delete_execution_for`).
- **Idle spin & lease fsync storm:** Idle workers polled SQLite every 50 ms (160 tx/s for 8 workers); active workers renewed 30 s leases every 250 ms under `synchronous = FULL` (4 fsyncs/sec per worker); `authenticate` performed a full table scan over `paired_clients`.
- **Head-of-line blocking & infinite RAM retention:** `claim_next()` ignored per-module `WorkerPool` seat saturation (queued Cast jobs starved idle Voice workers); warm workers kept multi-GB models pinned in RAM forever with no idle timeout; `serve()` ignored `SIGTERM` and exposed no `/healthz`.
- **WAV re-upload & cold TLS per request:** Remote Voice ran 3 sequential jobs (`prepare` → `synthesize` → `timing`), deleting the server job after `synthesize` and forcing Android to **re-upload the entire uncompressed WAV** for `voice.timing`; `CompanionClient` instantiated a fresh `SSLContext` and closed the TCP socket on every HTTP call, polled events every 300 ms, and ran only 1 lookahead thread.
- **High pairing & multi-device friction:** Pairing required manually entering 4 fields (including a 64-hex cert fingerprint without `.trim()`), self-signed IP cert regeneration broke all paired phones, and multi-device listeners (phone + tablet/e-ink) had zero way to sync reading position, cast decisions, or bookmarks.

The owner decided on 2026-12-04 to keep Companion **stateless ephemeral compute by default** while adding an **opt-in client-encrypted sync namespace (`/v2/sync`)** and overhauling the server and transport for high-throughput pipelining.

## Decision

1. **Dual-mode privacy boundary (stateless default + opt-in E2EE sync):**
   - **Compute plane (`/v2/capabilities`, `/v2/artifacts`, `/v2/executions`):** Remains **strictly zero-book-retention by default** (ADR 0021). Uploaded inputs and job outputs are deleted immediately upon client collection (`DELETE /v2/executions/{id}`) or after the configurable TTL (default 24 h).
   - **Opt-in Encrypted Sync plane (`/v2/sync/{vault_id}/...`, disabled unless explicitly enabled by both server config and listener):**
     - Stores opaque **AEAD client-encrypted blobs** (XChaCha20-Poly1305 / AES-256-GCM) encrypted with a vault key shared only between the listener's own devices (QR / passphrase-derived via Argon2id — **never sent to Companion**).
     - Syncs compact Conductor deltas only: book catalog metadata, source hash, cast choices & character merges, text/speaker/pronunciation corrections, bookmarks/notes, and conflict-free playback cursors (`max(heard_ranges)` + latest timestamped `(utterance_id, sample_frame)`). Raw books and audio takes stay local on each device (or re-render on demand via Companion compute).
     - Companion remains completely content-blind: zero plaintext book titles, text, character names, or notes ever exist in the sync store.
2. **Eliminate remote audio round-trips & pipeline concurrency:**
   - Deterministic `voice.timing` (when not returned inline by `voice.synthesize`) runs **locally on the client**; better yet, v2 `voice.synthesize` returns inline speech bounds/timing metadata alongside the compressed **Ogg/Opus** take (ADR 0025), turning 3 sequential remote jobs (`prepare` → `synthesize` → `timing`) into **1 compact remote job** (or 1 `voice.render` composite op) with **~18× less payload**.
   - `CompanionClient` records server-retained artifact SHAs in `UploadJournal` cleanly and checks `POST /v2/artifacts/exists` before uploading.
   - Android pipelines up to `min(server.max_workers, 4)` concurrent remote passages per chapter when offloading Voice/Cast, saturating multi-core/GPU Companion hosts instead of serializing on a single lookahead thread.
3. **High-throughput Companion server internals (`whisperbook-companion` v2):**
   - Split the 4,167-line `src/lib.rs` into focused modules (`config`, `tls`, `auth`, `db`, `store`, `routes`, `scheduler`, `runner`, `sync`, `discovery`).
   - **Zero blocking I/O under SQLite locks:** Stage and hash artifact files *before* short SQLite transactions via `spawn_blocking` + connection pool; run `objects/` GC sweeps asynchronously on a periodic background task rather than inside `DELETE /v2/executions/{id}`; add secondary indexes on `executions(status, adapter)`, `execution_artifacts(hash)`, `grants(client, book)`, and indexed lookup `WHERE token_sha256 = ?` in `authenticate`.
   - **Event-driven scheduling & memory hygiene:** Replace 50 ms polling with `tokio::sync::Notify`; renew 30 s leases every 10 s while cancelling immediately via an in-memory `CancellationToken`; make `claim_next()` seat-aware (`WHERE adapter NOT IN (saturated)`) to eliminate head-of-line blocking; add `idle_timeout_seconds` (e.g., 10 min) to reap idle warm C library workers and release multi-GB model RAM; wire `wb_*_call_with_events` (`whisperbook-wire`, ADR 0023) so library workers stream real progress events and capture per-job stderr.
   - **Modern HTTP/2 & ops hygiene:** Stream PUT/GET artifacts (`ReaderStream` + `AsyncSeekExt` for `Range:`) without 64 MiB RAM buffering or double-reads; enable `tower-http` `zstd`/`gzip` compression; add SSE / long-poll event streaming (`GET /v2/executions/{id}/events?cursor=N&wait_ms=25000`), `GET /healthz`, graceful `SIGTERM` + `SIGINT` shutdown, TLS cert hot-reloading, and HTTPS (`rustls`) support in the OTLP telemetry exporter.
   - **Cross-platform worker loading:** Replace Unix-only `dlopen` in `worker.rs` with `libloading` so Windows/Linux/macOS GPU machines can all host Companion natively.
4. **Zero-friction pairing & transport on Android:**
   - `whisperbook-companion invite --endpoint https://...` outputs a `whisperbook://pair?url=...&spki=...&client=...&token=...` URI and an ASCII QR code.
   - Support optional LAN **mDNS / DNS-SD** discovery (`_whisperbook._tcp.local.`), **SPKI pinning** or standard WebPKI trust (so Let's Encrypt / `tailscale cert` renewals never break paired phones), and reverse-proxy URL base paths (`https://host.ts.net/whisperbook`).
   - Replace per-request `HttpsURLConnection` + fresh `SSLContext` in `CompanionClient` with a shared HTTP/2 `OkHttpClient` (connection & TLS session pooling) and show the mandatory Supertonic OpenRAIL-M Attachment A + telemetry consent sheet before third-party pairing (ADR 0020).

## Considered options

- **Keep Companion strictly compute-only with no sync option.** Rejected by the owner: listeners with a phone and a tablet/e-ink reader benefit greatly from opt-in E2EE progress, bookmark, and cast continuity without compromising the zero-retention default.
- **Make Companion the primary plaintext book authority (ADR 0020 option B).** Rejected: breaks offline-first local ownership and forces the server to see plaintext books.

## Consequences

- Remote Voice and Cast offload becomes **4–8× faster** with **>90% lower bandwidth** (Opus + zstd + eliminating WAV re-upload + HTTP/2 pooling + concurrent passage pipelining).
- Multi-device listeners get seamless encrypted progress/cast/bookmark sync when enabled, while zero-sync privacy remains the default.
- Pairing drops from typing 4 error-prone fields (including a 64-char hex digest) to scanning a single QR code or tapping a discovered LAN server.
