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
  - Run 3 used 1.6.17 / 84 (`b1d93a0`) against Companion 0.2.4 (`02e7286`).
  - **Run 4**, the Voice and check 7 figures below, used **1.6.18 / 85** (`feature/remote-stages` `23f68fe`) against Companion 0.2.4, installed over run 3's data.
- **Phone level (2026-11-24, owner's go-ahead):** the owner's A024 on app **1.6.20 / 87** (`feature/remote-stages` `dd60bd1`, code as 1.6.19 `77afc8d`), against Companion **0.2.5** on `127.0.0.1:9443`, reached through `adb reverse` over wireless debugging (Wi-Fi through the adb tunnel, not a direct LAN connection). Checks 1, 4 and 7's phone half; see "Phone run" at the end.

**The headline (1.6.18 / 0.2.4, emulator):**

- **Remote English books work end to end:**
  - pairing, the offer and Supertonic's licence gate;
  - every Cast stage on the server, with **1,206 of 1,206 decisions equal to Cast's phone replay**;
  - Voice on the server, with takes the reader plays.
- **Waiting is safe:**
  - when the server stops, the screens say "Waiting for 10.0.2.2" and ready audio keeps playing;
  - after the restart the work resumes, and a job cut off mid-run is retried as attempt 2 of the same execution;
  - every passage has exactly one take.
- **Deleting a book deletes the server's copy** in under 0.35 s.
- **Still open:** checks 1, 3 and 4 need the owner's phone.

**Findings** (all fixed as measured):

- **F1** (fixed in 1.6.14–1.6.15): the app capped every request reference at 64 MiB, the server-held model files included, before sending it.
- **F4** (fixed in Companion 0.2.4 and 1.6.16): Companion accepted only version 1 references, so it failed the app's `cast.reconcile`, whose `cast.candidate_gender.v1` output is `whisperbook.cast_candidates` version 2.
- **F5** (fixed in 1.6.16–1.6.17): a dropped connection ("unexpected end of stream") failed an import instead of waiting.
- **F6** (fixed in 1.6.18): the phone refused every `voice.prepare` result. Its `render_request` lists the Supertonic model files, and the 64 MiB cap was applied to that 78 MB file nested in a downloaded output.
- **F7** (fixed in 1.6.18): preparation's chapter step said "Understanding the next selected chapter…" while it waited for the server.
- **F8** (fixed in 1.6.18): a job running when the server stopped came back `worker_lost` ("explicit retry required"). The app never sent the retry, so that chapter stayed stuck.
- **F2c** (test-only, fixed in 1.6.18): the pinned live test read its receipt without the book.

**The checks:**

1. **Unchanged when local: audio measured-pass; rate: no regression on 1.6.24 (re-run below), first run's deficit explained as chance** (phone, 1.5.43 against 1.6.20, on "Chronicles of Amber" `1e5e8c29`, the measured book `ab1213a8` having been deleted):
   - **Audio:** 283 of 283 utterances both builds recorded are byte-identical.
   - **Rate:** three turns, A, B, A again. A (1.5.43) 1.50 from 26.2 °C; **B (1.6.20) 1.06 from 34.0 °C; A again (1.5.43) 1.30 from 34.0 °C**: B is 18.5 % slower than the A turn that started at its temperature, against a 5 % limit.
   - **Where B's time went:** each native call took as long in both builds. B waited five times for the phone to cool (160.1 s); neither A turn waited, with skin traces within about 1 °C of B's. Derived, not measured: without those waits B makes 1.28 against 1.30.
   - **Code:** for a book on the phone the cooling rule is the same in both builds (1.6.20 moved it into `HeatPace.before`, which returns at once for a server stage and otherwise waits or rests exactly as 1.5.43 did). The Conductor `head` polling is not higher in 1.6.20 (1,961 calls in B against 2,490 and 2,243 in the A turns).
   - **Run again on 2026-11-24/25 (phone charging; book "Chronicles of Amber" imported again as `78b21893`, 2,390 pages; app 1.6.24, the branch's current code):** 1.6.24 from 31.2 °C **1.25**; 1.5.43 from 33.9 °C **1.11**; 1.6.24 from 33.8 °C **1.21** (one 30 s cool wait, in the first turn only). Audio byte-identical: 304 of 304 and 321 of 321. **No regression:** from the same ~34 °C, 1.6.24 is 9 % faster; the afternoon's deficit of 1.6.20 did not recur, so it was one run near the cooling threshold. The same build varies by more than 5 % between turns (1.5.43: 1.30 on battery, 1.11 charging), so single 15-minute turns cannot resolve the literal 5 % bound.
   - Peak memory of the preparation process: 1.66, 1.64, 1.66 GB.
2. **Same Cast:**
   - **Host level: measured-pass.** The 13 recorded harness requests (`cast.reconcile` and 12 `cast.attribute`) gave outputs byte-identical to the phone's replay of `en-speaker-ranker-v1`. Decisions compared by speaker kind and candidate labels: **1,206 of 1,206 same, 0 different**. This covers reconcile and attribute only.
   - **App level (1.6.17, run 3): measured-pass.**
     - The harness book imported with route `{cast, voice}`: Document on the phone (its `reading_book` is the replay's), then on the server 12 `cast.segment`, 12 `cast.mentions`, 1 `cast.reconcile` and 12 `cast.attribute`.
     - Segmentations and mentions are byte-identical to the replay's (12 of 12 each).
     - **Decisions: 1,206 of 1,206 same, 0 different, none missing on either side** (489 unknown, 473 narrator, 244 candidate), by span id as speaker kind and candidate labels, the phase 3 method.
     - The attribution bytes differ from the replay's, as expected: the app's candidates are version 2 (with genders), the replay's version 1. Their label sets are equal (473 candidates).
     - **How the run was made:** in run 3 Voice still failed (F6), so each chapter was asked for through Contents. The 1,206 come from an uninterrupted import; an earlier import of the same file gave the same candidates and attributions byte for byte.
3. **Same voice: measured-pass by the transcription check** (2026-11-25; 20 passages of "Chronicles of Amber", 60–300 characters each, that the owner's phone voiced itself on app 1.6.24 with Voice 1.1.0, each prepared and synthesized again on the Mac's server, Voice 1.1.5, with the app's profile: Supertonic 3, 5 steps, seed 42, speed 1, 44.1 kHz):
   - **Bytes differ, length does not:** 0 of 20 identical, but every server take has exactly the phone take's length (118.2 s in all on each side). The waveforms differ (sample correlation 0.56–0.93), as the design allowed for (Apple Silicon's floating point, and here also another Voice version).
   - **Same text heard** (`bench/voice-engines`' Whisper turbo and scoring): word error against the passage text is identical, passage by passage, for the phone and the server (median 0; 16 of 20 within 10 % on each side); the transcripts are word for word the same in 18 of 20. The other two differ only in Whisper's own output: an 8-word line both transcriptions pad to 12 words, and punctuation or hyphenation ("catch off." / "catch-offs.") with the same score against the text. No take was flagged by the length check.
   - **F-P1's cause confirmed:** the server's render requests differ from the phone's only in `settings.text_normalization` (the phone's `enfr-reading-v1`; Voice 1.1.5 another) and the `realized_text_map` derived from it; the text spoken, the voice and every other setting are the same. That is why the phone's Voice refuses the server's render request.
   - Records (numbers only, no book text): `whisperbook-speaker-model/work/merge-queue/remote-engine-check3-2026-11-25/`. Earlier, host level only: the server's audio equals the 2026-11-14 Mac recording (`ee4d87a1…`).
4. **Speed: measured-pass on the phone** (every model stage on the server, the phone standing in for a weak one; take file times on the phone):
   - **Screen on: 2.19** s of audio per second of preparation (167 takes, 920.8 s of audio in 421.2 s, from "Prepare narration") against 1.5. Later windows: 2.45 and 2.32–2.63.
   - **Screen off: 1.77** (145 takes, 754.5 s of audio in 427.1 s, the phone dozing; the owner's one 6.6 s unlock left out) against 1.0.
   - Battery 27–33 °C, thermal status 0. Caveats: the path is the adb tunnel, polled every 15 s during the screen-off window; 7 minutes allows only light Doze.
   - For comparison, the same phone voicing on its own ran at 2.99 (33 passages, check 7).
   - The emulator over the Mac's loopback, for orientation only: 3.6 (34 passages, 240.1 s in 66.4 s).
5. **Warm** (as Ruling 26 restates it: the second job is within 20% of the processor's own warm time): **measured-pass in steady state, host level** (Ruling 31).
   - **Cast's ranker:** 0.466 s against a 0.497 s limit (1.13×).
   - **Qwen:** 20.860 s against 24.821 s (1.01×).
   - **Voice:** within noise of the limit. Jobs with settled links took 0.320–0.348 s against 0.343 s (warm in process: 0.286 s).
   - **Recorded, not hidden:** the second Voice job on a new worker takes about 0.5 s more, once per worker (0.801 s), because the worker's links are made during its first job.
6. **Apart: measured-pass, host level.** Companion's tests: 68 passed on 0.2.3 (A8) and 71 on 0.2.4 (A9), including A4's `two_clients_same_ids_are_apart` and the scoped deletion tests. There is no app-level test.
7. **Unreachable** (app level, 1.6.18 unless said otherwise; each stop a SIGINT, each restart exactly as D1 does, listening again after 6 s):
   - **During an import (1.6.15, run 2): measured-pass.** "Waiting for 10.0.2.2" within 2.1 s; a resume 34–38 s after the restart; 25 jobs, each once.
   - **During Voice preparation: measured-pass.**
     - **A job in flight:** the server was stopped while `voice.synthesize` ran.
       - "Waiting for 10.0.2.2" showed within 1.6 s in the reader and on the book page.
       - **Ready audio kept playing** through the outage.
       - After the restart the same execution was retried as **attempt 2** and completed 32–37 s later.
     - **No job running:** waiting within 2 s, playback went on, and preparation resumed within 9 s of the restart.
     - **Exactly one take per passage:** 202 passages with takes, 0 with more than one. All 202 takes are server outputs; 203 `voice.synthesize` (one of them the attempt 2); no `render_request` sent twice.
   - **During the chapter step: measured-pass.**
     - **A job in flight:** the server was stopped while a chapter's `cast.attribute` ran. The reader, book page and library said "Waiting for 10.0.2.2". After the restart, attempt 2 of the same execution completed within 24 s.
     - **No job running:** waiting within 2 s; resumed within 8 s of the restart, the chapter's Cast run once.
   - **On the phone (1.6.20 / 0.2.5): measured-fail at the switch; local continuation after a tap, resume and no duplicates pass. On 1.6.21 (F-P1 fixed): measured-pass** (see F-P1 below).
     - The server was stopped (SIGINT, 13:53:44.2) while `voice.synthesize` ran for a passage the server had prepared. The phone ran that passage's `voice.synthesize` **locally** on the server's render request; the phone's Voice refused it: "invalid_render: Render does not match frozen script, voice library and current intended normalization". Preparation stopped with "Try preparing again" (finding F-P1).
     - After "Try preparing again", with the server still down, the phone voiced on its own with `supertonic3-v1`: 33 passages, 197.4 s of audio in 66 s.
     - After the restart (13:55:23) the first remote synthesis came 24 s later. The interrupted server execution ended `worker_lost` and was never retried or adopted.
     - **Whole book (1,206 passages):** 1,194 takes (1,161 from the server, 33 from the phone), one per passage, none twice. The other 12 passages, one per chapter count, have no take (not checked whether these are the headings).

**Also measured at app level:**

- **Pairing:** through Settings → Companion server over the pinned certificate (`e565c6db…`), with an invite, in under 4 s. Done in runs 1–3; run 4 kept run 3's pairing.
- **The offer:** "Run character and voice models on 10.0.2.2" appears in the panel and in "Add a story". The server's capabilities match the app's catalog for `en-speaker-ranker-v1` and `supertonic3-v1`.
- **The licence gate:** Supertonic's sheet and the acceptance saved per pairing. Since 1.6.15 the full licence is reflowed, the sheet's list fades at the bottom, and "Read the full licence" is an underlined link.
- **The book page** says "Voices come from 10.0.2.2" for a routed book.
- **Voice:**
  - The first remote take was ready within 3.8 s of starting chapter 1.
  - "Play" gave audio within 3 s: a 44.1 kHz mono speech track.
  - The reader followed the voice through the first passages.
- **Deletion (1.6.17):** "Delete for good" removed the book from the phone at once (a tombstone remains; its bytes wait for the sweep's 15-minute grace). The server's copy went in under 0.35 s: its book row, 58 executions, 93 grants and 183 events. Re-importing the same file afterwards ran every stage again with no stale state.
- **The owed deletion of a routed import** was settled when the book was saved: no pending deletion was left.
- **The live tests (1.6.18): both pass.**
  - `realOwnBookRunsOnceUploadsOnceAndIsDeleted`: own book created, `cast.reconcile` at the server's listed adapter version, the input uploaded once over three calls, the book deleted.
  - `realPinnedOffloadPersistsReceiptAndResumesExactExecution`:
    - pairing;
    - the encrypted connection file holds neither the endpoint nor the token in clear;
    - protocol 1.0.0;
    - a wrong pin refused with an SSL error;
    - the receipt persisted, and a new client resumes the exact execution.
  - Both tests end with `disconnect()`, which also removes the app's own pairing; the runs put it back from a copy.
- **Minor UI notes:**
  - the waiting pill covers the reader's last visible line;
  - the book page shows the waiting text twice (inline and as a notice);
  - "On this device" sits next to "Voices come from 10.0.2.2" while the server keeps a copy of the text.

### Phone run (2026-11-24)

- **Setup:** pairing through Settings → Companion server as `a024-owner` (invite token typed over adb, never shown); the owner accepted Supertonic's licence (13:43:47) and turned on "Run character and voice models on 127.0.0.1"; `book_en_12.txt` imported from Downloads. Cast ran on the server for the import (12 `cast.segment`, 12 `cast.mentions`, 1 `cast.reconcile`, 1 `cast.attribute`, then the rest chapter by chapter). The book page read "English · Voices on 127.0.0.1".
- **Deletion:** the owner deleted the book on the phone. The phone forgot it at 14:53:57.9; the server's copy (book row and 5,870 grants) was gone 3.7 s later. No deletion was left owed.
- **After the run:** the test file and the adb tunnel were removed from the phone; the phone keeps app 1.6.20 and its pairing with 127.0.0.1 (the licence acceptance stays with that pairing).
- **Findings, open:**
  - **F-P1 (Important): a passage the server prepared cannot be voiced on the phone.** When the server stops between `voice.prepare` and `voice.synthesize`, the phone runs the synthesis locally on the server's render request and its Voice refuses it (`invalid_render`); preparation stops until the listener taps "Try preparing again". Cause, confirmed by check 3: every Voice request names adapter 1.1.0, the phone's Voice; the server runs Voice 1.1.5 for all of them (its `describe` lists 1.1.0, so it accepts the request), and 1.1.5's render request carries another `text_normalization` (and `realized_text_map`), so it does not pass 1.1.0's check. Cause confirmed in the Voice source: `synthesize` prepares the passage again itself and refuses a render request that is not byte for byte its own, so it holds for any version difference. **Fixed in app 1.6.21** (`feature/remote-stages` `a8aeb73`): a passage's synthesis runs where its preparation ran; when it must move to the phone, the passage is prepared again there from `voice.prepare`, and a render request the Conductor already holds that the phone's Voice refuses is prepared again where it is voiced. Checked with fake stages on the emulator (`StagesRoutingTest` 16/16, `RemotePreparationTest` 11/11, `RemoteImportTest` 18/18) and 362 JVM tests, after an independent review and a scoped re-review; APKs frozen in `wb-worktrees/.targets/app-1.6.21-apk/` (`c844223b…`, test `69987b43…`). **Confirmed on the owner's phone (1.6.21, 15:55–16:06):** the server stopped (SIGINT) while voicing a passage it had prepared; the phone logged "Preparing a passage again: it was prepared at REMOTE and is voiced at LOCAL", prepared and voiced it itself, and went on (29 passages here, no `invalid_render`, no error, no tap); preparation was back on the server 10 s after the restart; 74 takes for 74 passages, none twice; deleting the book removed the server's copy 2.6 s later. So check 7's phone half now passes on 1.6.21. Not met with real Voice: a held render request refused at a switch (`voiceHeld`).
  - **F-P2 (Minor): the panel's "Supertonic 3 licence" link reads as the acceptance.** The owner opened it, read it, closed it and took the licence as accepted; nothing was saved and the switch stayed off. The acceptance only appears after turning the switch on. **Fixed in app 1.6.23** (`710151b`): the link reads "Read the Supertonic 3 licence", and under it the panel says "Reading it accepts nothing. The switch asks you to accept its use restrictions first.", or, once accepted for this pairing, "You accepted its use restrictions for SERVER." Seen on the emulator's screen (the unaccepted wording); JVM-tested; not yet seen on the owner's phone.
- **Observed, not investigated:** while the companion panel was open, the app read the Conductor's head about every 0.55 s (about 35 ms each).
- **Check 3** was run on 2026-11-25 (see check 3 above); check 1 was run again (see check 1 above).
- **The two findings parked at the final review, fixed in app 1.6.24** (`feature/remote-stages` `631ab9e`; emulator and JVM tests, two reviews; not on the owner's phone):
  - **A story's server is the one it was imported with.** A pairing is the device name and the server's certificate (not its address: another server can answer at the same address). Another certificate gets a new pairing id instead of inheriting the stories' routes and owed deletions. Earlier pairings are remembered (no address, no token), so pairing a server again restores its id. A routed story's stages go only to its own server: otherwise they run on the phone, or stop with a message to import the story again or pair the original server again on a phone that cannot run them; a remote call refuses a pairing replaced since routing decided. Cost: a deliberate certificate change on one's own server is a new pairing (routed stories continue on a phone that runs the models; owed copies under the old certificate stay).
  - **The companion panel asks the server again after every successful pairing**, so a re-pair as the same client no longer leaves "Pair SERVER again" on screen (seen on the emulator against Companion 0.2.5: revoked, then paired again in the open panel).
- **App 1.6.24 on the owner's phone** (17:31–17:34): the panel shows "You accepted its use restrictions for 127.0.0.1."; a routed import's Cast ran on the server, and in its first minute of narration all 26 passages were voiced on the server (none on the phone, no errors) with the real pairing record; deleting the book removed the server's copy 0.9 s later. F-P2's fix is therefore seen on the phone too.
- **Records:** the run's samples, take times, logs and screenshots are in `whisperbook-speaker-model/work/merge-queue/remote-engine-check4-2026-11-24/`; check 1's in `…/remote-engine-check1-2026-11-24/`.
