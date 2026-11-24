---
status: accepted
date: 2026-11-24
---

# Companion runs Cast and Voice for phones that cannot

Other people's phones cannot run Whisperbook's model stages, or cannot run them fast enough. The English speaker ranker runs on the Hexagon v73 NPU of the owner's phone, and a preparation process uses 1–2.6 GB.

The owner decided on 2026-11-23 to separate the app from the engine, and chose "A: phone keeps books": the phone keeps the book and the server runs the model stages. This is record [0008](0008-two-kinds-of-offload.md)'s same-engine offload. The design is [docs/plan/2026-11-23-remote-engine-design.md](../plan/2026-11-23-remote-engine-design.md), approved by the owner on 2026-11-23.

Companion 0.1.0 could not do it:

- **One process per job,** so every job loaded its model again.
- **Every input copied into every job,** model files included. A 2.5 GB Qwen file would be copied per passage, and the 64 MiB artifact limit kept it from being uploaded at all.
- **Only books listed in its configuration,** so each new book on a phone needed the owner to edit the server.

## Decision

- **A library worker** (Companion 0.2.0). A `library` module names the processor's C library and its symbol prefix (`wb_cast`, `wb_voice`). A long-lived `worker` process loads it once and serves one request at a time through `wb_<module>_call` and `wb_<module>_free`, the ABI the phone uses. The processor's own process statics keep its models loaded. Voice keys its warm engine by its store path, so since 0.2.2 each worker keeps one store path. Since 0.2.3, that store also keeps the module's resident model links and `profiles/` between jobs, so the files' change time stays put. Only the job's other files and `engine-work/` are removed between jobs; a dead worker's store is emptied completely. A worker that dies fails its attempt as retryable `unavailable`; a job over its time limit kills its worker.
- **Versions are matched as the processor lists them** (Companion 0.2.2). A request's `adapter_version` is accepted when it is the module's own, or when the processor's `describe` lists the request's profile at that version. The request reaches the processor unchanged; nothing falls back. The app pins Voice 1.1.0, and Voice 1.1.5 lists `supertonic3-v1` at 1.1.0.
- **Server-held models.** The owner provisions each library module's host store. Its `resident_assets` are the model files whose exact references (SHA-256, length, schema, media type) equal the app's catalog. They are hard-linked into the worker's store, never uploaded by a phone, copied or granted. The store must be on the filesystem of `data_dir`, and the files must not be writable. Startup refuses anything else.
- **Each phone creates its own books.** With `client_books`, a paired phone creates and deletes its own book scopes (`POST`/`DELETE /v1/books`). The ledger keys them by client, so no phone sees another's books, artifacts or jobs. `whisperbook-companion invite --client NAME` creates a one-time pairing for one phone, without a restart.
- **Option (a)** (decided, owner, 2026-11-23, "Yes, option (a)"). The Conductor (1.4.8, `conductor.unheld_model_assets.v1`) and the app accept a model reference they hold no bytes for, when it is a model asset of the book's pinned profile, whose digest and length the app's catalog pins. A take still pins the exact model files it depends on, as record [0007](0007-independent-repositories-and-contracts.md) asks.
- **Tom stays off the server in part 1** (Claude's call, in the approved design). Record [0017](0017-the-french-voice-pack-keeps-both-voices-and-is-a-gpl-component.md) proposes that "Tom is not used by a hosted offload service unless that service's source is published". The owner has not confirmed that clause, and `piper-fr-v1` holds both Siwis and Tom, so French Voice stays on the phone. The first server holds no Piper runtime profile and cannot run `piper-fr-v1`.
- **The first host** is the owner's Apple Silicon Mac, run natively. It listens on 127.0.0.1 only; an Android emulator reaches it at 10.0.2.2. How other phones reach it is the owner's decision, still open.

## Considered options

- **The phone keeps the book, the server runs the stages (A).** Chosen by the owner.
- **The server keeps the book and the phone plays it (B).** Rejected by the owner. It supersedes 0008, moves 6–7k lines of the app's orchestration, and a phone must download takes to listen offline.
- **A `serve` loop in each processor's command line (A2).** Rejected. Four repositories change, and the server would run a path the phone never runs.
- **Command-line modules as in 0.1.0.** Rejected: a model load and a model copy for every job.
- **For a phone without the pack's files:**
  - (b) Voice accepts render requests that name no model files. Rejected: it weakens what a take's identity pins.
  - (c) The phone downloads the voice pack (about 145 MB) only so the checks pass. Rejected: part 3's server-only voices will be too large for a phone.
- **Docker on the Mac.** Not chosen: Docker on macOS cannot use the Apple GPU, which parts 2 and 3 will want. A Linux image comes later.

## Licences

The project is non-commercial, so record [0002](0002-permissive-licences-restricted-allowed-for-now.md) allows use-restricted models. Serving them to other people's phones is new. This is a reading of the licences, not legal advice.

- **Supertonic 3 (OpenRAIL-M).** Read from `whisperbook-voice/models/SUPERTONIC3-WEIGHTS-LICENSE` (SHA-256 `0d944a91…`, the archived upstream model at revision `aafc6e32…`).
  - "Distribution" includes "providing the Model as a hosted service" (§1(g)).
  - Hosting for third parties is allowed (§4) on these conditions:
    - the use restrictions of §5 (Attachment A) are an enforceable provision of whatever agreement governs the use, and users are told the model is subject to them (§4.a);
    - each recipient gets a copy of the licence (§4.b);
    - the notices are kept (§4.c, §4.d).
  - Every user must be required to comply with Attachment A (§5). Its 13 restrictions include using the output without stating that it is machine-generated (e) and impersonation without consent (g).
  - The licensor asks for reasonable efforts to use the latest version (§7). Upstream is archived (record [0012](0012-supertonic-3-first-neural-engine.md)).
  - So a phone that is not the owner's is shown Attachment A and the licence, and its listener accepts them, before it pairs. That screen is not built in part 1.
  - The owner's own phone and emulator are not third parties.
- **Piper (`piper-fr-v1`).** Not served in part 1. Its eSpeak-ng runtime is GPL-3.0-or-later and Tom is AGPL-3.0 (0017).
- **The ranker and Qwen3-4B.** The design records no hosting obligation beyond notices. The ranker's weights are MIT and its PDNC training labels CC BY 4.0, with attribution. Qwen3-4B-Instruct-2507 is Apache-2.0.

## Measured on the first host (2026-11-24)

Companion 0.2.3, Cast 1.6.0, Voice 1.1.5, on the owner's Mac (Apple M5), through `scripts/remote_engine_check.py`, on a freshly started server. The warm check is the controller's ruling 26: a module's second job is within 20% of the processor's own warm time for the same request, called in one process on one store.

- **Cast's ranker matches the phone and passes.** All 13 recorded harness-book requests (one `cast.reconcile`, 12 chapters of `cast.attribute`) gave the phone's own output bytes. The ranker stays loaded. For the first chapter:
  - through the server: 1.80 s cold, then 0.466 s;
  - in one process: 0.414 s warm.
- **Qwen v3 stays loaded and passes.** One authored chapter, with the same output each time:
  - through the server: 21.6 s, then 20.9 s;
  - in one process: 20.7 s warm.
- **The app's Voice requests are accepted.** Requests at 1.1.0 run on Voice 1.1.5 and give the same audio bytes as before.
- **Voice is warm from the third job on, but fails on the second.** The in-process warm time is 0.286 s, so the limit is 0.343 s.
  - Back to back on a new worker, jobs took 1.004 s, then 0.801 s (the second, which fails), then 0.573 s.
  - Later jobs on the same worker took 0.320–0.348 s, 1.12–1.22 times the in-process time. One of six was just over the limit.
  - The worker's store links the model files during its first job. Voice re-checks in full, and does not record, a file whose last change is under two seconds old, so the second job checks them twice. The third checks them once and records the check.
  - When the store's links were over two seconds old before the first `voice.synthesize`, the second took 0.321 s and passed.
  - This cause is inferred from timings and Voice's two-second rule. It was not traced inside Voice.
- **Earlier versions:**
  - 0.2.1: Voice took 1.00 s per job, and the app's Voice requests were refused as `unsupported_profile`.
  - 0.2.2: Voice took 0.82–0.84 s per job, because the model files were linked again for every job.

## Not settled

- How other phones reach the server (the same Wi-Fi, a VPN, a public address), and the certificate that goes with it.
- ADR 0017's Tom clause, before French Voice goes to a server.
- The pairing screen for Supertonic's use restrictions, before the first phone that is not the owner's.
- Voice's second job on a new worker. Linking each worker's model files when Companion starts, before any job, would settle them first.
- Whether the server's Supertonic audio equals the phone's bytes. No phone take of the same request has been compared yet.

## Consequences

- A phone never uploads model weights, and the server never copies them per job.
- A worker process is shared across clients and books, the same trust as the phone's `:preparation` process. Configured libraries are trusted local programs; Companion is not an operating-system sandbox.
- Every resident model file of a module is linked into every job's store, not only the ones its request names. A processor can read all of its module's model files in any job; it is trusted with them, as with the rest of its store.
- Resident model files are hard links. Making them read-only changes every link to the same file, including the owner's other stores that hold it.
- A book pins its profiles. A phone that cannot reach the server and cannot run the pinned profile waits; no stage ever runs another profile.
