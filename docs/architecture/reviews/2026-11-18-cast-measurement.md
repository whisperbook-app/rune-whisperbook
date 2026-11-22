# Character analysis on real chapters: rules, Qwen v3, and one pass per scene

Measured 2026-11-18, on this Mac (10 cores, CPU only, 4 threads for the model). This is step 1 of [the scene-shard proposal](../cast-scene-shards.md). The tooling is in `integration/cast-eval/` (`measure.py`, `scene_pass.py`, `score.py`; the raw outputs are in `out/`).

## In short

- **Qwen v3 as shipped does not work on ordinary novel chapters.** It refused 4 of the 5 chapters before any inference: in those four the rules propose 45 to about 100 "candidates" (most of them capitalised sentence openers such as "However" or "Indeed"), and the limit is 32. In the fifth chapter it named no one.
- **Even with the candidates cleaned by hand, v3 is too slow.** It hit the 600 s limit on 3 of 5 chapters (88 to 154 dialogue lines), at about 6.8 s per line. On the lines it did name, it added nothing to the rules.
- **The same model, asked once per scene, is useful.** It answered every line at 1.3 to 2.7 s per line. Where the right people were offered, it was right on 95 of 100 English lines.
- **But it never says "unknown",** so a missing speaker becomes a confident wrong answer for a whole scene. With Mrs. Bennet absent from the list, it gave 46 of 53 lines to Mrs. Long, who is only mentioned. In French it gave 20 of Morrel's lines to Leclère, the dead captain he talks about.

## What was run

- **Texts:** the harness's 12-chapter extracts of Pride and Prejudice (`pg1342`) and of Le Comte de Monte-Cristo, tome I (`pg17989`), with the French `--` dialogue dashes rewritten as `—` (the `frd` variant). The plain `fr` text gives only 147 dialogue spans in 12 chapters, against 1,666 for `frd`, because the segmentation does not take `--` as a dialogue dash.
- **Processors:** the frozen r17 binaries (`wb-worktrees/.frozen-bins/r17`), with Document preparing each book and Cast running per chapter in whole-book mode, as the Android app does. The model file is the pinned Qwen3-4B-Instruct-2507 Q4_K_M (`2fde00ce…`), already on this Mac; nothing was downloaded.
- **Reference speakers:** 303 dialogue spans, being the first 50 to 75 spans of five chapter runs: English chapters 1, 6 and 9 (153 spans) and French chapters 1 and 4 (150). **I labelled them (Claude), from the text; no person checked them.** The labels are in `integration/cast-eval/gold.json`. A span inside a speech turn takes that turn's speaker, including a French reporting incise such as "— … dit l'armateur."
- **Scoring:**
  - *right* means the label names the labelled person.
  - *wrong* means it names someone else, or a non-person such as "Indeed".
  - *vague* means a label that names no one person: "Mr", "Mrs", "Bennet", "M".
  - *silent* means unknown, narrator, or a refused chapter.

**Five set-ups:**
1. **Rules:** the `default` profile.
2. **v3 as shipped:** profile `neural-qwen3-4b-instruct-q4-v3`, with the reconciled candidates as they are.
3. **v3 with cleaned candidates:** the same, but each chapter's candidates are cut by hand to the real people among them (`keep.json`, for example 11 kept of 25 in English chapter 1). This is an oracle cleaning, so the model step can be measured on its own.
4. **Scene pass:** a prototype (`scene_pass.py`) on the same model file, served by Homebrew `llama-server` 0.9.0 (CPU, 4 threads, 8,192-token context):
   - A chapter is cut into windows of whole paragraphs of at most 6,000 characters.
   - Each window goes in once, with its dialogue spans marked `[L0: …]`, the two previous paragraphs as unmarked context, and the same cleaned candidates.
   - One grammar-constrained answer gives `{"L0": name, …}`, each value a candidate or "unknown".
   - The prompt was written once, before scoring, and checked only on unlabelled English chapter 2. Its examples were changed so that none comes from the test chapters.
5. **Scene pass, titled names:** as 4, but the bare labels "Mr", "Mrs", "Bennet" and "Hurst" are replaced by titled names that one fixed pattern finds in the chapter text ("Mrs. Bennet", "Mr. Darcy"…). English only.

