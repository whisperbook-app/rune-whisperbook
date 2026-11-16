# Overnight report, night of 2026-11-14 to 2026-11-15

Author: the design-review session, working under "make the right call". Status: for the project owner to read and overturn where needed.

**State:** every change from the hand-off (C1 to C12) that could be done without a download or a device is implemented on local `handoff/*` branches, tested, and run end to end on two real novels. As of the morning of 2026-11-15 nothing was merged or pushed and the seven main checkouts were untouched; since then the contract branch alone has been merged into its `main` (see item 3). Left: your decisions below, real audio, a device run.

This report supersedes the status column of `2026-11-14-v1-gap-list.md`.

## Ownership from 22:35 on 2026-11-15

The other session was Codex Desktop, working in these repositories by mistake: the owner was comparing two models from the same instructions and believed it used another folder. The owner stopped it and gave this instruction: the Claude session takes ownership and applies only what was discussed with the owner in this session, unless Codex came up with a better implementation or design.

What Codex committed on 15 November, and the verdict. Everything listed is already merged with the hand-off work and passes both sets of tests; nothing is removed.

| Codex's work | Where | Verdict |
| --- | --- | --- |
| Performance work with frozen-output tests: verified-input caches, borrowed readings, no state clone per command, moved snapshot DOMs | cast (2 commits), conductor (6) | Kept. Where it overlapped a hand-off mechanism, Codex's is the one now in use (one cache of verified inputs for cast acceptance; one for voice inputs; indexed rules in cast, which made slice analysis about 30 times faster on the French chapters). |
| PDF import in batches with progress and cancellation | document, Android | Kept. Outside what the hand-off covered. The Android part has not run on a device in this session. |
| Script windows, bounded `head`/`page`, bounded acknowledgements, pending planning target, utterance anchor | contracts (4), conductor (3) | Kept, and extended by the accepted design: it answers the reply-size and per-command-cost problems this report listed as open. |
| Identity "only when separately negotiated" | contracts | Replaced by what was decided here: identity is turned on per book (record 0018). |
| The planner must verify granted nested inputs and not advertise dereferenced grants | conductor tests | Combined with the hand-off's rule (payload references only) into a rule neither wrote. To be settled by the owner of the code, with measurements. |

Codex's unfinished work is kept on branches named `codex/unfinished-2026-11-15`, created without touching the checkouts: 38 files in `whisperbook-android` (the app's move to script windows, version 1.1.0 / code 10, last written 22:10) and 7 files in this repository (packaging scripts, `workspace.json`, the PDF import note, three tests). Neither was built or run here.

## Night of 2026-11-15 to 2026-11-16: second night run

The owner's instruction at about 23:50: keep working through the night and defer every decision that needs approval. Nothing is merged into any `main`, nothing is downloaded and nothing is pushed during this run.

### What the night produced

Three pieces of work, each on its own hand-off branch. "Proof" below means I ran it myself; an agent's own report is not counted.

**1. The app's screens** (`handoff/android-windows` in the Android repository, head `930e3e1`, version 1.2.0 / code 11). Codex's unfinished window work, merged with the hand-off's three Android changes, with its single screen replaced by the design the owner approved on 2026-11-15 (sixth version: one typeface for tired eyes, the spoken sentence at full ink and the rest one step softer, a light day theme and a true-black night theme). The design canvas is private to the owner.

- Proof: 120 unit tests, 0 failures; lint 0 errors; the debug app builds offline. I looked at every designed screen in day and night (home, reading, who is speaking, contents, people, settings) from the sample story, and they match the approved canvas apart from the typeface (system serif until Literata is installed).
- Proof: a real import. The app, with the seven native libraries copied from the main checkout's untracked folder, ran on a throwaway emulator created and deleted for this run (not the phone, not `emulator-5556`, and nothing removed from `Pixel_10_API_37`, which was too full). A 428-word authored story with three chapters went in through "Add a story" and the system file picker; the reading screen showed the real text, Contents listed its entries, the home screen showed the book, in day and in night, with no crash in the log.
- Screens of that run: [adding a story](assets/2026-11-16-real-import/add-a-story-day.png), [the reading screen](assets/2026-11-16-real-import/reading-day.png), [contents](assets/2026-11-16-real-import/contents-day.png), [home at night](assets/2026-11-16-real-import/home-night.png).
- Not proved in that run (**proved later on 2026-11-16, see item 3 of the deferred list**): real preparation and playback. Tapping listen stops at "this story needs its voices", and a voice pack is a download. So the pace control, hearing a person's voice, the speaker sheet on a real line and every undo have only been seen with sample state. No instrumentation test was run. Nothing ran on a phone.
- Seen in the real run and left for a decision: the book is named after its file (`the-lamp-keeper`), not after the title in its text; a leading section holding only the title line is called "Document" and counted as chapter one; tapping a line before any audio exists opens nothing.
- Changed after the real run: the "needs voices" message still had the earlier wording and named a screen that no longer exists by that name. Wording only.
- Left out of the build because nothing behind it exists yet: "Prepare the whole book tonight", the "same person?" card, "most likely" in the speaker sheet, a description of each person's voice, the "finished" state on the shelf.

**2. Language and slice analysis in window books, contract** (`handoff/window-language` in the contracts repository, two commits on `main` `08aae7e`: `0b9c5a9` and `8c6923f`). Written and verified; merged into `main` on 2026-11-16, see item 1 of the deferred list.

- Proof: the validator passes 3,079 checks on `8c6923f` (2,929 on `0b9c5a9`). The agent reports that the two older validators also pass on the new tree (2,407 and 2,942); I did not re-run those two.
- `8c6923f` ("round 7") exists because the first implementation showed where the proposal was silent or wrong. It writes down the six rules listed under item 1 of the deferred list, each with vectors, and replaces the hand-written example of a window flow with the real program's output: the hand-written head claimed no cast, no accepted artefacts and no work for a flow that has all three, and its adoption command could not have been accepted (it did not grant the source text).
- Not fixed, found on the way: the version-1 example of a window flow (`examples/script-windows`, written by Codex) has the same two defects. The validator does not check them.

