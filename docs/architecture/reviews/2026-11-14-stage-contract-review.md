# Design review: the stage contract

Date: 2026-11-14 · Under review: [pipeline-contracts.md](../pipeline-contracts.md) v0 and [decision record 0003](../../adr/0003-stages-exchange-immutable-artefacts.md)

Requested by the project owner before accepting the contract. Part A is the author's own attempt to break it. Part B is an independent review by a reader who had not seen the design.

## Verdict

**Accept with amendments, not as written.** Both reviews reached this verdict independently. The eight amendments are listed at the end. The central idea holds: pure stages that exchange immutable, keyed artefacts do deliver offload, scale-out and replacement for the heavy stages. But v0 specifies the easy half of the system and leaves the hard half to one unspecified module, and it over-promises on three properties: corrections never lost, cheap re-runs, and interchangeable local and remote results.

## What holds up

- **Synthesis scales and offloads cleanly.** One utterance plus one voice in, one take out, no shared state. This is where most of the cost is.
- **Forward-first re-rendering falls out of comparing two scripts.** No special mechanism is needed.
- **Nothing lost on a kill.** Each committed take is its own checkpoint.
- **Replacing an adapter cannot serve stale results**, because the adapter's identity is in the key.
- **Merging characters without re-running attribution** works through the redirect.

## Part A: findings by the author

Severity: **serious** means a promised property fails; **moderate** means a cost or gap that must be designed before building; **minor** is a clarification.

### A1. The hard part has no contract (serious)

- **Scenario.** The listener changes a voice during playback while a worker is offline and the phone is hot. Which takes are needed, in what order, sent where, under what budget, and which old takes may be deleted? Every one of those answers lives in "the conductor", which v0 describes in five bullet points.
- **What it exposes.** Section 8. The stages are simple pure steps; the conductor holds the corrections, the effective view, planning, ordering, routing, privacy, budgets and clean-up. That is where the defects will be, and it is the one module without an interface.
- **Amendment.** Split the conductor into parts with their own contracts, and keep as many as possible pure: a correction log (primary data), an effective-view builder (pure), a planner (pure: wanted state and store contents in, work list out), a scheduler (ordering and budgets), a dispatcher (routing and transport), a collector (clean-up).
- **Cost.** More design before code; one more contract document.

### A2. Corrections do not survive an upstream re-run (serious)

- **Scenario.** The listener fixes forty speakers in a PDF book. A better PDF parser is installed, or the layout pack is switched on. Block and sentence boundaries shift, so the ids the corrections point at no longer exist.
- **What it breaks.** Rule 6 and the sixth property in section 1 promise corrections are never lost. v0 only keeps them apart; it does not say what they are attached to.
- **Amendment.** Anchor every correction to the source (position in the source file plus a fingerprint of the text), not to derived ids. Define re-anchoring after an upstream change, and a visible "could not re-attach" state for the remainder.
- **Cost.** Fuzzy matching logic and a small piece of interface for orphaned corrections.

### A3. "Stages never see corrections" contradicts "corrections teach" (moderate)

- **Scenario.** The listener says a line is Tom's. The plan wants neighbouring low-confidence lines re-scored. Rule 5 forbids the attribution stage from seeing that correction.
- **Amendment.** Corrections reach a stage only as an explicit input artefact (`Constraints`), which is then part of the key. Rule 5 stays true as written; the plan's wording changes.
- **Cost.** Each correction changes the key of that chapter's attribution, which leads to A4.

### A4. Chapter-sized keys make small changes expensive (serious)

- **Scenario 1.** One wrongly split paragraph is joined in a long chapter. The chapter's segmentation changes, so the key of its attribution changes, so the heaviest tier (a language model, minutes of compute) re-runs for the whole chapter.
- **Scenario 2.** A new character first appears in chapter 12. The cast's candidate set changes, so attribution for chapters 1 to 11 is invalid under the key rule.
- **What it breaks.** The plan's promise that small fixes are cheap; open point 5 admits the second case without solving it.
- **Amendment.** (a) Attribution for a chapter takes the cast as it stood at that chapter, so later discoveries do not reach back. (b) A stage given a prior result must reuse every decision whose local context is unchanged and report how much it reused.
- **Cost.** Reuse logic inside each attribution adapter, and a contract test for it.

