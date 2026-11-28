# One take per passage: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every book is spoken in passages, which are one speaker's consecutive sentences in one paragraph, said in one take. Supertonic's silence is trimmed. The app bundles the newest Cast, Conductor and Voice.

**Architecture:**
- The Conductor's two planners (`conductor.plan` and `conductor.plan_window`) group sorted span rows with one shared rule (`src/passages.rs`), and emit one utterance per group.
- Voice trims Supertonic PCM, and times a multi-sentence take with one estimated interval per sentence.
- The Android app moves its Voice pin, computes the plan key with semantics v2, and bundles the new libraries. Books made before are deleted at install.

**Tech Stack:** Rust (Conductor, Voice, Cast), Kotlin/Gradle (Android), Python 3 with the `bench/voice-engines` venv for the Mac listening check.

**Spec:** [2026-11-28-merged-passages-design.md](2026-11-28-merged-passages-design.md). Paths below are relative to `/Users/chakib/Documents/code/ai/` unless they start with a repository's own tree.

## Global Constraints

- Work only in worktrees under `wb-worktrees/`; main checkouts are never written.
- Rust builds are offline: `CARGO_HOME=wb-worktrees/.cargo-homes/<module> cargo <cmd> --offline`, with `CARGO_TARGET_DIR=wb-worktrees/.targets/<worktree>` (outside every checkout).
- After each commit, push the branch to `origin` (all four repositories report PRIVATE).
- Every Android commit bumps `versionCode` and `versionName`.
- Nothing is merged without the owner's word.
- Never run Gradle `connected*` tasks. Every `adb` call goes through a wrapper pinned to one serial.
- No download without asking. Installing on the phone and deploying to the server each wait for the owner's go-ahead.
- Values from the spec:
  - passage cap: `400` bytes; `pause_after_ms`: `250` at a passage's end;
  - plan key semantics: `"whisperbook.conductor.plan_window.v2"`;
  - trim: `40` ms margins, threshold `1 %` of the take's peak;
  - passage timing: `method: "sentence-share-estimate"`, `confidence: 0.0`, `granularity: "sentence"`.
- Releases: Conductor `1.5.0`, Voice `1.3.0`, Android `1.8.8` (code 122) for the first commit, then one step per commit. Cast `1.8.0` as already pushed on `fix/speech-tags`.
- Out of scope:
  - Voice `release/1.1`'s 1.1.2–1.1.5 changes; they are not on the line the app bundles;
  - the Document cross-paragraph join;
  - a sentence highlight inside a passage.

## Review Focus

1. **Multi-byte text at the cap:** curly quotes and accents count as bytes, and a passage still ends only at a span boundary. Test: Task 1, `the_cap_counts_bytes_not_characters`.
2. **Windows at passage edges:** a window never splits a passage, and cursor ordinals count passages, not spans. Test: Task 2, `windows_of_every_size_join_to_the_passage_plan`.
3. **Soft takes and soft word endings:** the trim follows the take's own peak, so a quiet voice or a soft final consonant above 1 % is kept. Tests: Task 3, `a_quiet_take_is_trimmed_by_its_own_peak` and `a_soft_ending_above_one_percent_of_the_peak_is_kept`.
4. **Passage timing on quotes and abbreviations:** "Dr." is no sentence end, and closing quotes stay with their sentence. Test: Task 4, `passage_timing_cuts_where_cast_cuts`.
5. **Punctuation-only pieces:** one with the same speaker as its sentence joins it, and then has letters to read. One between two different speakers stays alone, and the app leaves it out as today. Test: Task 2, `a_punctuation_only_piece_joins_its_speakers_sentence`.

---

### Task 1: Conductor, the passage rule

**Files:**
- Create: `wb-worktrees/conductor-passages/src/passages.rs` (rule and unit tests)
- Modify: `wb-worktrees/conductor-passages/src/lib.rs` (`mod passages;`)

