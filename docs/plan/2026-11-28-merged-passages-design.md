# One take per passage: merge one speaker's sentences, trim the silence

Written 2026-11-28. Paths are relative to `/Users/chakib/Documents/code/ai/`. Each statement is marked **measured**, **decided** (by the owner), **proposed** (my call, open to correction), or **unknown**.

**Owner's answer to the approval question (2026-11-28):** "this app is still not public so there is no need for retro compatibility for now, you can upgrade everything and erase the previous data". I read it as approval, with that change. This version keeps no compatibility with books made before it.

## Why

**Decided (owner, 2026-11-28),** from testing *The Chronicles of Amber* on the phone:

- "Since we are parsing short texts, Supertonic starts each phrase with a high energy then lowers it by the end, so sometimes it feels unnatural when the sentence is split."
- Of four listening samples of the same Amber passage, the owner chose **"3, merged"**: one speaker's consecutive sentences said in one take, with Supertonic's leading and trailing silence trimmed.
- Asked whether the reader's highlight and line menu may cover a speaker's whole passage rather than one sentence: **"Yes, option 1"**.
- No compatibility with earlier books: upgrade every module, and erase the previous data.

**Measured:**

- Today every Cast span becomes one utterance, and so one take: `whisperbook-conductor/src/planner.rs` and `src/window_plan.rs`, `pause_after_ms` 250 after each one. In Amber chapters 2 to 7 that is 4,556 takes, with a median of 40 bytes of text (p90 104).
- Supertonic pads each take with about 0.21–0.23 s before the speech, and 0.04–0.40 s after it (`exp_repeat` runs, seeds 1, 7, 42). In the chosen sample, the padding was 28 % of the time: 49.1 s as today, 35.4 s trimmed.
- The chosen sample: 20 takes became 9; 49.1 s became 35.0 s.

## Goals

1. Every book is spoken in passages: the consecutive sentences of one speaker, in one paragraph, in one take. This holds whatever its language, voice, or where it is prepared.
2. Supertonic takes carry no more than 40 ms of silence before and after the speech.
3. In the reader, a passage is one line: it is highlighted, picked, corrected and resumed from as a whole.
4. Every module the app bundles is at its newest version, Cast 1.8.0 included, and nothing is pinned to an older one.

## Non-goals

