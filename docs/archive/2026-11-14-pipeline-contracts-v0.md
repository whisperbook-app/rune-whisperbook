# Pipeline contracts

Status: proposal v0, under amendment after [design review](reviews/2026-11-14-stage-contract-review.md) · 2026-11-14 · Nothing here is implemented

Amendments applied so far: 1 (correction anchors), 2 (character identity), 3 (result keys), 4 (what follows a correction), 5 (planner and runner), 6 (checking and streaming takes), 7 (offload).

This document fixes what each stage of the pipeline takes in, what it gives back, and the rules it obeys. The summary and the reasons for each technology pick are in the [architecture plan](../plan/2026-11-14-architecture-plan.md). Words in **bold** on first use are defined in section 2 or in the [glossary](../../GLOSSARY.md).

Everything is my proposal unless marked **[D]** (decided by you).

---

## 1. What the contracts must make possible

You asked for interfaces that let a stage be offloaded, scaled out, replaced, split or merged **[D]**. Each of those is a property the contract has to guarantee:

| You want to | What must be true | Where it is specified |
| --- | --- | --- |
| Offload a stage | A request is a self-contained message. Inputs are named by content, so they can be shipped. The stage cannot tell where it runs | Rules 1, 5; envelope (4) |
| Scale out | Each stage has a declared unit of work, and units do not depend on each other's execution | Rule 4; catalogue (6) |
| Replace | Implementations sit behind one interface, and their identity is part of the result's key, so old results are never mistaken for new ones | Rule 3; contract tests (9) |
| Split | A new intermediate artefact kind can be introduced without changing what consumers of the final artefact see | Section 7 |
| Merge | One implementation may produce a later artefact directly from an earlier one | Section 7 |

A sixth property follows from your experience rules: **a listener's correction is never lost when a stage is re-run or replaced** (rule 6).

---

## 2. Vocabulary

| Term | Meaning |
| --- | --- |
| **Stage** | One step of the pipeline, defined only by the artefact kinds it consumes and produces. "Block" is reserved for a piece of book text |
| **Artefact** | An immutable, versioned piece of data that stages exchange. Identified by the hash of its content |
| **Adapter** | One concrete implementation of a stage (rules, a model, a remote worker) |
| **Seam** | The place where adapters can be swapped. A seam exists only where at least two adapters do |
| **Unit of work** | The smallest slice a stage can process on its own: a book, a chapter, a character or an utterance |
| **Key** | The identity of a result: hash of the stage, the adapter and its output generation, the parameters, and exactly the inputs the stage is handed |
| **Output generation** | A number a pack raises only when its output is meant to change. It stands in for the pack's exact version in keys |
| **Store** | Holds artefacts by id, and remembers which key produced which artefacts |
| **Conductor** | A planner and a runner. The planner is a pure function that decides what should exist, in what order and where; the runner carries it out (8.1) |
| **Pack** | An installable bundle: model files plus a manifest (section 8) |
| **Profile** | The per-book choice of adapters and packs |

---

## 3. Rules every stage obeys

A stage's interface is more than its input and output types. These rules are part of it.

