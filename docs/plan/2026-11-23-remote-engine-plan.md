# Remote engine, part 1: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A phone that cannot run the models has its Cast and English Voice run by a paired Companion server with today's profiles, while the phone keeps the book.

**Architecture:**
- Companion gains library workers: long-lived subprocesses that load a processor's C library, so models stay loaded.
- It also gains server-held model assets, hard-linked into each job, and books that each phone creates for itself.
- The Conductor accepts a model file of the book's pinned profile that the phone does not hold.
- The Android app sends every stage call through one `Stages` interface, local or remote, chosen per book by a `StageRoute` written at import.

**Tech stack:**
- Rust 2024 (axum 0.8, rusqlite, tokio) for Companion.
- Rust for the Conductor.
- Kotlin, Compose and JUnit 4 for Android.
- The processors' C ABI: `wb_<module>_call(store_path, invocation_json) -> char*` (NDJSON) and `wb_<module>_free(char*)`.

**Spec:** `docs/plan/2026-11-23-remote-engine-design.md` (approved by the owner on 2026-11-23). Paths below are relative to `/Users/chakib/Documents/code/ai/`.

## Global Constraints

- **The phone keeps the book.** The Conductor always runs on the phone.
- **Profiles are pinned.** A book pins its profiles, and nothing swaps them. Moving between machines that run the same profile is allowed (ADR 0008).
- **Text leaves the phone only by choice.** A local book goes to a server only by the listener's choice.
- **No model weights travel.** The phone never uploads model weights, and the server never copies them per job.
- **"With nothing remote, the owner's phone behaves exactly as before"** (check 1).
- **French Voice stays local.** French Voice (`piper-fr-v1`) stays on the phone in part 1. A French book's route never contains `voice`.
- **Versions:** `whisperbook-android` 1.6.0, `whisperbook-companion` 0.2.0, `whisperbook-conductor` 1.4.8.
- **Cast and Voice: no change.**
- **Companion's new crates:** the only new crates are the 39 approved for download (24.2 MB, the versions in Companion's `Cargo.lock`). The C library is opened through `unsafe extern "C"` declarations of `dlopen`, `dlsym`, `dlclose` and `dlerror` from the platform C library, not through a new crate.
- **Wording on screen, verbatim from the spec:** "Run character and voice models on SERVER" and "Waiting for SERVER", with SERVER replaced by the paired endpoint's host name.
- **Working rules** (`whisperbook-speaker-model/HANDOFF.md`, `docs/merge-queue.md`):
  - work only in worktrees under `wb-worktrees/`;
  - commit every verified checkpoint and push its branch to its private `origin`;
  - bump the repository's version in the commit that changes it;
  - merge nothing into a `main`;
  - any download needs the owner's approval with file, source and size;
  - one phone run at a time, through the merge queue session, after the owner's go-ahead.
- **Branches:**
  - `whisperbook-companion` `feature/remote-stages` from `main`, worktree `wb-worktrees/companion-remote-stages`;
  - `whisperbook-conductor` `feature/unheld-model-assets` from `develop`, worktree `wb-worktrees/conductor-unheld-models`;
  - `whisperbook-android` `feature/remote-stages` from `develop` (1.5.41 `0744392`), worktree `wb-worktrees/android-remote-stages`;
  - `rune-whisperbook` `design/remote-engine` (exists, worktree `wb-worktrees/rune-remote-engine`).

## Review Focus

1. **Two phones with the same book ID or execution ID never see or block each other's work.** The phone builds execution IDs as `scope:operation:digest`, and book IDs repeat across phones. Test: Task A4, `two_clients_same_ids_are_apart`.
2. **Remote Voice sends each artifact once per server and book, not once per passage.** Re-uploading a long book's reading closure per passage would make remote preparation far too slow on mobile data. Test: Task C3, `second_execute_uploads_nothing_new`.
3. **When a worker dies or the server restarts mid-job, the job fails as retryable and the next job starts a fresh worker.** The phone retries, and no take is duplicated. Tests: Task A2, `dead_worker_fails_retryable_and_restarts`; Task C5, `unreachable_then_back_resumes_without_duplicates`.
4. **When the server has lost artifacts the phone's journal records as uploaded** (data directory wiped), the phone forgets that book's journal and uploads again, once. Test: Task C3, `lost_server_artifacts_are_uploaded_again_once`.
5. **When a weak phone later downloads the pack for a remote book, the file it now holds is checked as usual.** A corrupt file still fails; the "no bytes" rule applies only when the file is absent. Tests: Task B1, `present_corrupt_pinned_model_still_fails`; Task C4, `present_model_file_is_still_verified`.

---

## Part A: Companion (`whisperbook-companion` 0.2.0)

Verify every task with these commands, run from `wb-worktrees/companion-remote-stages` with `CARGO_HOME=/Users/chakib/Documents/code/ai/wb-worktrees/.cargo-homes/companion`:
- `cargo fmt --check`
- `cargo test --locked --offline`
- `cargo clippy --locked --offline --all-targets -- -D warnings`

### Task A1: The worker subprocess

