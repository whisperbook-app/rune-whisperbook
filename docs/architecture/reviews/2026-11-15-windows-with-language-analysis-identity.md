# Window books with language, cast analysis and character identity

Status: design proposal for the project owner, 2026-11-15, second draft. Author: the design-review session. Nothing here is implemented. A separate reviewer checked the first draft against the contract and the code; its corrections are folded in, and what is still open is listed as open.

**Recommendation.** Extend script windows so they carry the hand-off's conductor features, and make character identity something a book opts into. This is three pieces of work that depend on each other in a fixed order, not independent steps. The first piece (opt-in, and a repair of the bounded reader) is small, and after it the hand-off conductor branch can be merged without changing anything for the existing app. The other two are a real design-and-build effort, and four interactions listed below have no answer yet.

Terms used here. A **window book** is a book with at least one chapter planned through script windows (bounded fragments of a chapter's Script). A **whole-Script book** has one complete Script per chapter. The **hand-off features** are the conductor features of the hand-off: language per passage, cast analysis by chapter slice, character identity, and the listening horizon that identity uses.

## What is true today

Three places are involved: the contract at `f539f3d`, the hand-off conductor branch at `43c7eed`, and the conductor `main`, which has moved twice since that branch was merged with it (`45346d6`, `7940767`).

In the contract (proof):

- **The window proposal treats the features as independent.** `docs/script-windows.md` says windows change no cast analysis, identity, horizon or language rule, and that identity rules apply "only when that independent feature is separately negotiated".
- **The bounded reader has the slots.** `head` has an optional `voice_language_policy`. `page` has the collections `identity_proposals`, `analysis_requests` and `analysis_ready`.
- **Window planning takes version-1 inputs only,** on purpose: "no language information is discarded or downcast. A future operation version may add version-2 planning." The fragment manifest pins a version-1 Script.
- **Identity is negotiated per conductor, not per book.** The hand-off's own contract round says a conductor that advertises identity behaves differently "without a command", and that a client which cannot handle that "must not open such a Conductor". The window proposal's "separately negotiated" therefore has no per-book meaning yet.
- **The hand-off's contract round contradicts itself here.** It also says identity "changes nothing for a client that does not negotiate it" and that every earlier command keeps its bytes, while the identity rules refuse some `accept_cast` requests that were accepted before.

In the code (proof, from the review):

- **On the branch, identity applies to every whole-Script book and to no window book.** The merge made "has windows" the only switch.
- **`accept_cast` now refuses four cases.** Mapping a candidate onto a character it shares no lines with; mapping a candidate that also holds another character's lines; mapping to a new id a candidate whose lines already belong to an accepted character; naming a derived id. The listener's confirmation lifts the first two only. The third is the one a host that creates ids per analysis would meet.
- **The reserved reader slots are empty for every book.** `head` never reports the language policy, and the three pages return nothing, in window books and whole-Script books alike.
- **`page(work)` differs from `work`** on a whole-Script book with a version-2 Script: no required features, no withholding when the voice cannot speak the book language, and a different order while playback waits for a chapter.
- **`read_as` (record 0016) is written only for whole-Script books.** A window book keeps one effective Script per fragment, so there is a place to write it.
- **The pending planning target (`head.planning_locator`) is on `main`, not on the branch.**

Unknown: whether the Android app's current cast flow triggers one of the four refusals. It has not been run against the hand-off conductor.

## Decision 1: a book opts into character identity

**Accepted by the owner on 2026-11-15** and recorded as [decision record 0018](../../adr/0018-character-identity-is-turned-on-per-book.md), which also fixes the points listed below as "not yet specified". The text here is the proposal as it was put to the owner.

**Proposal.** Identity becomes a property of a book. A new command turns it on; a book that never sends it keeps the earlier rules for cast acceptance and publication. Once on, it stays on, because the register and the horizon only grow.

**Why.** It is what the window proposal already assumes. It makes the sentence "changes nothing for a client that does not negotiate it" true. It lets the conductor branch merge before the app changes.

**What it costs, plainly:**

- **It reverses normative text of the hand-off's contract round** (identity as a capability of the conductor, visible "without a command") and the sentences that tie the shape of analysis work to the capability. The proposal is unreleased and no released conductor advertises the token, so the meaning can change without a new token.
- **It amends decision record 0006.** The anchored register stays the model, but it becomes the model of books that opted in. The earlier by-id model remains the default until the app opts every new book in.
- **Two models live side by side** until a later version retires the old one.

**The alternative.** Keep identity per conductor, as written. Then the app must handle the identity rules before the conductor branch can merge, and identity must work in window books first, because the app is moving to windows. That delays the merge by the whole of this design while the other session keeps changing the conductor.

**What the command needs, not yet specified:** payload, result and event shapes (the command schemas are closed per command type); behaviour when sent twice under different command ids; where a client reads that a book is enabled (`head` and the snapshot have no such field); refusal on a window book until identity works there; and the conversion of a book that already has an accepted cast. The existing migration is a database upgrade and does not see fragments, so that conversion is new work.

## Decision 2: version-2 inputs in window planning

**Proposal.** The same route as `conductor.plan`: required features on the existing operation version.

- Under `cast.chapter_slice.v1`, window planning accepts slice-bound segmentation and attribution, checked by recomputing the slice from the reading.
- Under `reading.block_language.v1`, it accepts a language-tagged reading and emits a version-2 Script, bound by a version-2 fragment manifest.
- The sequence is exactly what `conductor.plan` produces from the same inputs under the same features, including the split at a language boundary.

**Why this route.** The first draft proposed a second operation version. The review showed that the wire pins the operation version to 1 in the request and derivation-identity schemas, and that capabilities list input versions per operation, not per operation version. A second version would be the first on the wire and would need those changed. Features are how every other version-2 input was added.

**What it costs.** One sentence of the other session's window proposal changes ("version 1 … advertises version-1 inputs only"), and so does the test that holds its conductor to it. Both are unreleased.

**`read_as` in windows.** The conductor writes it into each fragment's effective Script by the rule of record 0016, and `head` reports the policy. Two contract sentences change: the per-chapter count of passages read in the book language covers planned utterances only, so for a partly planned chapter it is "so far"; and a fragment's effective Script may exceed the planning size limit by those fields. The limit is on the planner's output; the effective Script is read by Voice from the store and never travels through a bounded reply.

## Decision 3: cast analysis and identity in window books, together

The first draft made these two steps. They are one, for three reasons the review found:

- **Conductor-planned analysis uses slices whenever the cast supports them,** so its results are version 2. Window planning must accept them first (decision 2).
- **Without identity, the contract plans one reconcile over the whole book.** That holds back the first line until every chapter is analysed, which record 0006 rejected. The per-chapter-prefix reconcile belongs to identity.
- **Adopted analysis results and accepted artefacts are separate today.** Fragment adoption wants its four inputs among the accepted artefacts, and only `accept_artifacts` selects or replaces a chapter's plan basis. The contract says no worker completion may select it.

What the combined step has to deliver:

- `set_cast_processor` and `adopt_analysis` work in a window book, and the requests appear in `page(analysis_requests)` and `page(analysis_ready)`.
- A rule for how an adopted analysis becomes a chapter's plan basis. Proposed: adopting the attribution of chapter N makes it the basis for N, as an explicit, recorded effect of that command.
- Fragment adoption resolves speakers through the register; a binding is the pair (candidate id, analysis), as the window proposal already says; a fragment may name candidates nobody accepted.
- `record_playback` commits the heard speaker and voice. The horizon is a position in the text, so unplanned stretches do not disturb it.
- `merge_characters`, `separate_characters` and confirmed merges re-resolve the planned utterances, and `page(identity_proposals)` returns the reached proposals.
- Analysis requests are ordered from where the listener is: the pending planning target when there is one, else the chapter being played, else reading order from the first chapter. This closes a gap the hand-off left open for both kinds of book.

## Repairs that do not wait

- **`head` and `page` tell the truth for whole-Script books:** `page(work)` equals `work`, the language policy is reported, and the three reserved pages return what the snapshot holds.
- **The branch catches up with `main`** (a fourth merge), which also brings the pending planning target.

## Order of work

1. **Fourth merge, reader repairs, identity opt-in** (decision 1). *Done on hand-off branches on 2026-11-15, not merged: contract `3cef3d6`, conductor `578aa13`; see the overnight report.* The identity tests change mechanically: each opens its book with the new command. After this, the conductor branch changes nothing for a host that does not opt in, and can be merged.
2. **Version-2 inputs in window planning** (decision 2): contract text, schemas and conformance cases first, then planner, adoption and `read_as` per fragment. Voice already accepts a version-2 Script on its `main`.
3. **Cast analysis and identity in window books** (decision 3). The four boundary tests the merge added assert today's refusals; they are replaced by tests of the new behaviour.
4. **The app:** opt in, read the policy, show proposals. The other session's area; needs a device.

Step 1 stands alone. Steps 2 and 3 do not give a listener anything until both are done.

## Open problems this design does not answer

1. **A speaker correction re-plans the chapter.** In slice mode a correction changes the attribution request, hence the attribution, hence the plan key. In a window book that drops the chapter's planned coverage while it plays. Audio is kept where the voice binding is unchanged, but the windows must be planned again.
2. **A derived speaker's voice under partial planning.** A speaker nobody accepted takes the voice of its first planned line. With windows arriving out of order, "first" changes, and prepared audio would be redone.
3. **A merge changes more than the merged lines.** The effective Script is per fragment, so every placement of a touched fragment gets a new reference and an in-flight preparation on the old one is rejected as stale. Audio itself is redone only where the voice binding changes.
4. **Large event rows.** A merge event carries the affected utterance ids and a full cast snapshot as one row, which can exceed the bounded page limit.

## Not solved by this, or unknown

- **Process memory still grows with the book.** Windows bound what is delivered, not what the conductor holds.
- **No device run.** Nothing in the hand-off has run on a phone.
- **Sequence equality for version-2 inputs** (a window's utterances byte-identical to the full plan's) is asserted and must be shown by conformance cases.
- **Cost of a far seek.** With identity, chapter N's attribution needs the mentions of chapters 1 to N. The rule-based cast analyses twelve chapters in about a second (hand-off harness, `cast_total_secs`). The neural cast took 374 s for two chapters.
- **Most dialogue still has no known speaker** (75 to 83%). Nothing here changes that.
- **Mixed books** (some chapters whole, some in windows) are untested on both sides.

## For the owner to decide

1. **Direction.** Extend windows to carry the hand-off features (this proposal), keep the features for whole-Script books only, or drop the hand-off conductor branch.
2. **Identity per book or per conductor** (decision 1). **Decided 2026-11-15: per book** (record 0018).
3. **Who changes the conductor.** Both sessions edited the same functions four times today. One of them should own the conductor while steps 1 to 3 are done.

Decision 1, if accepted, needs a decision record that amends 0006: the opt-in is hard to reverse once books exist under it.
