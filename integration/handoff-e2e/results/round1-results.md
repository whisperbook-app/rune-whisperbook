# handoff-e2e results (run of 2026-11-14)

Worktree heads: contract 3cf6fa9, document 9b2b7ad, cast cf04690, voice d7c75c0, conductor 3131f66. `git status --short` is empty
in all five at the end of the run. Counts below come from `results/results.json`. Paths are under
`/Users/chakib/Documents/code/ai/wb-worktrees/`.

## How far each step got

| step | `slice` (new work) | `whole-v1` (old path) |
|---|---|---|
| a | reading_book v2, 15 blocks, 1 block tagged `en` (the English paragraph), 2 ranges tagged `en` (ch1 `« The weather in London ... »` bytes 67-195, ch2 `“It was the best of times ...”` bytes 119-219). The 3-word quote stayed untagged. | reading_book v1, no tags |
| b | `analysis_mode=chapter_slice`; 7 requests run on the real Cast (2 segment, 2 mentions, 1 reconcile, 2 attribute), 7 adopted, 0 pending. Slice requests granted slices only; 13/13 slices byte-equal to an independent projection; all derivation keys equal SHA-256(JCS(projection)). cast.reconcile adoption was refused first (M1) and only passed after a host rewrite. | `whole_book`; same 7 requests, 7 adopted (same M1 workaround) |
| c | accept_cast refused (M2), voice.suggest refused (M3); both worked around. conductor.plan with both features gave Script v2: ch1 12 utterances (10 fr, 2 en), ch2 14 (13 fr, 1 en); every utterance language equals the reading tags, none straddles a boundary; accepted. | Script v1, 12 + 14 utterances; accept_cast and voice.suggest fine |
| d | `set_voice_capabilities` accepted, policy `supported`, 24 prepare items (2 headings default to skipped). voice.prepare 0/24 (M3). | prepare 24/24, synthesize 24/24, timing 24/24, all render languages `fr` (v1 behaviour), adopted 0 (diagnostic, see N1) |
| e | see below | see below |