**Files:**
- Create: `src/worker.rs`, `tests/fixtures/fake_processor.c`, `tests/library_worker.rs`, `tests/common/mod.rs`
- Modify: `src/main.rs` (new subcommand), `src/lib.rs` (`pub mod worker;`)

**Interfaces:**
- Produces:
  - `pub fn worker::run(library: &Path, prefix: &str) -> Result<(), Box<dyn std::error::Error>>`. It reads stdin lines `{"store":"<abs path>","invocation":{...}}` and, for each, writes one stdout line: `{"output":"<the C call's NDJSON, verbatim>"}`. If the library cannot be opened or a symbol is missing, it writes one line `{"error":"<message>"}` and exits 2.
  - CLI: `whisperbook-companion worker --library PATH --prefix PREFIX`, where PREFIX matches `^wb_[a-z]+$`.
  - Test helper: `tests/common/mod.rs::fake_library(dir: &Path) -> PathBuf` compiles `fake_processor.c` with `cc -shared -fPIC` into `libfake.dylib` (macOS) or `libfake.so` (Linux).
- Fake library (`wb_fake_call` / `wb_fake_free`):
  - It keeps a static call counter.
  - It answers with one `completed` event whose `result` carries `{"calls":N,"store":"<store_path>"}`.
  - If the invocation's payload has `"mode":"crash"`, it calls `abort()`.

- [ ] **Step 0: Fetch the approved crates.** Only after the owner approves the 39 crates (24.2 MB): `CARGO_HOME=… cargo fetch --locked`. Expected: the fetch succeeds, then `cargo test --locked --offline` passes the existing 20 tests.
- [ ] **Step 1: Write the failing test** `worker_keeps_state_between_calls` in `tests/library_worker.rs`. It spawns `env!("CARGO_BIN_EXE_whisperbook-companion") worker --library <fake> --prefix wb_fake`, writes two request lines, and asserts the two `output` lines decode to `completed` events with `calls` 1 and 2. Add `worker_reports_missing_symbol`: prefix `wb_absent` gives an `error` line and exit status 2.
- [ ] **Step 2: Run the tests.** `cargo test --locked --offline --test library_worker`. Expected: FAIL (no `worker` subcommand).
- [ ] **Step 3: Implement `worker::run` and the `Worker` subcommand.** Declare `dlopen`, `dlsym`, `dlerror` and `dlclose` in an `unsafe extern "C"` block. Open with `RTLD_NOW | RTLD_LOCAL`. The two functions are `unsafe extern "C" fn(*const c_char, *const c_char) -> *mut c_char` and `unsafe extern "C" fn(*mut c_char)`.
- [ ] **Step 4: Run the tests.** Expected: PASS, plus the existing 20.
- [ ] **Step 5: Commit** "feat: a worker subprocess serves a processor's C library across jobs (0.2.0-dev)" and push.

### Task A2: The `library` module kind and its worker pool

**Files:**
- Create: `src/pool.rs`
- Modify: `src/lib.rs`: `Module` (84-93), `Config` (29-57), `Host::open` validation (255-266), `Host::execute` (1468-1598), `Inner` (138-144)
- Test: `tests/library_worker.rs`

**Interfaces:**
- Consumes: the worker protocol from Task A1.
- `Module` gains these fields, all `#[serde(default)]`:
  - `kind: ModuleKind`, with `#[serde(rename_all = "lowercase")] enum ModuleKind { Command /*default*/, Library }`;
  - `library: Option<PathBuf>`;
  - `symbol_prefix: Option<String>`;
  - `store: Option<PathBuf>`;
  - `max_workers: usize`, default 1, between 1 and 8.
- `binary` stays required for both kinds and still answers `describe` at startup.
- `Config` gains `worker_binary: Option<PathBuf>`, `#[serde(default)]`, defaulting to `std::env::current_exe()`.
- `Host::open` refuses a `library` module unless `library` is an absolute existing file, `symbol_prefix` matches `^wb_[a-z]+$`, and `store` is an existing directory.
- Produces:
  - `pub(crate) struct WorkerPool`, one per `library` module, held in `Inner.pools: HashMap<String /*adapter_id*/, WorkerPool>`.
  - `pub(crate) async fn WorkerPool::call(&self, store: &Path, invocation: &Value, deadline: tokio::time::Instant) -> Result<String /*ndjson*/, ApiError>`.
  - `pub(crate) fn WorkerPool::kill_busy(&self, attempt_store: &Path)`.
- Make `Host::router` and `Host::start_workers` `pub` if they are not, for `tests/library_worker.rs`.
- Behaviour:
  - A `library` job's attempt store is built as for `command`.
  - Its NDJSON goes through the same line limit (1 MiB), `strict_json::parse`, `validate_event`, `publish` and terminal rules as a `command` child's stdout.
  - While the call runs, the existing 250 ms renew tick runs. If renewal fails, the worker is killed and the attempt fails as `unavailable`, retryable.
  - The 300 s deadline kills the worker and fails as `resource_exhausted`.
  - A worker that exits or returns `{"error":…}` fails the attempt as `unavailable`, retryable, and is dropped. The next job spawns a new one.

