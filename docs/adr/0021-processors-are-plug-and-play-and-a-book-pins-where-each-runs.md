---
status: accepted
date: 2026-11-25
---

# Processors are plug and play, and a book pins where each one runs

The owner decided on 2026-11-25 to make Whisperbook plug and play: Document, Cast and Voice are each run on the phone or on a paired server, chosen per part in Settings, with the same model options on either side. The design is [docs/plan/2026-11-25-plug-and-play-design.md](../plan/2026-11-25-plug-and-play-design.md). It extends record [0020](0020-companion-runs-cast-and-voice-for-phones-that-cannot.md), which already routes each stage locally or remotely, pinned per book at import.

## Decision

- **Swappable parts are the processors.** Document, Cast and Voice can be local or remote. The UI and player, the Conductor and the store are not.
- **The Conductor is portable, never remote.** The same library may be built for other platforms, but it always runs on the listener's device. A server-side Conductor is the "server keeps the book" approach the owner rejected on 2026-11-23.
- **A part's setting is the default for new books.** A book pins its host and profile per stage at import. A started book's settings cannot change mid-book: changing them warns and restarts the book, keeping the listener's corrections, voice choices and reading position, and dropping the audio and, if Cast changed, Cast's suggestions.
- **No silent fallback.** When a book's pinned server is unreachable, preparation pauses, says how much is ready, and offers a restart on the phone. This replaces the fallback to the phone that remote engine part 1 built.
- **One host per stage per book.** Queues run only inside that host, across workers with identical versions. A book's work is not split between the phone and a server.
- **Processors ship inside the app; packs are data.** Installing a part downloads its pack. A settings screen is built into the app, chosen by dependency injection, and drawn from the host's `describe()` plus a pack options schema in `whisperbook-contracts`.
- **Companion keeps no book state.** It keeps its job ledger. Job files are deleted when collected, or after 24 hours if not. There is no book cache.
- **Observability is opt-in on the phone and content-free.** OpenTelemetry into one `grafana/otel-lgtm` container; a fixed list of allowed fields enforced in code; nothing leaves a phone unless its listener turns it on.

## Considered options

- **A live switch that moves a started book to another host.** Rejected. Check 3 of remote engine part 1 measured different audio bytes from the same engine on the Mac and the phone, so heard voices could change.
- **Falling back to the phone when the server is unreachable**, as part 1 does. Rejected for the same reason, and because the listener would not know where their book is being prepared.
- **Splitting one book's work across the phone and a server.** Rejected: it follows from pinning one host per stage.
- **A fully stateless Companion, without a job ledger.** Rejected. A phone that disconnects would lose its jobs, duplicate submissions could not be detected, and every input would be uploaded again per job.
- **A server-side book cache to avoid repeated work.** Rejected. It breaks the promise that books stay on the phone.
- **Packs that bring their own UI or native code.** Rejected. Google Play allows downloaded native code only through Play Feature Delivery, iOS forbids it, and pinned SHA-256 checks and licence screens assume packs are data.
- **A portable Rust client core now.** Deferred until a second platform starts; until then the stage interface is kept clean.

## Consequences

- Remote engine part 1's fallback to the phone (`StageRouting.where`) is replaced by a pause and an explicit restart.
- Companion's job files, kept today until a book is deleted, are deleted on collection or after 24 hours.
- `whisperbook-contracts` gains a pack options schema and a schema of allowed telemetry fields.
- A restart flow, with its warning, is added to the app.
- A phone that is not the owner's needs a telemetry choice beside the licence screen ADR 0020 already requires before pairing.