**3. Language and slice analysis in window books, conductor** (`handoff/window-language` in the conductor repository, from `main` `a542616`, head `90212f9`, package 1.3.0). Merged into `main` on 2026-11-16, see item 1 of the deferred list.

- Proof: format and lints clean; 266 tests pass, 0 fail, 3 ignored (243 before). The vector file the tests read is a byte copy of the contract's at `8c6923f`. A contract check of the real program's output passes 51 schema validations for one window flow (plan, adopt, record the voice, read the head and its pages). On a frozen build (`r14`) the end-to-end scenarios give the same four notes as before, and both novels (12 chapters each, English and French) give 0 errors and the same results as the reference runs, timings aside: the only differences are the per-book identity switch the harness now sends (24 snapshot revisions one higher, two session fields added). Wall time is in the same range as the reference (English 206 s against 243 s, French 1,018 s against 1,042 s; other builds were running, so this is not a measurement).
- The agent executed 42 of the 46 vectors of the first commit against the real code, and the round-7 vectors after it; the four left out ask what a processor without the features answers, which this processor can no longer be asked.
- Still refused in a window book, as agreed: choosing a cast processor, adopting an analysis, turning identity on, merging and separating characters. That is step 3 of the design and has not started.

### Deferred to the owner, in the order I would take them

1. **Merge the window-language contract** (`8c6923f`) into the contract `main`, then the conductor branch (`90212f9`) into the conductor `main`. **Contract merged on 2026-11-16 on the owner's instruction ("Yes, merge"):** `main` of `whisperbook-contracts` fast-forwarded from `08aae7e` to `8c6923f` (two commits, no merge commit, not pushed; the repository has no remote; the checkout was clean). On merged `main` the validator passes 3,079 checks, and the end-to-end scenarios give the same four notes with the new conductor build (`r14`) and with the conductor currently on its `main` (`r13`). **Conductor merged on 2026-11-16 on a second instruction ("Yes, merge", in answer to the question about the conductor branch):** `main` of `whisperbook-conductor` fast-forwarded from `a542616` to `90212f9` (five commits, no merge commit, not pushed; the repository has no remote; the checkout was clean before and after). On merged `main`: format and lints clean, 266 tests pass, 0 fail, 3 ignored, and the vector file the tests read is byte for byte the contract's at `8c6923f`. The build ran with its output folder outside the checkout. The frozen build `r14` was made from this same commit, so its end-to-end and two-novel results stand for `main`; I did not run them again after the merge. Six rules in the contract go beyond what was discussed and were written as proposals:
   - recorded voice capabilities do not block the first window;
   - a whole Script of version 2 is accepted for a chapter that has no windows (the text already said so; no vector beyond the general one);
   - `request_work` in a window book accepts the three input tokens;
   - the head of a window book over a version-1 reading reports the voice policy only once capabilities are recorded, over a version-2 reading always;
   - under `supported` every chapter with a Script has a `read_as` count, zero included. The merged conductor already did this; the validator's formula said otherwise and no vector tested it;
   - the order of refusals when a manifest fails several adoption checks at once: unsupported, versions that disagree, the state of the book (`conflict`), then content. This is the one rule that changes what the validator asserted before: it follows the released code. Read "Order of refusals" in `docs/script-windows.md` first.

   My recommendation is to accept all six: each either removes an order-dependence, keeps old bytes stable, or makes the text say what the released code does.
