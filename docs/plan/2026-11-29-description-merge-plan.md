# Description → name suggestions ("the doctor" is Mr. Losberne) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A description candidate that is really a named character ("the doctor" in Oliver Twist chapter 23 is Mr. Losberne) gets that character's voice. Cast merges it on its own only when the text is unambiguous; otherwise it suggests the name, and the owner confirms in cast review.

**Architecture:**
- **Cast 1.10.0, title rule.** A line tagged "said the doctor" goes straight to a name candidate of the chapter whose label is that noun used as a title ("Doctor Losberne").
- **Cast 1.10.0, suggestion carrier.** On every other line the tag gives to a description candidate, Cast records the model's best roster name as the decision's one `alternative`, with the model's probability as its `confidence`. The attribution wire already has this field, so no contract change is needed.
- **The host decides.** It reads those alternatives, applies the measured vote rule per description candidate, and offers "same person as Mr. Losberne?" in cast review. On a yes, both candidates are bound to one logical character.

- **The host is the Android app, on window books** (every book the app makes; character identity is refused on window books, conductor-api.md:406-410).
  - The conductor already accepts a confirm as `accept_cast` re-binding the description candidate to the existing character's `logical_character_id`. Bindings are keyed by candidate only, last write wins, and many-to-one is allowed (whisperbook-conductor `authority_windows.rs:172-244`).
  - Fragments adopted afterwards map the candidate to that character and its voice (`authority_windows.rs:795-806`).
  - So the conductor needs a proving test, not a change.

**Tech Stack:** Rust (whisperbook-cast), Python 3 standard library (rune-whisperbook `integration/unnamed-speakers/`), Kotlin/Compose (whisperbook-android), Rust tests only (whisperbook-conductor).

**Spec:** The owner's decision of 2026-11-29 ("Yes, suggest-and-confirm"). It rests on the link-signal measurements in `.superpowers/sdd/2026-11-29-v4-descriptions-plan/merge-signals.md`, taken on Cast 1.9.0 r19 runs of 8 PDNC books:
- 906 of 1,267 labelled description-answer lines are split voice: the speaker has a name candidate in the same chapter.
- **Title rule:** 26 of 26 right, one candidate.
- **v3 vote:** p ≥ 0.5, at least 3 votes, a share of at least 0.75. 227 right and 51 wrong (0.817), over 278 lines.
- **Apposition and nearest-name rules:** unusable (no hits, and 0.09).
- No v6 ranker is trained (v5 failed: `whisperbook-speaker-model` f955b28).

## Global Constraints

- **Cast worktree.** `<workspace>/wb-worktrees/cast-descriptions`, new branch `feature/description-suggestions` cut from `feature/whole-book-descriptions` (942e59f). The version goes 1.9.0 → 1.10.0. `CARGO_HOME=<workspace>/wb-worktrees/.cargo-homes/cast`, `--offline`.
- **Main checkouts are never written.** Nothing is merged or pushed to a shared branch without the owner's word. No phone install, no adb, no downloads.
- **No contract change for Cast.** Cast uses the existing `decisions[].alternatives[{candidate_id, confidence}]` field (contracts `docs/payloads.md:56`). Its `confidence` is the model's softmax probability of that roster name. Contracts `docs/model-profiles.md:74` allows it, since that is the adapter's own confidence evidence.
- **What Cast changes, and only under the speaker-ranker profiles:**
  - **The alternative.** A line the description tag gives to a description candidate carries exactly one alternative: the candidate `candidate_for` maps the model's best roster name to (`best_name`, the first of equal maxima, never the "none" column), with that name's probability. When the name maps to no candidate, `alternatives` stays `[]`.
  - **The title rule.** A line whose description tag names key K (its last word H) goes to the name candidate of the chapter (`scoped`) with a label of two or more words whose first word, lowercased, equals H ("Doctor Losberne" for "doctor"). This holds only when exactly one such candidate exists. Its evidence is the tag's description range; `confidence` is null and `alternatives` is `[]`. With two or more matches, the line keeps the description candidate and the alternative.
  - **Everything else is unchanged.** Every other decision, the candidates and the mentions stay byte-identical to Cast 1.9.0 (942e59f) on all three v1 paths (CPU, HTP, GPU). Rows are softmax probabilities on all three (ranker.rs:262, gpu.rs:467, npu.rs:521).
- **The vote rule, as measured (merge-signals.md).** These exact values come from the measurement; a host implements them as written:
  - A description candidate D of chapter C gets suggestion N when, over the attribution decisions of C whose `candidate_id` is D, the alternatives with `confidence ≥ 0.5` name N at least 3 times.
  - Those votes must also make up at least 0.75 of D's decisions.
  - Otherwise D gets no suggestion.