### A5. A bad take is frozen, and nothing checks takes (serious)

- **Scenario.** The engine drops a word or produces noise for one sentence, which speech models do. The take is committed under its key. "Same key, same result" (rule 9) means asking again returns the same bad audio, and no rule would have caught it.
- **Amendment.** (a) A quality gate before commit: at minimum, duration against text length and a silence check. (b) A listener action "say it again" recorded as a correction that adds a variation number to the request parameters, giving a new key.
- **Cost.** A small check per take; one more menu action, which should stay in the overflow.

### A6. Exact versions in the key throw away hours of audio (moderate)

- **Scenario.** A pack ships a fix that does not change how the voice sounds. The pack hash changes, every key changes, and a ten-hour book is re-rendered.
- **Amendment.** The key uses a declared output-compatibility id, which a pack bumps only when its output is meant to differ. The exact version stays in `produced_by` for diagnosis.
- **Cost.** Trusting pack authors to bump it honestly; a contract test can compare outputs.

### A7. Local and remote takes are interchangeable only in the less useful case (serious for the product)

- **Scenario.** The listener offloads to a home server to get a better engine than the phone can run, then leaves the house halfway through chapter 9. The phone cannot produce takes in that voice.
- **What it exposes.** Section 7 presents offload as invisible. That is true only when both sides run the same engine, which helps a slow phone but is not why most people would offload.
- **Amendment.** State two offload modes in the contract: same engine (transparent) and stronger engine (the book depends on the worker). For the second, the planner must render far ahead while connected, and the interface must say plainly when a book cannot continue offline.
- **Cost.** A product decision, not just a technical one.

### A8. Playing audio before a take is committed is outside the model (moderate)

- **Scenario.** For a fast start the player plays chunks as they are produced. The stage is then cancelled or fails. The listener has heard audio that does not exist in the store, and a retry produces different audio.
- **Amendment.** Chunks may be played only from the request that will commit that take; on failure the player re-requests and resumes at the sentence start. Remote transports must support streaming for this path.
- **Cost.** A defined failure path in the player.

### A9. Book-wide stages work against a fast start (moderate)

- **Scenario.** An 800-page PDF. Structuring needs statistics across all pages to spot running headers, so nothing can be spoken until the whole book is extracted.
- **Amendment.** Allow provisional artefacts: structure the first pages at once, mark the result provisional, replace it when the full pass finishes. Takes made from provisional text may be discarded.
- **Cost.** Some wasted synthesis at the start of large PDFs; a "provisional" flag consumers must respect.

### A10. "Derived data can always be rebuilt" is not true of takes (moderate)

- **Scenario.** A schema change triggers "just rebuild". For takes that means hours of battery, and different audio from what was heard.
- **Amendment.** Three classes instead of two: primary, cheap derived (rebuild freely), expensive derived (takes: keep across schema changes, migrate).

### A11. The store is not designed for a phone (moderate)

- **Scenario.** A long book is roughly ten thousand takes; fifty books is half a million small files plus superseded ones.
- **Amendment.** Specify packing (many takes per file or a database), reachability-based clean-up with a grace period, and a size budget.

### A12. One sentence per request limits intonation (minor, to measure)

- **Scenario.** Engines sound better with surrounding context. Passing the previous take as input would chain keys, so one change would invalidate everything after it.
- **Amendment.** Allow neighbouring text, never neighbouring audio, as optional context. Measure the difference in spike S1 before deciding the unit.

## Part B: independent review

A fresh reviewer read the contract, the two proposed decision records, the plan and the glossary without seeing Part A. Its verdict was also **accept with amendments**, with the advice to settle correction anchors, cast identity and key design before any code depends on ids or keys.

