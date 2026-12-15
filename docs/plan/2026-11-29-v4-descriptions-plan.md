# v4: description keys on the speaker ranker's roster — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Train v4 of the English speaker ranker with the chapter's description keys ("nurse", "old gentleman") on its roster, so that lines tagged "she replied" can go to the nurse. Then run v4 in Cast under a new CPU profile `en-speaker-ranker-v2`, and measure it on PDNC and Amber.

**Architecture:**
- A Python port of Cast 1.9.0's `descriptions::find`/`key` feeds `prep/build_examples.py --descriptions`. It appends at most 8 description keys to each chapter's roster, and it adds gold for speakers whose PDNC alias is that description.
- v4 is trained with v3's recipe and judged against the phase-1 bar plus two new checks.
- Only if v4 passes, Cast gets profile `en-speaker-ranker-v2`. Its Rust scenes build the same roster, it pins v4's fp32 ONNX, and a model answer naming a key goes to the chapter's description candidate.

**Tech Stack:** Python 3.13 (whisperbook-speaker-model `.venv`: torch 2.15, transformers 4.57.6, onnxruntime 1.32), Ettin 150M on MPS; Rust (whisperbook-cast).

**Spec:** "Part B" of `<workspace>/rune-whisperbook/docs/plan/2026-11-29-unnamed-speakers-plan.md` (decisions fixed 2026-11-29; the owner said "Start Part B" after the Part A gate). Part A's measured state: Cast 1.9.0 at `942e59f`, journal 1.9.0 entry.

**Revision 1 (2026-11-29, the owner said "Yes, revise the plan").**

*Done so far:* Tasks 1–3 are done, on `feature/v4-descriptions` at `6f0e468`.

*Why v4 failed:* it fails the bar (`eval/results/phase1-v4.json`).
- Dickens precision is 0.938.
- Oliver Twist's unnamed lines are 9 right and 9 wrong.
- There are 96 split-voice answers (4 right, 92 wrong): a description key given to a speaker whose name is on the roster.
- A separate description threshold set on The Age of Innocence brings Dickens to 0.952, but the unnamed lines stay 9/5. No threshold makes a split-voice answer right. This was measured on v4's predictions and is not committed.

*Hypothesis (not measured):* v4's gold teaches split voice. In 327 training spans, the gold holds both the speaker's name and a key, and the loss lets the model put its mass on the key. The loss is a marginal over the gold indices, `logsumexp(row) - logsumexp(row[gold])` at train/ranker.py:163, so for those spans the key is enough. In 445 more spans, the key is the only gold.

*The revision:*
- **Task 4 adds a "names-first" gold rule:** a key is gold only when no name of the speaker is on the roster.
- **Task 5 trains and judges v5** on it.
- **Tasks 6 and 7** (previously 4 and 5) run v5 in Cast, and only if v5 passes.
- **Unchanged:** the roster, the judge, the single threshold and the bar.

## Global Constraints

- **Speaker-model worktree.** Work in `<workspace>/wb-worktrees/speaker-v4`, branch `feature/v4-descriptions`, cut from `develop` (84976e6). `phase-1` is already inside `develop`.
- **Git-ignored inputs.** These are reached through symlinks in the worktree: `data`, `models`, `work/cast`, `work/texts`, `work/pdnc`, `work/examples`, `runs/v3`. They are read-only.
- **New outputs.** They go in the worktree's own `work/examples-v4/`, `work/examples-v5/`, `work/phase3/`, `runs/v4/`, `runs/v5/`.
- **Main checkouts are never written.**
- **Never in git:** weights, data, book text, PDNC labels, `work/` or `runs/`.
- **One commit per trained version.** It holds the code, `eval/results/phase1-vN.json` (v4, then v5) and a `docs/journal.md` entry (what changed, config, validation loss per epoch, numbers against the bar, verdict).
- **Training.** v3's recipe unchanged:
  ```
  --epochs 2 --lr 3e-5 --head-lr 3e-4 --accum 4 --warmup 50 --max-len 2048 --seed 13
  ```
  fp32 on MPS. `--empty-cache` is allowed: it frees memory and leaves the numerics unchanged (v4 needed it on the shared 32 GB Mac). Same split (train/ranker.py:37-45: Oliver Twist, Pride and Prejudice, Hard Times and harness-en12 held out; The Age of Innocence is the validation and threshold novel).