- **Android worktree.** New `<workspace>/wb-worktrees/android-description-merge`, branch `feature/description-merge` cut from `develop` (1958f7a, 1.8.11 / versionCode 125).
  - Every app commit bumps the version: 1.8.12 / 126 first, then +1 patch / +1 code per commit.
  - Unit tests run under `app/src/test`, and acceptance tests on the Mac's emulator only.
  - Cast 1.10.0 is not built into the app here. Shipping it (with Part A's 1.9.0) needs the owner's word, so the app tasks use hand-made attribution fixtures.
- **Conductor worktree.** New `<workspace>/wb-worktrees/conductor-description-merge`, branch `test/description-rebind` cut from `develop` (2456f4e). It gets tests only; any needed code change stops the plan for the owner.
- **The confirm, on a window book.** `accept_cast` with one binding `{candidate_id: D, logical_character_id: N's id}` over the same `cast_candidates` as D's current binding. No `confirmed_merge` (it is refused on unswitched books).
  - "Not the same" is stored by the app only, keyed by (book, `cast_candidates` sha256, D), and is never asked again.
  - A character that no candidate is bound to any more is not listed in "People in this story".
- **Gate (Task 2).** On the 8 PDNC books and Amber, against PDNC labels:
  - Title-rule lines must be ≥ 0.95 right, or the title rule is removed and the plan continues with the suggestion alone.
  - The vote's suggestion precision is reported. It is a suggestion, so it has no bar, but it must not fall below 0.75 without a ledger ruling.
  - Every book's right lines on name candidates stay exactly as in 1.9.0.
- **Measurement scripts** live in rune-whisperbook `integration/unnamed-speakers/` (standard library, `python3 -I`). They are uncommitted, as the Part A scripts are; committing them needs the owner's word. Run outputs go to whisperbook-speaker-model's git-ignored `work/phase3/unnamed/<book>-new20/`, and the frozen binary to `<workspace>/wb-worktrees/.frozen-bins/r20/new-1.10.0/`.
- **Commits** end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Each Cast commit gets a `docs/journal.md` entry; the 1.10.0 bump lands in Task 1's commit.
- **Pushes.** After each commit, plain-push its branch to `backup` if the repo has one, else to `origin` only when `gh repo view --json visibility` says PRIVATE. Otherwise keep the commit local and say so in the report.

## Review Focus

1. **A chapter with two titled names of one noun** ("Doctor Losberne", "Doctor Grimwig"): no title merge, and the description voice stays. Owned by Task 1.
2. **A best name that maps to a description candidate or to no candidate:** no alternative. Owned by Task 1.
3. **A model answer at or above the threshold:** never touched. The tag only acts on open lines, so the title rule must not steal a sure model answer (`description_tag_never_overrides_a_sure_model` must keep passing). Owned by Task 1.
4. **Byte-identity off the description path:** the v1 outputs for a book with no description candidates (Pride and Prejudice) are byte-identical to 1.9.0. Owned by Task 2.
5. **Lines already adopted before the confirm** keep D's voice until their window is planned again. The app must say so in one line under the confirm, and must not claim the whole book changed. Owned by Task 5.
6. **The reverse lookup at `authority_windows.rs:1085-1090`** (logical id → the first candidate bound to it) is ambiguous after a confirm. Task 3 records what it returns, and the plan proceeds only if nothing a listener hears depends on it.

---

### Task 1: Cast 1.10.0 — the model's name as an alternative, and the title rule

**Files:**
- Modify: `src/ranker.rs`:
  - `best_name` (around :222) loses `#[cfg(debug_assertions)]`;
  - `described_decision` (:439) takes the alternative;
  - the `Answer::Description` arm in `attribute` (around :1060);
  - a new `fn titled_name(key: &str, scoped: &Candidates) -> Option<String>`;
  - the module doc (:18-19);
  - the observation at :1107.
- Modify: `Cargo.toml` (version 1.10.0), `Cargo.lock`, `docs/journal.md`.
- Test: `src/ranker.rs` `mod description_tests`.

**Interfaces:**
- Produces: `fn described_decision(span_id: &str, d: &Described, alternative: Option<(String, f64)>) -> Value`. With `Some((id, p))`, `alternatives` is `[{"candidate_id": id, "confidence": p}]`, else `[]`.
- Produces: `fn titled_name(key: &str, scoped: &Candidates) -> Option<String>`. It returns the unique candidate of `scoped` with a label of ≥ 2 words whose first word, lowercased, equals the key's last word after `descriptions::normal`; otherwise `None`.
- Produces the observation `ranker_titled_description_answers`: "{n} line(s) tagged with a description went to the chapter's name titled with it (\"said the doctor\" → \"Doctor Losberne\")." It is emitted only when n > 0. `ranker_description_answers` then counts only the lines that stayed with the description candidate.

- [ ] **Step 1: Write the failing tests** in `mod description_tests`. Extend `decide` so that its `Answer::Description` arm builds the alternative and applies the title rule exactly as `attribute` will; give it a `roster: &[&str]` parameter.
  - `description_line_carries_the_models_name`: `chapter(" said the nurse.", &[("nurse", true)])`, roster `["Mrs. Bedwin"]`, p = 0.75. It expects `alternatives == [{"candidate_id":"c-bedwin","confidence":0.75}]`, `candidate_id == "c-nurse"`, `confidence == null`.
  - `description_line_without_a_mapped_name_has_no_alternative`: roster `["Nobody"]` (no candidate holds it). It expects `alternatives == []`.
  - `title_rule_gives_the_line_to_doctor_losberne`: the chapter's name candidates are `Doctor Losberne` (id `c-losberne`) and `Mrs. Bedwin`, with `" said the doctor."` and `("doctor", true)`, p = 0.75. It expects `candidate_id == "c-losberne"`, evidence = the range of "doctor" in the tag, `alternatives == []`.
  - `title_rule_needs_one_titled_name`: `Doctor Losberne` and `Doctor Grimwig` both in scope. It expects `candidate_id == "c-doctor"` with the alternative.
  - `title_rule_ignores_one_word_labels`: a candidate labelled `Doctor` alone does not take the line.
  - Update `description_tag_answers_open_line` to its new `alternatives` value (`c-bedwin`, 0.6 as `f64::from(0.6f32)`). `description_tag_never_overrides_a_sure_model` stays unchanged and must pass.

- [ ] **Step 2: Run them to see them fail.**
  ```
  CARGO_HOME=<workspace>/wb-worktrees/.cargo-homes/cast cargo test --offline description_tests
  ```
  Expected: the new tests FAIL (alternatives `[]`, title rule absent).

- [ ] **Step 3: Implement** the Interfaces above. In `attribute`'s `Answer::Description(d)` arm:
  1. Take `rows_of[span_id]`, then `best_name`, then `candidate_for(&roster[k], scoped, all)`, as the alternative.
  2. Apply `titled_name(key of described[d], scoped)` first. The key is the description candidate's label, which `chapter_descriptions` already holds: carry it in `Described`.
  3. Count each path for its observation.

  Update the module doc's 1.9.0 bullet with a 1.10.0 bullet for both behaviours.

- [ ] **Step 4: Run every check.**
  ```
  CARGO_HOME=<workspace>/wb-worktrees/.cargo-homes/cast cargo test --offline
  CARGO_HOME=<workspace>/wb-worktrees/.cargo-homes/cast cargo clippy --offline --all-targets -- -D warnings
  cargo fmt --check
  ```
  Expected: all pass, with 0 warnings.

- [ ] **Step 5: Bump and commit.** Set `Cargo.toml` to 1.10.0 (and `Cargo.lock` by `cargo build --offline`). The journal entry "1.10.0: the model's name beside a description answer; the title rule" covers what changed and the measured basis from merge-signals.md; its numbers come in Task 2. Commit `feat[en-speaker-ranker]: a description answer carries the model's name; "said the doctor" goes to Doctor Losberne (1.10.0)`, then push per Global Constraints.

### Task 2: Measure 1.10.0 on PDNC and Amber

**Files:**
- Modify (uncommitted, rune-whisperbook): `integration/unnamed-speakers/unnamed_check.py`. Add a `suggest` subcommand that applies the vote rule of Global Constraints to a run's decisions and scores it, and make `score` count title-rule lines.
- Create (uncommitted): `integration/unnamed-speakers/cast-1.10.0-suggestions.json` (counts only).
- Modify (cast): `docs/journal.md` with the 1.10.0 numbers.

**Interfaces:**
- Consumes: Task 1's binary.
- Produces, in `cast-1.10.0-suggestions.json`, per book and in total:
  - title-rule lines right / wrong;
  - description candidates with a suggestion, and their labelled lines: suggestion right / wrong (right = the PDNC speaker is a label of N, by `eval/phase1_check.py`'s judge with bare surnames);
  - split-voice lines a confirmed suggestion would fix;
  - unnamed-speaker lines a wrong confirmation would break;
  - `right lines lost` on name candidates (must be 0);
  - Amber: description candidates with and without a suggestion, by key.

- [ ] **Step 1: Build and freeze.** Build the debug binary at Task 1's head and copy it to `<workspace>/wb-worktrees/.frozen-bins/r20/new-1.10.0/whisperbook-cast` (a new folder; never overwrite r18 or r19).
- [ ] **Step 2: Run the new variant.** Use `unnamed_check.py run --variant new20` on the 8 PDNC books and `amber-run --variant new20`, exactly as `.superpowers/sdd/2026-11-29-unnamed-speakers-plan/task-4-report.md` describes. Run them in the background, several at a time.
- [ ] **Step 3: Write a failing self-test first.** `python3 -I unnamed_check.py suggest --selftest` must fail until the rule is written. It checks one hand-made chapter:
  - 4 lines of D whose alternatives (p 0.6) name N → N;
  - 2 votes → none;
  - 3 votes of 5 lines → none (0.6 < 0.75);
  - votes at p 0.49 → none.
- [ ] **Step 4: Implement `suggest`, and score.** Write `cast-1.10.0-suggestions.json`.
  - Check the gate in Global Constraints: title-rule lines ≥ 0.95, and right lines lost = 0.
  - Check byte-identity: Pride and Prejudice decisions equal r19's.
  - Check that across the 8 books the decisions differ from r19's only in `alternatives` and in the title-rule lines.
- [ ] **Step 5: Record the results.** Write the journal numbers and commit `docs[en-speaker-ranker]: 1.10.0 measured: title rule and suggestions on PDNC and Amber`. If the title rule fails its gate, the commit message says so and Task 1's title rule is reverted in a separate commit `revert[en-speaker-ranker]: the title rule fails its gate` (the alternative stays).

### Task 3: Conductor — prove the re-bind on a window book (tests only)

**Files:**
- Test: `tests/description_rebind.rs` (new), using the existing window-book helpers of `tests/authority.rs`.

**Interfaces:**
- Consumes: the conductor commands `accept_cast`, `adopt_script_fragment` and `set_voice`, unchanged.
- Produces: a ledger note in this plan's workspace saying which branch (A or B) the app tasks take.

- [ ] **Step 1: Write `description_candidate_rebinds_to_named_character`.** It sets up a window book with candidates N ("Mr. Losberne", bound to `character-N`, voice `v-n`) and D ("doctor", bound to `character-D`, voice `v-d`). It adopts fragment 1, with one D line, then sends `accept_cast` with `{candidate_id: D, logical_character_id: character-N}`, then adopts fragment 2, with one D line. It asserts:
  - fragment 2's utterance has `logical_character_id == "character-N"` and voice `v-n`;
  - fragment 1's utterance still has `character-D` and `v-d`;
  - the snapshot's `bindings` hold D → `character-N` and N → `character-N`;
  - `character-D` still exists with no candidate bound to it.
- [ ] **Step 2: Write `rebind_reverse_lookup_is_recorded`.** It exports or projects fragment 2 and asserts which `candidate_id` the item carries. This is the current behaviour, recorded rather than judged.
- [ ] **Step 3: Run the tests.**
  ```
  cargo test --offline --test description_rebind
  ```
  - **Branch A:** both pass as written. Commit `test: a description candidate re-bound to a named character takes its voice in later fragments`, and the app tasks proceed.
  - **Branch B:** Step 1's first assertion fails. Commit nothing, write the failing output to the ledger, and stop the plan for the owner (a conductor change).
- [ ] **Step 4: Run every check** with `cargo test --offline` and `cargo clippy --offline --all-targets -- -D warnings`. All must pass.

### Task 4: App — the suggestion rule (pure Kotlin, unit-tested)

**Files:**
- Create: `app/src/main/java/com/whisperbook/modular/DescriptionSuggestions.kt`.
- Test: `app/src/test/java/com/whisperbook/modular/DescriptionSuggestionsTest.kt`.
- Modify: `app/build.gradle.kts` (version 1.8.12 / 126).

**Interfaces:**
- Produces:
  ```kotlin
  data class Decision(val candidateId: String?, val alternatives: List<Pair<String, Double?>>)
  data class Suggestion(val description: String, val named: String, val votes: Int, val lines: Int)
  fun suggestions(decisions: List<Decision>, descriptionIds: Set<String>, namedIds: Set<String>): List<Suggestion>
  ```
  It applies the vote rule of Global Constraints exactly: an alternative counts as a vote only with confidence ≥ 0.5 and a `candidateId` in `namedIds`. A suggestion needs at least 3 votes for one candidate, and votes / lines ≥ 0.75, where lines = decisions whose `candidateId` is D. The output is ordered by `lines` descending, then by `description`.
- Produces: `fun descriptionIds(candidates: JSONObject, mentionSets: Map<String, JSONObject>): Set<String>`. These are the candidates whose evidence is all `description` mentions (contracts protocol.md:203-214).

- [ ] **Step 1: Write the failing tests**, with the same cases as Task 2's self-test:
  - 4 of 4 lines at 0.6 → one suggestion (votes 4, lines 4);
  - 2 votes → none;
  - 3 of 5 → none;
  - 4 votes at 0.49 → none;
  - votes for a description id → none;
  - two description candidates → ordered by lines.
- [ ] **Step 2: Run them to see them fail:** `./gradlew :app:testDebugUnitTest --tests '*DescriptionSuggestionsTest*'`.
- [ ] **Step 3: Implement** the Interfaces.
- [ ] **Step 4: Run them to see them pass,** then run `./gradlew :app:testDebugUnitTest` (all).
- [ ] **Step 5: Commit** `feat: suggest which named character a description candidate is (1.8.12)`.

### Task 5: App — "Same person as Mr. Losberne?" in People in this story

**Files:**
- Modify: `ui/CastScreen.kt:99-154` (the row), `ReaderHost.kt` (wiring near :977), `MainActivity.kt` (new `confirmSamePerson`, next to `useProposedName` :638-655), `NativeComposition.kt` (new `rebindCandidate`, next to `acceptCharacterProposals` :636-767), `ReaderLibrary.kt` (reads the chapter attributions through each script's `attribution` ref and calls Task 4's `suggestions`), and `res/values/strings.xml`.
- Test: `app/src/test/.../CastRoutingTest.kt` (or a new `SamePersonTest.kt`), and `app/src/androidTest/.../CharacterSummariesAcceptanceTest.kt`.

**Interfaces:**
- Consumes: Task 4's `suggestions`, and Task 3's branch A (the re-bind).
- Produces:
  - `NativeComposition.rebindCandidate(bookId, castCandidates: ArtifactRef, candidateId: String, logicalCharacterId: String)`, which sends one `accept_cast` with that single binding and no `confirmed_merge`;
  - `MainActivity.confirmSamePerson(description, named)`;
  - `MainActivity.declineSamePerson(description)`, which persists the dismissal under the key in Global Constraints.
- Copy (strings.xml, exact):
  - `same_person_question`: "Same person as %1$s?"
  - `same_person_yes`: "Same person"
  - `same_person_no`: "Not the same"
  - `same_person_later_lines`: "Lines already prepared keep their voice until they are prepared again."

- [ ] **Step 1: Write the failing unit test** `confirm_rebinds_only_the_description_candidate`. With a fake conductor, `confirmSamePerson` sends exactly one `accept_cast`: one binding, D → N's logical id, the same `cast_candidates` ref, and no `confirmed_merge`.
- [ ] **Step 2: Write the failing unit test** `declined_suggestion_is_never_shown_again`. After `declineSamePerson`, `suggestions` filtered by the app yields none for D, across a reload of the library.
- [ ] **Step 3: Write the failing unit test** `unbound_character_is_not_listed`. After a re-bind, `character-D` (no candidate bound) is absent from the People list.
- [ ] **Step 4: Implement.** A description character with a suggestion shows the question, the two buttons and the later-lines line under its row. Nothing else on the screen changes.
- [ ] **Step 5: Run checks.** Run `./gradlew :app:testDebugUnitTest :app:lintDebug`. Then, on the Mac's emulator only (pinned serial, never the phone), run `CharacterSummariesAcceptanceTest` with a new case that confirms a fixture suggestion and sees one row "Mr. Losberne" with the doctor's lines. Take a screenshot and inspect it.
- [ ] **Step 6: Bump to 1.8.13 / 127 and commit** `feat: People in this story asks whether a described person is a named one (1.8.13)`. Push per Global Constraints.

### Not in this plan (each needs the owner's word)

- Building Cast 1.10.0 (with Part A's 1.9.0) into the app, installing it on the phone, and the Amber check on the phone.
- Merges of any branch into `develop` or `main`, and committing the measurement scripts or this plan to rune-whisperbook.
- Identity on window books, or `merge_characters` on unswitched books (contracts changes).