### Where it agrees with Part A

| Independent finding | Part A |
| --- | --- |
| B1. Corrections are anchored to ids minted by replaceable stages (rated blocker) | A2 |
| B3. Keys over whole-artefact ids are too coarse for a phone | A4, A6 |
| B4. "Corrections teach" cannot be expressed | A3 |
| B5. The streaming path sits outside the contract | A8 |
| B6. Synthesis unit and prosody | A12 |
| B8. The store has no delete, roots or rebuild cost | A10, A11 |

### What it found that Part A missed

**B2. The cast depends on the order chapters were processed (blocker).**
- **Scenario.** The listener starts at chapter 12, so the cast is built in the order 12, 1, 2. A worker, or a rebuild after clean-up, processes 1 to 12 and arrives at different character ids and merges. Speaker corrections and voices already heard now point at ids that no longer exist.
- **What it breaks.** "Derived data can be rebuilt at any time", offload parity, and rule 5 in spirit: listening order leaks into a stage through "previous cast" and "existing assignments".
- **Amendment.** Cast building must give the same result for the same set of chapters in any order. Character identity, merges and voices already heard become primary data.

**B3, in detail: the key is defined two different ways.**
- The plan defines an utterance's key from its text, voice, engine and options. The contract keys on input artefact ids, and "one script utterance" is not an artefact kind, so under the contract one speaker fix would re-render the whole chapter.
- Adding an optional field to an artefact changes its id and so every key downstream.
- **Amendment.** Each stage declares exactly which projection of its inputs is hashed (an utterance, a candidate set, a chapter slice), and keys on an adapter-declared output generation instead of the exact pack hash.

**B5, in detail: streamed audio and committed audio can differ.**
- The phone streams the sentence at the playhead while a worker commits the same key first. The committed take's timing no longer matches what is playing, so the highlight drifts.
- Trimming silence and levelling loudness need the whole utterance, so a stream can never equal the stored take.
- **Amendment.** A streaming request holds a lease on its key, and what it streams is the prefix of what it commits. Post-processing must work on a stream, which means a fixed gain per voice, not per-utterance levelling.

**B6, in detail: the unit of synthesis is constrained, not free.**
- With a paragraph unit, a take must still carry sentence timing, which the leading phone engine does not provide. The schema could not be satisfied without a large aligner.
- For "a batch in one voice" the commit key is unspecified. If the batch were keyed as a whole, single-utterance lookups would miss.
- **Amendment.** A batch is only a way to group requests; each unit is committed under its own key. The engine's timing capability decides which unit sizes are allowed.

**B7. Two stores, two "first" results; and sync can leak.**
- Phone and worker each commit a different result under one key. Nothing says which wins, so later artefacts diverge.
- Store-wide synchronisation would ship artefacts of books the listener never opted in, and asking "do you have this id?" reveals which books the phone holds.
- **Amendment.** Only the phone records which result belongs to a key. Synchronisation is limited to the inputs of one request.

**B9. Two smaller contradictions.**
- Contract test 5 (quality at or above the current adapter) would block registering a lighter engine or the permissive fallback that the licence rule requires. Thresholds should be per tier.
- "Retry later: out of memory" is, on Android, a process kill that also stops playback if the adapter runs in the app's process. Heavy adapters should run in a separate process.

### What the independent review confirmed holds

Resume after a kill; reverting a voice at no cost; synthesis offload with an identical engine; hints kept out of the key; merging characters by redirect; the cascade as one stage with a prior; typed outcomes; label-never-delete; seams only where two adapters exist.

## Consolidated amendments

Eight changes, in the order they should be settled. The first three shape ids and keys, so they come before any code.