**Interfaces:**
- Consumes: `crate::planner::TextRange { start: usize, end: usize }`, `crate::artifact::key(&Value) -> Result<String>`.
- Produces:
  ```rust
  pub(crate) const MAX_PASSAGE_BYTES: usize = 400;
  pub(crate) struct Row<'a> {
      pub position: usize,          // the block's index in the chapter
      pub range: &'a TextRange,
      pub kind: &'a str,            // speaker_kind
      pub candidate: Option<&'a str>,
      pub voice: &'a str,
      pub language: Option<&'a str>, // Script v2 only
  }
  /// `rows` sorted by (position, range.start). Consecutive index ranges covering every row once.
  pub(crate) fn passages(rows: &[Row<'_>]) -> Vec<std::ops::Range<usize>>;
  /// "u-" + the first 24 characters of the key. One span: key({chapter, span, block, range}),
  /// exactly today's id. Several: key({chapter, spans: [ids in order], block, range}).
  pub(crate) fn passage_id(chapter: &str, block: &str, spans: &[&str], range: &TextRange) -> Result<String>;
  ```
- Rule: row `j` joins the group holding `j-1` when all of these hold:
  - same `position`, `kind`, `candidate`, `voice` and `language`;
  - `rows[j-1].range.end == rows[j].range.start`;
  - `rows[j].range.end - group_start <= MAX_PASSAGE_BYTES`.

- [ ] **Step 1: Create the worktree.** `git -C whisperbook-conductor worktree add ../wb-worktrees/conductor-passages -b feature/passages main`. Then `cargo test --offline` passes; note the count.
- [ ] **Step 2: Write the failing tests** in `src/passages.rs` `mod tests`, with a `row(position, start, end, kind, candidate, voice, language)` helper:
  - `one_speakers_consecutive_spans_in_a_block_make_one_passage`: three narrator rows `0..10, 10..20, 20..30` → `vec![0..3]`.
  - `a_change_of_block_kind_candidate_voice_or_language_ends_the_passage`: for each field changed on row 1 of two contiguous rows → `vec![0..1, 1..2]`.
  - `the_passage_stops_before_400_bytes`: rows of 150, 150, 150 bytes → `vec![0..2, 2..3]`; rows of 200, 200 → `vec![0..2]`.
  - `a_span_longer_than_the_cap_stays_alone`: rows of 10, 625, 10 bytes, same speaker → `vec![0..1, 1..2, 2..3]`.
  - `rows_with_text_between_them_never_merge`: `0..10` then `12..20` → `vec![0..1, 1..2]`.
  - `the_cap_counts_bytes_not_characters`: two contiguous rows over `"é".repeat(105)` each (210 bytes, 105 characters: 420 bytes, 210 characters together) → two groups.
  - `one_span_keeps_todays_id_and_several_get_their_own`:
    - `passage_id(ch, "b", &["s1"], &r)` equals `format!("u-{}", &key(&json!({"chapter":ch,"span":"s1","block":"b","range":r}))?[..24])`;
    - `&["s1","s2"]` gives a different id, and so does `&["s2","s1"]`.
- [ ] **Step 3: Run them.** `cargo test --offline passages::` → FAIL (`passages` not defined).
- [ ] **Step 4: Implement** `passages` and `passage_id` in `src/passages.rs`, and add `mod passages;` to `src/lib.rs`.
- [ ] **Step 5: Run them.** `cargo test --offline passages::` → 7 passed.
- [ ] **Step 6: Commit and push.** `git add src/passages.rs src/lib.rs && git commit -m "feat: the passage rule, one speaker's contiguous spans in a block up to 400 bytes"`, then `git push -u origin feature/passages`.

### Task 2: Conductor, both planners plan passages; release 1.5.0

**Files:**
- Modify: `src/planner.rs` (`plan_with`, about lines 200–275: collect rows, sort, check overlaps, then group)
- Modify: `src/window_plan.rs` (line 72 semantics; `Span`/`Utterance` about lines 157–200; ordering and selection about lines 445–500)
- Create: `tests/passages.rs`
- Modify: `Cargo.toml`, `Cargo.lock`, `README.md` (line 3 and the release table), `docs/journal.md`