- [ ] **Step 1: Write failing tests** in `tests/library_worker.rs`. They use `Host::open` with one `library` module on the fake library, `worker_binary = env!("CARGO_BIN_EXE_whisperbook-companion")`, `--http-loopback`-style router calls through `tower::ServiceExt::oneshot`, and `start_workers()`.
  - `library_jobs_share_one_warm_worker`: two submitted executions complete, with `result.calls` 1 then 2.
  - `dead_worker_fails_retryable_and_restarts`: an execution with payload `mode:"crash"` ends `failed`, code `unavailable`, `retryable:true`. The next execution completes with `calls` 1.
  - `cancel_kills_a_busy_worker`: payload `mode:"sleep"` (the fake sleeps 30 s) plus cancel. The state is `cancelled` within 2 s, and the next job completes with `calls` 1.
  - `library_module_validation`: a relative `library`, a bad prefix, or a missing `store` each make `Host::open` fail.
- [ ] **Step 2: Run the tests.** Expected: FAIL to compile (no `kind` field).
- [ ] **Step 3: Implement** `ModuleKind`, the config validation, `WorkerPool` and the dispatch in `Host::execute`. Extract the existing stdout line handling into one function that both kinds feed.
- [ ] **Step 4: Run the full suite.** Expected: PASS, and every existing test passes unchanged.
- [ ] **Step 5: Commit** "feat: library modules keep their models loaded in a worker pool" and push.

### Task A3: Inputs are linked, and server-held model assets need no grant

**Files:**
- Modify: `src/lib.rs`: `Module`, `validate_request` (947-1044), `submit_for` (1055-1147), `Host::execute` input staging (1485-1493), capabilities (766), `load_capabilities` (437-499)
- Test: `tests/library_worker.rs`, `src/tests.rs`

**Interfaces:**
- `Module` gains `#[serde(default)] resident_assets: Vec<ArtifactRef>`. `Host::open` checks that each one exists at `<store>/objects/<sha256>` with the right length and digest, and refuses to start otherwise.
- Produces:
  - `fn link_or_copy(from: &Path, to: &Path) -> Result<(), ApiError>`: `std::fs::hard_link`, falling back to `atomic_file` with the source's bytes when linking fails with `CrossesDevices` or `Unsupported`.
  - `fn resident(&self, adapter_id: &str, r: &ArtifactRef) -> bool`.
- Rules:
  - In `submit_for` and `validate_request`, a ref in `execution_profile.model_assets` for which `resident(adapter, r)` holds must be listed in `input_artifacts` (unchanged), but skips `validate_grant`.
  - In `execute`, resident refs are linked from `<store>/objects/`, and every other input from the host object store.
  - Every regular file under `<store>/profiles/` is linked into `<attempt>/profiles/`. These are host-only profiles with runtime paths, such as Voice's `supertonic3-v1.json`.
  - Resident objects are never imported back into the host store or granted. `import_ref` skips them.
- Capabilities:
  - Each module entry gains `"kind"` and `"resident_model_assets": [ArtifactRef…]`.
  - `features` gains `"library_workers"` and `"resident_model_assets"`.

- [ ] **Step 1: Write failing tests.**
  - `resident_model_asset_needs_no_grant`: a request whose profile names a resident asset the client never uploaded completes.
  - `non_resident_model_asset_still_needs_grant`: the same request with an asset that is not resident gives `undeclared_artifact` or `forbidden`, as today.
  - `inputs_are_hard_linked`: inside the fake call, `stat` of the input object in the attempt store has the same inode as the host object. The fake reports the inode in its result when payload `mode:"inode"`.
  - `capabilities_list_resident_assets`.
  - `startup_refuses_missing_resident_asset`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement** the rules above.
- [ ] **Step 4: Run the full suite.** Expected: PASS.
- [ ] **Step 5: Commit** "feat: server-held model assets are linked into each job, never granted or copied" and push.

### Task A4: Each phone creates and deletes its own books

**Files:**
- Modify: `src/lib.rs`: `Config`, schema (295-311), `book_scope` (544-549), `assert_owner` (1149-1163), `submit_for`, the router (347-366), the end of `publish`
- Test: `src/tests.rs`

**Interfaces:**
- `Config` gains `#[serde(default)] client_books: bool`, `max_books_per_client: usize` (default 64) and `max_bytes_per_client: u64` (default 4 GiB). The defaults are Claude's call.
- Schema: `CREATE TABLE IF NOT EXISTS client_books (client TEXT, book TEXT, state TEXT NOT NULL, created INTEGER NOT NULL, PRIMARY KEY(client,book))`, where `state` is `active` or `deleting`.
- Routes (authenticated):
  - `POST /v1/books` `{"book_id":S}` returns `{"book_id":S,"state":"active"}`. It is idempotent. It gives 403 when `client_books` is false, and 409 `book_limit` above `max_books_per_client`.
  - `DELETE /v1/books/{id}` returns `{"book_id","state":"deleting"|"deleted"}`.
- `book_scope` accepts a configured book or an `active` `client_books` row.
- Executions are stored under the internal key `"{client}/{execution_id}"`. Responses still show the client's `execution_id`. A migration rewrites existing rows in `executions`, `events` and `commands`.
- Client IDs must match `^[A-Za-z0-9._-]{1,64}$`. `Host::open` checks configured clients against it.
- Deletion:
  - It marks the book `deleting`, refuses new submissions with 409 `book_deleting`, and cancels queued executions.
  - Once no execution of that client and book is `running`, it deletes their grants, events and executions, then every object in `objects/` that no grant references.
  - The sweep runs at the `DELETE` call and after each terminal `publish`.