2. **Download the design's typeface**, Literata (two files, SIL Open Font Licence, from the Google Fonts repository; sizes not checked). Until then the app uses the system serif.
3. **Download one voice pack onto an emulator** so that preparation and playback can be run with the new screens. This is what stood between the Android branch and a merge. **Decided 2026-11-16 ("Yes, download"), and run the same day; recorded on the Android branch (`0bf76bc`, documentation only, the build is still 1.2.2 / code 13).**
   - What was downloaded, and where: only the English pack, "Neural voices" (pack `supertonic3-int8-2026-05-11`, seven files, 145,295,768 bytes, Hugging Face `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` at a pinned revision), fetched by the app itself onto a throwaway emulator that was deleted afterwards with the pack on it. Nothing was saved on the Mac except the 60 recordings the app produced, in the session's scratch folder. The French pack and the character-understanding pack were not downloaded. The phone was not addressed.
   - Proof, by hand through the app's own screens: the app installed and verified the pack ("Installed and verified · 145.3 MB · ready offline"); `the-lamp-keeper.txt` went in through the file picker; preparation recorded 60 of 60 passages in about two minutes; Play went through all 60 in order and stopped by itself; the page followed the voice; no crash.
   - Proof, the recordings: all 60 match their SHA-256 and length, are mono 16 bit 44,100 Hz, 174.4 seconds in all, with the loudness and pace of speech, none silent, none clipped. **Not proved: that the words spoken are the words written.** Nobody listened and no speech recogniser was run; the emulator ran without sound.
   - Proof, automated, with the pack installed: `PlaybackAcceptanceTest` 4 of 4 and `WindowPlaybackAcceptanceTest` 4 of 4.
   - Screens: [the pack installed](assets/2026-11-16-voice-run/voice-pack-installed.png), [reading while it plays](assets/2026-11-16-voice-run/reading-while-playing.png), [the end of the story](assets/2026-11-16-voice-run/end-of-story.png), [the shelf after the end](assets/2026-11-16-voice-run/shelf-after-the-end.png).
   - **Found, and fixed the same day after a go-ahead ("Yes, fix it"), see the next bullet:** a story heard to its end looks like one never started. The reading page says "The storyteller speaks next · Not ready yet" and the shelf says "Shall we begin?" and "Not ready yet." with "Begin the story", although every passage is recorded and was heard; Play starts the book again from its first passage. The screens have no "finished" state: ready audio is measured from the listener's place onwards, and the shelf found no saved place after the last passage (why was not established before the emulator was deleted).
   - **The end of a story, fixed on the Android branch (`cdb8909`, 1.2.3 / code 14; merged into the Android `main` the same day, see "Merging").**
       - Cause, read in the conductor's source: when the last line of the last chapter is heard through, the conductor clears the saved place, and it does not publish its own "completed through" mark. The screens read "no saved place" as "never started".
       - Rule in the app: a story is finished when no place is saved, the last line read aloud was heard through, and no later chapter still waits for its script. Skipped lines do not count against the end.
       - What the listener sees: the shelf asks "Shall we hear it again?" with "Heard to the end." and "Hear it again"; the player reads "The end of the story · Play to hear it again"; Contents shows the last chapter as heard. Screens: [shelf, day](assets/2026-11-16-end-of-story/shelf-day.png), [shelf, night](assets/2026-11-16-end-of-story/shelf-night.png), [reading page](assets/2026-11-16-end-of-story/reading-day.png), [contents](assets/2026-11-16-end-of-story/contents-day.png).
       - A second defect seen in the same run and fixed with it: after preparation the book's title line was drawn struck through, like a line the listener left out. It is shown plain.
       - Proof: 140 unit tests (13 new, 7 seen failing first), lint 0 errors. On a third throwaway emulator, with the emulator's own system voice and **no voice pack or download** (neural narration switched off in Offline models): a short two-chapter book was imported, prepared, played to its end; the screens read as above in day and night, still after a forced restart of the app; hearing it again clears the state and the second end brings it back; no crash. `BookTitleAcceptanceTest` and `ReadingViewsAcceptanceTest` pass on this build.
       - **Not covered, for a decision:** a long book (a chapter of more than 64 passages) is opened one part at a time, and that view cannot tell whether the book's last line was heard, so it still looks never started after its end; for the same reason a finished book that is not the open one still reads "not started" in the shelf list. The conductor knows the fact and hides it; publishing it in the book's head is a conductor change, and the conductor library for Android would have to be rebuilt.
       - Not run for 1.2.3: the two playback test classes (they require the neural pack, deleted with the earlier emulator), a phone.
   - Also seen: chapter headings are not spoken (known, see item 4), so a listener gets no audible sign of a new chapter; the download button reads "Resume download" while the download runs; the notification prompt appears at the first press of the headphones button, and declining it did not stop preparation or playback.
   - Still not run: a phone, a French book, character understanding, the other instrumentation classes.