## Results

| Set-up | English 153 spans: right / wrong / vague / silent | French 150 spans: right / wrong / silent | Seconds per dialogue line |
|---|---|---|---|
| Rules | 30 / 0 / 1 / 122 | 30 / 0 / 120 | under 0.01 |
| v3 as shipped | 0 / 0 / 0 / 153: chapters 6 and 9 refused (`limit_exceeded`, more than 32 candidates); chapter 1 named no one | 0 / 0 / 150: both refused | 0.93, chapter 1 only |
| v3, cleaned candidates | 6 / 0 / 1 / 146: chapter 6 timed out at 600 s | 0 / 0 / 150: both timed out at 600 s | 6.8 (chapter 9: 86 lines in 585 s) |
| Scene pass, cleaned candidates | 73 / 6 / 74 / 0 | 119 / 31 / 0 | 1.3 to 2.2 (English), 1.9 to 2.7 (French) |
| Scene pass, titled names | 102 / 51 / 0 / 0: chapters 6 and 9 got 95 / 5; chapter 1 got 7 / 46 | not run | 1.4 to 2.2 |

**On the lines the rules leave open** (122 English, 120 French):

| Set-up | English right / wrong | French right / wrong |
|---|---|---|
| v3, cleaned candidates | 0 / 0 | 0 / 0 |
| Scene pass, cleaned candidates | 44 / 5, plus 73 vague | 89 / 31 |
| Scene pass, titled names | 71 / 51 | not run |

The rules were never wrong on these spans. Taking the rules' answer first and the model's for the rest changes the scene pass's counts by at most one line, because the scene pass already agrees with the rules where the rules speak. In a single pass it saves only output tokens, since the window is read once either way.

## Where the scene pass went wrong

- **A speaker missing from the list.** English chapter 1 never writes "Mrs. Bennet" ("his wife", "his lady"), so the titled list had no Mrs. Bennet. The model gave 46 of 53 lines to Mrs. Long, who is only talked about.
- **Bare titles.** With Cast's own labels, the Bennets can only be "Mr", "Mrs" or "Bennet". Read as Mr and Mrs Bennet, the model got 50 of her lines and 10 of his right, and 12 wrong between the two.
- **Mentioned, not present.** 20 of the 31 French errors are Morrel, "l'armateur", answered as Leclère, the dead captain the conversation is about.
- **Forced choice.** No set-up of the scene pass answered "unknown" for a single labelled line. The grammar allows it, but nothing makes it likely.

## What this means for the proposal

1. **v3, one call per line, should not be developed further.** It is refused or times out on ordinary chapters. On the lines it reaches, it named nothing the rules had not, here and on 2026-11-15.
2. **One pass per scene is the step worth building,** not one call per line with a shared prefix: it is several times faster and far more useful. Its largest prompt was 2,454 tokens, so a 4,096-token context is enough for these windows; that is about 576 MiB of KV cache by `docs/research/2026-11-14-local-cast-model.md`. Memory was not measured here.
3. **Two things come before scene shards, because they decide whether answers can be trusted:**
   - **A roster that names the people in the scene,** with titles kept with names and no sentence-opener noise ("However", "Indeed"), and with the people carried from earlier scenes.
   - **Abstention:** the model must be able, and encouraged, to say "unknown". A wrong voice for a whole scene is worse than the narrator's voice.
4. **Scene shards are still needed for long chapters:** a 6,000-character window covers 50 to 75 dialogue lines, and the 600 s and 32-candidate limits apply per call.

## Limits of this measurement

- 303 spans, five chapter runs, two books, labelled by me. That is enough to see these effects, not to give an accuracy figure.
- The cleaned candidate lists are an oracle. A real system has to build its roster itself, and English chapter 1 shows what happens when it misses someone.
- The scene pass ran on Homebrew's llama.cpp build, not on Cast's pinned `llama-cpp-2 =0.1.161`. Both used CPU only, 4 threads and the same model file, so the speed ratio is indicative, not exact.
- Nothing ran on a phone. Seconds per line on the phone are not known for either way of asking.
- The French text needed its dashes rewritten; the shipped segmentation finds almost no dialogue in the plain Gutenberg French.