- Uploads (`put_artifact`) give 409 `quota_exceeded` when the bytes granted to a client would exceed `max_bytes_per_client`.

- [ ] **Step 1: Write failing tests** (`src/tests.rs`, existing `fixture()`, `call()` helpers).
  - `client_creates_and_uses_its_own_book`.
  - `two_clients_same_ids_are_apart`: alice and bob both create `book-x` and submit execution `e1` with different requests. Both get their own snapshot, neither gets 409, and neither can read the other's artifact.
  - `book_limit_and_quota`.
  - `delete_waits_for_running_then_removes_objects`: a `slow` job runs while the book is deleted. `deleting` is returned, the job finishes, then the book's objects are gone, and an object also granted to bob stays.
  - `client_books_off_forbids_create`.
  - `old_execution_ids_survive_migration`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite.** Expected: PASS.
- [ ] **Step 5: Commit** "feat: each paired phone creates and deletes its own books" and push.

### Task A5: Invites, pairing for own books, and certificates for a LAN name

**Files:**
- Modify: `src/main.rs`, `src/lib.rs` (`pair` 700-759, schema, the TLS setup where the self-signed certificate is made, near `lib.rs:410`)
- Test: `src/tests.rs`, `tests/https_smoke.py`

**Interfaces:**
- CLI: `whisperbook-companion invite --config PATH --client NAME` prints `{"client_id":NAME,"pairing_token":T,"certificate_sha256":HEX}`.
  - It opens the ledger directly with `rusqlite` (busy timeout 5 s), without `Host::open`, so it works while `serve` holds the data-directory lock.
  - It stores `sha256(T)`, never T.
- Schema: `CREATE TABLE IF NOT EXISTS invites (token_sha256 TEXT PRIMARY KEY, client TEXT NOT NULL UNIQUE, created INTEGER NOT NULL, consumed INTEGER)`.
- `pair`:
  - It first matches `sha256(pairing_token)` against an unconsumed invite whose `client` equals the request's `client_id`. It marks the invite consumed and inserts into `paired_clients` with books `[]`.
  - Otherwise it uses today's single `pairing_token` path, unchanged.
- `Config` gains `#[serde(default)] dev_cert_names: Vec<String>`: extra DNS names and IP addresses for the self-signed certificate. A change of names makes a new certificate, and the new fingerprint is printed at startup.
- Capabilities `features` gains `"client_books"` (only when enabled) and `"invites"`.

- [ ] **Step 1: Write failing tests.**
  - `invite_pairs_once_while_serving`: one host is open, `invite` runs against the same data directory, pairing succeeds, and a second pairing with the same token gives 403.
  - `invite_token_is_not_stored`: the ledger does not contain T.
  - `invite_for_other_client_id_is_refused`.
  - Extend `tests/https_smoke.py` to pair through an invite.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and `python3 tests/https_smoke.py target/debug/whisperbook-companion`. Expected: PASS.
- [ ] **Step 5: Release.** Set the version to 0.2.0 in `Cargo.toml`, `Cargo.lock` and README line 1. Document `kind`, `library`, `symbol_prefix`, `store`, `resident_assets`, `max_workers`, `worker_binary`, `client_books`, the limits, `dev_cert_names`, `invite`, and `/v1/books` in the README. Commit "release: 0.2.0, library workers, server-held models, own books, invites" and push.

---

## Part B: Conductor (`whisperbook-conductor` 1.4.8)

Verify with `CARGO_HOME=/Users/chakib/Documents/code/ai/wb-worktrees/.cargo-homes/conductor cargo test --locked --offline` from `wb-worktrees/conductor-unheld-models`. Baseline: 312 pass, 4 ignored.

### Task B1: A pinned model file the phone does not hold is accepted

**Files:**
- Modify:
  - `src/artifact_verification.rs` (`VerificationSession`, :26-53, and `reference`, :105-143)
  - `src/artifact.rs` (`Store`)
  - `src/authority.rs` (`adopt_take` :3405-3411, `accept_artifacts` :966-983)
  - `src/authority_windows.rs:543`
  - `src/capabilities.rs`, `src/protocol.rs` (`FEATURES`, :55-75)
  - `src/process_verified.rs` (:124-146)
- Test: `src/verify_once_tests.rs`, `src/artifact_verification_tests.rs`

**Interfaces:**
- Produces:
  - `pub(crate) fn Store::holds(&self, r: &ArtifactRef) -> bool`: whether the object file exists.
  - `pub(crate) fn VerificationSession::with_pinned_models(self, pinned: &'a [ArtifactRef]) -> Self`.
  - `pub(crate) fn pinned_model_assets(profile: &Value) -> Vec<ArtifactRef>`, in `authority.rs`, decoding `BookState.profile["model_assets"]`.
  - `pub const UNHELD_MODEL_ASSETS_FEATURE: &str = "conductor.unheld_model_assets.v1"`, advertised in `describe` with the book features.
