# Character analysis in scene shards

Status: **proposal**, 2026-11-18. Nothing here is decided or built. Paths are relative to `/Users/chakib/Documents/code/ai/`. Step 1 (the measurement) was run the same day: see [the results](reviews/2026-11-18-cast-measurement.md) and "Measured" below, which change the order of the plan.

## Measured (step 1, 2026-11-18)

- On 303 labelled lines from five chapters of two novels, **Qwen v3 as shipped named no one**. Four chapters were refused for having more than 32 candidates, because the rules propose every capitalised sentence opener. With candidates cleaned by hand, three chapters hit the 600 s limit (about 6.8 s per line), and v3 still named nothing the rules had not.
- **The same model, asked once per window of about 6,000 characters (option B below),** ran at 1.3 to 2.7 s per line and answered every line. With the right people offered it was right on 95 of 100 English lines. On the French lines the rules leave open it was right on 89 and wrong on 31.
- **It never says "unknown".** When a speaker is missing from the list, it gives the whole scene to someone merely mentioned: 46 of 53 lines to Mrs. Long in English chapter 1, and 20 of Morrel's lines to the dead captain Leclère.
- **So the order changes.** First the roster (titles kept with names, no sentence-opener noise, people carried from earlier scenes) and abstention. Then one pass per scene as a new Cast profile, with v3's one-call-per-line retired. Scene shards and their contract follow, for chapters longer than one window.

## In one paragraph

The Qwen character model does not fail on long books because its context overflows. It fails because each analysed chapter has hard limits, because a chapter can be any size, and because it makes one slow call per line of dialogue. Cutting chapters into scenes removes the refusals and gives progress and resume per scene, but on its own it saves no time and does not make Qwen more useful. This note proposes scene shards together with two other changes: a roster of characters carried from one scene to the next, and fewer model calls. It also proposes to measure first whether Qwen adds anything over the rules before building any of it across four repositories.

## The problem, as measured

- **Limits per analysed chapter.** A neural `cast.attribute` refuses more than 1,024 dialogue spans (`whisperbook-cast/src/neural.rs:616`) and more than 32 candidates (`neural.rs:152`). It also stops after 120 s on one line or 600 s on one invocation (`neural.rs:62-80`).
- **Chapters cannot be the unit.** The 2,390-page PDF imported as 36 chapters. Its first chapter alone has 75,117 utterances, 27,598 dialogue spans and 76 candidates, so it is refused before any inference (`whisperbook-android/VERIFICATION.md:177,189`; `docs/architecture/pdf-import.md:71`).
- **Cost.** There is one model call per dialogue line. Each call starts from a fresh context and re-reads up to nine neighbouring spans (`neural.rs:683-723`; `whisperbook-cast/README.md`, "The model is kept warm…"). Chapters 1–2 of Pride and Prejudice took 374 s for 102 dialogue lines, against 0.13 s for the rules (`docs/architecture/reviews/2026-11-15-overnight-report.md:250`). *Inferred:* at that rate, a chapter with more than about 160 dialogue lines exceeds the 600 s limit, and a novel takes hours of processor time.
- **Value.** On the same chapters, Qwen named 5 of 102 lines and the rules named 9. Every line Qwen named, the rules had named too (same report). The v3 profile's 8 of 10 is a development result, not a held-out one (`whisperbook-cast/README.md`).
- **Identity.** Nothing is carried from one call to the next, and `prior_attribution` is read but not used (`whisperbook-cast/src/lib.rs:973`). The Android import runs in whole-book mode, which keeps the same name in two chapters as two candidates (`whisperbook-android/.../NativeComposition.kt:984`; `whisperbook-cast/README.md`, "Chapter slices"). Aliases such as Lizzy and Elizabeth stay separate.

## What sharding fixes, and what it does not

| Fixes | Does not fix |
|---|---|
| The limit refusals: each shard stays under 1,024 dialogue spans and 32 candidates | Total processor time: the number of model calls is unchanged |
| A timeout per shard instead of per huge chapter | Whether Qwen names lines the rules cannot |
| Progress and resume per scene ("Scene 12 of 140", in the 1.2.7 progress line) | Aliases |
| An edit re-runs one scene: a slice's key depends only on its own text (`whisperbook-contracts/docs/protocol.md`, chapter-sized analysis) | |

So sharding is paired with the cost changes below, and the whole proposal waits on step 1 of the plan.

## Proposal

### 1. A shard is a scene excerpt

The contract already defines a `chapter_slice` with extent `excerpt`: a contiguous run of one chapter's blocks (`whisperbook-contracts/docs/payloads.md:52`). The Conductor can already build one (`whisperbook-conductor/src/analysis.rs:29`, `excerpt_slice`). Today Cast accepts an excerpt only as context, and only a whole chapter as the analysed slice (`whisperbook-cast/src/lib.rs:1161`).

**Change:** allow an excerpt as the analysed slice, under a new feature (working name `cast.scene_slice.v1`). Its outputs are version-2 segmentation, mentions and attribution that reference the excerpt, as chapter slices already do. Block ids and byte ranges still address the reading book directly, so nothing downstream changes.

### 2. Where a scene ends (the "semantic" part)

The Conductor computes the boundaries from the accepted reading book. This is a pure rule that anyone holding the book can recompute, like the slice itself. It never cuts inside a block. In order:

1. **Marked breaks.** A block whose whole text is a scene mark (`* * *`, `***`, `⁂`, `#`, a lone dash or ornament). The Document has no scene-break role today: nothing in `whisperbook-document/src` handles one. So the rule matches block text. A later Document role could replace this.
2. **A change of people.** Where there is no mark, cut at the paragraph boundary where the named characters mentioned before it and after it overlap least. This works like TextTiling, but on character names instead of all words. The names come from `cast.mentions`, which is already run per chapter by rules: twelve chapters take about a second (`docs/architecture/reviews/2026-11-15-windows-with-language-analysis-identity.md:107`). It needs no other model. This signal is the one that matters for speaker attribution: who is in the room.
3. **A size cap as the backstop.** A shard holds at most *N* dialogue spans and at most 32 candidates, cut at the nearest paragraph boundary. *N* is set by measurement: about 150 fits the 600 s limit at the rate measured above.

The order of work for a chapter is: rules segmentation and mentions over the whole chapter (cheap, no limit), then the boundaries, then attribution per scene.

### 3. A roster carried from scene to scene

- **Candidates.** Reconciling version-2 mention sets already groups names across slices (`whisperbook-cast/README.md`, "Reconciling across chapter slices"). Scene *k* is attributed against the reconcile of scenes 1..*k*: the same prefix rule the Conductor uses for chapters, so scene *k* never depends on later text. The candidates in scope are the names with evidence in scene *k*, plus the last speakers of scene *k*−1, up to 32, most recent first. Today's rule keeps only candidates with evidence in the analysed slice, so a scene that names nobody has no one to choose from.
- **Context.** The last few paragraphs of the previous scene go in as a context excerpt. Today such excerpts are checked but never used as evidence (`whisperbook-cast/README.md`, "Chapter slices"). They would become usable, so a pronoun at the start of a scene can resolve to someone named just before it. The contract already allows only preceding text, so analysis still never reads past the listener.

### 4. Rules first, the model for the rest

The rules' explicit speech-verb decisions are kept as they are. The model sees only the lines the rules leave unknown. Today the neural profile never uses a rule decision (`whisperbook-cast/README.md`), so this is a new profile (v4). Books pinned to v3 keep v3, as happened with v2 → v3.

On the measured chapters this removes only about 9% of the calls, since the rules named 9 of 102. What it buys is consistency, because the model can no longer contradict an explicit tag. It does not buy speed.

### 5. Fewer model calls per scene (the speed lever)

There are two options, to be chosen by measurement:

- **A. Shared prefix.** Encode the system prompt and the scene once, then ask about each open line from that cached state. *Not checked:* whether `llama-cpp-2 =0.1.161` exposes the KV-cache sequence operations this needs.
- **B. One pass per scene.** One grammar-constrained generation returns the speakers of all the scene's open lines. This saves the most, because the scene is read once and each line costs a few output tokens. It may also help with turn-taking. A 4B model may lose accuracy line by line, which step 1 has to show.

**Memory limits both options.** A 150-line scene does not fit in 2,048 tokens. At 4,096 the KV cache is about 576 MiB, twice the 288 MiB at 2,048: arithmetic estimates from `docs/research/2026-11-14-local-cast-model.md:69`, not measurements. The phone's measured peak with the model loaded is already 2.91 GB (`docs/verification-neural.md:24`). Option B therefore caps scenes by tokens (about 1,500) as well as by lines.

## Plan, in order

1. **Measure before building.** Done on 2026-11-18 ([results](reviews/2026-11-18-cast-measurement.md)), on 12-chapter extracts of both novels with 303 lines labelled by Claude, not by a person. No thresholds were set beforehand; the owner decides from the numbers.
2. **Cast, the roster:**
   - candidates that are people, not sentence openers;
   - titles kept with names ("Mrs. Bennet", not "Mrs" and "Bennet");
   - the people of earlier scenes carried forward, marked as present or only mentioned.
   This is measured the same way before going further.
3. **Cast, one pass per scene with abstention:** a new profile (v4) in which a line the text does not settle is "unknown". It is measured the same way; a wrong voice for a whole scene must become rare.
4. **Contracts and Conductor:** excerpts as analysed slices, the scene-boundary rule, context excerpts usable as evidence, the carried roster, and a key per scene.
5. **Android:** run character analysis scene by scene in the import worker, show "Scene *k* of *n*" (1.2.7 already counts chapters), and resume per scene.

Aliases come after this, as separate work.

## For the owner to decide

- **Whether Qwen stays** if step 1 shows it adds little over the rules. The alternative is to put the effort into rules for turn-taking and pronouns and to keep Qwen off by default, as it is now.
- **Whether the step-1 numbers justify steps 2 and 3,** and the precision a scene pass must reach before it voices anyone.
- **Whether neural character analysis may run on the companion.** The app forces it to run on the phone today (`whisperbook-android/.../NativeComposition.kt:508-516`). A Mac running it would be much faster; see [ADR 0008](../adr/0008-two-kinds-of-offload.md).
- **The scene cap** (*N* lines and a token budget).

## Not known

- Seconds per dialogue line on a phone with v3: none was measured line by line.
- Whether a 4B model keeps its accuracy when it attributes a whole scene in one pass.
- KV prefix reuse in the pinned Rust binding (option A).
- How often real books mark their scene breaks, and how well the change-of-people rule finds unmarked ones.
