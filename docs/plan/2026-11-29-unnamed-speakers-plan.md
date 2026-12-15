# Unnamed speakers ("the nurse") Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the English speaker ranker give a line to a character the book never names ("the nurse", "the policeman"), starting with a speech-tag rule that needs no retraining, then a v4 model that can learn the cases with no tag (Amber chapter 1).

**Architecture:** Part A adds *description candidates* to whole-book mode: `cast.mentions`, under the `en-speaker-ranker-v1*` profiles only, emits `description` mentions for role nouns in the narration. `cast.reconcile` groups them per chapter, and a new tag rule in `src/ranker/tags.rs` gives a line tagged "said the nurse" to that candidate when the model is unsure. Part B (its own plan, written after the Part A gate) puts the same descriptions on the roster and retrains the model as v4. Part B starts only if the owner approves at the gate.

**Tech Stack:** Rust (whisperbook-cast, ONNX Runtime, QNN), Python stdlib (whisperbook-speaker-model prep/eval), JSON Schema (whisperbook-contracts), Kotlin (whisperbook-android, packaging only).

**Spec:** this document's "Findings" section. There is no separate design doc: the owner chose this direction on 2026-11-29 after the measurements below.

## Findings (2026-11-29, measured; scripts in `integration/unnamed-speakers/`)