- The rule (in `reference`, before `store.read`): a ref is accepted without reading when all of these hold:
  - its `media_type` is not JSON;
  - its `schema_id` is `whisperbook.model_asset`;
  - it is granted;
  - it is in `pinned`;
  - `!store.holds(r)`.

  A ref whose file exists is read and checked as today.
- `adopt_take`, `accept_artifacts` and the window path pass `pinned_model_assets(&s.profile)`.
- A ref accepted by the rule counts as recorded for `process_verified`, so its parents can still be recorded as verified once.

- [ ] **Step 1: Write failing tests** in `verify_once_tests.rs`, using `Book::new` (which writes seven model files and pins them).
  - `unheld_pinned_model_is_accepted`: delete `Book::model`'s object file, then `passage(0)` is accepted.
  - `unheld_unpinned_model_is_refused`: re-pin a profile without that asset, delete it, and `adopt_take` is refused with `unavailable`. That is the `artifact_io` path, as today.
  - `present_corrupt_pinned_model_still_fails`: overwrite the model file with wrong bytes, and the refusal is `artifact_integrity`.
  - `unheld_model_parents_are_verified_once`: two passages, and the shared script's reads (`take_read_counts()`) equal those of a book whose model files are present.
  - In `artifact_verification_tests.rs`, `window_fragment_accepts_unheld_pinned_model`.
  - Test that `describe` lists `conductor.unheld_model_assets.v1`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement** the rule and the feature.
- [ ] **Step 4: Run the full suite.** Expected: 312 + new tests pass, 4 ignored.
- [ ] **Step 5: Release 1.4.8:**
  - `Cargo.toml`, `Cargo.lock` and README line 3;
  - append an "Implementation release 1.4.8" paragraph to the README naming the rule;
  - commit "release: 1.4.8, a pinned model file the phone does not hold is accepted on its pin";
  - push.

---

## Part C: Android (`whisperbook-android` 1.6.0)

Verify from `wb-worktrees/android-remote-stages`:
- `scripts/build-android.sh testDebugUnitTest lintDebug assembleDebugAndroidTest`. Baseline: 287 unit tests and 0 lint errors.
- `scripts/format-kotlin.sh --dry-run --set-exit-if-changed`.
- Device tests run on the emulator only: `scripts/build-android.sh connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=<Test>`.

`org.json` is a stub in JVM unit tests. Logic with decisions takes plain Kotlin types and is tested on the JVM; JSON handling is tested on the emulator.

### Task C1: The book's route, and where a stage runs

**Files:**
- Create: `StageRoute.kt`, `StageRouting.kt`, `app/src/test/java/com/whisperbook/modular/StageRoutingTest.kt`, `app/src/androidTest/java/com/whisperbook/modular/StageRouteJsonTest.kt`
- Modify: `BookMetadata.kt` (32-37), so `route` is written once at import and never merged over

**Interfaces:**
- Produces:
  - `enum class Stage(val module: String) { DOCUMENT("document"), CAST("cast"), VOICE("voice") }`.
  - `data class StageRoute(val remote: Set<Stage>, val pairingId: String?)`, with `companion object { val LOCAL = StageRoute(emptySet(), null); fun parse(json: JSONObject?): StageRoute }`.
  - `fun StageRoute.json(): JSONObject`: `{"remote":["cast","voice"],"pairing_id":"…"}`, stored under the book key `"route"`.
  - `enum class Where { LOCAL, REMOTE, WAIT }`.
  - `object StageRouting { fun where(stage: Stage, route: StageRoute, localCapable: Boolean, serverReachable: Boolean, serverHolds: Boolean): Where }`.
  - `fun StageRouting.backoffMillis(attempt: Int): Long`: 5 000 ms, doubling, capped at 300 000 ms.
- Rules:
  - A stage not in `route.remote` runs `LOCAL`.
  - Otherwise it runs `REMOTE` if the server is reachable and holds the profile.
  - Otherwise `LOCAL` if `localCapable`, else `WAIT`.
  - A book without `route` (every existing book, and the legacy `companion` key, which is never read back) is `LOCAL`.

- [ ] **Step 1: Write failing JVM tests.** `where_table` covers all 16 rows, and `backoff_doubles_and_caps` checks attempts 0, 1, 2 and 10, which give 5 000, 10 000, 20 000 and 300 000. Write the emulator test `route_round_trips_and_absent_is_local`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests.** Expected: PASS, and the 287 existing tests still pass.
- [ ] **Step 5: Commit** "feat: a book's route says which stages a server runs (1.6.0-dev)" and push.

### Task C2: One `Stages` interface behind `invoke`

**Files:**
- Create: `Stages.kt` (the interface, `LocalStages` and `RemoteStages`), `app/src/androidTest/java/com/whisperbook/modular/StagesRoutingTest.kt`
- Modify: `NativeComposition.kt` (`invoke`, 666-807, and its call sites 531, 661, 1106, 1527), `PreparationService.kt` (522, 536)

