# Plug-and-play processors: each part local or on a server, chosen once per book

Written 2026-11-25. Paths are relative to `/Users/chakib/Documents/code/ai/`. Each statement is marked **measured**, **decided** (by the owner), **proposed**, or **unknown**, as in `whisperbook-speaker-model/HANDOFF.md`.

The decisions below were taken by the owner on 2026-11-25 in one design interview (questions Q1–Q17), each by accepting a stated recommendation or by giving their own answer. The decision record is [ADR 0021](../adr/0021-processors-are-plug-and-play-and-a-book-pins-where-each-runs.md). Nothing here is built yet beyond what "What exists today" lists.

## Why

**Decided (owner):** Whisperbook becomes a plug-and-play system. Its interchangeable parts are processors with their own packs. In Settings the listener chooses, per part, whether it runs on the phone or on a paired server, installs that part, and gets that part's settings screen. The same model options exist on either side.

This extends remote engine part 1 ([design](2026-11-23-remote-engine-design.md), [ADR 0020](../adr/0020-companion-runs-cast-and-voice-for-phones-that-cannot.md)), which already gives each stage a local and a remote implementation, chosen per stage at import and pinned in the book. It adds four things: one rule for what a setting change does to a started book, screens drawn from what a host advertises, a Companion without book state, and observability.

## Goals

1. Document, Cast and Voice are each local or remote, chosen per part.
2. A book never changes host or profile while it is being listened to.
3. The local and remote options of a part come from one source, so they cannot drift apart.
4. Companion holds no book beyond the life of a job.
5. The owner can see how preparation behaves on phones and servers, without any book content leaving a phone.

## Anti-goals

The work fails, even if it runs, if any of these happens:

- A voice the listener has already heard changes mid-book.
- A setting change silently moves a started book to another host.
- A log line, metric or trace carries book text, a title, a character name or a path.
- A phone sends telemetry its listener did not turn on.

## The design

### 1. Layers (Q1, Q10, Q12)

| Layer | Parts | Swappable between phone and server |
|---|---|---|
| Client | UI, media player, playback | No |
| Authority | Conductor | No. Portable to other platforms, always on the listener's device |
| Processors | Document (capture, extract, prepare), Cast, Voice | Yes, per part |
| Store | Artifact store, Conductor database | No. One adapter per platform |

- **Decided:** "text preprocessor" is Document's preparation; Cast stays its own processor.
- **Decided (Q1, owner's answer):** the Conductor is swappable in the sense of portable: the same library is built for Android, and later iPhone or the web (WebAssembly, with the book in the browser). It always runs on the listener's device. Its `command`, `observe` and `work` interface is the contract each platform's client codes against. Running it on a server would be approach B, which the owner rejected on 2026-11-23.
- **Decided (Q10):** every platform's app carries all the processors. Installing a part means downloading or importing its pack; choosing a remote host needs no install, only pairing. Google Play allows downloaded native code only through Play Feature Delivery, iOS does not allow it, and processors are small while weights are large.
- **Decided (Q12):** the store is a fixed interface, put and get bytes by SHA-256 plus the Conductor's database, implemented once per platform (the filesystem on Android and iOS, the browser's origin-private file system on the web). It is never a local-or-server choice: the store holds the book.

### 2. Routing: chosen once per book (Q2, Q6, Q7)