4. **How a text file gets its title and its first chapter** (the two findings of the real import above). My recommendation: take the title from the first line when it stands alone, and do not count a title-only section as a chapter. It belongs in the document module, not in the screen. **Decided 2026-11-16 ("Yes, do that"). Chapter half done on `handoff/text-title` in the document repository (`8404faa`, from `main` `9bb8f6d`, package 1.3.0). Title half done the same day after a second go-ahead ("Yes, add it"), on three branches; see the last bullets. All three are merged (the Android branch on 2026-11-16, see "Merging").**
   - What the code showed: every heading opens a chapter, and whatever stands before the first heading becomes a chapter named "Document". An EPUB title page is already kept as `furniture`, which joins the first chapter and is not read aloud (headings are not read aloud either).
   - The rule, from adapter 1.3.0 and in plain text only: the first block is `furniture` when it is one unbroken line of narration of at most 100 characters, not closed by `. ! ? : ; ,` or an ellipsis, and directly followed by a heading. It keeps its text and its place. Anything less certain stays content, because a line wrongly taken for a title would silently leave the narration.
   - Proof: 13 new tests, each written and seen failing or guarding first; every condition of the rule was removed in turn and a test failed for it (one condition no test could reach was deleted). Module total 71 pass, 0 fail (58 before); format and lints clean; the module's contract check passes. The story of the real import gives 3 chapters under 1.3.0 (title first in "Chapter 1", as furniture) and the earlier 4 under a request pinned to 1.2.0. The reading books of both novels and of the end-to-end texts are byte for byte the same under 1.2.0 and 1.3.0, versions 1 and 2. End-to-end scenarios on a frozen build `r15` (this document build, the other three as `r14`): the same four notes. The two-novel run was not repeated: its document output is unchanged, only the adapter version in the keys differs.
   - Versioning: output bytes change, so the adapter is 1.3.0 and the rule is decided by the pinned version, like the two rules of 1.2.0. The profile list has three entries now (1.3.0, 1.2.0, 1.1.0); nothing was dropped. The end-to-end harness assumed "prior" meant the entry after the current one; it now picks the newest entry that lacks block language (same four notes on `r14` and `r15`).
   - **The title on the wire (2026-11-16, "Yes, add it").** Where it lives is my choice: an optional top-level `title` in the reading book. The reason is a fact I found, not a preference: the schema of the reading book is open at its top level, cast ignores members it does not know there, and the conductor reads it as a value and copies it when it writes a projection. So no reader had to change, and no feature token was added. The conductor and cast are untouched.
     - Contract, `handoff/book-title` (`582a055`, from `main` `8c6923f`). **Merged on 2026-11-16 on the owner's instruction ("Merge contract first"):** `main` of `whisperbook-contracts` fast-forwarded from `8c6923f` to `582a055` (one commit, no merge commit, not pushed, no remote; the checkout was clean before and after). On merged `main` the validator passes 3,115 checks, and the end-to-end scenarios give the same four notes with the title build (`r16`) and with the builds on the other mains (`r14`). What the branch holds: the field (one line, no surrounding white space, at most 300 code points), 5 accepted and 12 rejected values against both example reading books. Validator 3,115 checks (3,079 before); the new check was seen failing before the schema changed.
     - Document, `handoff/text-title` (`63a96d4`). **Merged on 2026-11-16 on the owner's instruction ("Yes, merge", in answer to the question about the document branch):** `main` of `whisperbook-document` fast-forwarded from `9bb8f6d` to `63a96d4` (two commits, no merge commit, not pushed, no remote; the checkout was clean before and after). On merged `main`: format and lints clean, 76 tests pass, 0 fail, and the module's contract check passes against the contract `main`. A release build of `main` is byte for byte the frozen `r16` binary, so the end-to-end and novel results of `r16` stand for `main`. The build ran with its output folder outside the checkout. What the branch holds: from adapter 1.3.0 the title line is also the reading book's `title`, in both artefact versions; a book without such a line has no `title` member. Module total 76 pass, 0 fail; the three tests that need the field were seen failing first.
     - Proof across modules, on a frozen build `r16` (this document build, cast, conductor and voice as `r14`) against the contract branch: the end-to-end scenarios give the same four notes, both with the usual texts and with a title line added to them. In the titled run 23 reading books carry the title (versions 1 and 2), all valid against the new schema, and the 3 projections the conductor wrote keep it. No contract vector covers "a projection keeps the title"; that is observed, not specified.
     - Android, `handoff/android-windows` (`b1707ea`, 1.2.1 / code 12; see the next bullet for 1.2.2): the import keeps the title in the book record, and the shelf, the contents page, the story settings and the playback notification show it, falling back to the file name. 123 unit tests, 0 failures (120 before); lint 0 errors. On a throwaway emulator the new reading-view test fails on a build without the change and passes with it, and the class's four tests pass, one of which imports a text through the native processors.
     - **Shown on a throwaway emulator with a real import (2026-11-16, after the owner approved one download).** Captures: `assets/2026-11-16-book-title/` (`home-day`, `home-night`, `contents-day`, `reading-day`). The shelf and the cover say "The Lamp Keeper", the contents page names the book and lists three chapters, the reading page shows the title line, then "Chapter 1" once, then the text. A book with no title line still shows its file name.
       - The download: `rust-std-1.99.1-aarch64-linux-android.tar.xz`, 30,404,588 bytes, from `static.rust-lang.org`; its SHA-256 matches the publisher's; only its library files were unpacked (its install script was not run). It is kept in `wb-worktrees/.toolchains/`.
       - The Homebrew compiler cannot use it (it refuses a standard library built by "another" compiler, because its version text carries "(Homebrew)"). So the document module was compiled as a static library by the official 1.99.1 compiler in the local `rust:1.99-trixie` container, with no network, and linked with the installed NDK. The result has the same three exported symbols, system libraries and 16 KB alignment as the library it replaces, which is kept aside.
       - **The real run found two defects the unit tests could not, both fixed on the Android branch (`20c91c6`, 1.2.2 / code 13):** new imports pinned document 1.1.0, so they could never have had a title, whatever library was installed (they pin 1.3.0 now, and the bundled library must be 1.3.0 or later); and the reading page showed the title line under the chapter's opener and printed the heading twice (what stands before a chapter's heading now stands before its opener; this also covers an EPUB title page). 127 unit tests, 0 failures; lint 0 errors. On the emulator the import test fails on a build that pins 1.1.0 and passes on this one; the reading-view class passes (4 tests).
       - **A correction:** I first wrote that the app's prebuilt document library was 1.2.0. It is older: it has no block-language code at all. Its exact version is not established.
       - Not run then: preparation and playback (run later that day, item 3 above), the other instrumentation classes, a phone. The companion host was not checked against a document profile pinned to 1.3.0.
     - Not done: titles from EPUB and PDF metadata; letting the listener rename a book.
   - Limits written in the module's README: a title of several lines (title, then author) still forms a "Document" chapter; the chapter's name on the line below "Chapter 1" is narration, so the contents list says "Chapter 1" and the name is read as a sentence.
5. The rule neither session wrote for which inputs the planner verifies.
6. Whether switching a book to identity should stay stricter than the identity rules themselves.
7. The two unconfirmed points of record 0017 (the French pack installed separately; the Tom voice kept off hosted services).
8. Merge the documentation branch of this repository (`handoff/design-review-2026-11-15`).
9. One small function left for the owner on purpose (learning mode): which greeting the home screen shows at which hour (`ui/Greeting.kt` in the Android branch).

Not asked again: nothing was merged into any `main`, downloaded or pushed during this run. The throwaway emulator is deleted; the spare emulator and Codex's are as they were found.

## Yours to decide