**Interfaces:**
- Consumes: `StageRoute` and `StageRouting` (C1).
- Produces:
  - `interface Stages { fun execute(module: String, invocation: JSONObject, granted: List<JSONObject>, call: StageCall): JSONObject }`. It returns the `completed` event's `result`, and throws `ProcessorFailure` on a `failed` event or a remote failure.
  - `data class StageCall(val bookId: String?, val profileId: String, val documentObserver: NativeDocumentObserver?, val onNativeStart: ((Int) -> Unit)?)`.
  - `class LocalStages(private val composition: NativeComposition) : Stages`: today's lines 748-780, moved as they are.
  - `class RemoteStages(private val composition: NativeComposition, private val client: CompanionClient) : Stages`. It throws `ServerUnreachable(server: String, cause: IOException)` when the server cannot be reached.
  - `class WaitingForServer(val server: String) : IllegalStateException("Waiting for $server")`.
- `invoke` changes:
  - It replaces `offload: OffloadTarget?` with `route: StageRoute = StageRoute.LOCAL`.
  - It decides with `StageRouting.where`. On `ServerUnreachable` it decides again with `serverReachable = false`.
  - On `WAIT` it throws `WaitingForServer`.
  - It keeps the profile building, grants, audio screening (791-804) and `output_refs` extraction around the call.
  - The refusals at 679-687 and 723-726 are removed.
- Every call site passes the book's route: `StageRoute.parse(book.optJSONObject("route"))`.

- [ ] **Step 1: Write failing emulator tests** with hand-written fake `Stages`.
  - `no_route_calls_local_only`.
  - `remote_cast_and_voice_go_remote`.
  - `unreachable_and_capable_runs_local`.
  - `unreachable_and_not_capable_waits`: `WaitingForServer` is thrown.
  - `voice_quality_screening_applies_to_remote_results`: a remote `completed` result with `mostly_silent_audio` still fails with `audio_quality:`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.** Make `invoke` testable with injectable `Stages`: `internal var localStages` and `remoteStages` on `NativeComposition`, defaulting to the real ones.
- [ ] **Step 4: Run** the unit tests, lint and the new emulator test. Expected: PASS, and the 287 still pass.
- [ ] **Step 5: Commit** "refactor: stage calls go through one Stages interface, local or remote" and push.

### Task C3: `CompanionClient` for Cast and Voice, own books and the upload journal

**Files:**
- Modify: `CompanionClient.kt` (`Connection` 56-68, `pair` 86-121, `capabilities` 135-138, `execute` 174-245, `validateOffloadRequest` 730-792, the journal database)
- Test: `app/src/androidTest/java/com/whisperbook/modular/CompanionClientTest.kt`, in its existing style

**Interfaces:**
- `Connection` gains `pairingId: String`: a UUID made at `pair`, and kept across `selectBook`.
- Produces:
  - `fun residentModelAssets(): Map<String /*adapter_id*/, Set<String /*sha256*/>>` (from `/v1/capabilities`, cached per connection).
  - `fun holds(profile: JSONObject): Boolean`: every `model_assets` sha256 is resident for the profile's `adapter_id`.
  - `fun ownBooks(): Boolean`: whether capabilities features contain `client_books`.
  - `fun createBook(bookId: String)` and `fun deleteBook(bookId: String)`.
- `validateOffloadRequest`:
  - It accepts `document.*`, `cast.*` and `voice.*` operations.
  - A pinned profile is accepted when its model assets are resident (`holds`).
  - The `profile_id == "default"` and `adapter_version == "0.1.0"` requirements are dropped.
  - French Voice profile `piper-fr-v1` is refused ("French voices stay on the phone").
- Upload journal: table `uploads(scope TEXT, book TEXT, sha256 TEXT, PRIMARY KEY(scope,book,sha256))` in `remote-executions.sqlite`.
  - `execute` uploads only inputs not in the journal, and never uploads a resident model asset.
  - If submission fails with `undeclared_artifact`, `forbidden` or 404 on an artifact, it clears that book's journal rows and retries the submission once.
- The remote book is the local book ID, created with `createBook` before the first upload.
- One paired server at a time, as today. A book whose route names another `pairingId` runs on the current server when `holds(profile)` is true. The journal's scope includes the endpoint and pin, so a new server gets the book's inputs uploaded again.

- [ ] **Step 1: Write failing tests.**
  - `second_execute_uploads_nothing_new`: count `PUT`s.
  - `resident_model_assets_are_never_uploaded`.
  - `lost_server_artifacts_are_uploaded_again_once`.
  - `voice_operations_are_accepted_french_voice_refused`.
  - `pairing_id_survives_select_book`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** "feat: the companion client runs Cast and Voice, creates its books and uploads each artifact once" and push.

### Task C4: Remote profiles without packs, and model files the phone does not hold

**Files:**
- Modify:
  - `GrantDiscovery.kt` (8, `discover` 68-101)
  - `NativeComposition.kt` (606, `profile` 1020-1023, `castProfile` 1026-1038, `open_book` 1250-1265, `warmCastReconcile` 490)
  - `PreparationService.kt` (308-362 and 440-447)
  - `ModelPacks.kt` (`pinnedProfile` 86-112)
- Test: `app/src/androidTest/java/com/whisperbook/modular/GrantDiscoveryAcceptanceTest.kt`, `app/src/test/java/com/whisperbook/modular/CastRoutingTest.kt`

