# Design review: who owns a character's identity

Date: 2026-11-14 · Under review: amendment M2 of the [stage-contract review](2026-11-14-stage-contract-review.md)

Requested by the project owner, who judged this decision critical, before accepting it.

## The proposal under review

1. A light whole-book name pass at import computes the cast from the entire book.
2. The heavy work (who says each line, character descriptions) stays chapter by chapter.
3. A permanent register on the phone gives each character an id that never changes.
4. For large books, listening may start with the cast found so far; late arrivals are added, never renumbered.
5. The quick check draws its questions from the whole-book cast.

Claimed: chapter order cannot matter; characters do not keep arriving later; ids stay stable; the quick check has the whole cast.

## Verdict

**Do not adopt the proposal as stated; adopt the anchored register described at the end.** A whole-book pass and a permanent register are both worth having. But the proposal treats finding names as if it were finding people, and that is the part of the problem that is hard. As stated, it would also leak plot and fill the register with entries that can never be removed. The independent review reached the same conclusion and supplied the better design.

## Part A: findings by the author

### A1. A name pass finds names, not people (serious)

- **Scenario.** *Pride and Prejudice*: "Elizabeth", "Lizzy", "Eliza", "Miss Bennet" and "Miss Elizabeth Bennet" are one person. "Miss Bennet" is also Jane, "Mr Bennet" and "Mrs Bennet" are two more people, and there are five Miss Bennets. A pass without a model produces either five Elizabeths or one "Bennet".
- **What it breaks.** The claim that characters do not keep arriving later. Names may stop arriving, but identities keep changing: merges and splits continue for as long as the chapter-by-chapter analysis learns more.
- **Amendment.** Treat the name pass as a first draft of the cast, not as the cast. Merging and splitting are normal events with a stated policy (A5).

### A2. The whole-book cast leaks the plot (serious, new)

- **Scenario 1.** The quick check asks "Is 'the stranger' the same person as 'Lord Ashby'?" before the listener has read page one. That is the twist of the book.
- **Scenario 2.** The cast sheet lists a character who first appears in chapter 30, or shows that someone presumed dead has 200 lines in the last part.
- **Scenario 3.** The stranger speaks in chapter 1 with Lord Ashby's voice, because the whole-book pass already merged them.
- **Amendment.** A spoiler rule: nothing learned from beyond the listening position is shown, asked, or used to merge two characters. Whole-book knowledge may be used silently for things that reveal nothing, such as ranking who gets the most distinct voices.
- **Cost.** The quick check loses its most tempting questions, and the cast sheet needs a "so far" view.

### A3. Some speakers have no name, or get one later (serious)

- **Scenario.** "The waiter", "a voice from the hall", "the girl" who becomes Anna in chapter 5, a first-person narrator nobody addresses by name until chapter 3. None of these is visible to a name pass, and all of them speak.
- **Amendment.** The register must accept characters known only by a description, and a later naming is a rename of the same entry, not a new character.

### A4. Matching new name groups to the register by name is fragile (serious)

- **Scenario.** A better model later splits "Bennet" into three people. Which of the three inherits the old id, the voice already heard and the listener's corrections? Name equality cannot answer.
- **Amendment.** A register entry is identified by its evidence in the source, the passages it speaks and is mentioned in, using the same anchors as corrections. A new group is matched to the entry whose evidence it overlaps most. Names become labels.
- **Cost.** More stored evidence per character; matching logic shared with amendment 1.

### A5. Changes to heard characters could flood the listener (moderate)

- **Scenario.** The name pass finishes ten minutes into listening and proposes fifteen merges. Under the "heard voices never change by themselves" rule each becomes a question.
- **Amendment.** Changes to characters not yet heard apply silently. Changes to heard characters are suggestions, capped and ranked like the quick check; the rest wait.

### A6. The fallback path is the real design (moderate)

- **Scenario.** An 800-page scanned PDF. The name pass needs the whole book extracted first, and with character recognition that is the slowest step. The listener starts with a partial cast, which is the incremental case the proposal was meant to avoid.
- **What it exposes.** Point 4 of the proposal is not an edge case. The incremental path must be correct on its own; the whole-book pass only makes the hard cases rarer.
- **Related.** Running the pass at import spends battery on books the listener may drop after one chapter.

### A7. "No language model" does not hold outside English (moderate)

- **Scenario.** French: "Rose" and "Pierre" are names and common words; particles and titles ("M. de Rênal") break simple rules. Arabic has no capital letters at all.
- **Amendment.** Expect a small name-recognition model per language. The "seconds" estimate then becomes minutes, and it is unmeasured.

### A8. The book is the wrong scope for collections (minor)

- **Scenario.** A short-story collection has a "Tom" in three unrelated stories. A whole-book cast makes them one person with one voice.
- **Amendment.** The cast belongs to a work, and a collection contains several.

## Part B: independent review

A fresh reviewer was given the proposal and the project documents, without Part A, and was asked both to break it and to design it differently. Its verdict: **do not ship the proposal; ship an alternative that keeps the register and the chapter-by-chapter work but changes when identities are created and how they are matched.**

