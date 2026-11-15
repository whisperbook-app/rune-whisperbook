# Reconciling the design-review decisions with the v1 contract

Date: 2026-11-14 · Author: the design-review session · Status: hand-off for whoever maintains the v1 contract

## Why this document exists

Two sessions worked on this project at the same time. One ran a design review with the project owner and recorded eight decisions against the v0 contract. The other wrote the v1 contract, seven repositories and a working slice. This document says how the eight decisions map onto v1, which calls were made to reconcile them, and what v1 still needs.

The project owner's instruction for this reconciliation, 2026-11-14: use best judgment for everything, except that voice quality matters and a neural engine is needed.

**What was read:** the v1 guide and plan in this workspace, `whisperbook-contracts/docs/protocol.md` and `payloads.md`, and `whisperbook-voice/README.md`. The schemas and the code were not read, so "not stated" below means not found in those documents.

**What was not touched:** nothing in the v1 plan, the v1 contract guide, the glossary, `IMPLEMENTATION.md` or any sibling repository was edited, because the other session was still writing to them.

## Judgment calls

### J1. v1 is the source of truth

The v1 contract is more precise than v0 (schemas, test vectors, attempt and lease handling), the running code is tested against it, and it already honours most of the review's decisions. The v0 contract and plan under `docs/archive/` are history. The two review documents in this folder refer to v0.

### J2. Result keys: exact versions stay in the key; the output-generation number is withdrawn

The review's amendment 3 chose an output-generation number in place of exact versions, to stop a minor model update from re-rendering a whole book. v1 pins the exact adapter version and model files in every key and says so deliberately.

v1's position is the better one for identity: a key that depends on an author remembering to raise a number can serve the wrong audio silently. The concern behind amendment 3 is still valid, and belongs one level up, in what the conductor asks for and accepts:

- **A book keeps the profile it was started with.** Installing a newer pack does not change what an existing book asks for.
- **Moving a book to a newer profile is an explicit act**, offered to the listener, never automatic.
- **A pack may declare that its output is equivalent to an earlier version.** The conductor may then keep takes made by that earlier version. This is the output-generation idea, moved from identity to acceptance.

The second half of amendment 3 stands: a stage should be handed inputs cut to its unit of work. v1 does this for synthesis. For the analysis operations see change C2.

### J3. Everything else the review decided is kept, as conductor policy or as an addition to v1

None of the remaining decisions contradicts v1. Most are policies of the conductor or the Android app, which the wire contract neither requires nor forbids. They are listed as changes below so that they are written down somewhere current.

### J4. Decision records

- Decision record 0003 is superseded by 0007 (independent repositories); accepted.
- The review's "planner and runner" record was renumbered from 0007 to 0010 to remove a clash with the other session's 0007.
- Records 0005, 0006, 0008, 0009 and 0010 remain valid under v1 as statements of intent. Where they mention v0 section numbers, the archived contract is meant.
- Record 0011 is new: a neural voice engine is required.

## How the eight decisions map onto v1

| # | Decision | In v1 | Follow-up |
| --- | --- | --- | --- |
| 1 | Corrections anchored by position and quoted text | Yes: range, quote, prefix, suffix; attached, ambiguous or unplaced | C7 |
| 2 | Cast recomputed; accepted characters recognised by anchored lines | Mostly: throwaway candidate ids, accepted characters with anchors and redirects owned by the conductor | C3 |
| 3 | Keys from purpose-built inputs; output generation | Synthesis yes; analysis no; output generation withdrawn (J2) | C1, C2 |
| 4 | A correction changes only that passage; one-tap offer | Not stated | C4 |
| 5 | Pure planner and a runner | Not stated | C5 |
| 6 | Light check, "say it again", streaming rules, text-only context | Mostly: variants, regenerate, playback pinned to one attempt | C6 |
| 7 | Two kinds of offload; only the phone records results | Mostly: minimal transfer, adoption by the conductor | C8 |
| 8 | Separate process; kinds of data; clean-up | Partly: separate process and partial coverage | C9 |

## Changes requested

Ordered by when they matter. "Contract" means `whisperbook-contracts`; "policy" means behaviour of the conductor or the app that needs to be written down and tested, with no wire change.

### Before more code depends on it

**C1. Profile pinning and declared equivalence (policy, small contract addition).**
- A book records the exact profile it uses. A newer installed pack does not change the book's desired work.
- A pack manifest may list earlier versions whose output it declares equivalent. The conductor may adopt takes from those.
- Test: install a newer pack mid-book; nothing is re-rendered and playback continues.

**C2. Chapter-sized inputs for analysis (contract).**
- `cast.segment`, `cast.mentions` and `cast.attribute` take a reference to the whole reading book. One repaired paragraph in chapter 7 then changes the key of chapter 3's attribution.
- Hand these operations a per-chapter slice of the reading book, or define their key over the slice they actually read.
- Test: edit one block; only that chapter's analysis keys change.

**C3. Cast binding rules (policy, with a conformance case).**
- Binding a candidate to an accepted character is by overlap of anchored lines, never by label alone.
- An accepted character is created only when one of its lines has been heard, or when the listener acts on it.
- Two accepted characters are never merged automatically; a proposed merge is shown to the listener.
- Candidates not yet heard are merged automatically only on strong evidence.
- Nothing learned from beyond the listening position is shown, asked, or used to merge.
- Speakers known only by a description are scoped to a chapter.
- Test books: *Wuthering Heights* (two Catherines) and *Le Comte de Monte-Cristo* in French. Arabic is out of scope for the tests.

**C10. A neural voice engine (contract and voice repository). Decided by the project owner; see record 0011.**