**Interfaces:**
- Produces:
  - `GrantDiscovery(resolve: (JSONObject) -> File, unheld: (JSONObject) -> Boolean = { false })`. A non-JSON ref for which `unheld(ref)` is true and whose object file is absent is listed as a grant without resolving.
  - `fun ModelPacks.catalogAsset(sha256: String, byteLength: Long): Boolean`: whether the pair appears in any bundled catalog under `assets/models/`.
- Behaviour:
  - For a stage in the book's route, the import pins `ModelPacks.pinnedProfile(module, settings)`, which is built from the catalog only, and never calls `ModelPacks.profile`, which requires installed files.
  - For a remote-Voice book, `PreparationService` skips the `packs.installed` check (329-331) and compares the pinned model assets with `pinnedProfile`, not `profile` (356-362).
  - `warmCastReconcile` returns without work for a remote-Cast book.
  - Before writing a route with `voice`, the import requires the bundled Conductor to advertise `conductor.unheld_model_assets.v1` (`supportsFeature`). Otherwise it refuses with a typed error.
  - `NativeComposition` builds `GrantDiscovery(::objectFile) { ModelPacks(context).catalogAsset(it.getString("sha256"), it.getLong("byte_length")) }`.

- [ ] **Step 1: Write failing tests.**
  - `unheld_catalog_model_is_granted_without_file`.
  - `unheld_unknown_model_still_fails`: a model asset not in any catalog throws "Artifact integrity check failed".
  - `present_model_file_is_still_verified`: a corrupt present file fails.
  - A JVM test that `pinnedProfile` needs no installed marker, by extending `CastRoutingTest`'s catalog reading.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.** The app's bundled Conductor must be 1.4.8 (Task B1). Build it into `jniLibs` with `scripts/build-native.sh` from `wb-worktrees/conductor-unheld-models`.
- [ ] **Step 4: Run** the unit tests, lint and the two emulator tests. Expected: PASS.
- [ ] **Step 5: Commit** "feat: remote books pin catalog profiles and accept model files the phone does not hold" and push.

### Task C5: Waiting for the server, and heat pacing for local work only

**Files:**
- Modify:
  - `PreparationService.kt` (`status` 163-199, `begin` 127-134, the window loop 1185-1461)
  - `ImportService.kt` (326-374)
  - `ui/ReaderHost.kt` (456-469)
  - `app/src/main/res/values/strings.xml`
- Test: `app/src/androidTest/java/com/whisperbook/modular/RemotePreparationTest.kt`

**Interfaces:**
- Consumes: `WaitingForServer` (C2) and `StageRouting.backoffMillis` (C1).
- Produces:
  - The preparation status state `"waiting"`, with message "Waiting for SERVER" and the field `"server"`.
  - `ui/ReaderHost.kt` shows `"waiting"` as a quiet note, not a problem notice, with no "try again" action.
- Behaviour:
  - On `WaitingForServer`, preparation and import write `waiting`, sleep `backoffMillis(n)` and retry the same step, with no limit, until the service is stopped.
  - Audio already prepared plays throughout.
  - `HeatPace` waits and rests apply only when the next step's `Where` is `LOCAL`.

- [ ] **Step 1: Write failing emulator tests.** Use a fake `RemoteStages` that throws `ServerUnreachable` N times, then answers.
  - `unreachable_then_back_resumes_without_duplicates`: the status passes through `waiting`, preparation ends `ready`, and the book holds exactly one take per passage.
  - `waiting_is_not_an_error_notice`.
  - `heat_pace_is_skipped_for_remote_steps`: a fake `HeatPace` sensor reporting hot does not delay remote steps.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** "feat: a remote book waits visibly for its server, and only local work is paced for heat" and push.

### Task C6: Choosing the server at import, the book page, deletion, and the release

**Files:**
- Modify:
  - `CompanionPanel.kt` (45-197)
  - `MainActivity.kt` (82, 90, 128, 154, 167, 594-606)
  - `ImportService.kt` (93-99, 131, 310-316)
  - `NativeComposition.kt` (1059-1301, the `LibraryDeletion.Host` at 358-402)
  - `LibraryDeletion.kt` (35-70)
  - `ui/SettingsScreen.kt` (67, 114-148), `ui/BookScreen.kt`, `ui/StorySheets.kt`
  - `strings.xml`
  - `app/build.gradle.kts` (13-14)
  - `VERIFICATION.md`, `README.md`
- Test: `app/src/test/java/com/whisperbook/modular/LibraryDeletionTest.kt`, `app/src/androidTest/java/com/whisperbook/modular/RemoteImportTest.kt`

**Interfaces:**
- `MainActivity.nextImportOffload: OffloadTarget?` becomes `nextImportRoute: StageRoute?`. `importOnWorker(…, route: StageRoute?)` replaces `offload` in the import request (`"route"`) and in the import fingerprint.
- `CompanionPanel`:
  - When `ownBooks()` holds, it shows the switch "Run character and voice models on SERVER". On, it sets `nextImportRoute = StageRoute(setOf(CAST, VOICE), pairingId)` for English and `setOf(CAST)` for French.
  - When `ownBooks()` does not hold, the old book chips stay.