- **Decided (Q2):** a part's setting is the default for new books. At import a book pins, per stage, its host and profile, as remote engine part 1 already does.
- **Decided (Q2, owner's answer):** settings are atomic per book. The listener cannot change a started book's host or profile mid-book. Changing them shows a warning and restarts the book. Books already made keep their stored data.
- **Decided (Q6):** a restart keeps the listener's own decisions, and throws away what was derived from the old setting:
  - **kept:** text corrections, speaker corrections, voice choices made by hand, the reading position. They are anchored to the source (ADR 0004, 0005), not to an engine;
  - **thrown away:** the audio, and Cast's suggestions when Cast's host or profile changed;
  - it is the same book, not a new import.
- **Decided (Q7):** when a book's pinned server is unreachable, preparation pauses, says how much is ready, and offers "restart this book on the phone" as an explicit choice. Nothing falls back silently. **Measured** on the Mac and the phone (remote engine check 3, 2026-11-25): the same engine and words gave different audio bytes, through a float difference and a text normalisation difference between Voice 1.1.5 and 1.1.0.

### 3. Queues (Q8)

- **Decided:** one host does a given stage of a given book. Splitting one book's work between the phone and a server is ruled out by section 2.
- **Decided:** within that host, a queue may feed several workers in parallel. Workers in one pool, on one machine or several, must report identical processor and pack versions; Companion refuses to pool workers that differ.
- The phone already prepares in parallel lanes (phase 4, `whisperbook-speaker-model/docs/phase-4.md`); that is unchanged.

### 4. Settings screens (Q4, Q9)

- **Decided (Q4):** each part's settings screen is built into the app. Dependency injection chooses the screen for the part and its host. A pack is data only: its profiles, its options and its licence text. It never brings UI code.
- **Decided (Q9):** the screen is drawn from the chosen host's `describe()` answer, the same call whether the processor is the local library or behind Companion, plus a pack options schema. The schema is new, in `whisperbook-contracts`. So the local and remote options of a part come from one source, and a screen lists only what that host actually offers.

### 5. Companion without book state (Q3, Q11)

- **Decided (Q3):** Companion keeps no book state. It keeps its job ledger: idempotent submission, leases, fencing, retries and recovery after a phone disconnects (ADR 0008).
- **Decided (Q11):** a job's input and output files are deleted once the phone has collected the outputs. Uncollected outputs are deleted after 24 hours; the server owner can change that limit. A phone that never collected a job sends it again.
- **Decided:** no book cache on the server. Caching books would break the promise that books stay on the phone.
- Server-held model files (ADR 0020's resident assets) are not book state and stay.

### 6. Portability (Q13)

- **Decided:** the client logic (work loop, routing, retries, handing results to the Conductor) stays in Android's Kotlin until a second platform is actually started. Meanwhile the stage interface (`Stages.kt`, local and remote) is kept clean, so moving that logic into a portable Rust client core stays mechanical.
- **Proposed:** that core is the client's own code, shared by its platforms. It is not a runtime shared between processors, so it does not conflict with ADR 0007.

### 7. Observability (Q14–Q17)

- **Decided (Q14):** the phone writes logs and metrics to a local ring buffer and sends nothing by default. Sending is an opt-in in Settings that names the destination: a collector the listener chose, the owner's or their paired Companion's. Companion's own logs and metrics always go to the server owner's collector.
- **Decided (Q15):** records are built from a fixed list of allowed fields, enforced in code:
  - **allowed:** error codes, profile ids, versions, timings, memory, thermal status, and hashed book, job and device ids;
  - **never:** book text, titles, character names, file names, paths, IP addresses, pairing tokens.
- **Decided (Q16):** OpenTelemetry (OTLP) everywhere, into one `grafana/otel-lgtm` container (logs, metrics, traces and dashboards). Companion exports through Rust's `tracing` and OpenTelemetry. The phone uploads its ring buffer in batches when allowed.
- **Decided (Q17):** the first metrics are those the phase checks were written against:
  - seconds of audio prepared per second of preparation;
  - time per stage and per job;
  - ms per dialogue line;
  - peak memory per process;
  - thermal status;
  - job queue depth and attempts per job;
  - failures by error code;
  - seconds from an import's end to a chapter's first recording.

## What exists today

**Measured** (read 2026-11-25 on `whisperbook-android` `feature/remote-stages` 1.6.26 and `whisperbook-companion` `feature/remote-stages` 0.2.5; checked again the same day after remote engine part 1 was merged, on Android `develop` `c0c847f` and Companion `main` `49609f9`, with the same result):

- **Per-stage routing pinned at import exists.** `NativeComposition.invoke` routes each call through `StageRouting` to local or remote `Stages`; the route is written once at import (rulings, task C1).
- **An unreachable server falls back to the phone today.** `StageRouting.where` returns `LOCAL` when the server is unreachable and the phone can run the pinned profile, and `WAIT` otherwise (`StageRouting.kt`). A passage the server began is prepared again on the phone (F-P1's fix). Q7 replaces that fallback with a pause and an explicit restart.
- **Companion keeps job files until the book is deleted.** Artifacts are deleted only when no grant references them, and grants go when a phone deletes its book scope (`whisperbook-companion/src/lib.rs`, around line 1030). There is no deletion on collection and no time limit. Q11 changes that.
- **Companion keeps per-phone book scopes** (`client_books`). Under Q3 a scope stays as an access namespace for a phone's jobs, holding no files once its jobs are collected.
- **No pack options schema, restart flow or observability** exists. **Unknown:** whether any process exports logs or metrics today beyond Android's logcat and Companion's standard error; not checked.

## Repositories and order

**Proposed**, each on its own branch, never merged into a main without the owner:

1. `whisperbook-contracts`: the pack options schema, and the allowed telemetry fields as a schema.
2. `whisperbook-companion`: delete on collection and after 24 hours; refuse a pool of differing versions; OpenTelemetry export.
3. `whisperbook-android`: the restart flow and its warning; the pause on an unreachable server in place of the fallback; settings screens drawn from `describe()`; the ring buffer and opt-in upload.
4. Processors: `describe()` answers that carry what the schema needs, where they do not already.
5. An observability compose file (the one `grafana/otel-lgtm` container) beside the Companion server, outside any repository that holds tokens.

Remote engine part 1, which this work builds on, was merged into `develop` and `main` of its four repositories on 2026-11-25 (owner). Step 1 is done: `whisperbook-contracts` `feature/plug-and-play` `2d3dcc5` adds the pack options and the telemetry record schema (`docs/pack-options.md`, `docs/telemetry.md`).

Step 2 is done on `whisperbook-companion` `feature/plug-and-play` (**measured**: 77 unit and 25 library-worker tests, clippy, format and the HTTPS smoke test pass; not yet run against a phone or a real collector):

- `986b9d5` (0.3.0), section 5: `DELETE /v1/executions/ID` for a collected job; finished jobs expire after 24 h; uploads no job uses yet are kept 10 min; a released input is refused as 403 `forbidden`, which the app already treats as lost and uploads again.
- `0731190` (0.3.1), section 3: every worker of a library module loads one file, so a pool can only mix versions when that file is replaced while the server runs. A module whose files changed since startup now refuses its jobs until the server restarts.
- `96fc6e0` (0.4.0), section 7: content-free logs and metrics as OTLP/HTTP JSON. **Changed from Q16:** the exporter is Companion's own, about 300 lines over `hyper`, not Rust's `tracing` plus the OpenTelemetry SDK. The SDK would add a large dependency tree for four logs and four gauges; the wire format is the same. Not yet tried against a real `grafana/otel-lgtm`.
- `6c9159c` (0.5.0), section 7, left to the builder and decided here: the phone sends **through Companion**, since Android blocks plain HTTP to a collector. `POST /v1/telemetry` parses each record strictly against the contract and forwards it.

**Decided (owner, 2026-11-25, "Rebuild and replay"):** a restart rebuilds the book from its own source under the same id and replays the listener's decisions. The alternative, keeping the audio when only the host changes, was rejected: the Conductor cannot drop a book's takes, and the server's Voice 1.1.5 and the phone's 1.1.0 normalise text differently (check 3).

Step 3 is done on `whisperbook-android` `feature/plug-and-play`, pushed (**measured** on `emulator-5580`; nothing yet on the owner's phone):

- `da08aa8` (1.6.30): formatting only.
- `eec78a6` (1.6.31), section 5: a collected job is released on the server; a job the server forgot is submitted again. Checked live against a throwaway Companion 0.4.0.
- `e74f226` (1.6.32), section 2: the three silent fallbacks to the phone are gone (server away, pairing refused, another server paired).
- `ee16be2` (1.6.33), section 2: restart. A routed story offers "Prepare it on this phone instead"; decisions go to `restarts/<id>.json` first; corrections, chapter selection and the narrator's voice are replayed at once, people's voices and the position after planning. `StoryRestartAcceptanceTest` passes local to local. **Not covered:** people's voices other than the narrator's, windowed books, a restart off a real server, and moving a local story to a server (no screen for it yet).
- `e64a33a` (1.6.34), section 7: phone telemetry, off by default, sent through the paired server. Checked live to a stand-in collector.
- **Not done:** settings screens drawn from `describe()` (section 4) wait for Cast and Voice to advertise packs. No new screen (the restart link and dialog, the telemetry switch) has been looked at on a device screen.

## Left to the builder

- Whether the phone sends telemetry to the collector directly or through Companion.
- Using the contracts' `execution_id` as the trace id that joins phone and server records.
- The warning's wording, under `whisperbook-android/DESIGN.md`.

## Still open for the owner

- The licence screen a phone that is not the owner's must accept before pairing (ADR 0020), which also covers telemetry consent if both appear at pairing.
- How other phones reach the server (open since ADR 0020).