- **Roster.** Names are v3's roster (own names by count, then the previous chapter's), truncated to `40 − d`. Then come `d` = min(8, distinct keys) of the chapter's description keys, by mention count with first-seen on ties.
  - A key whose `norm_name` equals a name already on the roster is left out.
  - A chapter with no description keys gets exactly v3's roster.
  - Description keys come from the chapter only, never from the previous chapter.
- **Gold.** A description key on the roster is the speaker's when it equals a PDNC alias of the speaker with its article removed ("the", "a", "an"), lowercased, whitespace collapsed. A named speaker with such an alias is right under either label.
  - **Judging is the same for v4 and v5.** The rule above, one threshold `tau` set on The Age of Innocence, `eval/phase1_check.py --descriptions` at `6f0e468`.
  - **Training gold for v5, names-first (`--desc-gold names-first`):** a key index is gold only when no name index of the speaker is gold in that span. Otherwise the gold holds only the name indices. v4's rule stays the default (`--desc-gold any`).
- **Profiles.**
  - `en-speaker-ranker-v2` runs the version that passes: v5. It never runs v4, which failed.
  - The v1 profiles (`en-speaker-ranker-v1`, `-htp`, `-gpu`) keep v3, and their outputs stay byte-identical to Cast 1.9.0 (`942e59f`).
  - `en-speaker-ranker-v2` is CPU only in this plan. HTP and GPU compression, contracts pack options, the app and the phone are out of scope (they need the owner's yes and downloads).
- **Cast.**
  - Work in the worktree `<workspace>/wb-worktrees/cast-descriptions`, new branch `feature/ranker-v2` cut from `feature/whole-book-descriptions` (942e59f).
  - The version goes 1.9.0 → 1.10.0. `CARGO_HOME=<workspace>/wb-worktrees/.cargo-homes/cast`, `--offline`.
  - Frozen binaries go to new `.frozen-bins/rN` folders; never overwrite one.
- **Bar (the gate).** The phase-1 bar, judged with the decided bare-surname rule:
  - ≥ 0.95 precision on held-out Pride and Prejudice and on Dickens (Hard Times plus Oliver Twist);
  - coverage not below v3's (Pride and Prejudice 0.317, Dickens 0.306);
  - more than 30 right on the 97 cast-eval spans.

  Plus two checks:
  - on held-out Oliver Twist's unnamed-speaker lines, at least one right at ≥ 0.95 precision on those lines;
  - on the Amber chapter-2 replay, the nurse's lines named, and none of them given to anyone else.
- **If v4 fails the bar:** its commit and journal entry still land with the verdict "fails". This happened, and Tasks 4–5 below replace it with v5.
- **If v5 fails the bar:** its commit and journal entry land with the verdict "fails". Tasks 6 and 7 do not run, Part A stays as shipped, and the controller stops and reports to the owner. There is no v6 without the owner's word.

## Review Focus

1. A PDF-extracted block with double spaces, hyphen breaks or curly apostrophes: the Python and Rust descriptions give the same keys at the same offsets (Task 1, parity over all 21 books).
2. A crowded chapter where reserving `d` slots pushes a v3 roster name off the roster: this is measured, as the count of v3 gold names lost to the reserve (Task 2).
3. A chapter whose text has both the name "Doctor" and "the doctor": one roster entry, no index collision (Cast's `index_of` keeps the later duplicate). Tested in Task 2 and Task 4.
4. A chapter with no descriptions: the roster, mentions and spans are byte-identical to v3's examples (Task 2 test; Task 4 scene parity).
5. A model answer naming a key that has no description candidate in the chapter (possible only through a stale scene): Cast decides `unknown`, never an error (Task 4 test).

---

### Task 1: Python port of Cast's descriptions, with parity against Cast 1.9.0

**Files:**
- Create: `prep/descriptions.py`, `tests/test_descriptions.py`, `eval/descriptions_parity.py`
- Create the worktree and its symlinks (see Global Constraints)

**Interfaces:**
- Produces:
  - `find(block_text: str, dialogue: list[tuple[int, int]]) -> list[tuple[int, int, str]]`: (start, end, phrase), character offsets, the same as Rust's `descriptions::find`, including the capital rule from f34ddc7.
  - `key(phrase: str) -> str | None`: the same as Rust's `descriptions::key`.
  - `ROLE_NOUNS`, `AGE_SIZE`: copied from Cast 1.9.0's `src/descriptions.rs` and `src/gender.rs` at 942e59f.

- [ ] **Step 1:** Create the worktree and symlinks. Verify that `.venv/bin/python -m unittest tests/test_probe.py` passes inside it (it needs `runs/v3/model.pt` and `models/` through the links).
- [ ] **Step 2: Write the failing tests.** `tests/test_descriptions.py` (unittest) mirrors every unit test in Cast's `src/descriptions.rs` at 942e59f, case for case, same inputs and same expected keys and offsets. It includes `no_description_from_a_capitalised_phrase`, the PDF double-space case (key `guy`) and the dialogue exclusion.
- [ ] **Step 3:** Run `.venv/bin/python -m unittest tests/test_descriptions.py`. Expected: FAIL (module missing).
- [ ] **Step 4:** Implement `prep/descriptions.py` (stdlib `re`). Offsets are in characters, as in Cast's scenes.
- [ ] **Step 5:** Run the tests. Expected: PASS.
- [ ] **Step 6: Parity.** `eval/descriptions_parity.py --cast <frozen 1.9.0 binary>` replays `cast.mentions` under `en-speaker-ranker-v1` for every chapter of the 20 PDNC books and harness-en12.
  - Reuse `eval/phase3_parity.py`'s transcript replay; only the mentions step is needed.
  - Compare Cast's `description` mentions (block, start, end, key) with `find`/`key` on the same blocks and segmentation spans.
  - Frozen binary: `wb-worktrees/.frozen-bins/r19/new-1.9.0/whisperbook-cast`, Cast 1.9.0 with the capital rule; 942e59f only adds docs.
  - Expected: 0 differences across 21 books. Print counts only.
- [ ] **Step 7: Commit.** `feat[prep]: Python port of Cast 1.9.0's description finder, parity on 21 books`, then push to private origin.

### Task 2: Examples with description keys on the roster

**Files:**
- Modify: `prep/build_examples.py` (the roster at :215-230, mentions at :143-149, gold at :198-204 and :269-292, CLI at :326)
- Create: `tests/test_build_examples_descriptions.py`

**Interfaces:**
- Consumes: Task 1's `find`, `key`.
- Produces:
  - `work/examples-v4/<book>.jsonl` in v3's format. Roster entries that are description keys are their key text (e.g. `old gentleman`).
  - The new `desc` field is the list of roster indices that are description keys.
  - Mentions include `(idx, start, end)` for every description mention of that key in the scene text, mapped from block offsets.
  - Gold indices follow the Global Constraints rule.
  - `work/examples-v4/summary.json` with counts.

- [ ] **Step 1: Write the failing tests**, on a small synthetic chapter built in the test, not a book:
  - `test_no_descriptions_is_v3`: without the flag, and with the flag on a chapter with no description, the output lines are byte-identical to v3's function output.
  - `test_keys_after_names_by_count`: with 3 "the nurse" and 1 "the old gentleman", the roster tail is `["nurse", "old gentleman"]` and `desc` holds their indices.
  - `test_reserve_truncates_names`: with 39 names and 2 keys, the roster has 38 names and then 2 keys.
  - `test_name_equal_to_key_dropped`: with the name "Doctor" on the roster and "the doctor" in the narration, there is no `doctor` key.
  - `test_gold_by_stripped_alias`: a PDNC speaker with aliases {"The Nurse"} gives gold = [index of `nurse`]. A speaker with {"Mrs. Bedwin", "the old lady"}, both on the roster, gives gold = both indices.
  - `test_description_mentions_mapped`: the description mention offsets in the scene text equal `text.index("the nurse")`-based spans.
- [ ] **Step 2:** Run `.venv/bin/python -m unittest tests/test_build_examples_descriptions.py`. Expected: FAIL.
- [ ] **Step 3:** Implement the `--descriptions` flag (default off; with the flag the default `--out` is `work/examples-v4`). Description mentions come from `find` over each block, with dialogue = the block's quote spans as `prep/cast_books.py` recorded them. The stored Cast mention sets are 1.8.0 and have no descriptions, so `find` is the source.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Build.** Run it with the flag for all 21 books, as prep/README.md:9-22 runs build_examples (Docker `rust:1.99-trixie python3 -I`). Then regenerate 2 books without the flag and `cmp` them with `work/examples/`. Expected: identical.
- [ ] **Step 6: Counts** in `summary.json` and the report (counts only):
  - per book: windows, spans, mean roster, spans whose gold gains a description index, off-roster spans (gold `[]` under v3) that now have gold;
  - the v3 gold names lost to the reserve (Review Focus 2);
  - training-split totals.
  
  If the training-split off-roster spans that gain gold number fewer than 200, stop and report (thin data; the controller decides).
- [ ] **Step 7: Commit.** `feat[prep]: description keys on the roster (--descriptions)`, then push to private origin.

### Task 3: Train v4, judge it, record it (done: fails, `9ee2104`..`6f0e468`)

**Files:**
- Modify: `train/ranker.py` (`--examples` option, default `work/examples`, read at :36/:51), `eval/phase1_check.py` (description-aware judge and the Oliver Twist unnamed check)
- Create: `eval/results/phase1-v4.json`; modify `docs/journal.md`

**Interfaces:**
- Consumes: Task 2's `work/examples-v4/`.
- Produces:
  - `runs/v4/model.pt`, `runs/v4/config.json`, `runs/v4/pred-<book>.jsonl` (same fields as v3, plus `is_desc` for the predicted roster entry);
  - `runs/v4/onnx/ranker-fp32.onnx` and its sha256 and bytes;
  - the v4 threshold `tau_v4`.

- [ ] **Step 1: Write the failing judge tests** in `tests/test_phase1_judge.py`:
  - a predicted key `nurse` for a speaker with alias "The Nurse" is right;
  - `old gentleman` for a speaker without that alias is wrong;
  - a bare-surname name answer is judged as `phase1_check` judges it today;
  - the Oliver Twist unnamed set = labelled spans whose PDNC speaker has no alias without an article.
- [ ] **Step 2:** Run the tests. Expected: FAIL. Then implement them in `eval/phase1_check.py` behind `--descriptions`. Without the flag, the output for `--run runs/v3 --out <tmp>` must be byte-identical to `eval/results/phase1-v3.json`'s judge; check it.
- [ ] **Step 3: Train.** Run it in the background:
  ```
  .venv/bin/python train/ranker.py train --run runs/v4 --examples work/examples-v4
  ```
  Then run `predict` (default books). Record the validation loss per epoch from `runs/v4/train.log`.
- [ ] **Step 4: Judge.**
  ```
  python3 eval/phase1_check.py --run runs/v4 --descriptions --out eval/results/phase1-v4.json
  ```
  The threshold is picked on The Age of Innocence as for v3. Fill in the bar table: each criterion, v3's value, v4's value, pass or fail. Add the Oliver Twist unnamed lines: count, right, wrong, precision. Add the split-voice count: description answers whose speaker is named and on the roster.
- [ ] **Step 5: Export, if v4 passes the PDNC parts of the bar.**
  ```
  .venv/bin/python compress/onnx_ranker.py export --run runs/v4
  ```
  Then `agree` against the PyTorch predictions on held-out Pride and Prejudice: the same best name on every span, and p within 1e-3.
- [ ] **Step 6: Journal entry** "v4: description keys on the roster", with the structure of v3's entry and its verdict. Commit `v4: description keys on the roster; <pass|fails> the phase-1 bar`, then push to private origin.
- [ ] **Step 7: Gate.** If any PDNC part of the bar fails, stop. Report and do not run the Cast tasks. The Amber check is Task 7's.

### Task 4: Names-first gold (`work/examples-v5`)

**Files:**
- Modify: `prep/build_examples.py` (gold at :382-384, CLI)
- Modify: `tests/test_build_examples_descriptions.py`

**Interfaces:**
- Consumes: Task 2's `--descriptions` builder.
- Produces:
  - `--desc-gold {any,names-first}` (default `any`, which is v4's rule). With `names-first` the default `--out` is `work/examples-v5`.
  - `work/examples-v5/<book>.jsonl`: v4's lines with only `gold` changed;
  - `work/examples-v5/summary.json`.

- [ ] **Step 1: Write the failing tests** on Task 2's synthetic chapter:
  - `test_names_first_drops_key_when_name_on_roster`: a speaker with {"Mrs. Bedwin", "the old lady"}, both on the roster, gives gold = [index of `Mrs. Bedwin`] under `names-first`, and both indices under `any`.
  - `test_names_first_keeps_key_alone`: a speaker with {"The Nurse"} gives gold = [index of `nurse`] under both rules.
  - `test_names_first_changes_only_gold`: for every line, everything except `gold` is equal between `any` and `names-first`.
- [ ] **Step 2:** Run `.venv/bin/python -m unittest tests/test_build_examples_descriptions.py`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement. Filter the computed gold: if any gold index is below `n_names`, drop the indices at or above `n_names`.
- [ ] **Step 4:** Run the whole suite. Expected: PASS.
- [ ] **Step 5: Build** all 21 books with `--descriptions --desc-gold names-first`, the same way Task 2 built them. Then rebuild 2 books with `--descriptions` alone and `cmp` them with `work/examples-v4/`. Expected: identical.
- [ ] **Step 6: Counts**, in `summary.json` and the report (counts only):
  - training-split spans whose gold lost a key (expected 327, per the measurement in Revision 1);
  - spans with key-only gold (expected 445, unchanged);
  - the same two counts for The Age of Innocence and the held-out books.
- [ ] **Step 7: Commit** `feat[prep]: names-first description gold (--desc-gold)`, then push to private origin.

### Task 5: Train v5, judge it, record it

**Files:**
- Modify: `docs/journal.md`
- Create: `eval/results/phase1-v5.json`
- The code changes only if a step below needs it. The judge is not changed.

**Interfaces:**
- Consumes: Task 4's `work/examples-v5/`, Task 3's `--examples`, `--empty-cache` and the judge.
- Produces: `runs/v5/{model.pt,config.json,pred-<book>.jsonl}`; `runs/v5/onnx/ranker-fp32.onnx` with its sha256 and bytes (only if v5 passes); `tau_v5`.

- [ ] **Step 1: Train** in the background. Check free memory first: if other jobs hold more than about 14 GB, say so in the report and use `--empty-cache`.
  ```
  .venv/bin/python train/ranker.py train --run runs/v5 --examples work/examples-v5 --empty-cache
  ```
  Then run `predict` (default books). Record the validation loss per epoch.
- [ ] **Step 2: Judge.**
  ```
  python3 eval/phase1_check.py --run runs/v5 --descriptions --cast-eval <rune-whisperbook>/integration/cast-eval --out eval/results/phase1-v5.json
  ```
  Also write `phase1-v5-strict-names.json`, as for v4.
  - Fill in the bar table with v3, v4 and v5 columns.
  - Add the Oliver Twist unnamed lines, split into name answers and key answers.
  - Add split voice: total, right, wrong. v4 had 96 (4 right, 92 wrong).
  - Add the description answers over the held-out books.
- [ ] **Step 3: Export, if v5 passes the PDNC parts of the bar.** Run Task 3's Step 5 with `runs/v5`.
- [ ] **Step 4: Journal entry** "v5: names-first description gold", with the structure of v4's entry and its verdict. Say whether the hypothesis held: did split voice fall? Commit `v5: names-first description gold; <pass|fails> the phase-1 bar`, then push to private origin.
- [ ] **Step 5: Gate.** If any PDNC part of the bar fails, stop and report; Tasks 6 and 7 do not run.
  - Known risk: v4's 4 wrong unnamed-line answers were name answers, and this gold rule does not touch name answers. With 4 wrong, the unnamed check needs 76 right.

### Task 6: Cast profile `en-speaker-ranker-v2` (CPU, v5)

**Files:**
- Modify:
  - `src/ranker/scenes.rs`: the roster takes description keys when told to;
  - `src/ranker.rs`: the v2 profile constants, `own_names` and descriptions, answer mapping;
  - `src/lib.rs:639-641`: profile registration;
  - `Cargo.toml`, `Cargo.lock`: 1.10.0;
  - `README.md`, `docs/journal.md`.
- Create: `models/en-speaker-ranker-v2.json` (as v1's, with paths.cpu only)

**Interfaces:**
- Consumes: Task 5's ONNX sha256/bytes, tokenizer sha (unchanged from v3: 9fd55248…), `tau_v5`; Task 2's roster rule.
- Produces: the profile `en-speaker-ranker-v2`, whose decisions name description candidates; frozen debug binary `.frozen-bins/r21/cast-1.10.0/whisperbook-cast`.

- [ ] **Step 1: Write the failing tests.**
  - Scenes: a chapter with "the nurse" ×3 and "the old gentleman" ×1 gives the roster tail `[nurse, old gentleman]` under v2, and v3's roster under v1.
  - Reserve: 39 names and 2 keys give 38 + 2.
  - "Doctor" plus "the doctor" gives one entry.
  - An answer naming `nurse` gives the chapter's `nurse` description candidate.
  - An answer naming a key with no candidate gives `unknown` (Review Focus 5).
  - The 1.9.0 tag rule still fills unknown lines under v2.
  - v1's existing tests pass unchanged.
- [ ] **Step 2:** Run `cargo test --offline`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
  - Description keys for the roster come from the chapter's `description` mentions, in mention order and counted as Task 2 counts them. Mentions in the scene come from `descriptions::find` on the scene's blocks.
  - The v2 profile reads the same model-asset layout as v1 (fp32 ONNX plus tokenizer).
  - Threads: 4. Threshold: `tau_v5`.
- [ ] **Step 4:** Run `cargo test --offline`, clippy with `-D warnings` and `fmt --check`. Expected: all clean.
- [ ] **Step 5: v1 byte identity.** A/B against the r19 1.9.0 binary under `en-speaker-ranker-v1` on The Age of Innocence and Oliver Twist, using `rune-whisperbook/integration/unnamed-speakers/unnamed_check.py` run folders. Mentions, candidates and attributions must be identical.
- [ ] **Step 6: Commit.** `feat[en-speaker-ranker]: profile en-speaker-ranker-v2 runs v5 with description keys on the roster (1.10.0)`, then push to private origin. Freeze the debug binary to r21.

### Task 7: Parity, measurement, and the owner's gate

**Files:**
- Modify: `eval/phase3_parity.py` (`--profile v2`: profile, assets runs/v5/onnx, `tau_v5`, examples `work/examples-v5`, preds runs/v5), `rune-whisperbook/integration/unnamed-speakers/unnamed_check.py` (`--profile`)
- Modify: Cast `docs/journal.md` (1.10.0 numbers), the speaker-model `docs/journal.md` (v5 in Cast)

- [ ] **Step 1: Scene parity.** `phase3_parity.py --profile v2 --cast <r21>` on all 21 books.
  - Cast's scenes (roster, desc, mentions, spans) must be identical to `work/examples-v5`, whose scenes equal `work/examples-v4`'s; only gold differs.
  - The model's best name must be identical to `runs/v5` preds, with p within v3's tolerance.
  - The rules-first answer at `tau_v5` must match. Expected: 0 differences.
- [ ] **Step 2: PDNC.** `unnamed_check.py run --profile en-speaker-ranker-v2 --cast <r21> --variant v2` for the 8 books, scored against 1.8.0 (r18 base) and 1.9.0 (r19 new). This gives the table of Part A's Task 4:
  - right, wrong and open lines;
  - lost lines, which must be 0 against 1.8.0;
  - description answers;
  - tag-level and voice-level precision;
  - split voice;
  - merged candidates.

  Read the new wrong-by-aliases groups as Part A's Step 3 did.
- [ ] **Step 3: Amber.** `amber-run --profile en-speaker-ranker-v2` over the pulled objects, in scratch, with no phone. For chapter 2, report:
  - the 9 nurse and 7 orderly spans: how many are named, to which candidate, and any given to someone else;
  - the decisions that changed from 1.9.0, for chapters 2–6;
  - the candidate counts.
- [ ] **Step 4: Journals.** Cast 1.10.0 numbers; a speaker-model entry for "v5 in Cast". Commit both (counts only), then push to private origin.
- [ ] **Step 5: Gate for the owner.** Has v5 named the nurse without losing lines? Shipping v2 needs HTP W8A16 and GPU fp16 compression, contracts pack options and app routing, a new model pack and the owner's approval of downloads. That is a separate plan.
