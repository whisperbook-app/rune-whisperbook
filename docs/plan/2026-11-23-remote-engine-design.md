# Remote engine, part 1: phones that cannot run the models use a server's Cast and Voice

Written 2026-11-23. Paths are relative to `/Users/chakib/Documents/code/ai/`. Each statement is marked **measured**, **decided** (by the owner), **proposed**, or **unknown**, as in `whisperbook-speaker-model/HANDOFF.md`.

## Why

Whisperbook's best paths need the owner's phone: the English speaker ranker runs on the Hexagon v73 NPU of a Nothing Phone (3), and a preparation process uses 1–2.6 GB. Other people's phones cannot run those models, or cannot run them fast enough.

**Decided (owner, 2026-11-23):** separate the app from the engine, so the engine can also be reached through a server. The server is for:

1. other phones, which cannot run the models the owner's phone runs;
2. later, smarter models for both character selection (Cast) and voice generation (Voice) than any phone can run.

**Decided (owner, 2026-11-23, "A: phone keeps books"):** the phone keeps the book, and the server runs the model stages. This is the offload ADR 0008 already names: same-engine offload first, stronger-engine offload later.

The work is three projects, in this order (**proposed**):

1. **This design:** the split. A phone can have its Cast and Voice run on a paired server, with today's engines and profiles.
2. A smarter Cast profile that only the server runs.
3. A smarter Voice engine that only the server runs.

Parts 2 and 3 each need a model choice, a licence check under ADR 0002 and the owner's approval for downloads. They get their own designs.

## Goals

1. A phone can import, prepare and play a book with Cast and Voice run on a paired server, using the same profiles the owner's phone uses: Cast's `en-speaker-ranker-v1` and Qwen v3, and Voice's `supertonic3-v1`. French Voice (`piper-fr-v1`) stays on the phone in part 1 (see "Licences").
2. The app reaches every model stage through one interface with a local and a remote implementation. Which one a book uses, per stage, is chosen at import and pinned in the book.
3. The server keeps each model loaded between jobs.
4. Each paired phone creates its own books on the server without the owner editing its configuration, and no phone can see another phone's books, artifacts or jobs.
5. With nothing remote, the owner's phone behaves exactly as before.

## Non-goals

- Smarter models (parts 2 and 3).
- A server that keeps books, with the phone as a player only (approach B, rejected below).
- Moving the Conductor, Document or the app's orchestration (`PreparationService`, `ChapterPipeline`, the library) off the phone.
- Syncing a book between devices. ADR 0008 forbids workers acting as a shared store.
- A public service: accounts, billing, sign-up. Phones are paired one by one by the owner.
- iOS.

## Anti-goals

The work fails, even if it runs, if any of these happens:

- A book changes profile, so voices already heard change mid-book. A book pins its profiles; nothing ever swaps them. Moving between machines that run the same profile is allowed: ADR 0008 makes same-engine offload interchangeable.
- Book text leaves the phone without the listener having seen where it goes. Today's companion import already shows the destination; the same holds for Cast and Voice. A local book goes to a server only by the listener's choice.
- A phone uploads model weights, or the server copies them per job.
- The owner's phone gets slower or changes its audio when nothing is remote.

## What exists today

**Measured** (read 2026-11-23 on `whisperbook-android` `feature/reader-ui` 1.5.42 and `whisperbook-companion` `main` 0.1.0):