| # | Amendment | From | Severity |
| --- | --- | --- | --- |
| M1 | Corrections are anchored to the source (position plus quoted text). Applying them is its own tested step, with an explicit "could not re-attach" result shown under "To check" | A2, B1 | Blocker |
| M2 | Character identity, merges and voices already heard are primary data. Cast building gives the same result in any chapter order | B2 | Blocker |
| M3 | Each stage declares which projection of its inputs is hashed. `Utterance` and `CandidateSet` become artefact kinds. Keys use an output generation, not the exact pack hash | A4, A6, B3 | Serious |
| M4 | Corrections reach a stage only as an explicit `Constraints` input; re-scoring is bounded to a window and reuses unchanged decisions; spans already heard are frozen | A3, A4, B4 | Serious |
| M5 | The conductor is split into contracted parts: correction log, effective view (pure), planner (pure), scheduler, dispatcher, collector | A1 | Serious |
| M6 | Takes: a quality gate before commit; "say it again" as a correction that changes the key; a lease and prefix rule for streaming; batches committed per unit; neighbouring text, never audio, as context | A5, A8, A12, B5, B6 | Serious |
| M7 | Offload: two explicit modes (same engine, stronger engine); only the phone records results under keys; synchronisation limited to one request's inputs | A7, B7 | Serious |
| M8 | Storage and operations: three data classes (primary, cheap derived, expensive derived); clean-up roots and a size budget; provisional artefacts for fast start; per-tier test thresholds; heavy adapters in their own process | A9, A10, A11, B8, B9 | Moderate |

Each is a decision for the project owner.

## Decisions

| # | Decided | Outcome |
| --- | --- | --- |
| M1 | 2026-11-14 | Position and quoted text. Applied to the contract (rule 6, section 5.1, contract test 7) and recorded as decision record 0005 |
| M2 | 2026-11-14 | Anchored register, filled on commitment, after a separate [review](2026-11-14-cast-identity-review.md). Applied to the contract (sections 5, 5.2, 6) and recorded as decision record 0006. Arabic left out of the tests |
| M3 | 2026-11-14 | Purpose-built inputs: the key is the hash of exactly what a stage is handed, with an output generation in place of the pack hash. Applied to the contract (rule 3, sections 2, 5, 6, 8, 9, 10) |
| M4 | 2026-11-14 | Override only, plus a one-tap offer for the rest of an exchange. A `Constraints` input is reserved but unused. Applied to the contract (rule 5, section 5.1.1) |
| M5 | 2026-11-14 | Two parts, not six: a pure planner and a runner. Applied to the contract (section 8.1) and recorded as decision record 0010 (renumbered from 0007) |
| M6 | 2026-11-14 | Light check on every take, with one automatic retry; "say it again"; streaming under a lease; fixed gain per voice; batches committed per utterance; text-only context. Applied to the contract (rules 9 and 11, store interface, section 6.1) |
| M7 | 2026-11-14 | Both kinds of offload in the contract, same-engine built first; only the phone records results under keys; only one request's inputs are sent. Applied to the contract (sections 4 and 7.1) and recorded as decision record 0008 |
| M8 | 2026-11-14 | Heavy models in a separate process from the start; three kinds of data (cannot be rebuilt, cheap to rebuild, expensive to rebuild); clean-up rules and a size budget; provisional results; test thresholds per tier. Recorded as decision record 0009. **Not applied to the contract or the plan**, see the note below |

## Note on concurrent changes (2026-11-14, about 16:07)

While amendment 8 was being recorded, another session rewrote `docs/architecture/pipeline-contracts.md`, `docs/plan/2026-11-14-architecture-plan.md`, `GLOSSARY.md` and decision record 0003, and added `docs/adr/0007-independent-repositories-and-contracts.md`. The earlier versions, including amendments 1 to 7, were archived by that session under `docs/archive/`.

- This review and its decisions table refer to the archived v0 contract, not to the rewritten v1.
- Two decision records carried the number 0007; the review's own was renumbered to 0010.
- The decisions were reconciled with the v1 contract in [the v1 reconciliation](2026-11-14-v1-reconciliation.md).
- The rewritten record states that it supersedes the shared-core assumption and the output-generation key rule chosen in amendment 3. Whether the eight decisions above still hold against the v1 contract has not been checked.