**Interfaces:**
- Consumes: Task 1's `Row`, `passages`, `passage_id`, `MAX_PASSAGE_BYTES`.
- Produces: Script utterances where one utterance is one passage:
  - `range = {first.start, last.end}`;
  - `text` = that slice of the block;
  - `pause_after_ms` = the last row's pause (250 at a span's end, 0 at a language cut inside a span);
  - `speaker_kind`, `candidate_id`, `voice_id`, `language` taken from the group.
  - `PlanWindowPayload::plan_key()` now uses `"whisperbook.conductor.plan_window.v2"`.

- [ ] **Step 1: Write the failing tests** in `tests/passages.rs`. Build the fixture like `tests/window_plan.rs` `Fixture::new`, but with explicit speakers. One block, spans in order:
  - `"He waited. "` narration/narrator;
  - `"It rained. "` narration/narrator;
  - `"“Go,” "` dialogue/candidate `alice`;
  - `"she said. "` narration/narrator;
  - `"“Now. "` dialogue/candidate `alice`;
  - `"Please.”"` dialogue/candidate `alice`.

  The tests:
  - `conductor_plan_says_one_speakers_sentences_as_one_utterance`:
    - `planner::plan` texts are `["He waited. It rained. ", "“Go,” ", "she said. ", "“Now. Please.”"]`, every `pause_after_ms` 250;
    - utterance 0's id is `passage_id("chapter", "b", &["span-0", "span-1"], &TextRange { start: 0, end: 22 })`;
    - utterance 1's id is today's one-span id.
  - `windows_of_every_size_join_to_the_passage_plan`: for `max_utterances` in 1..=4, the windows from ordinal 0 by cursor concatenate to the plan's utterances. `total_utterances` is 4.
  - `a_language_change_inside_a_span_ends_the_passage`: reuse `tests/window_plan.rs` `language_fixture()`'s construction, with a span X cut en→fr and a following fr span Y of the same speaker.
    - The utterances are X-en (`pause_after_ms` 0), then X-fr+Y as one (250).
    - Windows equal the plan.
  - `a_punctuation_only_piece_joins_its_speakers_sentence`: in the spans `"“Are you an M. D. "` and `"?”"` (both candidate alice), then `" I asked."` (narrator), the first two make one utterance, `"“Are you an M. D. ?”"`.
  - `the_plan_key_names_plan_window_v2`: `payload.plan_key()?` equals `key(&json!({"semantics":"whisperbook.conductor.plan_window.v2","inputs":payload.inputs()}))?`.
- [ ] **Step 2: Run them.** `cargo test --offline --test passages` → FAIL (one utterance per span).
- [ ] **Step 3: Implement in `src/planner.rs`.** Build the rows into `ordered`, keeping `span_id`, `text` and `pause`. Sort and check overlaps as today, then emit one utterance per `passages(..)` group.
- [ ] **Step 4: Implement in `src/window_plan.rs`.**
  - After the sort and overlap check, group `ordered`. A `Passage { rows: Range<usize> }` replaces `Span::utterance`.
  - `total` is the number of passages, and `skip`/`take` select passages.
  - Set the semantics string on line 72 to v2.
- [ ] **Step 5: Run them.** `cargo test --offline --test passages` → 5 passed.
- [ ] **Step 6: Run the whole suite.** `cargo test --offline`. For each failure:
  - if its fixture has two contiguous spans of one speaker in one block, update the expected utterances to the merged one, and name the test in the commit body;
  - any other failure stops the task for debugging.
- [ ] **Step 7: Lint.** `cargo fmt --check && cargo clippy --offline --all-targets -- -D warnings` → clean.
- [ ] **Step 8: Release 1.5.0.**
  - `Cargo.toml` version, and `cargo build --offline` for `Cargo.lock`.
  - `README.md` line 3 and a table row: `| 1.5.0 | One speaker's consecutive sentences in a paragraph are planned as one utterance, up to 400 bytes; plan key semantics v2 | |`.
  - A `docs/journal.md` section with the spec's Amber table.
- [ ] **Step 9: Commit and push.** `git commit -am "feat: release 1.5.0, plan one speaker's sentences as one passage"` (plus the new test file), then `git push`.

### Task 3: Voice, trim Supertonic's silence

**Files:**
- Modify: `wb-worktrees/voice-passages/src/supertonic.rs` (end of `synthesize`, line 438 on; `mod tests` at line 539)