- **One choke point in the app.** Every stage call goes through `NativeComposition.invoke` (`NativeComposition.kt:666`). It builds the invocation from the module, operation, payload, grants and pinned profile. Then it either calls the native C library (`NativeBridge.call`), or, given an `OffloadTarget`, sends the request to Companion through `CompanionClient.execute`. Afterwards it checks failure events and, for `voice.synthesize`, the audio screening.
- **The app refuses remote Voice and neural Cast.** `invoke` throws "Only document and cast stages can use a companion" for any other module (line 724), and "a companion choice never replaces a selected local neural profile" (line 679) keeps neural Cast local. The Android README states it: "Voice preparation and speech remain local."
- **A book already pins its companion.** An import with a target writes `book.companion` (`NativeComposition.kt:1301`), and `CompanionClient` keeps a durable journal keyed by the book and the request digest.
- **Companion runs one process per job.** `Host::execute` (`whisperbook-companion/src/lib.rs:1468`) spawns `BINARY execute --store ATTEMPT_DIR` per attempt. Every model load therefore happens per job.
- **Companion copies every input into each job.** The same function reads each input artifact whole and writes a copy into the attempt store (`lib.rs:1486–1491`). Model assets are inputs (`model_assets` must be granted, `lib.rs:1034`), so a 145 MB Supertonic pack or a 2.5 GB Qwen file would be copied for every passage. Its default artifact limit is 64 MiB, so the Qwen file could not even be uploaded.
- **Companion only knows books listed in its configuration.** Clients carry fixed `book_ids`, and pairing grants only `pairing_book_ids` ("Book IDs have no wildcard interpretation"). A new book on a phone needs the owner to edit the server's configuration.
- **The processors keep models loaded per process.** Voice holds its engine in process statics (`whisperbook-voice/src/supertonic.rs:411`, `piper.rs:521`), and Cast holds its models the same way (`whisperbook-cast/src/neural.rs:31`, `ranker.rs:154`). A long-lived process that calls the C library therefore loads each model once.
- **Every processor builds a C library.** Cast, Voice, Document and Conductor all declare `cdylib` in `Cargo.toml`, with the `wb_<module>_call(store_path, invocation_json)` / `wb_<module>_free` ABI the phone uses.
- **Voice runs on Apple Silicon.** Its README installs Supertonic 3 with the `mac-arm64` sherpa-onnx 2.0.1 runtime into a host store (`install-supertonic3`), which writes the host-only profile `STORE/profiles/supertonic3-v1.json` holding the runtime's paths. The frozen Voice binary `wb-worktrees/.frozen-bins/r17/whisperbook-voice` is an arm64 Mach-O.
- **Companion cannot be built offline here.** Its crates (axum 0.8, axum-server, rusqlite 0.32, rcgen, rustls) are not in `~/.cargo/registry`, and `cargo metadata --offline` fails. Building it needs a crate download, which needs the owner's approval. **Measured** (2026-11-23, against `Cargo.lock` and crates.io's published sizes): 39 of its 166 registry crates are missing, 24.2 MB in all. The largest are `aws-lc-sys` 0.47.0 (9.7 MB), `libsqlite3-sys` 0.30.1 (5.1 MB) and three Windows-only `winapi` crates (7.1 MB).

## Approaches

| | A: the phone keeps the book, the server runs stages | B: the server keeps the book, the phone plays |
|---|---|---|
| What moves | Cast and Voice calls, through Companion | the library, imports, the preparation loop, the Conductor: about 6–7k lines of Kotlin |
| ADRs | follows 0007, 0008, 0009 | supersedes 0008 |
| Offline | prepared audio stays on the phone | the phone must download takes to listen offline |
| Weak phones | still run Document, the Conductor and Cast's rules, which load no model | run nothing but playback |
| Risk to the owner's phone | one function gets a second implementation | everything measured in phases 3 and 4 is re-verified |

**Decided (owner): A.**

Within A, the server must keep models loaded. Two ways:

- **A1, Companion loads each processor's C library in a long-lived worker process (proposed, picked).** No processor repository changes. The server runs the code path the phone runs, through the same ABI.
- **A2, each processor's command line gets a `serve` loop.** That means four repositories change, and the server would run a path the phone never runs.

## The design

### 1. The app: one stage interface

**Proposed:**

- `invoke` keeps what it does before and after a call: building the invocation, the profile, the grants, the failure check and the audio screening. The call itself goes through an interface, `Stages`, with two implementations:
  - `LocalStages`, today's native branch, unchanged;
  - `RemoteStages`, today's Companion branch.