Isolating the language feature, `standin-v2` (real Document and Voice and Conductor; analysis authored by the host because real Cast results cannot reach Voice): Script v2 10 + 10 utterances (fr 17, en 3), voice.prepare 18/18 with `render_request.language` equal to the language of the covered text 18/18, synthesize 18/18, timing 16/18 (the two refusals are single utterances containing `? demanda Marie.`, which Voice's single-sentence detector treats as two sentences; a stand-in artefact, real Cast splits them), adopted 0.
A correction inside the English quote (`best` -> `very finest`) kept the utterance `en`, produced a schema-valid projected reading_book v2 with consistent `language_ranges`, and Voice rendered it `en`.
Negative checks: Voice refuses Script v2 without the feature (`unsupported`), and refuses utterance language `de` (`unsupported_language` -> `unsupported`); Document refuses the feature under the 1.0.0 profile (`unsupported`). With a French-only voice describe the conductor reports `unsupported`, `missing_languages:["en"]` and withholds all work.

### Step e, second revision (chapter 2 sentence `le quai` -> `le vieux quai` / `le port`)
- A revised source cannot become a revision of the open book: `accept_artifacts` of the re-extracted reading returns `dependency_mismatch: reading belongs to a different original source` (`conductor/src/authority.rs:1433-1438`). So e1 opens a second book over the edited source and reuses Cast results by derivation key.
- Slice mode: the first planned requests are chapter-1 `cast.segment` (same key as revision 1) and chapter-2 (new key). Chapter 1 segmentation and mentions were reused unchanged (adopted from the cache, byte-identical); chapter 2 segmentation and mentions ran on Cast; `cast.reconcile` ran again (book-wide); both `cast.attribute` ran again. Chapter 1 attribution reran only because `cast_candidates` (book-wide) changed, and its bytes changed with it. A stale chapter-2 segmentation offered for the new key was refused with `conflict` / `stale_analysis`.
- Whole-book mode, same edit: all 7 requests new, nothing reusable.
- e2, a `correct` text command in the open slice book: only `cast.attribute` chapter 2 is planned again, with the correction passed as `constraints`; Cast fails it (M5). In whole-book mode nothing is planned.

## Mismatches, worst first

**M1 cast.reconcile output is always refused by the conductor (both modes).** Conductor sends `mention_sets` in chapter order; Cast sorts them by digest and writes that order into `cast_candidates.mention_sets` (`cast/src/rules.rs:489-491`, `:535`). Conductor requires array equality (`conductor/src/analysis.rs:533-538`, `links=["mention_sets"]` set at `:493`): `invalid_input: dependency_mismatch: result mention_sets differs from the requested input`. Hit in 4 of 4 runs (slice and whole-v1, both revisions). Cast's canonical ordering is documented in its README; the conductor should compare the set (or Cast should keep caller order). Conductor side is the stricter, less defensible one.

**M2 accept_cast cannot bind any slice-mode candidate.** `candidate_anchors` reads `mentions["reading_book"]` (`conductor/src/authority.rs:1335`, called from `:692`); mentions v2 carries `chapter_slice`, no `reading_book` (contract `payloads.md`), so the decode fails: `invalid_input: invalid type: null, expected struct ArtifactRef`. Conductor is wrong. Without it no Script with candidate speakers can be accepted in slice mode.

**M3 Voice refuses any slice-mode closure.** `accepted_versions` lists v2 only for script, reading_book, segmentation, attribution (`voice/src/lib.rs:168-176`); `object_path` (`:200-211`) and `verify_tree` (`:324`) reject every other v2 ref. `cast_candidates -> mention_sets -> mentions v2` is therefore refused: `voice.suggest` and all 24 `voice.prepare` fail with `invalid_input: invalid_artifact: Invalid reference version or digest`. Voice is wrong (or must stop verifying versions of artefacts it does not parse). Together with M4 this means no real chapter-slice + language book can be voiced.

**M4 Cast exits without an event on a version-2 reading, and the conductor plans it anyway.** Cast `describe` lists reading_book `[1]`; with a v2 grant `ExecutionContext::new` fails before any event (`cast/src/main.rs:32` then `:4-7`, `store.rs:247-269`): exit 2, empty stdout, instead of a typed `failed`/`unsupported`. In the conductor, `analysis_mode` (`conductor/src/analysis.rs:141-205`) only looks at the slice feature, never at the advertised reading_book versions, so a v2 reading with a Cast lacking slices (scenario `whole-v2`) produces unrunnable whole-book requests. Both sides wrong.

**M5 Text corrections are sent to Cast as speaker constraints.** `authority.rs:2847-2858` and `analysis.rs:406-412,430` pass every attached correction; Cast accepts only `speaker` (`cast/src/lib.rs:1058-1066`): `unsupported: cast baseline supports speaker constraints only`. Also, the constraints artefact drags `source_snapshot` and the whole `source_bytes` into the grant list of a chapter-local request, which defeats the "reads only the slice" property. Conductor is wrong (filter by kind).

**M6 The contract schemas do not know the new conductor surface.** `conductor-command.schema.json` (`oneOf`, no `set_cast_processor`, `adopt_analysis`, `set_voice_capabilities`), `conductor-command-result.schema.json`, `conductor-receipt.schema.json`, `conductor-book-event.schema.json`: every one of those commands (45 sent), receipts (39) and observation events (172 observe calls) fails validation. `conductor-work` tolerates `analysis` and `voice_language_policy` only because top-level extras are open; `docs/conductor-api.md` does not describe them. Contract is behind.

**M7 Language policy cannot see the pinned profile.** Voice `describe` gives `languages` per operation as a union over engines (`voice/src/lib.rs:46-52`, `:434`); the conductor policy intersects those (`conductor/src/language.rs:322-362`). A book with English pinned to `piper-fr-v1` (fr only, `voice/src/lib.rs:39`) reports `supported`. Describe lacks per-profile languages; Voice would then fail at prepare.

**M8 Work items carry no required features.** A `voice.prepare` intention for a Script v2 has no `required_features` (`conductor-work.schema.json` item is closed; `authority.rs:2758`), yet Voice demands `reading.block_language.v1` (`voice/src/lib.rs:1703-1712`). The host had to infer it from the script version.

**M9 Different codes for the same refusal.** Feature omitted: Voice `unsupported`, Conductor `invalid_input` (`conductor/src/planner.rs:100-107`), Cast `invalid_input` (`cast/src/lib.rs:930`). The contract says `unsupported`.

**Notes.** N1 the conductor refuses every diagnostic take, even with `quality.diagnostic=false` (`authority.rs:2540`), so no take can be adopted with the allowed profile; correct by design. N2 a correction rewrites every chapter's effective Script digest (reading projection digest), not only the edited chapter (takes stay valid, synthesis keys ignore script hashes).

## Worked only because of the script
Host rewrite of cast.reconcile output (M1, slice and whole-v1); evidence-stripped `cast_candidates` copy for accept_cast and host-authored `voice_assignment` (M2, M3); host-authored narrator-only analysis in `standin-v2` (M3, M4); inferring `reading.block_language.v1` for voice.prepare (M8); cache-and-second-book for e1; copying grant closures between per-processor stores.

## Not covered
Neural profiles, export, cast.describe, document.reconcile, EPUB/PDF, FFI, restarts, concurrency, playback and selection commands, undo. Adoption of a take was never reached (diagnostic only). Detector quality judged on one synthetic text.
