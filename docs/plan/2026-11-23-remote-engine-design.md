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
  - The first run used 1.6.13 / 80 (`e0211c8`).
  - The rerun used **1.6.15 / 82** (`feature/remote-stages` `51e4959`), with F1 fixed.
- The owner's phone was not used.

**The headline (1.6.15):**

- **What works:**
  - the app pairs and offers the server;
  - Supertonic's licence gate;
  - remote `cast.segment` and `cast.mentions` for all 12 chapters, byte-identical to the phone replay's;
  - "Waiting for 10.0.2.2" while the server is down during an import, then a resume with no duplicate job.
- **What fails:** the server refuses the app's `cast.reconcile` (F4). So no remote book gets past the import: no decisions to compare, no Voice, and no preparation to interrupt.

**Findings:**

- **F1, fixed in 1.6.14–1.6.15.**
  - **What it was:** the app refused every remote request whose profile has a model file over 64 MiB, before sending it ("Invalid portable artifact reference").
  - **Measured on 1.6.15:** the ranker's 603 MB model file now passes, and Cast jobs run on the server.
- **F4 (measured; blocks app-level checks 2, 4 and 7 past the import).**
  - **The run:** the app's `cast.reconcile` reached the server and failed there with `integrity_failure` "Invalid full artifact reference".
  - **The cause** (read in the code, consistent with the run):
    - For English books the app asks for `cast.candidate_gender.v1` (seen in the failed job's request).
    - With that feature, Cast 1.6.0 returns `whisperbook.cast_candidates` version 2 (`cast-gender` `src/gender.rs:672`).
    - Companion 0.2.3 accepts only version 1 references (`ArtifactRef::validate`, `companion-remote-stages` `src/lib.rs`), so it fails the job when it publishes the result.
  - **Why D1 passed:** the recorded phase-3 reconcile asked for no feature and returned version 1.
- **F5 (measured).**
  - **The run:** stopping the server while a request was in flight ended an import with "unexpected end of stream on com.android.okhttp.Address@…" instead of waiting.
  - **The cause:** `RemoteErrors.map` treats only a connection, timeout, host, socket or TLS failure (or HTTP 502–504) as "cannot reach". OkHttp's end-of-stream error is a plain `IOException`.
  - **Inferred, not observed:** preparation uses the same mapping.

**The checks:**

1. **Unchanged when local: not run.** It needs the owner's phone.
2. **Same Cast:**
   - **Host level: measured-pass.** The 13 recorded harness requests (`cast.reconcile` and 12 `cast.attribute`) gave outputs byte-identical to the phone's replay of `en-speaker-ranker-v1`. The decisions in those outputs, compared by speaker kind and candidate labels: **1,206 of 1,206 same, 0 different**. This covers reconcile and attribute only.
   - **App level (1.6.15): measured up to reconcile, then blocked by F4.**
     - Document ran on the phone: its `reading_book` is byte-identical to the replay's.
     - The server's `cast.segment` (12 of 12) and `cast.mentions` (12 of 12) outputs are byte-identical to the phone replay's.
     - `cast.reconcile` was refused. So **0 of 1,206 decisions were compared**.
3. **Same voice: not run.** There is no phone take of a recorded request. At host level, the server's audio equals the 2026-11-14 Mac recording (`ee4d87a1…`), but both are Mac runs.
4. **Speed: not run.** It needs the owner's phone. F4 also stops any remote English book at its import, so the phone run should wait for the fix.
5. **Warm** (as Ruling 26 restates it: the second job is within 20% of the processor's own warm time): **measured-pass in steady state, host level** (Ruling 31).
   - **Cast's ranker:** 0.466 s against a 0.497 s limit (1.13×).
   - **Qwen:** 20.860 s against 24.821 s (1.01×).
   - **Voice:** within noise of the limit. Jobs with settled links took 0.320–0.348 s against 0.343 s (warm in process: 0.286 s).
   - **Recorded, not hidden:** the second Voice job on a new worker takes about 0.5 s more, once per worker (0.801 s), because the worker's links are made during its first job.
6. **Apart: measured-pass, host level.** Companion 0.2.3's tests: 68 passed, 0 failed (A8), including A4's `two_clients_same_ids_are_apart` and the scoped deletion tests. There is no app-level test.
7. **Unreachable:**
   - **During an import, app level (1.6.15): measured-pass for waiting and no duplicate jobs.**
     - The server was stopped with SIGINT after the first 7 remote Cast jobs.
     - "Waiting for 10.0.2.2" appeared within 2.1 s, under "Getting ready".
     - The server was restarted as before and listened again after 6.7 s. The import resumed 34–38 s later: the retry backoff.
     - The server ran 25 jobs for that book: 12 segment, 12 mentions and 1 reconcile, each once, on its first attempt. Then F4 stopped it.
   - **One stop mid-request failed the import instead of waiting** (F5).
   - **During preparation: not run** (F4). So these were not observed: playback while waiting, and exactly one take per passage.
   - **On the phone:** that half of check 7 needs the owner's phone.

**Also measured at app level:**

- **Pairing:** through Settings → Companion server over the pinned certificate (`e565c6db…`), with an invite, in under 4 s. Done twice (1.6.13 and 1.6.15).
- **The offer:** "Run character and voice models on 10.0.2.2" appears in the panel and in "Add a story". The server's capabilities match the app's catalog for `en-speaker-ranker-v1` and `supertonic3-v1`.
- **The licence gate:** Supertonic's sheet and the acceptance saved per pairing. On 1.6.15:
  - the full licence is reflowed;
  - the sheet's list fades at the bottom;
  - "Read the full licence" is an underlined link.
- **The live tests:**
  - **On 1.6.13:** both failed. They used `document.*`, and one assumed a configured book.
  - **On 1.6.15:** both still fail, at their first `cast.reconcile`. The server answers that adapter version 0.1.0 of profile `default` is neither the installed `whisperbook-cast` 1.0.0 nor listed by its `describe`. The test helper pins 0.1.0.
  - **What passed before that point:**
    - pairing;
    - the encrypted connection file holds neither the endpoint nor the token in clear;
    - the protocol version is 1.0.0;
    - a wrong certificate pin is refused with an SSL error;
    - own books are offered, and a book is created;
    - both books were deleted by the tests' cleanup.
- **Not captured,** because F4 means no routed book exists: the book page line "Voices come from 10.0.2.2", and the waiting note during preparation.