1. **Pure.** Output depends only on the input artefacts, the parameters and the adapter. A stage reads nothing else.
2. **Artefacts are immutable and self-describing.** Each carries its kind and schema version; its id is the hash of its canonical bytes.
3. **Results are keyed on exactly what the stage is handed [D].** `key = hash(stage, adapter id, output generation, parameters, input ids)`. Each stage receives small inputs made for it (one utterance, a candidate list, one chapter's segmentation) and nothing else, so it cannot read anything that is not in its key. Before running, the conductor looks the key up; a hit means the work is already done, wherever it was done. The exact adapter and pack versions are recorded in `produced_by` for diagnosis, not in the key.
4. **One unit, no neighbours.** A request covers one unit of work. Anything it needs from elsewhere in the book arrives as an explicit input artefact.
5. **No ambient state.** A stage never sees the library database, the playhead, settings, or what the listener has edited. The one way a correction could ever reach a stage is as an explicit `Constraints` input, which is then part of the key. That input is reserved and unused in the first release **[D]**.
6. **Suggestions and corrections stay separate, and corrections are anchored to the source [D].** Stages produce suggestions. The listener's corrections are stored apart and applied on top, producing the effective view that the next stage receives as an ordinary input. A correction never refers to an id a stage produced: it carries an anchor into the source file (section 5.1). Re-running or replacing a stage therefore cannot erase a correction, and a correction that can no longer be placed is reported, never applied to the wrong text.
7. **Safe to repeat.** Running the same request twice is harmless. Results are committed atomically under their key.
8. **Typed outcomes.** `ok`, `retry_later` (busy, hot, out of memory), `failed` (bad input) or `unsupported` (a capability is missing). The conductor reacts; the stage never retries or falls back on its own.
9. **Same key, interchangeable result.** Stages need not be deterministic (speech synthesis is not). The first result committed under a key is the result. To get a different result on purpose, the request must differ: "say it again" adds a variation number to the parameters.
10. **Hints are not identity.** Priority and deadline travel with a request and never enter the key.
11. **Cancellable between units, observable within.** Progress and partial output are reported as events. What a request streams is the beginning of what it commits, and a streaming request holds a lease on its key until it commits or fails.

---

## 4. The envelope

One message shape for every stage and every transport (in-process call, local network, queue).

```text
StageRequest
  stage              "synthesize"
  contract_version   1
  inputs             [ ArtefactRef { kind, id, schema_version } ]   by reference; small ones may be inlined
  params             { … }          stage-specific; part of the key
  hints              { priority, deadline }                          not part of the key
  trace              { book, chapter, position }                     for logs only

StageResult
  outcome            ok | retry_later{reason} | failed{reason} | unsupported{capability}
  outputs            [ ArtefactRef ]
  produced_by        { adapter id, version, pack hash, location }
  metrics            { wall_ms, cpu_ms, energy_mj?, audio_ms? }

StageEvent (optional stream)
  progress{done, total} | partial{ArtefactRef} | audio_chunk{bytes}
```

```text
Store
  put(bytes) → id        get(id) → bytes        has(id) → bool
  lookup(key) → [id] | none                     commit(key, [id])
  lease(key) → granted | held                   release(key)
```

Offloading is then mechanical: send the request, send any of that request's input artefacts the worker lacks, receive the result, fetch the output artefacts. Nothing else is exchanged: a worker never sees the library, and is never asked which artefacts it already holds beyond those inputs. **Only the phone records which result belongs to a key [D]**; a worker returns results and the phone commits them, so two machines can never disagree about a key.

---

## 5. Artefact kinds

The data contracts. Fields listed are the ones consumers rely on.

| Kind | Unit | Essential content |
| --- | --- | --- |
| `SourceFile` | book | Bytes, media type, where it came from |
| `RawDocument` | book | Ordered raw blocks: text, position in the source (page and box, or EPUB location), style hints (size, weight, indent); outline hints; metadata |
| `BookDocument` | book | Blocks with stable id, repaired text, role, role confidence, link back to raw blocks; the chapter tree; language |
| `Segmentation` | chapter | Sentences; spans marked narration or speech; turn boundaries |
| `Mentions` | chapter | Name and pronoun mentions, local groupings, gender cues, speech-verb links |
| `Cast` | work | Groups of mentions that appear to be one person: names and descriptions, the mentions themselves as anchors, gender and age with confidence, "possibly the same" links. Holds no permanent ids |
| `CandidateSet` | chapter | The names and descriptions of the groups that could be speaking in this chapter. Cut from the `Cast`; it is what attribution sees of the cast |
| `Attribution` | chapter | For each speech span: speaker (a group of the `Cast`, the narrator, or unknown), confidence, ranked alternatives, which tier decided. Never a register id |
| `CharacterSheet` | character | Persona, age, voice hints, supporting quotes |
| `Voice` | voice | Engine family; preset id or reference clip with transcript; descriptive attributes; licence |
| `VoiceAssignment` | book | Character → voice, with the reason |
| `Utterance` | utterance | The text span it covers, the spoken text after normalisation, the voice id, engine options. Small on purpose: with the `Voice`, it is the whole input of synthesis |
| `Script` | chapter | Ordered references to utterances, with the pause kind between them |
| `Take` | utterance | Encoded audio, sample rate, duration, loudness, timing marks (sentence level always, word level when available) |

Two kinds of data, treated differently:

- **Primary data** cannot be recomputed: the source file, the listener's corrections, the character register (5.2), the voice library, listening position. It is backed up and migrated with care.
- **Derived data** is everything in the table from `RawDocument` down. It can be deleted and rebuilt at any time, which is what makes schema changes and model swaps cheap.

### 5.1 Corrections and their anchors [D]

Decided 2026-11-14 (review amendment 1): a correction is anchored by **position and quoted text**.

```text
Correction   (primary data)
  what        speaker | role | join with previous | include chapter | say it again | …
  value       for example a character id
  anchor
    position  EPUB:      file inside the book, element path, start and end offsets
              PDF:       page and rectangle(s); a passage across a page break has two
              web page:  element path in the saved copy
    quote     the selected words in normalised form, plus about 30 characters before and after
  made_at     when two corrections overlap, the later one wins
```

Applying corrections is a pure step of its own: corrections and a derived artefact in, effective view and a list of unplaced corrections out.

| Step | Result |
| --- | --- |
| 1. Look at the anchor's position and compare the words found there with the quote | Match: **attached** |
| 2. Otherwise search for the quote, with its context, near the expected position | Found: **attached**, and the anchor's position is refreshed |
| 3. Otherwise | **Unplaced**: shown under "To check" in the Cast sheet, never applied |

- The quote is compared in normalised form (split words rejoined, whitespace and Unicode normalised), because the listener selects repaired text while the source holds the raw form.
- A correction on a passage applies to every sentence or speech span that lies mostly inside the re-found range.
- Position is a hint that makes the common case cheap and exact; the quote is what makes a wrong placement detectable.
- Known cost: the matching threshold needs tuning on real books. Too loose places corrections wrongly; too strict sends too many to "To check".

### 5.1.1 What follows a correction [D]

Decided 2026-11-14 (review amendment 4): **override only, plus a one-tap offer**.

- A correction changes the passage it was made on and nothing else. No stage is re-run because of it.
- When the surrounding lines look wrong in the same way, the undo bar offers one follow-on, for example "Swap the next 9 lines too?" for an exchange that alternates between two speakers. The offer comes from a simple rule outside the stages. Accepting it creates ordinary corrections, each with its own anchor.
- Re-scoring nearby lines with a model is deliberately left out. The reserved `Constraints` input (rule 5) lets it be added later without breaking the contract, if the attribution spike shows that clean alternations are not the common case.

### 5.2 Character identity [D]

Decided 2026-11-14 (review amendment 2, after a [separate review](reviews/2026-11-14-cast-identity-review.md)): an **anchored register, filled on commitment**.

```text
Register entry   (primary data, phone only)
  id            permanent, never reused
  pinned_to     a few anchored mentions or lines of this character (same anchors as 5.1)
  names         labels only: names and descriptions seen so far
  voice         the voice heard; one per name if two names were heard in different voices
  same_as       listener decisions: "these are the same person"
  not_same_as   listener decisions: "these are different people"
```

| Rule | Reason |
| --- | --- |
| The derived `Cast` holds no permanent ids and is recomputed from whichever chapters are available | Nothing has to be kept in step as chapters arrive, and chapter order cannot matter |
| An entry is created only when a character is first heard, or when the listener acts on it | Entries are permanent; noise from provisional text must not become a character |
| Binding matches a cast group to an entry by overlap of anchored lines, never by name | Names are shared, change and get split; the lines a character speaks do not |
| When a group splits, the entry follows the lines it is pinned to | The voice already heard stays with those lines |
| Two entries are never merged automatically | A wrong merge means re-rendering lines already heard; a missed merge is one tap |
| Groups not yet heard merge automatically only on strong evidence; otherwise they keep a "possibly the same" link | Same asymmetry |
| Nothing learned beyond the listening position is shown, asked, or used to merge | Spoiler rule |
| Speakers known only by a description are scoped to a chapter and share a pool of voices | "The waiter" of chapter 3 is not the waiter of chapter 17 |
| Workers never create or change entries | One writer, so no conflicting identities |

Binding is a pure step: derived cast and register in; effective cast and a list of unplaced entries out. Unplaced entries go to "To check".

Accepted costs: one person may speak in two voices until merged; characters appear later, quietly; audio prepared ahead for a character not yet heard may be re-rendered if its group changes.

---

## 6. Stage catalogue

| Stage | Input → output | Unit | Cost | Seam today |
| --- | --- | --- | --- | --- |
| Acquire | file or link → `SourceFile` | book | Trivial; the only stage allowed to use the network | Plain module |
| Extract | `SourceFile` → `RawDocument` | book (PDF: page range) | Light; heavy with OCR | **Real:** EPUB, PDF, web page |
| Structure | `RawDocument` → `BookDocument` | book | Light | Plain module, with an optional layout pack |
| Segment | chapter of `BookDocument` → `Segmentation` | chapter | Light | Plain module, one rule set per language |
| Find mentions | chapter + `Segmentation` → `Mentions` | chapter | Light to medium | Plain module |
| Build cast | the set of `Mentions` available → `Cast` | work | Light | Plain module. Same set in, same cast out, in any order |
| Bind cast | `Cast` + character register → effective cast + unplaced entries | work | Trivial | Plain module, pure |
| Attribute | `Segmentation` + `CandidateSet` + optional prior `Attribution` (+ optional `Constraints`, reserved) → `Attribution` | chapter | Light (rules) to heavy (language model) | **Real:** rules, classifier, language model, remote |
| Describe | `Cast` entry + evidence → `CharacterSheet` | character | Heavy | Real once a second model exists |
| Assign voices | effective cast + sheets + voice library + voices already heard → `VoiceAssignment` | work | Trivial | Plain module |
| Plan | effective `BookDocument`, `Segmentation`, `Attribution`, `VoiceAssignment`, pronunciations, profile → `Script` and its `Utterance`s | chapter | Trivial | Plain module |
| Synthesise | one `Utterance` + `Voice` → `Take` | utterance (or a batch in one voice) | **Heavy: most of the total cost** | **Real:** several engines, remote |
| Align (optional) | `Take` + text → `Take` with finer timing | utterance | Medium | Later |
| Export | `Script` + `Take`s → audio file or synchronised EPUB | chapter or book | Light | Later |

Notes on the non-obvious choices:

- **Seams only where two adapters exist.** Every stage has a fixed output artefact, which is what makes it replaceable later. A plug-in interface is built only for Extract, Attribute and Synthesise, where several implementations exist from the first release. Elsewhere it would be abstraction without a second user.
- **The cast is a map, a reduce, then a map.** Finding mentions is independent per chapter. Building the cast is a cheap merge over those results, recomputed from scratch whenever more chapters are available. Attribution is again independent per chapter, with the cast as an input. The expensive steps parallelise; the only book-wide coupling is the cheap one in the middle.
- **Merging two characters does not re-run attribution.** `Attribution` points at groups of the derived cast. "These two are the same person" is a decision stored in the register and applied when binding. Only a change in the set of candidate names changes the key of `Attribute`.
- **The attribution cascade is one stage applied repeatedly.** Each tier receives the previous tier's `Attribution` as its optional prior and refines only the low-confidence spans. Tiers can therefore run in different places: rules on the phone, a language model on the worker.
- **`Attribution` carries ranked alternatives.** They feed the "who says this" sheet directly, so the interface needs no extra query.
- **Inputs are cut to size.** Cutting a `CandidateSet` from the cast, or `Utterance`s from a chapter, is a pure step. If a re-run upstream produces an identical cut, the key is unchanged and nothing downstream runs. One speaker fix changes one utterance, not the chapter.
- **Planning is pure and cheap.** Any change produces a new `Script`; comparing it with the previous one gives exactly the utterances to re-render. Forward-first ordering is then a sort, done by the conductor.
- **Synthesis is stateless per utterance** because the `Voice` is an explicit input. This is what lets any number of workers share one book.

---

### 6.1 Takes: checking, repeating, streaming [D]

Decided 2026-11-14 (review amendment 6).

| Rule | Detail |
| --- | --- |
| Light check on every take | Duration against the length of the text, silence, clipping. On failure, one automatic retry with a new variation number; a second failure is kept and flagged |
| "Say it again" | A listener action in the overflow menu, stored as a correction on that utterance. It adds a variation number to the request, so the key changes and the old take is replaced |
| Streaming | Only the request that will commit a take may stream it, under a lease on the key. The audio heard is the start of the audio stored, so sentence timing cannot drift. On failure the player asks again and resumes at the start of the sentence |
| Loudness | One fixed gain per voice, measured once. Per-sentence levelling would make the stream differ from the stored take |
| Batches | A batch is a way to send several requests in one voice together. Each utterance is committed under its own key |
| Context | An utterance may carry the neighbouring text as context. It never carries neighbouring audio, which would chain keys so that one change invalidates everything after it |

Limits accepted:

- The light check cannot hear a dropped or wrong word. A speech-recognition check is a possible later pack.
- The sentence at the playhead, when streamed for a fast start, is heard before any check can run. A failed check there only fixes it for next time.
- Thresholds depend on the engine, the voice and the language, so they are calibrated per voice.

## 7. The five verbs, worked through

| Verb | Example | What changes | What does not |
| --- | --- | --- | --- |
| Offload | Synthesis moves to a home server | The conductor routes `synthesize` requests through a network transport; the `Voice` artefacts are shipped once | The stage, the script, the keys. Takes made on either side are interchangeable when adapter and voice match |
| Scale out | Fifty workers render one book | Workers pull utterance requests from a queue | Nothing in the stage; duplicate work is absorbed by the key lookup. The phone is simply a pool of one |
| Replace | A better attribution classifier | A new adapter and pack; keys change because adapter identity is in them; contract tests and the gold set decide if it ships | `Segmentation`, `Cast`, corrections, everything downstream |
| Split | "Structure" becomes "label roles" then "repair text" | A new artefact kind between them; two stages in the catalogue | `RawDocument` and `BookDocument`, so Extract and every later stage |
| Merge | A vision parser turns a PDF straight into a `BookDocument` | One adapter is registered as producing `BookDocument` from `SourceFile` | Every later stage |

The last two rows work because the conductor reasons about artefact kinds, not about a fixed list of steps: "a `BookDocument` is needed; which adapters can produce one from what exists?" The first release hard-codes the single path; the model stays valid when paths multiply.

### 7.1 Two kinds of offload [D]

Decided 2026-11-14 (review amendment 7): the contract defines both; the first is built first.

| | Same engine | Stronger engine |
| --- | --- | --- |
| What the worker runs | The adapter and voices the phone has, on a faster machine | An engine the phone cannot run |
| Keys | Identical on both sides, so takes mix freely | Different profile, so different keys |
| Leaving the worker's reach | Invisible: the phone carries on | The phone cannot produce that voice |
| Planner's behaviour | Sends work wherever it finishes soonest | Renders as far ahead as allowed while the worker is reachable |
| What the listener sees | Nothing | How much is prepared, and that more needs the worker. Playback stops at the end of prepared audio; the voice is never swapped for the phone's |
| Built | First | Later, with designed voices |

Falling back to the phone's voice when the worker is away was rejected: it changes voices the listener has already heard.

---

## 8. Outside the stages

### 8.1 The conductor: a planner and a runner [D]

Decided 2026-11-14 (review amendment 5). Everything that is policy, not transformation, lives in one pure function. Everything that touches the world lives in the runner, which holds no policy.

```text
plan(situation) → Plan            pure: no clock of its own, no input or output, no randomness

situation
  corrections, character register     primary data
  store index                         which keys already have results
  listening position                  and which chapters are included
  profile                             adapters, packs, offload consent for this book
  limits                              battery, heat, storage, charging, worker reachable, current time
  horizon                             how far ahead to plan

Plan
  work          ordered requests, each with a priority and where it may run
  questions     items for "To check", ranked and capped
  releasable    results no longer needed, and when each may be removed
```

| Decided by the planner | Done by the runner |
| --- | --- |
| What must exist: which chapters need analysis, which utterances need takes | Sends requests to local or remote adapters |
| Order: next up, rest of the chapter, later chapters, already heard last | Commits results to the store |
| Where a request may run, including the privacy gate for offload | Observes the device: battery, heat, connectivity, position |
| What to do after `retry_later`, `failed` or `unsupported` | Reports outcomes back as part of the next situation |
| What is shown or asked, under the spoiler rule and the question cap | Removes what the plan marks as releasable |
| What may be deleted, and after how long | Asks for a new plan whenever something changes |

- **The planner is the test surface.** Forward-first ordering, heard voices never changing, the spoiler rule and offload consent are each a table of situations and expected plans. None needs a phone.
- **The runner never chooses.** If it has to make a decision, that decision belongs in the planner.
- **Applying corrections (5.1) and binding the cast (5.2) are pure steps the planner uses.**
- **Planning is windowed.** A plan covers the horizon, not the whole book, and is recomputed from what changed. A naive full re-plan of a long book on every change would be too slow.
- A new plan is requested when the listener edits something, a result arrives, the listening position crosses a sentence, a limit changes, or a worker appears or disappears.

### 8.2 Packs

**A pack's manifest** tells the conductor what an adapter can do:

```text
Pack manifest
  adapter            id, version, stage
  output_generation  raised only when the output is meant to change
  languages          [en, fr]
  capabilities       streaming, batching, timing level, cloning, …
  needs              memory, storage, accelerator
  licence            name, blocks_commercial_use, permissive_fallback
  files              [ name, hash ]
```

---

## 9. Contract tests

One shared suite that every adapter of a stage must pass before it can be registered:

1. Output validates against the artefact schema.
2. The same request twice yields results that pass each other's checks (rule 9).
3. Interrupting and re-running leaves no partial artefact behind.
4. Unsupported inputs return `unsupported`, not a wrong answer.
5. The quality score on the stage's reference set is at or above the current adapter's.
6. Declared memory and speed are within a margin of what is measured.
7. For Extract and Structure adapters: after swapping the adapter in, the reference set of corrections re-attaches at or above the agreed rate, and none attaches to the wrong text.
8. For cast building: the same set of chapters in any order gives the same cast, and on the reference books (one English, one French) every heard character binds to the right group after the cast is rebuilt with a different adapter.
9. For a new version that keeps its output generation: output on the reference set is equivalent to the previous version's.

---

## 10. Versioning

- Each artefact kind has its own schema version. Adding an optional field is compatible; consumers ignore fields they do not know. Because stages are handed purpose-built inputs that copy only the fields they need, a field added upstream does not change keys downstream.
- A breaking change bumps the version. Derived data is simply rebuilt; primary data gets a migration.
- The envelope has its own `contract_version`, negotiated when a worker is paired.

---

## 11. Open points

1. **Encoding.** JSON with explicit schema versions is quick to start with and easy to inspect; a schema language (Protocol Buffers) enforces compatibility and suits several languages. My pick: JSON for the first phases, with one canonical form for hashing, and a planned move once the worker or the Python tooling becomes a second consumer.
2. **Synthesis unit.** Settled as one sentence, with neighbouring text allowed as context (6.1). Spike S1 measures whether that context improves intonation enough to be worth using.
3. **Remote transport.** Direct requests to one paired worker are enough for a home server; a queue is needed only for many workers. The envelope is the same in both.
4. **Pairing and trust.** How a phone and a worker authenticate each other and encrypt traffic on a local network.
5. **Candidate set.** Exactly which groups belong in a chapter's `CandidateSet`: those mentioned in the chapter, and how far back to look. Too few hurts accuracy; too many brings wide re-runs back.