- **What a book pins, and where it runs** (settled by ADR 0008; the details are Claude's call):
  - A book pins its profiles, as today. Its route names, per stage, a preferred server or none. The stages are `document`, `cast` and `voice`. The Conductor is always local.
  - The route names the server by its pairing, not by endpoint and certificate. The pairing holds the endpoint, the certificate pin and the client; re-pairing (a new certificate, a new address, the Mac replaced by a Linux host) updates it without touching any book.
  - A stage runs on any machine that holds its pinned profile's exact model assets: the preferred server, another paired server, or the phone itself when it has the pack and the device can run it. A server new to a book gets the book's inputs uploaded again: the phone holds them all.
  - A book with no route is all local: every existing book is unchanged.
- The two refusals in `invoke` (lines 679 and 724) are replaced by the route. The route decides where a stage runs; the pinned profile decides what runs.
- **A remote profile is built from the catalog.** For a remote stage, the import builds the execution profile from the app's model catalog (`app/src/main/assets/models/`, which pins every file's SHA-256 and length), not from installed files. Before the import, the app reads the server's capabilities. If the server does not hold that profile's exact model assets, the import refuses with a typed error and says why. Nothing is swapped silently.
- **Whether the phone still needs the pack's files.**
  - **Cast: no.** Cast's outputs name no model file.
  - **Voice: no, under option (a) below (decided, owner, 2026-11-23, "Yes, option (a)").** **Measured** (read 2026-11-23): Voice refuses a library entry whose model assets differ from the profile's (`whisperbook-voice/src/lib.rs:1218`), so every render request, take and timing names the pack's files. The phone's Conductor reads the bytes of every non-JSON file a take or a timing names before accepting it (`whisperbook-conductor/src/artifact_verification.rs:121`), and the app's `GrantDiscovery` resolves every reference to a checked local file.
  - The options:
    - (a) the Conductor and the app accept a model reference they hold no bytes for, when it is a model asset of the book's pinned profile, whose digest and length the app's catalog pins;
    - (b) Voice accepts render requests that name no model files;
    - (c) the phone downloads the voice pack (about 145 MB for English) only so the checks pass.
  - **Decided: (a).** Part 3's server-only voices will be too large for a phone, so the phone must learn to trust a pinned digest it cannot read in any case. (b) weakens what a take's identity pins (ADR 0007). (c) works for part 1 alone, with no code change. Under (a) the Conductor joins the repositories that change. Its rule only applies to references it has no bytes for, so the owner's phone, which has them, keeps its behaviour (check 1).
- **Grants.** A remote request lists its model assets in `input_artifacts`, as today. The phone never uploads them; the server satisfies them from its own models (section 2).
- **Choosing the server.**
  - The companion panel (Settings) gets "Run character and voice models on SERVER" for new imports, next to today's "Use for the next import".
  - When a selected pack cannot run on this phone (not installed, or a device the routing excludes), the import offers the paired server instead of failing.
  - The book's page names the server its voices come from.
  - The exact wording is left to the builder.
- **When the server cannot be reached.**
  - A phone that can run the pinned profile itself continues locally, as ADR 0008's same-engine offload intends.
  - A phone that cannot pauses with a visible state ("Waiting for SERVER") and retries with backoff. Audio already prepared keeps playing, and the reader already shows how much is prepared.
  - No stage ever runs a different profile.
- **Heat pacing** (`HeatPace`) applies to local stages only: a remote synthesis does not heat the phone.
- **Version:** `whisperbook-android` 1.6.0, on a branch from `develop`.

### 2. Companion: models stay loaded

**Proposed:**

- **A new module kind, `library`, in the configuration:** the processor's C library (`.dylib` or `.so`), its symbol prefix (`wb_cast`, `wb_voice`), its host store and a worker count. Command-line modules keep working as today.
- **Workers.** A worker is a Companion subprocess (`whisperbook-companion worker --library PATH --prefix P`).
  - It starts on the module's first job and stays.
  - It reads one request at a time (an attempt store path and the invocation), calls `P_call`, writes the NDJSON response and calls `P_free`.
  - The processor's own process statics keep its models loaded.
- **Failures.**
  - A worker that dies fails its attempt as `unavailable` and retryable, and a new worker starts on the next job.
  - A job over its time limit kills its worker, so its models load again next time.
  - The C ABI returns all events when the call ends, so events are published then. Voice and Cast have no progress to stream.