**Interfaces:**
- Produces:
  ```rust
  pub(crate) const TRIM_MARGIN_MS: u32 = 40;
  pub(crate) const TRIM_THRESHOLD: f64 = 0.01;
  /// From max(0, first loud − margin) to min(len, last loud + 1 + margin), where loud means
  /// |s| > TRIM_THRESHOLD × peak |s| of this take. An empty or all-zero take is returned whole.
  pub(crate) fn trim_silence(pcm: &[i16], rate: u32) -> &[i16];
  ```
  `supertonic::synthesize` returns `trim_silence(&audio, rate).to_vec()`.

- [ ] **Step 1: Create the worktree.**
  - `git -C whisperbook-voice worktree add ../wb-worktrees/voice-passages -b feature/passages origin/fix/main-verify-memory-1.2.0`, then `git rebase main` (one docs commit).
  - `cargo test --offline` passes; note the count.
- [ ] **Step 2: Write the failing tests** in `supertonic.rs` `mod tests`, at rate 44100 (40 ms = 1,764 frames):
  - `silence_around_speech_is_cut_to_40_ms`: 0.3 s zeros, 1 s at ±10000, 0.4 s zeros → length `44100 + 2 * 1764`.
  - `a_soft_ending_above_one_percent_of_the_peak_is_kept`: 1 s at 10000 from frame 0, then 0.2 s at 150, then 0.4 s zeros → length `44100 + 8820 + 1764` (no leading margin: speech starts at frame 0).
  - `a_quiet_take_is_trimmed_by_its_own_peak`: the first case at amplitude 100 → the same length.
  - `a_silent_or_empty_take_is_returned_unchanged`: `[]` and 1,000 zeros come back whole.
  - `margins_never_reach_past_the_take`: speech from frame 100 to the last frame → starts at 0, ends at the last frame.
- [ ] **Step 3: Run them.** `cargo test --offline supertonic::tests` → FAIL (`trim_silence` not defined).
- [ ] **Step 4: Implement** `trim_silence`, and apply it at the end of `supertonic::synthesize`.
- [ ] **Step 5: Run them.** `cargo test --offline` → all pass (baseline + 5).
- [ ] **Step 6: Commit and push.** `git commit -am "feat: trim a Supertonic take to 40 ms around its speech"`, then `git push -u origin feature/passages`.

### Task 4: Voice, time a passage; release 1.3.0

**Files:**
- Modify: `src/lib.rs`:
  - `single_sentence`, about line 1580, becomes a wrapper over `sentence_cuts`;
  - `fn timing`, about line 1774;
  - the doc comment on `PRIOR_VERSIONS`, line 25;
  - the tests near `single_sentence_before`, about line 2334.
- Modify: `tests/voice.rs` (one end-to-end case)
- Modify: `Cargo.toml`, `Cargo.lock`, `README.md`, `docs/journal.md`

**Interfaces:**
- Produces:
  ```rust
  /// Byte offsets where each following sentence starts, cutting exactly where single_sentence does.
  fn sentence_cuts(text: &str) -> Vec<usize>;
  /// Intervals [0,c1), [c1,c2), …, [ck,len) with frame boundaries floor(frames × chars before ÷ chars);
  /// the last ends at `frames`.
  fn passage_intervals(text: &str, cuts: &[usize], frames: u64) -> Vec<Value>;
  ```
- `timing` behaves in one of two ways:
  - with no cuts, it returns today's output;
  - otherwise it returns `passage_intervals`, with `method: "sentence-share-estimate"`, `confidence: 0.0`, `granularity: "sentence"`.

- [ ] **Step 1: Write the failing tests.**
  - `sentence_cuts_agree_with_single_sentence_on_every_case`: over the existing case list, `single_sentence(t) == sentence_cuts(t).is_empty()`.
  - `a_passage_is_timed_one_interval_per_sentence_by_character_share`: `"Wait for what? See what? Thing?"` with 31,000 frames:
    - text ranges `[0,15) [15,25) [25,31)`;
    - frames `[0,15000) [15000,25000) [25000,31000)`.
  - `passage_timing_cuts_where_cast_cuts`: `"“Dr. Smith came. He sat.” "` → 2 intervals, the first ending after `"came. "`; byte ranges valid on the text.
  - `one_sentence_is_timed_as_before`: `"“Stop!” he cried."` → 1 interval, method `"utterance-boundary"`.
  - In `tests/voice.rs`, `a_passage_take_is_timed_and_exported`: with the diagnostic-engine helpers already in that file, an utterance of 3 sentences is synthesized and timed. Assert 3 intervals and the method, and that `voice.export` accepts the timing.