- Keeping books made before this version. They are erased; the owner re-imports.
- Joining a sentence that the PDF import cut across two paragraphs. The chosen sample did join one ("…beside the big desk with" / "Africa facing me…"). Document cuts 8 % of Amber's paragraph boundaries mid-sentence (**measured**, earlier in this session). The fix belongs in Document, as its own change; until then, such a sentence stays two takes.
- A sentence highlight inside a passage (the owner's option 2).
- Trimming for Piper (French) and the system voice. Their padding is not measured. They get passages, but no trimming.
- The last word said twice (the owner's remark 2). It has not been reproduced on the Mac; it needs an example passage from the phone.

## Anti-goals

The work fails, even if it runs, if:

- One line holds two speakers by Cast's labels, so that a speaker correction lands on someone else's words.
- Trimming cuts the start or end of a word.
- A passage crosses a paragraph or a change of language.
- Erasing the old books also erases the downloaded model packs or the settings.

## Approaches

**Decided: approach 1.**

1. **Merge in the Conductor's planner; a line is the merged passage.** Voice gets longer texts; the reader changes nothing, because it already works per utterance. The highlight and the line menu cover the passage.
2. Approach 1, plus a sentence highlight inside the passage, at sentence ends estimated from the take. More work in the reader, and the estimated ends would be off by up to a word or two.
3. Keep one utterance per sentence, synthesize a passage, and cut its audio back at the pauses. It keeps today's reader exactly, but a wrong cut leaves a sentence with the next one's first word, or none.

The owner chose 1. The reasons against 2 and 3 are proposals.

## The design

### Which sentences make a passage

**Proposed.** The planner merges consecutive spans when all of these match:

- the same block (one paragraph of the reading book);
- the same `speaker_kind` and the same `candidate_id`;
- the same `voice_id`;
- in Script version 2, the same language run.

It stops before the passage would exceed **400 bytes** of text. A single span already longer than that stays alone, as today.

Narration and dialogue merge when they have the same speaker. With Cast 1.8.0, "I said" lines are narrator lines, so a first-person narrator's quote and the narration around it make one passage.

**"One speaker" means Cast's labels.** A line can still hold two real speakers where Cast gives two adjacent quotes of one paragraph the same label. On the six PDNC novels, with Cast 1.8.0's answers, that happens on 6 of 3,937 merged dialogue lines, all in *Hard Times* (**measured**). Correcting such a line changes both quotes. That is the cost of option 1, which the owner accepted. The planner does not see corrections, and splitting a passage at one is not part of this work.

**Why not merge by voice alone.** Unknown speakers read with the narrator's voice. Merging by voice gives 2,219 takes instead of 2,631 (**measured**, Amber ch. 2–7), but one line would then hold an unknown quote and the narration "she said". A speaker correction applies to every utterance covering its range (`whisperbook-conductor/src/authority.rs`, about line 2555). On such a line it would give the character's voice to the narration too.

**Measured, Amber chapters 2–7, with Cast 1.8.0's answers:**

| Rule | Takes | Fewer than today | Median bytes | p90 | Longest |
| --- | --- | --- | --- | --- | --- |
| Today, one per span | 4,556 | — | 40 | 104 | 625 |
| Merged, cap 400 bytes | 2,631 | 42 % | 57 | 223 | 625 (one span) |
| Merged, no cap | 2,550 | 44 % | 55 | 220 | 1,415 |

The spans of a block tile it, with no text between them (2,584 adjacent pairs out of 2,584, **measured**). So a passage's range is the union of its spans' ranges, and its text is exactly what the reader shows.

**Why 400 bytes (proposed).** The cap adds only 81 takes in six chapters, but it bounds the longest highlight and the longest stretch to repeat when a take must be made again. **Unknown:** whether Supertonic's fall in energy over a 400-byte take sounds worse than over one sentence. The owner heard passages of up to 174 bytes. Verification renders Amber's longest passages for a listen before the app moves.

### Identity, pauses and the Script

**Proposed:**

- A passage of one span keeps today's utterance id, `key({chapter, span, block, range})`. A merged passage's id is `key({chapter, spans: [span ids in order], block, range})`. (Amended while planning: the ids of unmerged lines, and the Conductor's test fixtures that use them, stay as they are.)
- `pause_after_ms` stays 250 at the end of a passage. There is none inside it: the take carries Supertonic's own pauses between sentences. Where a span is cut at a language change, its parts keep today's rule (no pause inside the span, 250 at its end).
- The Script's shape does not change: an utterance still has one block, one range and one text. The schema needs no change.

### The planner replaces the sentence plan

**Amended while building (2026-11-29, awaiting the owner's ratification):**

- Passages are planned under a required feature, `conductor.passages.v1`, on `conductor.plan` and `conductor.plan_window`. The app asks for it on every planning request (`PlanSemantics`), so every book is in passages.
  - Without the token, the Conductor plans one utterance per span as before.
  - Why: the contract's script-windows vectors (`whisperbook-contracts` `conformance/script-windows.json`, 10,698 lines, copied into the Conductor's tests) pin that sequence on a six-sentence narrator chapter, which passages collapse to two. 17 Conductor tests read them. Re-authoring that corpus is much larger than a flag.
  - Cost: a dead sentence path stays in the Conductor, and a host that leaves out the token on `conductor.plan` silently gets sentences.
- The contract documents the feature (`docs/script-windows.md#passages`). Its oracle learned the rule, and two vectors group the existing chapters (6 -> 2, 8 -> 7). The Rust Conductor and the Python oracle both match them (`whisperbook-contracts` `feature/passages` `8ab1674`).

**Proposed (as approved):**

- ~~`conductor.plan` and `conductor.plan_window` always plan passages. The sentence plan is removed, with no feature to ask for it.~~
- The plan key's semantics become `whisperbook.conductor.plan_window.v2`, so a cursor or window left from the sentence plan fails loudly instead of binding the new one. Windows still concatenate to exactly `conductor.plan`'s sequence, tested as today.
- The app's `WindowInputRegistration.kt` and the Conductor's fragment adoption (`authority_windows.rs`) compute the plan key with `v2`.
- A story restart rebuilds the book with the passage plan, as any import. Its corrections were made on passages, so they replay onto the same passages.

### Voice: trim the silence, time a passage

**Measured:**

- Voice refuses to time a take of more than one sentence (`unsupported_timing`, `whisperbook-voice/src/lib.rs`, `fn timing`).
- The app times every take and passes the timing to the Conductor's `adopt_take` (`PreparationService.kt`). Nothing in playback reads the timing intervals.
- System-voice takes are timed by Voice too, under the same pin.

**Proposed**, in a new Voice release:

- **Trim.** A Supertonic take is cut to 40 ms before the first sample, and 40 ms after the last sample, above 1 % of the take's peak. This is what the chosen sample used. The trim happens in `voice.synthesize`, so the take, its duration screen and its timing all see the trimmed audio.
- **Timing.** A take of several sentences gets one interval per sentence. The sentence cuts are the ones `single_sentence` already recognises. The frames are shared out by each sentence's character count over the trimmed take. The timing records `method: "sentence-share-estimate"`, `confidence: 0.0`, `granularity: "sentence"`.
  - This keeps the timing contract as it is, and leaves option 2 open.
  - The alternative is a new granularity, `passage`. That changes the contract in three repositories for a value nothing reads.
  - A one-sentence take is timed as today.
- **Duration screens.** Voice's screen (too short above 28 characters per second) and the app's neural screen were calibrated on padded takes. Trimmed takes are faster per second. Verification runs Voice's screen and both of the app's (`NEURAL` and `SYSTEM_SPEECH`) on Amber's passages. A bound moves only if it flags a take that sounds right.

### The app

**Proposed:**

- **Bundle the newest of every module:**
  - Cast 1.8.0 (`fix/speech-tags`);
  - the new Conductor and Voice;
  - Document as it is.
- **Move the pins.** `VoiceRouting.defaultAdapterVersion` names the new Voice version, for `voice` and `voice-fr` together: both are the one `libwhisperbook_voice.so`.
- **Reader.** It needs no change in behaviour. It builds a paragraph from the utterances in it and highlights by utterance id. Comments that say "sentence" for a line are corrected.
- **Version.** The app's version is bumped with each commit.
- **Unknown:** how many of the app's "leave out" pieces disappear. The owner's Amber book holds 7, all punctuation-only (`?”`, `... `, `“`). A piece with the same speaker as its sentence now joins that sentence, and so has letters to read.

### Erasing the previous data

**Proposed:**

- No migration code. Before the new APK is installed, the books on the phone are deleted with the app's own Delete. That removes their audio, state and journals, and keeps the downloaded packs and the settings.
- The owner then re-imports *The Chronicles of Amber* from its file.
- The install on the phone waits for the owner's go-ahead, with the list of what will be deleted.

### The Companion

**Measured:** the Companion runs each module's binary, which its config names with an adapter version (`whisperbook-companion/src/lib.rs`, `check_adapter_version`). It refuses any other version, with no fallback.

**Proposed:** no Companion code change. The new Voice and Conductor are built for the server, and the Companion's config names them. Deploying to the server waits for the owner's go-ahead. Until then, a book routed to the server fails at its first Voice request, with "unsupported_profile".

## Verification

**Proposed:**

1. Unit tests first in each repository:
   - the merge rule, cap, identity and pauses;
   - windows equal to the plan;
   - trimming bounds and passage timing.
2. On the Mac, replay Amber chapters 2–7 through the new Conductor and Voice, with the phone's Cast output already in the scratch store:
   - takes and lengths should match the table above;
   - no passage may mix speakers, blocks or languages;
   - the duration screens on every take.
3. Render chapter 3, and Amber's ten longest passages, for the owner to hear against sample 3.
4. The Android build and its unit tests. Then, on a throwaway emulator with the system voice:
   - an import is planned in passages, prepared and played;
   - a speaker correction on a passage;
   - a restart that keeps the position.
5. Installing on the phone, and deploying to the server, each wait for the owner's go-ahead.

## Repositories and branches

**Proposed:** one branch per repository, in worktrees under `wb-worktrees/`, each pushed to its private remote after each commit:

- Conductor: from `main` (1.4.8), release 1.5.0.
- Voice: from the newest line. `release/1.1` (1.1.5) and `main` (1.1.0) have diverged; the plan finds which one the app bundles and brings the other's changes in.
  - **Amended while building (awaiting ratification):** the app bundles 1.1.5 (`4660917`, `feature/gendered-voices-rebased`, the voices by gender). Voice 1.3.0 is that line plus the passage work (`feature/passages-1.1.5` `8b5f6c0`). `main`'s changes, block-language reading and the unmerged 1.2.0 fixes, are not brought in; the app uses none of them, and merging the two diverged lines is its own job. A first build on `main`'s line (`feature/passages`) lacked the gendered voices; it now reports `1.3.0-superseded` and must not be deployed.
- Android: from `develop` (1.8.7).
- Cast: `fix/speech-tags` (1.8.0), already pushed.

Nothing is merged without the owner's word.

## Left to the builder

- The exact Voice version number.
- The order of the repositories in the plan. Conductor and Voice are independent; the app needs both.
- The names of the tests.