- **Isolation.**
  - Each job keeps its own attempt store, but its inputs are hard-linked from the object store instead of copied, falling back to a copy across file systems.
  - A worker process is shared across jobs, clients and books. This is the same trust as the phone's `:preparation` process, which serves every book. Configured libraries are trusted local programs, as configured binaries are today.
- **Server-held models.**
  - Each `library` module has a host store provisioned by the owner. For Voice that is the output of `install-supertonic3` (and its Piper equivalent): the model objects and the host-only `profiles/*.json` with runtime paths.
  - A request's `model_assets` whose SHA-256 and length match an object in that store are linked into the attempt store. They are never uploaded and need no client grant.
  - Model assets the store does not hold still need a grant, as today.
  - `GET /v1/capabilities` lists, per module, the profiles and model assets the server holds.
- **Version:** `whisperbook-companion` 0.2.0, on a branch.

### 3. Companion: each phone creates its own books

**Proposed:**

- **Books.**
  - A client may create book scopes: `POST /v1/books` with a `book_id`. The scope belongs to that client, and the ledger keys it by client and book, so two phones can use the same book ID without meeting.
  - Configuration: `client_books: true`, `max_books_per_client` and `max_bytes_per_client`.
- **Deleting a book.** `DELETE /v1/books/ID` drops the client's grants once its running jobs end, then deletes the objects no other grant holds. The app calls it when a book is deleted (`LibraryDeletion`).
- **Pairing a phone.** `whisperbook-companion invite --client NAME` adds a one-time pairing token for one new phone to the ledger. It prints the token and the certificate fingerprint for the owner to pass on, and works without a restart. Today the configuration holds a single pairing token.

### 4. Where the server runs

