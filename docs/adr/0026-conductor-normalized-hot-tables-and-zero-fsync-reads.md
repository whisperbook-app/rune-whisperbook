---
status: accepted
date: 2026-12-04
amends: 0010, 0022
---

# Conductor v2: normalized hot SQLite tables, connection pooling, and zero-fsync reads

Auditing `whisperbook-conductor` 1.5.1 under real Android playback and multi-process preparation uncovered severe SQLite, I/O, and algorithmic amplification:

- **Monolithic state rewrites & revision storm:** `books.state` stored the entire `BookState` JSON blob in one row and rewrote it wholesale on every accepted command — including 1 Hz `record_playback` ticks (`50–80` SQLite `synchronous=FULL` writes/min, causing **90 lost revision races in 15 min** and forcing Android's UI to rebuild a 35,000-block map every second).
- **Per-call open/DDL/close:** Every C ABI call (`ffi::dispatch`) opened a fresh SQLite connection, executed 3 `PRAGMA` statements + 4× `CREATE TABLE IF NOT EXISTS`, ran one operation, and closed the connection.
- **Read-only `head()` performed 2× `fsync`s:** `bounded_reader::head_of()` unconditionally called `publish_cast()` → `Store::write_json_stream()`, creating a temp file and calling `sync_all()` twice on every UI poll.
- **Unindexed receipt scans & quadratic hotspots:** `forget_book` ran `DELETE FROM receipts WHERE json_extract(receipt,'$.book_id')=?1` (full table scan); `page_of` cloned and re-canonicalized `items` on every row (`O(k²)`) and materialized skipped rows before `offset`; `windows::refresh` rewrote every active fragment across the whole book with `O(U²)` linear `.find()` lookups; `authority_windows::adopt` double-planned every window and bypassed `process_verified`; `work_indices` ignored `awaited_index(s)` at planning gaps.
- **Uncoordinated memory ceilings:** Four separate 128 MiB caches + `ReadingFacts` + `kept` stacked past 700 MB RSS in one process.

With no v1 database migration constraint (ADR 0022), Conductor v2 redesigns its SQLite schema and hot paths cleanly.

## Decision

1. **Normalized hot SQLite schema (separating fast-changing state from structural book state):**
   - `books(book_id PK, revision, cast_revision, cast_snapshot_ref TEXT, state_json TEXT)` — holds structural book metadata, cast register, chapter selection, active window index, and corrections.
   - `book_playback(book_id PK, revision, intent TEXT, logical_utterance_id TEXT, sample_frame INTEGER, active_take_sha TEXT, speed REAL, updated_at INTEGER)` — updated by `record_playback` in O(1) without touching `books.state_json` or bumping the structural `cast_revision` / window revision!
   - `book_heard_ranges(book_id, logical_utterance_id, take_sha, start_frame, end_frame, PRIMARY KEY(book_id, logical_utterance_id, take_sha, start_frame))` — append/merge only the affected utterance row.
   - `book_bookmarks(book_id, bookmark_id PK, anchor_json TEXT, note TEXT, created_at INTEGER)` — durable bookmarks, quotes, and listener notes anchored to source offsets (ADR 0005).
   - `receipts(command_id PK, book_id TEXT NOT NULL, created_at INTEGER, command_hash TEXT, receipt TEXT)` with `CREATE INDEX idx_receipts_book_created ON receipts(book_id, created_at)`.
   - `book_events(book_id, cursor, kind TEXT, event TEXT, PRIMARY KEY(book_id, cursor))` — separates `playback` events from `structure` events so UI observers only reload reading/cast views on structural revisions.
   - `book_readings(book_id PK, sha256 TEXT, reading BLOB)` — unchanged fast local cache, paired with `PRAGMA auto_vacuum = INCREMENTAL`.
2. **Process-local SQLite connection pool & transaction discipline:**
   - Maintain a process-local connection pool keyed by canonical `db_path` (initialized once per path with WAL, `synchronous = NORMAL` for WAL durability without full-checkpoint stalls on playback ticks, `busy_timeout = 5000`, `foreign_keys = ON`, and one-time schema initialization via `PRAGMA user_version`).
   - Use `TransactionBehavior::Deferred` for read-only calls (`head`, `page`, `work`, `observe`) and `TransactionBehavior::Immediate` strictly for mutating commands.
   - Replace destructive `take()`/`keep()` book caching with `Arc<BookState>` in an `RwLock<LruCache<BookId, Arc<BookState>>>` so concurrent readers never evict each other.
3. **Zero-write read paths & algorithmic fixes:**
   - **Zero-fsync `head()`:** Publish `cast_snapshot_ref` *only* when `cast_revision` advances inside a mutating command (`accept_cast`, `set_voice`, `merge_characters`, `separate_characters`, etc.) and store the resulting `ArtifactRef` in `books.cast_snapshot_ref`. Read-only `head()` performs **zero disk writes and zero `fsync`s**.
   - **O(page) `page_of`:** Skip `offset` rows *before* constructing/serializing items, and accumulate exact JCS byte length incrementally instead of cloning + re-canonicalizing the entire array on every row.
   - **Diff-only `windows::refresh` & single-pass `adopt`:** Index utterances by `(chapter_id, script_utterance_id)` in a `HashMap`, rewrite only fragments whose derived utterances changed, route `adopt` through `whisperbook-wire`'s shared verified cache without double-planning, and index only the target chapter's blocks during `plan_window`.
   - **Correct gap priority & oversized-span safety:** Wire `awaited_index(s)` into windowed `work_indices` so seeking into an unprepared chapter always prioritizes that chapter first; auto-split any span exceeding engine byte limits (`4,096` UTF-8 bytes) at sentence/clause boundaries so playback can never permanently stall.
   - **Single unified memory budget:** Cap combined in-process Conductor caches under one shared byte-accounting budget (default 128 MiB on mobile, configurable via host limits) rather than stacking four independent 128 MiB caches.
4. **Coalesced playback checkpointing & listener state:**
   - `record_playback` updates `book_playback` / `book_heard_ranges` without writing a 2×-fsynced `command_receipt` CAS file.
   - Hosts coalesce `record_playback` calls to utterance boundaries, pause/seek/stop transitions, and every 10–15 seconds during continuous listening (keeping sub-second position in-memory in `PlaybackService`).

## Considered options

- **Keep monolithic `books.state` JSON and just throttle Android playback polling.** Rejected. Still leaves read-only `head()` fsyncing twice per call, `forget_book` scanning all receipts, `O(U²)` fragment rewrites on every cast edit, and forces every future listener feature (bookmarks, notes, per-book speed) to bloat every playback write.
- **Normalize every utterance into relational SQLite tables.** Considered and kept scoped: structural utterances stay in compact chapter/fragment blobs while hot-write state (`book_playback`, `book_heard_ranges`, `book_bookmarks`, indexed `receipts`) is normalized, keeping planner logic simple and atomic while eliminating all write amplification.

## Consequences

- `record_playback` drops from multi-millisecond full-book JSON rewrites + 2× CAS fsyncs to sub-millisecond single-row updates, eliminating cross-process revision races during playback.
- Read-only `head()` performs zero disk writes.
- Bookmarks, highlights, notes, and persisted per-book playback speed become durable Conductor-owned state (and sync cleanly via ADR 0028's optional encrypted sync).
