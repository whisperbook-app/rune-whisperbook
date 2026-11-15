# handoff-e2e results, round 2 (run of 2026-11-14, contract `contracts-round-2` 40eee30)

Heads: document 87fe59b, cast f65a774, voice 5ae2cd0, conductor 055630b. `git status --short` is empty in all five worktrees afterwards.
Round 1 is kept for comparison in `results/round1-results.md` and `results/round1-results.json`. Machine-readable results: `results/results.json`.
The harness validates against `contracts-round-2/schemas`; no schema violation of any kind was recorded (every request, event, artefact, command, receipt,
observation, work view and describe validated), and no round-1 workaround is left.

## Scenarios

| scenario | outcome |
|---|---|
| `slice` (tagged FR book, diagnostic voice) | a: reading v2, 1 block + 2 ranges tagged `en`, 3-word quote untagged. b: `chapter_slice`, 7 requests dispatched exactly as planned (2 segment, 2 mentions, 1 reconcile, 2 attribute), 7 adopted, 0 pending; 13/13 slices byte-equal to an independent projection; grants equal the dereferenced set every time. c: `accept_cast` 4 bindings with real evidence (7 anchors per character), real `voice.suggest`, `conductor.plan` with grants = payload references: Script v2 12 + 14 utterances (fr 23, en 3), accepted. d: 24 work items, all with `required_features`; prepare 24/24, synthesize 24/24, timing 24/24, render language equals the utterance language 24/24; adopted 0 (diagnostic tone, refused by design). e: see below. |
| `whole-v1` | `whole_book`, 7 requests, 7 adopted; Script v1 12 + 14; prepare/synthesize/timing 24/24; adopted 0. |
| `whole-v2` (v2 reading, Cast without slices) | `set_cast_processor` -> `analysis_mode: unavailable`, 0 requests, `missing_input_versions` lists reading_book v2 for segment, mentions, attribute. |
| `piper-read-as` | Piper entry pinned. Policy `supported`, `voice_languages:["fr"]`, `text_languages:["en","fr"]`, `read_as_by_chapter {chapter-1:2, chapter-2:1}`, 24 voice work items (not withheld), the 3 English utterances carry `read_as:"fr"` in the Scripts handed to voice, snapshot `voice_binding.language` equals read_as for 24/24. Stopped at voice.suggest / accept_script / voice.prepare (see R1). |
| same rule through a French-only diagnostic entry (in `slice`) | `read_as_by_chapter {2,1}`, 24 work items, voice.prepare on the 3 `read_as` utterances: Script `language:"en"`, `read_as:"fr"`, render_request `language:"fr"`; restoring the full describe removes `read_as`. |
| `piper-blocked` (English book, French passages, Piper) | `unsupported`, `missing_languages:["en"]`, `voice_work_items: 0`, no read_as. |

Step e (slice): a revised source through the document pipeline is still refused by the open book (`dependency_mismatch`, `authority.rs` accept_reading), so e1 opens a second
book over the edited source and reuses cached Cast results by key: chapter 1 segmentation and mentions reused byte-identical; chapter 2 segmentation and mentions,
reconcile, and both attributions rerun (chapter 1's only because the book-wide candidates changed); a stale chapter-2 result is refused with `conflict`.
Whole-book: all 7 rerun, nothing reusable. In the open slice book a text correction plans nothing; a speaker correction plans `cast.attribute` chapter 2 with
speaker-only constraints and grants {candidates, slice, corrections, segmentation, mentions x2} (no source), Cast ran it and it was adopted.

## Round-1 mismatches

| | status | how seen |
|---|---|---|
| M1 reconcile order | fixed | output `mention_sets` ascending, request order not ascending, adopted unchanged (slice 2/2, whole 2/2); no host rewrite |
| M2 accept_cast in slice mode | fixed | 4 bindings accepted on real candidates, anchors present |
| M3 Voice refusing slice closures | fixed | `voice.suggest` and 24/24 `voice.prepare` succeed with dereferenced grants |
| M4 Cast crash on reading v2 / mode ignores versions | fixed | `unavailable` plus `missing_input_versions`; Cast answers a typed `unsupported` failed event (negative test) |
| M5 non-speaker constraints | fixed | text correction plans nothing; speaker constraints only; no source in grants |
| M6 schemas lack new surface | fixed | all commands, receipts, observations, work (`analysis`, `voice_language_policy`) validate |
| M7 policy ignores pinned entry | fixed (changed) | policy now uses the entry's `languages`: Piper gives `voice_languages:["fr"]` |
| M8 work items lack features | fixed | 24/24 prepare items carry `reading.block_language.v1` |
| M9 inconsistent codes | fixed | missing token: `invalid_input` in voice, conductor and Cast; 1.0.0 profile: `unsupported` |

## Remaining or new

**R1 (environment, not a processor mismatch) Piper cannot go past the first voice call without the archives.** `voice.suggest` fails `unavailable: io_error: No such file or directory` because the granted model assets are not in the store; `accept_artifacts` of a Script bound to the Piper library fails `unavailable: No such file or directory` in the conductor; `voice.prepare` (`voice/src/lib.rs:379` verifies `execution_profile.model_assets`) fails the same way for 24/24. Prepare and suggest only need the refs, so verifying 67 MB archives there is a design choice worth confirming. Only two workarounds remain, both for this: a host-authored `voice_assignment`, and a second attempt with a Piper library listing `model_assets:[]` (not a faithful binding; the conductor accepts it, Voice would refuse it at `lib.rs:1057`).

**R2 (low) Two Piper entries differ only by `text_normalization` (`enfr-reading-v1`/`-v2`).** The harness pins the first; a host has no rule for choosing.

**R3 (low) Observation snapshots carry private state** (`analyses`, `scripts`, `script`, `source_text`, `candidate_bindings` ...), tolerated as open top-level metadata but not an API (`conductor-api.md`).

**R4 (low) `conductor.plan` without the feature answers `invalid_artifact: expected reading_book v1`** (`planner.rs:105`): right code, misleading text.

**Notes.** adopt_take still refuses every diagnostic take (design), so no take was adopted in any scenario. A speaker correction in whole-book mode is not fed to Cast (docs limit constraints to slice mode).

## Not covered
Neural audio, adoption of a take, `voice.export`, `cast.describe`, `document.reconcile`, EPUB/PDF, FFI, restarts, concurrency, selection/undo, Android. Detector quality judged on one synthetic text per language.