1. **Licence position on the French voice.** The Piper runtime carries GPL eSpeak-ng and the "Tom" voice is AGPL. **Decided 2026-11-15: both voices stay and the French pack is distributed as a GPL component** (record 0017). The Android French manifest is corrected on the hand-off branch (`9f06042`).
2. **Decision record 0016** (a passage the book voice cannot speak is read in the book language, explicitly). **Decided 2026-11-15: accepted by the owner.** A French book is read with a French accent, quoted passages included.
3. **Merging.** **Android merged 2026-11-16 on the owner's instruction ("Yes, merge", to the question that named the 38 uncommitted files):** `main` of `whisperbook-android` fast-forwarded from `d62fcd9` to `cdb8909` (13 commits, no merge commit, not pushed, no remote); application 1.2.3 / code 14. The checkout held the other session's 38 uncommitted files (16 modified, 22 new). Each was checked byte for byte against snapshot commit `1d89258` just before the merge and matched; they were then set aside in a labelled stash, not deleted, and the stash is still there. Of the 38, 32 are identical on merged `main`; the other 6 (`README.md`, `VERIFICATION.md`, `app/build.gradle.kts`, `MainActivity.kt`, `NativeComposition.kt`, `PreparationService.kt`) were changed by later commits of the branch, and their snapshot copies stay in `1d89258`. No ignored file was in the way. On the merged commit: 140 unit tests, 0 failures; lint 0 errors, 7 warnings. The ignored native library folder of that checkout still held the earlier document library (`dc3a5e8a198eb10e`), which the 1.3.0 pin of `main` refuses; **on a second instruction the same day ("Yes, copy it") the 1.3.0 library (`031ddf396dbc0881`) was copied there.** The earlier one is kept, byte for byte, in `wb-worktrees/.targets/document-android-container/replaced-library/`. The seven libraries of the main checkout are now identical to those of the hand-off worktree whose build ran on the emulators; the checkout is still clean, since the folder is ignored. No build was made in the main checkout itself. **Contracts merged 2026-11-15 on the owner's instruction** (the other session has since started new, uncommitted schema work on top of it in that checkout)**:** `main` of `whisperbook-contracts` fast-forwarded from `c01997e` to `a68152b` (five commits, no merge commit, not pushed; the repository has no remote). The three validations pass on merged `main`. **Voice merged the same day, also on instruction:** `main` of `whisperbook-voice` fast-forwarded from `936928d` to `5ae2cd0` (three commits, not pushed, no remote); 77 tests pass and 5 are ignored on that commit. The other four branches are not merged. **Document merged the same day, on instruction, after a rebase onto its `main` (`50ec49d`, the other session's PDF batches):** `main` of `whisperbook-document` fast-forwarded to `9bb8f6d` (six commits, not pushed, no remote). The rebase met a collision: both sides had named their release 1.1.0. The branch is now adapter 1.2.0, with 1.1.0 as the prior version it still accepts and 1.0.0 refused, as `main` already refuses it. The head before the rebase is kept as `handoff/block-language-pre-rebase` (`248d4cb`). The other session kept committing to cast, conductor and Android during the day (performance work with frozen-output tests, large-PDF import). For those three, `main` is merged into the hand-off branch instead of rebasing commit by commit: one conflict resolution against the final state of both sides, and `main` still fast-forwards to the result. State on the afternoon of 2026-11-15:
   - **Conductor: merged into the branch (`9bfc102`), not into `main`.** At 15:10 the other session had uncommitted work in the conductor `main` checkout (five files changed, two new), so git refused the fast-forward and nothing was changed there. The branch has to take that work in once it is committed. With the merged build the end-to-end scenarios give the same four notes and the English novel the same results as before. Three conflicts. A command applies to its owned state as on `main`; the snapshot is built as on `main` with the identity proposals and voice language policy added. `main`'s two frozen oracles were copies of its old code and are brought up to the branch's pre-merge code, so they still hold the new paths to the old bytes. Package 1.1.0, planner execution identity still 1.0.0. Backup: `handoff/slices-and-language-pre-rebase` (`cfc1305`).
   - **Android: merged into the branch (`2b90256`), not into `main`.** One conflict, in the import path. App version 1.0.4 / versionCode 10. Android `main` now requests Document 1.1.0, which the merged document library still serves with the old output. Backup: `handoff/take-check-pre-rebase` (`9f06042`).
   - **Cast: merged into `main` (`a54b1a0`, fast-forward, 15:25, not pushed).** An agent combined the two reworks; I re-ran its checks. Whole-book analysis goes through `main`'s verified input session and indexed rules; slice analysis keeps reading only what it names; there is one rules implementation with a mode. Neither side's test files changed, except one line of one `main` test (`read_json` to `read_closure`, the transitive read under the branch's name for it). 84 tests pass, 1 ignored (`main`'s large-shape diagnostic, run once by the agent: same digest as `main`). The agent's differential run on 12 chapters of both novels found byte-identical output against `main` (whole-book) and against the branch (slices), and slice analysis became faster (99 s to 3.4 s on the French chapters). Package 1.1.0, execution profile still 1.0.0. With that build the end-to-end scenarios give the same four notes, and both novels (12 chapters each) give the same results as before, timings aside, with 0 errors. Backup: `handoff/chapter-slices-pre-rebase` (`61acfdc`).
   - **Conductor, second round: merged into the branch (`2b09729`), not into `main`.** The other session's `194bc63` (a command-local cache for cast anchors) is combined with the identity-based cast acceptance: one cache, the other session's, serving the branch's evidence resolution. No oracle or test body changed. The agent restored three lookup behaviours that my speed-up commit `dc3d404` had changed without meaning to (first of two mentions with the same id wins; a non-string mention id still matches; a malformed source-map row of another block is ignored). 151 tests pass, 1 ignored; my re-run agrees. End-to-end scenarios and the English novel unchanged.
   - **Conductor, third round: merged into the branch (`43c7eed`), not into `main`.** At 15:44 the other session landed script windows (`5116d0a`, about 3,750 lines, package 1.1.0): bounded planner output, `head`/`page` reads with snapshot version 3, bounded command acknowledgements. It solves, by another route, the reply-size and per-command-cost problems listed below, and it overlaps this branch's design, not only its code. The merge is a union with no cross-product, behind one gate (the book has windows or it has not): a book without windows behaves as on the branch, a window book as on `main`. No test file of either side changed; four tests were added for the boundary. 180 tests pass, 1 ignored; my re-run agrees. Against the current contract `main` (`f539f3d`, which now carries the other session's window schemas on top of round 4) the end-to-end scenarios give the same four notes; the English novel is unchanged (the agent's run). Package 1.2.0, planner execution identity still 1.0.0. **At 16:21 the conductor `main` checkout again held uncommitted work by the other session (nine files), so `main` was not moved, and its next commit will need a fourth round.** I stopped there: see "Window books" below.
4. **The unused `network_allowed` flag.** The conductor stores it, nothing reads it, and the contract requires it without defining it. The real offload consent is in the Android app. **Decided 2026-11-15: deprecated, not removed.** Removing a required field needs a new snapshot version and a breaking command change; the contract now says the flag carries no meaning and schedules its removal for the next snapshot version. `power_connected` is also stored and never read; it is left as it is.
5. **The 145 MB Gradle distribution** an agent's build downloaded into `~/.gradle/wrapper/dists/gradle-8.13-bin` without your go-ahead. **Decided 2026-11-15: kept.**

## Branches

All under `/Users/chakib/Documents/code/ai/wb-worktrees/`. Test counts are from my own runs.

| Module | Branch | Head | Tests |
| --- | --- | --- | --- |
| Contracts | `handoff/contract-round-4` (on rounds 3, 2 and wave 1) | `a68152b` | Extended validator 1,735 checks; original validator on this tree 496; original examples against these schemas 389 |
| Document | `handoff/block-language`, rebased on `main` `50ec49d` | `9bb8f6d` | 58 pass, `main`'s 7 PDF batch tests included; lints and format clean; contract check passes against merged contracts |
| Cast | `handoff/chapter-slices`, with `main` `46852a1` merged in; now `main` | `a54b1a0` | 84 pass, 1 ignored (`main`'s large diagnostic); lints and format clean |
| Voice | `handoff/utterance-language` (on `handoff/take-check-and-dashes`) | `5ae2cd0` | 77 pass, 5 ignored (need model files) |
| Conductor | `handoff/slices-and-language`, with `main` `39c5492` merged in, plus identity per book | `a542616` (now `main`) | 243 pass, 3 ignored (the open gap below, and two benchmarks of the other session); lints and format clean |
| Contracts (new) | `handoff/identity-per-book`, from `main` `f539f3d`, with `0b27978` merged in | `08aae7e` | Validator 2,357 checks (`main` alone: 2,121) |
| Android | `handoff/take-check`, with `main` `d62fcd9` merged in | `2b90256` | 47 unit tests; device tests compile; never run on a device |
| Android (new) | `handoff/android-windows`: Codex's snapshot `1d89258`, `handoff/take-check` merged in, the designed screens, the book's own title, the end of a story; now `main` | `cdb8909` (1.2.3) | 140 unit tests; lint 0 errors; for 1.2.2: real imports, then preparation and playback of a whole book with the English voice pack and two playback test classes, on throwaway emulators; for 1.2.3: the end of a story seen on a third throwaway emulator with the system voice, and two test classes; no phone run |
| Contracts (new) | `handoff/window-language`, from `main` `08aae7e`; now `main` | `8c6923f` | Validator 3,079 checks |
| Conductor (new) | `handoff/window-language`, from `main` `a542616`; now `main` | `90212f9` | 266 pass, 3 ignored; lints and format clean; contract check of real output 51 validations |
| Document (new) | `handoff/text-title`, from `main` `9bb8f6d`; now `main` | `63a96d4` | 76 pass; lints and format clean; contract check passes |
| Contracts (newest) | `handoff/book-title`, from `main` `8c6923f`; now `main` | `582a055` | Validator 3,115 checks |

Voice and Android were not changed after wave 2; the voice count was re-run at the merge. After the document rebase the end-to-end scenarios give the same four notes and the English novel gives the same results as before, timings aside (frozen builds `r7`).

## Window books: the open design question

The other session's script windows and this hand-off's conductor features now sit side by side on `handoff/slices-and-language`, and do not combine. This is the owner's decision, not a merge detail. In a window book today:

1. **No language per passage.** Window planning takes version-1 inputs only, so record 0016 (read a foreign passage in the book language, explicitly) cannot apply. Version-2 artefacts and voice capabilities are refused.
2. **No cast analysis by chapter slice.** `set_cast_processor` and `adopt_analysis` are refused, and no analysis work is planned.
3. **No character identity rules.** Merge, separate and confirmed merges are refused; a cast is bound by candidate id with no check on anchored lines; nothing heard is committed to the register; `head` and `page` carry no identity proposals and no listening horizon.
4. **A book cannot enter window mode once it uses any of these** (a pinned cast processor, adopted analyses, voice capabilities, a version-2 Script, derived speakers, merged characters): the first fragment is refused.
5. **Before the first fragment the branch's rules apply**, so a host following the other session's window flow can meet `unconfirmed_merge` at `accept_cast`. Not verified against the Android app, which is being moved onto windows now.

Two smaller points from the merge: `page(work)` on a book without windows follows the other session's order and does not carry the branch's language rules, and a book that mixes whole-Script chapters with windows is untested on both sides.

A design proposal for combining them is in [2026-11-15-windows-with-language-analysis-identity.md](2026-11-15-windows-with-language-analysis-identity.md) (second draft, fact-checked by a separate reviewer; not implemented). **The owner accepted its first decision on 2026-11-15: character identity is turned on per book** (record 0018). Step 1 of the proposal, state at 18:30:
   - **Contract: done on `handoff/identity-per-book` (`3cef3d6`, from contract `main` `f539f3d`), not merged.** The command `enable_character_identity`, its result and event, the flag in the snapshot and the bounded head, the rules for a book that is not switched, conversion of an existing cast, and 17 conformance cases. Validator: 2,290 checks pass (2,054 before); the validator as it was at `f539f3d` also passes on the new tree. One line of the other session's window fixture had to change: it pins the digest of the snapshot schema file, which gains the optional flag. The contract `main` has since moved (`0b27978`), so this branch needs a merge before it can go in.
   - **Conductor, fourth merge: done on the branch (`be2a33a`), verified by me: 196 tests pass, 1 ignored.** The two sides pinned opposite behaviour for the grants of `conductor.plan` (the branch read payload references only; `main`'s new tests require that a granted nested reference is verified and that the operation does not advertise dereferenced grants). The merge applies a rule neither side wrote: a nested reference is verified when it is granted and not opened when it is not. This needs the owner's eye.
   - **Conductor, opt-in command and bounded reader repairs: done on the branch (`578aa13`), verified by me, not merged.** A book is switched by `enable_character_identity`; a book that is not switched uses the earlier rules, which are the same code the window books already used. The stored state, receipts, events and snapshot of a book that is not switched are compared byte for byte with a record written by the other session's `main` (`7940767`); the one remaining difference is the voice language policy, which belongs to another feature and appears whenever the reading has a language. The bounded reader now returns the real work, policy, proposals and analysis rows for books without windows. 212 tests pass, 1 ignored (196 before); 16 of the contract's 17 conformance book cases are executed against the real authority (the 17th needs a conductor without the capability). End-to-end scenarios against the new contract branch: the same four notes, no contract finding, every book switched. English novel: same results as before, apart from one more revision per snapshot (the new command) and two new result keys; the French novel likewise, 0 errors. Frozen builds `r11`.
   - **Catch-up, 21:20: both branches contain their `main` again.** Contract `08aae7e` (merged with the other session's utterance-anchor commit `0b27978`; 2,357 checks pass) **was merged into the contract `main` at 21:21 on the owner's instruction** (fast-forward from `0b27978`, not pushed, no remote; the validator passes on `main`). Conductor `50127a9` (fifth merge, with `9142708`; 236 tests pass, 2 ignored, one of them the other session's own benchmark; end-to-end scenarios and the English novel unchanged) could not at that time: that checkout held uncommitted files of the other session. Frozen builds `r12`.
   - **Conductor merged into `main` at 21:33, on the owner's standing instruction ("when clean").** The other session committed `39c5492` at 21:28 (the loaded reading is borrowed instead of read again) and its checkout was clean. A sixth merge, done by me: five small conflicts; a book that is not switched accepts a cast through a cache seeded with the loaded reading, as on `main`; a switched book keeps an unseeded one, because the register is updated between candidates. `main` fast-forwarded from `39c5492` to `a542616` (17 commits, not pushed, no remote). On `a542616`: 243 tests pass, 3 ignored (the open gap below and two benchmarks of the other session), lints and format clean; end-to-end scenarios against the merged contract `main`: the same four notes, every book switched; English and French novels unchanged apart from the opt-in revision, 0 errors. Frozen builds `r13`. Since this report was written the conductor `main` moved twice more (`45346d6`, `7940767`), so the branch is two commits behind again.

   - **Step 2, language and slice-analysis inputs in windows: done on branches during the night of 2026-11-16, both merged into their `main` on 2026-11-16** (contract `handoff/window-language` `8c6923f`, conductor `handoff/window-language` `90212f9`). With them point 1 of the list above no longer holds: window planning takes version-2 readings, segmentations and attributions under their feature tokens, a version-2 manifest is adopted, `set_voice_capabilities` is valid in a window book, and the voice language policy and `read_as` apply fragment by fragment. Point 4 is narrowed: recorded voice capabilities and a version-2 Script no longer stop a book from entering window mode; a pinned cast processor, adopted analyses, derived speakers and merged characters still do. Points 2, 3 and 5 are unchanged (step 3, not started).

The Android app is moving to windows, so as things stand the hand-off's conductor features would be unreachable from the app. Options, in the order I would take them: (a) extend windows to carry them (version-2 inputs in `plan_window`, analysis and identity in `head`/`page`), designed with the other session's window contract; (b) keep them for whole-Script books only; (c) drop the hand-off's conductor branch. Until that is decided, merging the branch into `main` changes nothing for window books and adds the identity rule of point 5 to every book.

## What two novels showed

The harness in `integration/handoff-e2e/` drives the real document, cast, voice and conductor programs through the first 12 chapters of *Pride and Prejudice* and *Le Comte de Monte-Cristo*, simulating a listener who hears every line. Audio is stood in (200 silent frames per take); everything else is real.

"Before" is the state at 02:00 (results kept in `integration/handoff-e2e/results/round3/`). "After" is the final builds.

| | English before | English after | French before | French after |
| --- | --- | --- | --- | --- |
| Accepted characters | 18, of which 8 bare titles or surnames | 13, all real people | 3 | 13, all real people |
| Names heard in more than one voice | Mr Bennet 3, Mrs Bennet 3, Darcy 2 | none | none (3 speakers) | none |
| Questions shown to the listener | 5, all "Mr vs Mr" or "Mrs vs Mrs" | 0 | 0 | 0 |
| Dialogue lines with a known speaker | 160 of 614 (26%) | 184 of 729 (25%) | 8 of 114 (7%) | 278 of 1,660 (17%) |
| Session time | 765 s | 264 s | 3,967 s | 1,220 s |
| Conductor database | 320 MB | 10 MB | 1.2 GB | 21 MB |
| Heard voice changed without a command | 0 | 0 | 0 | 0 |
| Spoiler problems, errors, schema findings | 0 | 0 | 0 | 0 |

French is the text as downloaded, where dialogue opens with `--`. Session times were taken with three sessions running at once.

What held from the start: no heard voice ever changed, and nothing from beyond the listening position was ever shown.

## What was wrong and is fixed

1. **Cast split titles from names.** "Mr. Bennet" became `Mr` and `Bennet`. A title now joins its name, a bare title is never a speaker, and sentence-opening words (`Et`, `Eh`, `Ah`) are no longer names. Candidates at chapter 12 went from 233 to 98 (English) and 557 to 200 (French).
2. **French dialogue was missed.** Neither document nor cast recognised `--` as a dialogue dash. Both do now.
3. **Document cut paragraphs at line breaks.** On hard-wrapped text, 114 of 554 block boundaries (English) and 234 of 1,692 (French) fell inside a paragraph, including "…said Mrs." then "Bennet…". Both books now have none.
4. **Cost grew with the book on every command.** One file was re-read twice per utterance, the whole reading was copied once per name mention, and each accept stored the full list of accepted artefacts twice.
5. **Identity rules had gaps.** Three spoiler leaks in proposals, a heroine who never received her name because her first line precedes the tag naming her, and a narrator whose heard voice could be changed by a re-plan.

## Calls I made by delegation

Design rules, each with its reason:

1. **A passage the voice cannot speak is read in the book language** (record 0016, since accepted by the owner). Blocking a whole book for one quoted paragraph is worse than a mispronounced passage.
2. **The listening horizon is the furthest position heard; it is stored and only grows.** Seeking back must not hide what the listener already knows.
3. **What a character shows follows the horizon:** its lines from chapters already left, the first heard line naming each label, and a placeholder until a name is heard. A value fixed at the moment of acceptance depended on timing.
4. **One narrator voice per book, fixed once narration is heard,** changed only by the listener. Lines with no known speaker follow it. They are 75 to 83% of dialogue today.
5. **"Mr. Darcy" and "Darcy" are one person; every other title stays distinct** ("Mrs", "Miss", "Lady", "père"). In these novels a bare surname is the man; merging on any other title joins different people.

Scope and compatibility calls:

1. **Old outputs are pinned byte for byte.** New cast rules apply in chapter-slice mode only; new document rules under adapter 1.2.0 only (1.1.0 until the rebase of 2026-11-15, when `main` released its own 1.1.0 with the old rules). A request pinned to 1.1.0 gets the old output.
2. **No automatic link between a first name and a surname.** It would have merged Mr Bennet with Elizabeth. Edmond and Dantès stay two characters until the listener merges them.
3. **No guessing speakers by alternation.** A wrong voice is worse than the narrator's.
4. **Accepting a whole cast in one command still publishes lines ahead of the listener.** That command is the old pre-listening flow, where the app has read the analysis itself.
5. **The cost fix leaves the wire unchanged.** The reply that returns the whole growing list needs a contract change, which I recorded and did not make.

## Corrections to things I said earlier

- **My wave 1 claim that the original validator passed on the changed contract was wrong.** The validator finds its root from its own path, so it had re-checked `main`. Run properly it fails on the wave 1 tree and passes from round 2 on. Stated in the round 2 commit message.
- **"Offload consent is stored but never checked" (gap list, C5) was imprecise.** What is stored and unread is the conductor's `network_allowed` flag. The app's actual consent is per import and is checked before dispatch.
- **"The neural cast has never been run and needs a model download" was wrong on both counts.** The model was already on this machine, and the other session had run a 10-line evaluation (neural 5 of 10, rules 4 of 10). It had not been run on a novel or through the conductor until 2026-11-15.
- **The rule that a lone title forms a chapter-scoped candidate,** which I added in round 3, is withdrawn in round 4.

## Not done, not verified

Quality still open:

- **Most dialogue has no known speaker** (75 to 83%). The rule-based cast only reads explicit speech tags. The neural cast does not close the gap: on English chapters 1 and 2 (my run, 2026-11-15) it named 5 of 102 dialogue lines against 9 for the rules, in 374 s against 0.13 s, and every line it named the rules had named too. A full novel was not run.
- **The conductor does not grant the cast model.** Its planned cast requests omit the profile's model from the grants, and the cast processor refuses an ungranted model. The harness adds the grant itself; the real fix is not decided.
- **Aliases stay separate:** Edmond and Dantès, Charlotte and Miss Lucas, Kitty and Catherine, Lizzy and Elizabeth.
- **Places remain candidates** (Netherfield, Marseille, Paris). They never speak, so the listener never sees them.
- **Bingley's first label is "BINGLEY",** taken from an upper-case line.

Not verified:

- **No real audio anywhere.** The voice models are on this machine, but no harness run has used them, and the conductor refuses diagnostic takes by design.
- **Android has never run on a device or emulator** with these branches.
- **The thresholds that detect hard-wrapped text are tuned on these two books.** PDF and EPUB are not covered.
- **Some agent checks I did not repeat:** the precision spot checks (30 of 30 per book), the contract mutation tests, and the per-phase timings.

Design questions left open:

- **Analysis requests carry no priority.** An app with one worker analyses every chapter before finishing chapter 1. Needs a wire change; kept as an ignored test.
- **The accept reply returns the whole list of accepted artefacts,** about 240 KB per heard line at chapter 12.
- **A revised source cannot revise an open book.**
- **The voice module verifies whole model archives at suggest and prepare.**
- **Per-command cost still has a floor that grows with the book** (state read and write, closure checks): about 0.1 s per command in English at chapter 12.

Not started: declared equivalence between pack versions (C1), naming the two kinds of offload (C8), storage clean-up (C9, deferred on purpose).

## How to repeat

```sh
W=/Users/chakib/Documents/code/ai/wb-worktrees
PY=/Users/chakib/Documents/code/ai/whisperbook-contracts/.venv/bin/python
export PYTHONDONTWRITEBYTECODE=1

# contract
$PY $W/contracts-round-4/tooling/validate.py

# modules (one per repo: document, cast, voice, conductor)
cd $W/conductor-slices-language && CARGO_HOME=$W/.cargo-homes/conductor cargo test --offline

# end to end, then the two novels, on the frozen final builds
cd /Users/chakib/Documents/code/ai/rune-whisperbook/integration/handoff-e2e
export WB_BIN_DIR=$W/.frozen-bins/r13   # document 9bb8f6d, cast a54b1a0, conductor a542616, voice 5ae2cd0 (the mains as of 2026-11-15; since 2026-11-16 the conductor main is 90212f9, which is r14)
export WB_CONTRACT_DIR=/Users/chakib/Documents/code/ai/whisperbook-contracts   # contract main, which knows the opt-in command
$PY run_e2e.py
$PY run_books.py --books en --runs main --work /tmp/wb-books --out results
$PY run_books.py --books fr --runs main --work /tmp/wb-books --out results
```

`README_books.md` in that folder says what is real and what is stood in.

For the window-language branches (night of 2026-11-16), the same commands with `WB_BIN_DIR=$W/.frozen-bins/r14` (the conductor of `handoff/window-language`, which is its `main` since 2026-11-16; the other three as in `r13`); for the title branches `r16` (the document of `handoff/text-title` at `63a96d4`, the other three as in `r14`; `r15` is the same at `8404faa`; since 2026-11-16 `r16` is what the four mains build), with `WB_CONTRACT_DIR=$W/contracts-book-title`, and the module tests in `$W/document-text-title`, the contract check in `$W/contracts-window-language`, and the module tests in `$W/conductor-window-language`. The Android checks are in `VERIFICATION.md` on `handoff/android-windows`.