- **Cause.** Cast's whole-book mentions are capitalised runs and pronouns only (`rules::mentions_indexed`, `Mode::Book`). The roster keeps only words the book capitalises mid-sentence (`ranker/scenes.rs` `keep_label`). v3 was trained to answer "no one" when the speaker is off the roster (`prep/build_examples.py`, `gold = []`). The phone's Amber import has 25,402 candidates and none for the nurse. Its nurse and orderly lines in chapter 1 (`chapter-2` in the reading book) are all `unknown`.
- **PDNC, 20 novels, v3's training windows.** 60,072 labelled lines, of which 2,551 (4.2%) have an off-roster speaker. Of those, 683 lines have a speaker PDNC lists only by description, and 612 of them (90%) have one of that speaker's descriptions in the window's narration (517 before the line). The lines are concentrated in *Oliver Twist* 250, *The Invisible Man* 149, *The Man Who Was Thursday* 119, *The Sport of the Gods* 74 and *The Gambler* 24.
- **Name-blind description tags** ("said the X", "the X said", in the line's own paragraph). They are found on 216 of those 683 lines (32%). All 24 sampled tags that PDNC's aliases rejected actually named the speaker; PDNC's alias lists have gaps. Description tags also sit on 972 lines of *named* roster people ("said the old lady" = Mrs. Bedwin), which is the split-voice risk below.
- **Rejected: "only one person of that gender in the scene".** Its precision is 84% with oracle presence and 78% with what Cast sees, against a bar of 0.95. Only 139 off-roster lines carry a pronoun tag. Amber's nurse ("A nurse poked her head in…", then "she said") is this rejected pattern, so Part A does **not** fix Amber chapter 1. Part B is what can.

## Global Constraints

- Profiles other than `en-speaker-ranker-v1`, `en-speaker-ranker-v1-htp` and `en-speaker-ranker-v1-gpu` produce byte-identical outputs before and after (mentions, candidates, attribution).
- Contracts: `whisperbook-contracts` `VERSION` 1.2.0 → 1.3.0. The Cast implementation goes 1.8.0 → 1.9.0, and its adapter version stays 1.0.0, as it did for 1.8.0.
- v3's scenes do not change in Part A: description candidates never enter the roster that v3 scores. `eval/phase3_parity.py` must still report the scenes identical to `work/examples/<book>.jsonl`.
- The Cast library for the app is built with `--features htp,gpu` and `QNN_SDK_ROOT=~/qairt/2.52.0.261104`. Check it with `strings lib | grep -c libQnnHtp` > 0.
- Every whisperbook-android commit bumps the app version (currently `versionName` 1.8.7, `versionCode` 121 on `main`; use the next free one on the target branch).
- Work in worktrees under `<workspace>/wb-worktrees/` (`contracts-descriptions`, `cast-descriptions`) on branch `feature/whole-book-descriptions`. Use `CARGO_HOME=wb-worktrees/.cargo-homes/<module>` and `--offline`. Main checkouts are never written. Nothing is merged or pushed without the owner's go-ahead.
- Device runs: never a bare `adb` or Gradle `connected*`. Pin the serial through a wrapper.
- No book text, PDNC labels, weights or phone data go into git. Committed evaluation output is counts only.

## Review Focus

1. **Determiner forms of one person.** "A nurse poked her head in" and "the nurse said" must give one candidate (`nurse`), not two. Test: `description_key_strips_determiner` (Task 2).
2. **A description inside dialogue.** In `"Call the nurse," he said`, "the nurse" is quoted speech, so it gives no mention. Test: `no_description_inside_dialogue` (Task 2).
3. **A named person described.** On a line tagged "said the old lady" where the model names Mrs. Bedwin at or above the threshold, the model's answer stays. Test: `description_tag_never_overrides_a_sure_model` (Task 3).
4. **Generic nouns that are not people.** "the other", "the voice", "a figure", "the one" produce no description. Test: `no_description_for_anaphora` (Task 2).
5. **Candidate count growth.** Description candidates are scoped to one chapter, so a long book gains up to one candidate per noun per chapter. The Task 4 gate reports candidates per chapter before and after, on Amber and *Pride and Prejudice*, with no cap applied.

---

## Part A: description candidates and the tag rule (no retraining)

### Task 1: Contract allows description candidates over version-1 mention sets

**Files:**
- Modify: `whisperbook-contracts/docs/protocol.md` ("Reconciling chapter slices" and the version-1 grouping text above it)
- Modify: `whisperbook-contracts/docs/payloads.md:54`
- Modify: `whisperbook-contracts/CHANGELOG.md`, `whisperbook-contracts/VERSION` (1.3.0)
- Test: a new conformance case in `whisperbook-contracts/conformance/` (the reconcile cases file the repo already uses), with the validator copied into the tree under test before it is trusted

**Interfaces:**
- Produces: the rule that, over version-1 sets, every `description` mention forms a candidate scoped to its own set with the descriptions of equal lowercased text in that set, and that names and descriptions are never one candidate (the version-2 rule, applied to version 1). `candidate_id` is a function of the reading-book digest, chapter id, the literal `"description"` and the lowercased text, so it can never equal a name's id.

- [ ] **Step 1:** Add a conformance case: one v1 mention set with name `Doctor` and descriptions `nurse` (twice) and `old woman`. Expected: three candidates, labels `["Doctor"]`, `["nurse"]`, `["old woman"]`, and `nurse` has two evidence entries.
- [ ] **Step 2:** Run the conformance suite. Expected: the new case fails against 1.2.0's text and fixtures.
- [ ] **Step 3:** Write the protocol and payload text, then bump `VERSION` and `CHANGELOG.md`.
- [ ] **Step 4:** Run the suite. Expected: all cases pass.
- [ ] **Step 5:** Commit: `docs[protocol]: description candidates over version-1 mention sets (1.3.0)`.

### Task 2: Cast emits whole-book description mentions under the ranker profiles and reconciles them

**Files:**
- Create: `whisperbook-cast/src/descriptions.rs` (lexicon, detection, key)
- Modify: `whisperbook-cast/src/rules.rs` (`mentions_indexed`: an extra `descriptions: bool` path in `Mode::Book`; `reconcile_sets`: `("description", false)` → `GroupKey::ChapterDescription(reading, chapter, key)`)
- Modify: `whisperbook-cast/src/lib.rs` (the `cast.mentions` handler passes `descriptions = ranker::is_profile(profile_id)`; the candidate validation near `lib.rs:1789` accepts description evidence in version 1 when every evidence entry is in the same set)
- Modify: `whisperbook-cast/src/gender.rs` only if `noun_gender` needs to read the new two-word keys (it already reads the last noun of a description)
- Test: `whisperbook-cast/src/descriptions.rs` unit tests; `whisperbook-cast/tests/pipeline.rs` for the profile gate

**Interfaces:**
- Produces: `pub(crate) fn find(block_text: &str, dialogue: &[Range]) -> Vec<(Range, String)>`, which returns each description's byte range and its key, and `pub(crate) fn key(phrase: &str) -> Option<String>`. Both are used by Task 3. A key is the head noun, lowercased, with at most one preceding adjective from `AGE_SIZE = [old, young, little, elder, younger, tall, fat, thin, stout]`. The mention's `range` covers exactly the key's words. Its `text` is that slice of the block, so that `lowercase(text) == key`.
- Produces: `ROLE_NOUNS`. It holds gender.rs's `FEMALE_NOUNS` and `MALE_NOUNS`, plus `nurse, doctor, stranger, servant, clerk, cook, child, officer, visitor, attendant, orderly, guard, jailer, porter, driver, keeper, physician, surgeon, professor, inspector, detective, traveller, traveler, croupier, undertaker, mariner, robber, thief, matron, beadle, waiter, landlord, landlady, constable, policeman, coachman, butler, maid, housemaid`. It never holds `other, one, voice, figure, person, creature, elder, younger`.

- [ ] **Step 1:** Write the failing unit tests in `descriptions.rs`:
  - `description_key_strips_determiner`: `key("A nurse") == key("the nurse") == Some("nurse")`, and `key("the old woman") == Some("old woman")`.
  - `drops_other_adjectives`: `key("the pretty nurse") == Some("nurse")`; for "the old, wrinkled nurse" the range covers "nurse" only.
  - `no_description_inside_dialogue`: `find` over `"Call the nurse," he said.`, with the quote as dialogue, is empty.
  - `no_description_for_anaphora`: `find` over `the other said; a voice called; the one who` is empty.
  - `double_spaces_from_pdf`: `"a  beefy  guy"` gives key `guy`. Amber's PDF text has double spaces.
- [ ] **Step 2:** Run `CARGO_HOME=…/.cargo-homes/cast cargo test --offline descriptions`. Expected: the tests fail (module empty).
- [ ] **Step 3:** Implement `find` and `key`. The match is `(?i)\b(the|a|an|this|that)\s+((?:[a-z][\w-]*,?\s+){0,2})(NOUN)\b` over the narration only, with `\s+` between words.
- [ ] **Step 4:** Write a failing pipeline test, `descriptions_only_under_ranker_profiles`. On the `tests/fixtures` book, add one narration line with "A nurse came in." Then:
  - under `rules-en-fr-v1`, the mention set and candidates are byte-identical to the stored expected outputs;
  - under `en-speaker-ranker-v1`, the mention set gains one `description` mention `nurse`, and reconcile gives a candidate with labels `["nurse"]` and gender `female` only if gender.rs's tally says so (assert the field, whatever it is, against a fixed expected file).
- [ ] **Step 5:** Wire the profile gate, the v1 grouping and the validation change. Run `cargo test --offline`. Expected: everything passes, the existing `gender`, `chapter_slices` and `pipeline` tests included.
- [ ] **Step 6:** Run `eval/phase3_parity.py --book pdnc-TheAgeOfInnocence --cast <debug build>` in whisperbook-speaker-model. Expected: scenes identical to `work/examples` (descriptions are not on the roster), and model answers identical to `runs/v3/pred-*.jsonl`.
- [ ] **Step 7:** Commit: `feat[en-speaker-ranker]: whole-book description candidates under the ranker profiles (1.9.0-dev)`.

### Task 3: The description speech-tag rule

**Files:**
- Modify: `whisperbook-cast/src/ranker/tags.rs` (new `pub(crate) fn description_tag(preceding: Option<&str>, following: Option<&str>) -> Option<String>`, which returns a key through `descriptions::key`; it uses the same 12-byte adjacency and `VERBS` as the pronoun tags)
- Modify: `whisperbook-cast/src/ranker.rs` (`tagged_answers`, `attribute`)
- Modify: `whisperbook-cast/Cargo.toml` (1.9.0), `whisperbook-cast/docs/journal.md` (a 1.9.0 entry with the Task 4 numbers)
- Test: unit tests in `tags.rs` and `ranker.rs`

**Interfaces:**
- Consumes: `descriptions::key` (Task 2), and the chapter's candidates whose evidence is a `description` mention of this chapter's set.
- Produces: a decision `{"speaker_kind":"candidate","candidate_id":<description candidate>,"confidence":null,"alternatives":[],"evidence":[{"block_id":…,"range":<tag range>}]}`.

Precedence, decided here:
1. The rules' answer wins.
2. Then "I said" (narrator).
3. Then the model at its threshold.
4. Then the description tag, when the chapter has a description candidate with that key.
5. Then `unknown`.

The existing one-speaker-per-quote rule spreads a description answer like any other.

- [ ] **Step 1:** Write the failing tests:
  - `description_tag_after`: following `, said the nurse.` → `Some("nurse")`.
  - `description_tag_before`: preceding `The old woman cried: ` → `Some("old woman")`.
  - `description_tag_adverb`: `, the nurse said softly` → `Some("nurse")`.
  - `description_tag_far`: a tag 20 bytes away → `None`.
  - `description_tag_never_overrides_a_sure_model`: the model names `Mrs. Bedwin` at 0.99 and the tag says `old lady`, so the decision is Mrs. Bedwin's candidate.
  - `description_tag_answers_open_line`: the model's best is 0.60 and the tag says `nurse`, so the decision is the `nurse` candidate.
  - `description_tag_without_candidate`: there is no `nurse` candidate in the chapter, so the decision is `unknown`.
- [ ] **Step 2:** Run `cargo test --offline tags ranker`. Expected: the new tests fail.
- [ ] **Step 3:** Implement the rule in the precedence above.
- [ ] **Step 4:** Run `cargo test --offline` and `cargo clippy --offline`. Expected: pass, no new warnings.
- [ ] **Step 5:** Commit: `feat[en-speaker-ranker]: "said the nurse" gives the line to the chapter's description candidate (1.9.0)`.

### Task 4: Measure, then the owner's gate

**Files:**
- Create: `whisperbook-speaker-model/eval/unnamed_check.py` (scores the decisions of a `WB_RANKER_DEBUG_DUMP` run against PDNC, as the 1.8.0 table was scored)
- Create: `whisperbook-speaker-model/eval/results/cast-1.9.0-unnamed.json` (counts only)
- Modify: `whisperbook-cast/docs/journal.md` (the 1.9.0 entry)

**Interfaces:**
- Consumes: the 1.9.0 debug build, and `eval/phase3_parity.py` for each book's chain.

- [ ] **Step 1:** For the six PDNC books of the 1.8.0 table (*Pride and Prejudice*, *Hard Times*, *Oliver Twist*, *The Age of Innocence*, *The Sign of the Four*, *The Gambler*), plus *The Invisible Man* and *The Man Who Was Thursday*, run `eval/phase3_parity.py --book pdnc-<Book> --cast <1.9.0 debug build>`.
- [ ] **Step 2:** Run `eval/unnamed_check.py` over the dumps. It reports, per book:
  - right / wrong / open, before (1.8.0) and after;
  - the description answers split as right, wrong by PDNC aliases, or *named speaker given to a description* (the split-voice count);
  - candidates per chapter, before and after.
- [ ] **Step 3:** Read every description answer that PDNC's aliases call wrong, and record how many are alias gaps and how many are real errors.
- [ ] **Step 4:** Replay the owner's Amber chapters 2–6 on the Mac from the phone's inputs (read-only `run-as cat` of the objects, as on 2026-11-29). Report the same counts, without the PDNC columns.
- [ ] **Step 5:** Write the journal entry and give the owner the gate. **Pass:** real-error precision of description answers ≥ 0.95, and no book loses right lines. **The owner decides:** whether the split-voice count is acceptable, and whether Part B starts.
- [ ] **Step 6:** Commit the eval script, the results and the journal entry in their repositories.

### Task 5: Ship to the app (after the owner's yes at the gate)

**Files:**
- Modify: `whisperbook-android` jniLibs (Cast 1.9.0, `--features htp,gpu`), `app/build.gradle*` version

- [ ] **Step 1:** Build the Android library, then check that `strings libwhisperbook_cast.so | grep -c libQnnHtp` is > 0 and that `strings` shows `wb_cast_` 1.9.0 symbols.
- [ ] **Step 2:** Run the app's Cast instrumentation classes on a throwaway emulator with the new library.
- [ ] **Step 3:** Bump the app version and commit.
- [ ] **Step 4:** Ask the owner before installing on the phone and before re-importing Amber.

---

## Part B: v4 with descriptions on the roster (own plan, after the gate)

Part B gets its own task-by-task plan once Part A's numbers are in. These decisions are fixed now:

- **Roster.** `prep/build_examples.py` adds the chapter's description keys after the names, at most 8 by count, within `MAX_ROSTER` = 40. The keys come from a Python port of `descriptions::find`/`key`. A parity test compares it with the Rust on the PDNC chains, through `phase3_parity.py`'s scene comparison.
- **Gold.** A description key on the roster is the speaker's when it equals the lowercased, article-stripped form of one of the speaker's PDNC aliases. A named person with a description alias is right under either label.
- **Training.** Same recipe and config as v3. One commit per trained version on branch `phase-1`, each with `eval/results/phase1-v4.json` and a `docs/journal.md` entry.
- **Bar.**
  - The phase-1 bar is unchanged: ≥ 0.95 precision on the held-out novels, coverage not below v3's decided judge (*Pride and Prejudice* 0.317, Dickens 0.306), and > 30 right on the 97 cast-eval spans.
  - Plus: on held-out *Oliver Twist* (250 unnamed-speaker lines), some right, at ≥ 0.95 precision on those lines.
  - Plus: in Amber chapter 1, the nurse's lines named, checked on the replay.
- **Profile.** v4 ships as a new profile (`en-speaker-ranker-v2`, `-htp`, `-gpu`) with its own thresholds and pins. v1 profiles keep v3. Then come compression (ONNX fp32, HTP W8A16, GPU fp16) and a new model pack for the app, both downloads the owner approves.
- **Risk.** About 600 training lines from five books is thin. If v4 fails the bar, the journal records it and Part A stays as shipped.