v1's voice adapter has the right seam (a pinned native model process) but its settings and flow were shaped by system speech. A neural engine needs:

| Need | v1 today | Change |
| --- | --- | --- |
| A voice defined by a reference clip or an embedding | `preset_id` plus model assets | Allow a voice asset per voice in the library, and make it part of the voice binding |
| Engine-specific controls | Closed settings: sample rate and words per minute | A profile for the neural engine with its own closed settings (speed factor, sampling temperature, steps) |
| Native sample rate | Default 22,050 Hz, exact rate required | Take the engine's rate (24 kHz for the candidates); no resampling inside the engine |
| Running on Android | A separately launched executable | Load the model inside the isolated worker process through a native library; Android does not allow launching arbitrary executables from app data |
| Fast first audio | Whole utterance buffered, then cut into chunks | Acceptable at first; true incremental output later, behind a declared capability |
| Storage | PCM or WAV only | A compressed rendition with an explicit timeline mapping; uncompressed is about 170 MB per hour at 24 kHz |
| Sentence timing | One sentence per utterance | Unchanged; one sentence per utterance remains the rule |

Update, same day: a first benchmark was run on the Mac and on one phone (see `bench/voice-engines/README.md`). Supertonic 3 was chosen as the first engine, with Pocket TTS as the challenger (decision record 0012). Supertonic 3 uses built-in voices, so the reference-clip row above matters for the challenger, not for the first adapter. Still unmeasured: a mid-range phone, energy, and how the voices sound.

### Before a first release

**C4. What follows a correction (policy).**
- A correction changes the passage it was made on and nothing else.
- No cast operation is re-run with the correction as a constraint in the first release.
- When the following lines look wrong in the same way, the app offers one follow-on in the undo bar; accepting it creates ordinary corrections.

**C5. The conductor's decisions as a pure function (internal design of the conductor).**
- What should exist, in what order, where it may run, what to ask and what may be deleted are computed by a function with no input or output of its own.
- Forward-first order, heard voices never changing, the spoiler rule and offload consent are covered by tables of situations and expected plans.

**C6. Checking takes (policy, using v1's quality observations).**
- Every take is checked for duration against text length, silence and clipping.
- A failed check triggers one automatic retry with a new variant; a second failure is kept and flagged.
- A batch never fuses utterances (already true in v1).

**C7. Anchors (contract, minor).**
- State how the quote is compared: split words rejoined, whitespace and Unicode normalised.
- Optionally carry a locator into the original file (page, or element path) beside the offset into extracted text, so that position still helps after a parser swap.

**C8. Offload when the worker is out of reach (policy).**
- Name the two kinds: same profile (invisible) and a different, stronger profile (the book depends on the worker).
- For the second kind, render far ahead while connected, show how much is prepared, stop at the end of prepared audio, and never swap in the phone's voice.

**C9. Storage (policy).**
- Three kinds of data: cannot be rebuilt (corrections, accepted cast, listening position); cheap to rebuild (analysis); expensive to rebuild (takes, kept across schema changes).
- Clean-up keeps takes used by the current script and those within the undo period, and works within a size budget.
- Quality thresholds in conformance are per tier, so that a lighter or more permissive engine can be registered.

**C11. The engine follows the voice (policy, one contract addition). Decided by the project owner; see record 0014.**
- The listener chooses a narrator voice, never an engine. The voice determines the engine, and the book's cast is drawn from that engine. One default engine per language.
- A book keeps the engine it was started with (this is C1 seen from the voice side).
- The engine is fixed per book and the language is set per utterance. The reading book therefore needs a language tag per block; today the contract carries one language per book.
- The voice module advertises a language only after it has been qualified for the exact pack, runtime and normaliser versions. A pack's own language list is not enough.
- A model pack is kept while a started book uses it.
- Style is not an input to engine choice.

**C12. What the transcription check requires of the pipeline (policy; text normaliser and planner).**

Evidence: `bench/voice-engines/README.md`, section "Transcription check".
- **Numbers are written out before synthesis.** Supertonic 3 dropped "1815" and garbled "1969" in French, and misread "4.5% in 2011" in English.
- **Abbreviations are written out** ("Mr.", "Mrs.", "M."). Pocket TTS repeats phrases after them; it costs nothing for other engines.
- **With Supertonic 3 in French, a short sentence is not synthesized alone** when a neighbouring sentence in the same voice exists; the two form one utterance. This relaxes "one sentence per utterance": highlighting for such an utterance is at utterance level.
- **A short French line with no same-voice neighbour remains a known defect.** It is the case to watch in dialogue.
- **The per-take check should include a transcription comparison where it can run** (while charging, or on a worker). The length check passed every one of the garbled French takes.
- **For Pocket TTS in French, a mid-sentence exclamation or question mark is replaced by a comma** before synthesis; otherwise the model stops there. This is an engine-specific normaliser rule, so the normaliser needs per-engine rules as well as common ones.
- **Pocket TTS April (French) loses text in about 3% of takes at random, and a retry recovers it.** It is only usable behind a check that detects lost text and retries. On an offload worker both the model's speed and the transcription check are affordable.

### Not to be lost

The owner's experience decisions are no longer in the current plan. They are recorded in the archived plan, section 2, and should be carried into whatever document guides the Android app:

- The sentence is the highlighted unit.
- Acting on text is by selecting it, then choosing from the system selection menu, with at most three actions and an overflow.
- An optional quick check before listening, with at most three questions that someone who has not read the book can answer.
- Three places only: the reader, the cast, the contents.
- Use what Android provides: share into the app, progress notifications, the media session, scheduled work while charging.
- The licence rule in decision record 0002 still applies to every model.