- Import:
  - When the selected Cast or Voice pack cannot run on this device (`CastRouting.module` gives none, or the pack is not installed), a server is paired, and `holds(profile)` holds, the add-story sheet offers the server, naming it. Only the listener's tap writes the route.
  - The import calls `createBook(bookId)` before its first remote stage.
- `ui/BookScreen.kt` shows "Voices come from SERVER" for a route containing `voice`, and "Characters come from SERVER" for `cast` alone.
- `LibraryDeletion.Host` gains `fun forgetRemote(bookId: String) {}`.
  - The `NativeComposition` implementation calls `CompanionClient.deleteBook`.
  - On failure it keeps the ID in `noBackupFilesDir/companion/pending-deletions.json` and retries at the next `sweepIfPending()`.
- Version: `versionCode = 66`, `versionName = "1.6.0"`.

- [ ] **Step 1: Write failing tests.**
  - JVM `LibraryDeletionTest`: `delete_calls_forget_remote_once` and `forget_remote_failure_is_retried_on_resume`, using `FakeHost`.
  - Emulator `RemoteImportTest`: `server_offer_only_after_tap_writes_route` and `french_route_never_contains_voice`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the unit tests, lint, format check and `assembleDebug assembleDebugAndroidTest`. Expected: PASS, 0 lint errors.
- [ ] **Step 5: Release.**
  - Add a `VERIFICATION.md` entry for 1.6.0 marking what was run and that the phone was not.
  - Add a README paragraph replacing "Voice preparation and speech remain local".
  - Commit "feat: Cast and Voice on a paired server for phones that cannot run them (1.6.0)" and push.

---

## Part D: On the Mac and the phone

### Task D1: Provision the Mac server and run the host checks

**Files:**
- Create: `rune-whisperbook/docs/adr/0020-companion-runs-cast-and-voice-for-phones-that-cannot.md`, `rune-whisperbook/scripts/remote_engine_check.py`
- Server config: `~/whisperbook-server/config.json`. It holds tokens and is never committed.

**Steps:**
- [ ] **Step 1: List what the Mac already holds.**
  - The Supertonic 3 model files and the `mac-arm64` sherpa-onnx 2.0.1 runtime (`whisperbook-voice/.cache/runtime`);
  - the ranker v3 ONNX and the ONNX Runtime dylib Cast used in phase 3;
  - the Qwen3-4B Q4_K_M GGUF.

  Ask the owner to approve anything missing, giving file, source and size.
- [ ] **Step 2: Build the macOS libraries and binaries** of Cast and Voice with `cargo build --release --locked --offline`, from the commits the app's `develop` pins (Cast `develop`, Voice 1.1.5). Record their SHA-256s.
- [ ] **Step 3: Provision the host stores.**
  - Voice: `whisperbook-voice install-supertonic3 --store ~/whisperbook-server/voice-store …`.
  - Cast: install the ranker and Qwen objects and Cast's host-only runtime profile in `~/whisperbook-server/cast-store`, following Cast's README for each profile.
  - Set each module's `adapter_version` to the one the app's catalog pins, and `resident_assets` to the catalog's `artifact` entries.
  - Startup's `describe` check must pass.
- [ ] **Step 4: Run the server.** `whisperbook-companion serve --config ~/whisperbook-server/config.json`, with `client_books: true`, `dev_cert_names` set to the Mac's LAN name and address, Voice `max_workers: 1` and Cast `max_workers: 1`.
- [ ] **Step 5: Write the host check.** `scripts/remote_engine_check.py` pairs through an invite, creates a book, and submits a captured `voice.synthesize` request twice and one `cast.attribute` request, all exported from the emulator's store. Expected:
  - check 5: the second Voice job's time is under a fifth of the first's;
  - check 3: the audio bytes are compared with the phone's take for the same request, and any difference is recorded, so the transcription check is needed;
  - check 6 is the Companion tests from Task A4.
- [ ] **Step 6: Write ADR 0020.** Record the library worker, server-held models, own books, option (a) (decided, owner), Tom kept off the server, and the Supertonic OpenRAIL-M obligations, read from its licence text. Commit it on `design/remote-engine` and push.

### Task D2: The emulator, then the phone

- [ ] **Step 1: On the emulator** (no NPU), import the harness book with route `{cast, voice}` to the Mac. Expected:
  - check 2: Cast decisions equal Cast's `en-speaker-ranker-v1` replay, all 1,206, compared with the tool `whisperbook-speaker-model/docs/phase-3.md` names;
  - check 7: stop the server mid-book, see "Waiting for SERVER" while prepared audio plays, restart it, and see no duplicate takes.
- [ ] **Step 2: Ask the owner and the merge-queue session for one phone run of 1.6.0.**
  - Check 1: a local book's audio bytes equal `develop`'s for the harness book, and `prep_rate.sh` is within 5%.
  - Check 4: a remote book over Wi-Fi reaches at least 1.5 s of audio per second of preparation with the screen on and 1.0 with it off.
  - Check 7 on the phone: with the server stopped, it continues locally with the same profile.
- [ ] **Step 3: Record** each check as measured in `docs/plan/2026-11-23-remote-engine-design.md`, marking which passed and which did not. Commit and push.