### Where it agrees with Part A

| Independent finding | Part A |
| --- | --- |
| Matching groups to the register by name is the whole unsolved problem (rated blocker) | A4 |
| The identity question in the quick check is a spoiler | A2 |
| The large-book fallback brings order dependence back | A6 |
| No cast without a model in French or Arabic | A7 |
| Unnamed and descriptor-only speakers are invisible to a name pass | A3 |
| Collections need a cast per story | A8 |

### What it found that Part A missed

**B1. Ids can stay stable and still come to mean someone else (blocker).**
- **Scenario.** *Wuthering Heights*. The first pass groups {Catherine, Cathy, Miss Linton, Mrs Linton} as one person, heard in one voice. A later model proposes mother and daughter as two groups sharing most names. Matching by name is a tie; nothing says which inherits the id, the heard voice and the corrections that name that id.
- **Knock-on.** If attribution results carry register ids, the register becomes hidden state inside a stage, and every addition to it changes attribution keys.
- **Amendment.** Attribution points at derived groups, never at register ids. Binding groups to the register is a pure step of its own, by overlap of anchored mentions. On a split, the entry follows its anchors.

**B2. The identity question cannot be answered by someone who has not read the book.**
- **Scenario.** A first-time listener of *Le Comte de Monte-Cristo* is asked whether l'abbé Busoni is the count. They cannot know, and now they do.
- **Amendment.** Before listening, ask only what a non-reader can answer: where to start, the narrator's voice, the language. Identity questions go to "To check" once both names have been heard. One character may keep a different voice per alias, which is also what a disguise calls for.

**B3. Over-merging is the expensive mistake.**
- A merge is a free redirect. A split means re-attributing and re-rendering lines already heard.
- **Amendment.** Merge automatically only on strong evidence (apposition, a unique title plus surname). Everything else stays a "possibly the same" link.

**B4. An eager register fills with permanent junk.**
- **Scenario.** On provisional text from a scanned PDF, a running header carrying the title becomes the top "character", and misread names add more. The register cannot be rebuilt, so the junk stays.
- **Amendment.** Create a register entry only on commitment: when a character's voice is first heard, or when the listener acts on it.

**B5. Smaller points.** Speakers known only by a description ("the waiter") should be scoped to a chapter and share a pool of minor voices, or the waiters of chapters 3 and 17 become one person. A novel with several hundred named characters needs a threshold in the Cast sheet.

### What the independent review confirmed holds

Workers never create ids; the register is primary data; heavy work stays chapter by chapter; ids are never renumbered; a whole-book skim is still worth having to give main characters the most distinct voices.

## Resulting proposal: an anchored register, filled on commitment

Both reviews point the same way. The author recommends adopting the independent reviewer's design, with the spoiler rule and the cap on questions from Part A.

| Element | Design |
| --- | --- |
| Derived cast | Computed from whichever chapters have been analysed. The same set of chapters always gives the same groups, in any order. Each group carries its mentions as anchors. It can be deleted and rebuilt freely |
| Attribution | Points at derived groups, never at register ids |
| Register entry | Created only when a character's voice is first heard or the listener acts on it. Holds a permanent id, a few anchored mentions, names as labels, the voice (one per alias if heard separately), and the listener's "same person" and "not the same person" decisions |
| Binding | A pure, tested step: derived cast and register in; effective cast and a list of unplaced entries out. Matching is by overlap of anchors, not by name |
| Merging | Automatic only on strong evidence and only for characters not yet heard. Anything involving a heard character is a suggestion under "To check", capped and ranked |
| Whole-book pass | Background work, never a gate. Used silently to rank characters and spread voices. Creates no register entries and asks no questions |
| Spoiler rule | Nothing learned beyond the listening position is shown, asked, or used to merge |
| Quick check | Only questions a non-reader can answer: start point, narrator voice, language |
| Minor speakers | Description-only speakers are scoped to a chapter and draw on a shared pool of voices |
| Scope | A cast belongs to a work; a collection holds several |

**How this answers the original dilemma.** Analysing the whole book first was attractive because tracking characters chapter by chapter is hard. This design shrinks what must be tracked: only characters the listener has actually heard are permanent. Everything else is recomputed from scratch whenever more chapters are analysed, so there is nothing to keep in step.

**What it gives up.**
- Characters do appear later, quietly.
- Voice contrast between main characters is weaker if listening starts before the background pass finishes.
- There is no identity question before listening.
- One person may speak in two voices until the listener, or strong evidence, merges them.
- Audio prepared ahead for a character not yet heard may be re-rendered if its group changes.

**Not yet tested.** The reviewer suggests writing the binding step's test on three books (*Wuthering Heights*, *Monte-Cristo* in French, one Arabic novel) before relying on it. That fits the attribution spike.

## Decision

Accepted by the project owner on 2026-11-14, with Arabic left out of the tests for now: the binding test covers the English and the French book only. Recorded as decision record 0006.