- [ ] **Step 2: Run them.** `cargo test --offline` → the new tests FAIL.
- [ ] **Step 3: Implement** `sentence_cuts` (`single_sentence` becomes `sentence_cuts(text).is_empty()`), `passage_intervals`, and the `timing` branch.
- [ ] **Step 4: Run them.** `cargo test --offline` → all pass; then `cargo clippy --offline --all-targets -- -D warnings` → clean.
- [ ] **Step 5: Release 1.3.0.**
  - `Cargo.toml` version, and `Cargo.lock`.
  - The `PRIOR_VERSIONS` comment says trim and passage timing apply to every pin, with no compatibility kept (owner, 2026-11-28).
  - A README release row, and a journal section.
- [ ] **Step 6: Commit and push.** `git commit -am "feat: release 1.3.0, time a passage one sentence at a time"`, then `git push`.

### Task 5: Android, new libraries, pins and plan key; 1.8.8

**Files:**
- Modify: `app/src/main/java/com/whisperbook/modular/VoiceRouting.kt:15` (`"voice", "voice-fr" -> "1.3.0"`, comment updated)
- Modify: `app/src/test/java/com/whisperbook/modular/VoiceRoutingTest.kt:9-10`
- Modify: `app/src/main/java/com/whisperbook/modular/WindowInputRegistration.kt:15` (`const val PLAN_SEMANTICS = "whisperbook.conductor.plan_window.v2"`, used in the key)
- Modify: `app/src/androidTest/java/com/whisperbook/modular/WindowInputRegistrationAcceptanceTest.kt` (use `PLAN_SEMANTICS`)
- Modify: `app/src/main/java/com/whisperbook/modular/ui/ReadingModel.kt:6,43` (a line is one speaker's passage)
- Modify: `app/build.gradle.kts:21-22` (122, `"1.8.8"`)
- Build, untracked: `app/src/main/jniLibs/arm64-v8a/libwhisperbook_{cast,conductor,voice}.so`

**Interfaces:**
- Consumes:
  - Task 2's v2 semantics string;
  - Task 4's Voice `1.3.0`;
  - Cast `fix/speech-tags` in `wb-worktrees/cast-speech-tags`.

- [ ] **Step 1: Create the worktree.** `git -C whisperbook-android worktree add ../wb-worktrees/android-passages -b feature/passages develop`. Copy every `.so` from `whisperbook-android/app/src/main/jniLibs/arm64-v8a/`.
- [ ] **Step 2: Write the failing test.** `VoiceRoutingTest` expects `"1.3.0"` for `voice` and `voice-fr`. Run `./gradlew :app:testDebugUnitTest --tests '*VoiceRoutingTest'` → FAIL.
- [ ] **Step 3: Change the code.** Move the pins, add `PLAN_SEMANTICS`, and fix the comments. Re-run the test → PASS.
- [ ] **Step 4: Build the three native libraries.** Build each from its worktree (cast-speech-tags, conductor-passages, voice-passages):
  - `PATH=whisperbook-android/.toolchain/rustup/toolchains/stable-aarch64-apple-darwin/bin:$PATH`;
  - the NDK variables of `scripts/build-native.sh`;
  - for Cast, `QNN_SDK_ROOT=~/qairt/2.52.0.261104`;
  - `CARGO_TARGET_DIR=wb-worktrees/.targets/<worktree>-android`;
  - `cargo build --offline --locked --release --target aarch64-linux-android --lib`.

  Copy each `.so` into the worktree's `jniLibs`. Check each with `strings` for its marker: `1.3.0` (voice), `plan_window.v2` (conductor), `ranker_storyteller_lines` (cast).
- [ ] **Step 5: Bump and build.** Bump to 1.8.8 / 122, then `./gradlew :app:testDebugUnitTest :app:assembleDebug` → BUILD SUCCESSFUL. Triage any test failure as in Task 2, Step 6.
- [ ] **Step 6: Commit and push.** The `.so` files stay untracked. `git commit -am "feat: passages, Voice 1.3.0, Conductor 1.5.0, Cast 1.8.0 bundled; 1.8.8"`, then `git push -u origin feature/passages`.

### Task 6: Mac check on Amber chapters 2–7

**Files:**
- Create (scratchpad, not committed): `passages_check.py`. It reuses `host_cast.py`'s `Store`/`call`, and `st.py` for synthesis.
- Output: `rune-whisperbook/artifacts/listening-2026-11-28/5-chapter-3-passages.wav` and `6-longest-passages.wav` (gitignored).

**Interfaces:**
- Consumes:
  - the release Conductor binary of `conductor-passages`;
  - `cast-store/objects`;
  - `runs/final/attribution-chapter-{2..7}.json`;
  - a `whisperbook.voice_assignment` v1 written per `whisperbook-contracts/schemas/artifacts/`: narrator `"8"`, each candidate its own preset.

- [ ] **Step 1: Plan the chapters.** Plan chapters 2–7 with `conductor.plan`. Expect:
  - 2,631 utterances, median 57 bytes, p90 223, longest 625;
  - each utterance's text is the reading block's slice at its range.
- [ ] **Step 2: Synthesize.** Synthesize chapter 3, and the ten longest passages, with `st.synth` (seed 42, 5 steps). Trim each take with 40 ms and 1 %, and join them with 250 ms gaps into the two files.
- [ ] **Step 3: Apply the duration screens** to every trimmed take: Voice's (`chars/7 + 1 s`, `28 chars/s`) and the app's `durationVerdict`. Expected: no flags. A flag is listened to, and a bound moves only if the take sounds right; record that in the Voice journal.
- [ ] **Step 4: Check every word survives.** Transcribe the ten longest passages with `transcribe.py`. Every word of the text must be heard; a repeat Whisper adds alone does not count.
- [ ] **Step 5: Send** the two files to the owner with SendUserFile, for a listen against sample 3.

### Task 7: Emulator check (throwaway AVD, system voice, no download)

- [ ] **Step 1: Start a throwaway emulator.**
  - Create a throwaway AVD from the installed API 37 image (`avdmanager create avd`), and start it.
  - Write an adb wrapper pinned to its serial.
  - Install `app-debug.apk`.
  - In Settings, Offline models, switch off "Neural narration for new English books".
- [ ] **Step 2: Import a test book.** Import a scratchpad text of three paragraphs, one of them `“Go,” she said. “Now. Please.”`. Wait for preparation. Then:
  - the reader highlights `“Now. Please.”` as one line while it plays (`dumpsys media_session`, `uiautomator dump`);
  - nothing fails in `logcat`.
- [ ] **Step 3: Correct a speaker.** Correct the speaker of a merged line, and check that the whole line changes voice.
- [ ] **Step 4: Restart the story.** Restart it, and check that the listening position is kept.
- [ ] **Step 5: Clean up.** Delete the AVD. Add a dated entry to `VERIFICATION.md` in the Android worktree, bump to the next patch version, commit, push.

### Task 8: Hand-off, each step on the owner's go-ahead

- [ ] **Step 1: Ask.** Tell the owner what the phone install will delete: each book by title, with its audio and journals. Ask for the go-ahead.
- [ ] **Step 2: Install, on a yes.**
  - List `files/` before.
  - Delete the books with the app's own Delete.
  - `install -r` the APK through the pinned phone wrapper.
  - List `files/` after: the model packs and settings are still there.
  - The owner re-imports Amber.
- [ ] **Step 3: Deploy the Companion, on its own go-ahead.** Build Voice 1.3.0 and Conductor 1.5.0 for the server, and point the Companion's config at them, with `adapter_version` `1.3.0`.
- [ ] **Step 4: Report.** Report the branches and commits of all four repositories, unmerged. Delete the private book data in the scratchpad (`phone/`, `cast-store/`).