**Proposed (Claude's call):**

- First host: the owner's Apple Silicon Mac, run natively, not in Docker. Docker on macOS cannot use the Apple GPU, and parts 2 and 3 will want it. Part 1 runs on the CPU.
- A Linux image (Companion already has a `Dockerfile`) comes later.
- TLS stays as today: a provisioned certificate, or the self-signed one pinned by fingerprint on each phone.

**Unknown, the owner's:** how other phones reach the Mac (the same Wi-Fi, a VPN such as Tailscale, or a public address). The code does not depend on it. The deployment and the exposure do, so it is settled before the first phone that is not the owner's. Companion's self-signed certificate names only localhost and 127.0.0.1 (`lib.rs:410`), so serving another phone needs a certificate for the address chosen; re-pairing (section 1) carries it to the phones.

### Licences

- **Tom (AGPL-3.0) stays off the server in part 1 (proposed, Claude's call).** ADR 0017 proposes, unconfirmed by the owner, that "Tom is not used by a hosted offload service unless that service's source is published". Companion and the processors are private. `piper-fr-v1` is one profile holding both Siwis and Tom, so French Voice stays on the phone. Piper is small and runs on the CPU; how fast it runs on weak phones is **unknown**. Serving it is decided when the owner settles that clause.
- **Supertonic 3 is OpenRAIL-M** (`assets/models/voice.json`). ADR 0002 allows a use-restricted model while the project is non-commercial. ADR 0020 records what its licence text requires of a hosted service. If it requires passing its use restrictions on to users, the app shows them when a phone pairs.
- Cast's ranker (MIT) and Qwen3-4B (Apache-2.0) carry no hosting obligation beyond notices.

### 5. The check

**Proposed:** part 1 is done when all of these hold.

1. **Unchanged when local:** the owner's phone, with no route, makes the same audio bytes for the harness book as `develop`, at the same rate of audio per second of preparation within 5%.
2. **Same Cast:** the harness book prepared with remote Cast on the CPU ranker gives the same 1,206 decisions as Cast's `en-speaker-ranker-v1` replay.
3. **Same voice:** remote Supertonic audio either matches the phone's bytes, or, if Apple Silicon's floating point differs from the phone's (**unknown**), passes the transcription check in `rune-whisperbook/bench/voice-engines/` with the same text heard.
4. **Speed:** over Wi-Fi, at least 1.5 s of audio per second of preparation with the screen on and 1.0 with it off, phase 4's pass mark. The phone stands in for a weak one, with every model stage remote. An emulator without an NPU is the second client.
5. **Warm:** a module's second job takes no model load. Its time is under a fifth of the first job's.
6. **Apart:** two paired phones cannot read each other's books, artifacts or jobs (host tests).
7. **Unreachable:** with the server stopped mid-book, the emulator (which cannot run the profile) pauses visibly while prepared audio plays, and the owner's phone continues locally with the same profile. After a restart, both resume with no duplicate takes.

### 6. Repositories and order

- **`rune-whisperbook`:** this design, and ADR 0020, "Companion runs Cast and Voice for phones that cannot". The ADR records the library worker, server-held models and client books. It also records the licence note: serving Supertonic, Piper (a GPL component, ADR 0017), Qwen and the ranker to other people's phones, while the project stays non-commercial (ADR 0002).
- **`whisperbook-companion`:** library workers, server-held models, client books, invite. Building it needs the crate download above.
- **`whisperbook-android`:** the `Stages` interface, routes, remote profiles, the waiting state, the deletion call.
- **Cast and Voice:** no change. Their macOS libraries are built from the commits the app's `develop` pins.
- **`whisperbook-conductor`:** under option (a) of section 1, it accepts a model asset of the pinned profile that it holds no bytes for. The app's `GrantDiscovery` gets the same rule.
- **`whisperbook-contracts`:** no change expected. Companion's HTTP shapes are Companion's own.

The working rules of `whisperbook-speaker-model/HANDOFF.md` apply:
- work in worktrees under `wb-worktrees/`;
- commit every verified checkpoint and push each branch to its private `origin`;
- bump each repository's version;
- merge nothing into a `main` without the owner;
- one phone run at a time, through the merge queue.

## Left to the builder

- Names of the Kotlin interface and types, the worker's framing, pool sizes, retry backoff, the wording on screen.
- Whether remote Voice prepares more than one passage at a time. Start with one, and add more only if check item 4 fails.
- Order of work inside each repository.

## Still open for the owner

1. The crate download for Companion: 39 crates, 24.2 MB, from crates.io, at the versions its `Cargo.lock` pins.
2. How other phones reach the server (section 4), before the first phone that is not the owner's.
3. ADR 0017's Tom clause, before French Voice goes to the server.

## Results (2026-11-24)

**Where the figures come from:**

- **Host level (D1):** a client script talking to the Mac server directly. Companion 0.2.3 on `127.0.0.1:9443`, Cast 1.6.0 (`f901562`), Voice 1.1.5 (`4660917`). Records are in `~/whisperbook-server/host-check-20261124*.json`.
- **App level (D2):** the debug app on the dedicated emulator `wb-remote-engine-36`, which has no model packs. It reached the server at `https://10.0.2.2:9443`.
  - Runs 1 and 2 used 1.6.13 / 80 (`e0211c8`) and 1.6.15 / 82 (`51e4959`) against Companion 0.2.3.
  - **Run 3**, the figures below unless said otherwise, used **1.6.17 / 84** (`feature/remote-stages` `b1d93a0`) against **Companion 0.2.4** (`02e7286`).
- The owner's phone was not used.

**The headline (1.6.17 / 0.2.4):**

- **What works:**
  - pairing, the offer and Supertonic's licence gate, through the UI;
  - every remote Cast stage of the harness book, including the gendered `cast_candidates` version 2 (F4 fixed);
  - **check 2 at app level: 1,206 of 1,206 decisions equal Cast's phone replay**;
  - waiting for the server and resuming with no duplicate job, during an import (run 2) and during preparation (run 3);
  - deleting the book deletes the server's copy in under 0.35 s.
- **What fails:**
  - **F6:** the phone refuses every `voice.prepare` result, so no remote take exists: no Voice, no playback.
  - **F7:** while preparation's chapter step waits for the server, the screens say "Understanding the next selected chapter…", not "Waiting for 10.0.2.2".
  - **F8:** a job running when the server stops is never retried after the restart; that chapter stays unprepared, and "Try again" does not help.

**Findings:**

- **Fixed:**
  - **F1** (fixed in 1.6.14–1.6.15): the app capped every request reference at 64 MiB, the server-held model files included, before sending it.
  - **F4** (fixed in Companion 0.2.4 and 1.6.16): Companion accepted only version 1 references, so it failed the app's `cast.reconcile`, whose `cast.candidate_gender.v1` output is `whisperbook.cast_candidates` version 2. Measured in run 3: the reconcile completes and its version 2 output is used; Voice's `voice_library` version 2 passes as well.
  - **F5** (fixed in 1.6.16–1.6.17): a dropped connection ("unexpected end of stream") failed the import instead of waiting. In run 3 a stop while a job was running and the app was polling it led to waiting. Whether an HTTP request was literally in flight at that instant is unknown.
- **F6 (measured; blocks Voice and checks 3, 4 and part of 7).**
  - **The run:** `voice.suggest` and `voice.prepare` complete on the server; 2.4 s after "Prepare narration" the phone fails with "Invalid portable artifact reference". No `voice.synthesize` is sent. It repeats for every chapter and on every retry.
  - **The cause** (read in the code, consistent with the run): `voice.prepare`'s `whisperbook.render_request` output lists the profile's model files, among them the 78,400,833-byte vector estimator. `CompanionClient.materialize` checks references nested in downloaded JSON with no resident set (`CompanionClient.kt:611`), so the 64 MiB cap refuses the server-held model file. C8 had deferred this case as unrealistic.
- **F7 (measured, UI).** In preparation's chapter step the import writes "Waiting for 10.0.2.2" to its own status and notification only; `preparation.json`, which the library, book page and reader show, keeps "Understanding the next selected chapter… Ready recordings remain playable." With notifications declined, nothing on screen says the server is away. The Voice phase does show "Waiting for 10.0.2.2".
- **F8 (measured; blocks the interrupted chapter).**
  - **The run:** the server was stopped (SIGINT) while chapter 11's `cast.attribute` ran. After the restart Companion marks the attempt `worker_lost`: "explicit retry required", `retryable: true` (it advertises `explicit_worker_lost_retry`).
  - **The app** observes the same execution, maps the failure to a processor failure and shows the server's message. It has a `control(…, "retry")` call that nothing uses, and "Try again" re-observes the same execution. The chapter stays stuck until the book is deleted.
- **F2c (test-only):** the pinned live test reads its receipt without the book (`CompanionClientTest.kt:307`, `:314`), so it fails after its first remote `cast.reconcile` completed.

**The checks:**

1. **Unchanged when local: not run (needs the owner's phone).**
2. **Same Cast:**
   - **Host level: measured-pass.** The 13 recorded harness requests (`cast.reconcile` and 12 `cast.attribute`) gave outputs byte-identical to the phone's replay of `en-speaker-ranker-v1`. Decisions compared by speaker kind and candidate labels: **1,206 of 1,206 same, 0 different**. This covers reconcile and attribute only.
   - **App level (1.6.17): measured-pass.**
     - The harness book imported with route `{cast, voice}`: Document on the phone (its `reading_book` is the replay's), then on the server 12 `cast.segment`, 12 `cast.mentions`, 1 `cast.reconcile` and 12 `cast.attribute`, each completed on its first attempt.
     - Segmentations and mentions are byte-identical to the replay's (12 of 12 each).
     - **Decisions: 1,206 of 1,206 same, 0 different, none missing on either side** (489 unknown, 473 narrator, 244 candidate), by span id as speaker kind and candidate labels, the phase 3 method.
     - The attribution bytes differ from the replay's, as expected: the app's candidates are version 2 (with genders), the replay's version 1. Their label sets are equal (473 candidates).
     - **How the run was made:** Voice fails (F6), so preparation never starts the next chapter's Cast by itself; each chapter was asked for through Contents. The first import lost chapter 11 to F8 (1,084 of 1,084 same); the 1,206 come from a second import of the same file, uninterrupted. Both imports' candidates and shared attributions are byte-identical.
3. **Same voice: not run.** It needs a phone take of a recorded request. At host level, the server's audio equals the 2026-11-14 Mac recording (`ee4d87a1…`), but both are Mac runs. F6 also stops any remote take at app level.
4. **Speed: not run (needs the owner's phone).** F6 stops every remote English book before its first take, so the phone run should wait for the fix.
5. **Warm** (as Ruling 26 restates it: the second job is within 20% of the processor's own warm time): **measured-pass in steady state, host level** (Ruling 31).
   - **Cast's ranker:** 0.466 s against a 0.497 s limit (1.13×).
   - **Qwen:** 20.860 s against 24.821 s (1.01×).
   - **Voice:** within noise of the limit. Jobs with settled links took 0.320–0.348 s against 0.343 s (warm in process: 0.286 s).
   - **Recorded, not hidden:** the second Voice job on a new worker takes about 0.5 s more, once per worker (0.801 s), because the worker's links are made during its first job.
6. **Apart: measured-pass, host level.** Companion's tests: 68 passed on 0.2.3 (A8) and 71 on 0.2.4 (A9), including A4's `two_clients_same_ids_are_apart` and the scoped deletion tests. There is no app-level test.
7. **Unreachable** (app level; each stop a SIGINT, each restart exactly as D1 does, listening again after 6–7 s):
   - **During an import (1.6.15): measured-pass** for waiting and no duplicate job: "Waiting for 10.0.2.2" within 2.1 s, a resume 34–38 s after the restart (the retry backoff), 25 jobs each once.
   - **During preparation (1.6.17), three stops:**
     - **No job running, Voice phase: pass.** "Waiting for 10.0.2.2" within 2 s in the reader and on the book page; resumed 32–36 s after the restart; no new job.
     - **No job running, chapter step: pass for resume, fail for the note (F7).** The step waited and resumed 35–40 s after the restart; the chapter ran once.
     - **A job running: fail (F8).** The step waited (no "end of stream" failure, so F5 holds), then failed 66 s after the restart on the `worker_lost` job.
     - **No duplicate jobs:** each book's 58 executions have distinct requests; every chapter's Cast ran once.
   - **Not observed (F6, no audio exists):** prepared audio playing while the server is away, and exactly one take per passage.
   - **On the phone:** that half of check 7 needs the owner's phone.

**Also measured at app level:**

- **Pairing:** through Settings → Companion server over the pinned certificate (`e565c6db…`), with an invite, in under 4 s. Done in all three runs.
- **The offer:** "Run character and voice models on 10.0.2.2" appears in the panel and in "Add a story". The server's capabilities match the app's catalog for `en-speaker-ranker-v1` and `supertonic3-v1`.
- **The licence gate:** Supertonic's sheet and the acceptance saved per pairing. Since 1.6.15 the full licence is reflowed, the sheet's list fades at the bottom, and "Read the full licence" is an underlined link.
- **The book page** says "Voices come from 10.0.2.2" for a routed book.
- **Deletion:** "Delete for good" removed the book from the phone at once (a tombstone remains; its bytes wait for the sweep's 15-minute grace) and the server's copy in under 0.35 s: its book row, 58 executions, 93 grants and 183 events. Re-importing the same file afterwards ran every stage again with no stale state.
- **The owed deletion of a routed import** was settled when the book was saved: no pending deletion was left.
- **The live tests (1.6.17):**
  - `realOwnBookRunsOnceUploadsOnceAndIsDeleted`: **pass.** Own book created, `cast.reconcile` at the server's listed adapter version, the input uploaded once over three calls, the book deleted.
  - `realPinnedOffloadPersistsReceiptAndResumesExactExecution`: **fail** at its receipt read (F2c). Before it: pairing; the encrypted connection file holds neither the endpoint nor the token in clear; protocol 1.0.0; a wrong pin refused with an SSL error; a book created; its first remote `cast.reconcile` completed. Its book was deleted.
  - Both tests end with `disconnect()`, which also removes the app's own pairing.
- **Not captured:** the reading view with remote audio playing (F6).
