# Design review: the voice engine chosen per book

Date: 2026-11-14 · Under review: [decision record 0014](../../adr/0014-the-engine-follows-the-voice.md), status proposed

Requested by the project owner before accepting it. Part A is the author's own attempt to break it. Part B is an independent review.

## The proposal under review

1. The engine is a property of the book, not of the app.
2. The app proposes an engine from the book's language and style.
3. The proposal comes from a table that only lists combinations an engine has passed in the benchmark.
4. The listener can change the engine before generation starts.
5. One engine per book by default.

## Verdict

**Keep point 1; replace the rest with "the engine follows the voice"** (described at the end). That a book records which engine speaks it is cheap and already needed for pinning a book to its model version. The table, the style estimate and the listener-facing choice are machinery that today's evidence does not justify, and two of them contradict the owner's own rules. The independent review reached the same conclusion and supplied the replacement.

## Part A: findings by the author

### A1. The evidence does not support the machinery (serious)

- **Scenario.** The benchmark has the same winner in all six cells. The proposal adds a table, a style estimate in the document stage and a choice screen in order to pick between engines, and today they would always pick the same one.
- **Amendment.** Build only "a book records its engine, and the app has a default per language". Add a table when a second engine wins a cell.

### A2. Style cannot be known in time (serious)

- **Scenario.** The owner's first rule is audio within seconds of import. The engine has to be fixed before the first sentence is spoken, because changing it later means re-rendering everything heard. Style is only known after the book has been analysed.
- **What it breaks.** Either fast start, or the rule that a heard voice never changes by itself.
- **Amendment.** Choose by language, which is known at import from the file's metadata or a quick detection. Style can only refine the choice for books not yet started.

### A3. Style belongs to passages, not to books (serious)

- **Scenario.** A novel contains narration, rapid dialogue, a letter and a list of figures. A popular-science book quotes speech. One label per book misdescribes most of it.
- **What the evidence says.** The failures found were tied to tokens, not to style: quotation marks, numbers, names. Cleaning the text removed Pocket TTS's run-on takes in English fiction. That is a job for the text normaliser and the per-take check, not for engine routing.

### A4. One engine per book is right, but one language per book is wrong (serious)

- **Scenario.** A French novel with English dialogue, a bilingual edition, a Latin epigraph. Pocket TTS has separate English and French models; with one model per book the English lines are read by the French model.
- **Amendment.** The engine is fixed per book; the language is a property of each utterance, and the engine is told it per utterance. Engines with one model per language must be able to hold two.

### A5. "Passed the benchmark" has no meaning yet (serious)

- **Scenario.** A cell is declared passed on 0 bad takes in 8. An engine that fails 5% of the time shows 0 in 8 two times out of three, so the gate would wave it through.
- **Amendment.** Define the gate: how many takes, what failure rate is tolerated, at what confidence. Showing a rate under 1% needs about 300 clean takes, not 8. Also define who re-runs it when a pack or the runtime changes.

### A6. The listener cannot make this choice (serious)

- **Scenario.** A screen offers "Supertonic 3" or "Pocket TTS". The listener has no basis for choosing, and the owner asked not to overload them with options.
- **Amendment.** The listener chooses voices, never engines. An engine becomes visible only as a consequence, for example "more voices for this book (larger download)".

### A7. Packs and pinned books (moderate)

- **Scenario.** A book started with engine A stays pinned to it. The listener removes that pack to free 400 MB. The book can no longer continue in the voices already heard.
- **Amendment.** A pack is kept while any started book uses it; removing it tells the listener which books will stop.

### A8. The table measures reliability, not how voices sound (moderate)

- **Scenario.** What a per-style choice should really capture is expressiveness for fiction against clarity for non-fiction. Nothing in the benchmark measures that; no one has listened.
- **Amendment.** A listening protocol before style is used for anything.

## Part B: independent review

A fresh reviewer read the proposal, the benchmark, the related decision records and the v1 contract without seeing Part A, and was asked both to break it and to design it differently. Its verdict: **adopt an alternative that keeps per-book pinning and drops the style axis and the listener-facing engine choice.**

### Where it agrees with Part A

| Independent finding | Part A |
| --- | --- |
| The evidence cannot carry a style axis; the differences seen are text-normaliser defects | A1, A3, A5 |
| Language and style belong to passages, and the choice comes before they are known | A2, A3, A4 |
| The listener is asked something they cannot answer | A6 |
| Nobody owns a pack's lifecycle once books are pinned to it | A7 |
| How voices sound is not in the gate | A8 |

It also put numbers on the weakness of the evidence: the whole matrix is 56 sentences, under two book pages; 0 bad takes in 8 still allows a true failure rate of up to about 31%, and 0 in 12 up to about 22%; and Pocket TTS's clean run of twelve with cleaned text would happen about one time in five even if nothing had changed.

### What it found that Part A missed

**B1. The gate as written admits combinations the benchmark itself calls unproven (blocker for the wording).**
- **Scenario.** "Passes the reliability check" is a length test. Pocket TTS on French non-fiction scored 0 bad takes of 8, so it would enter the table, although the report says that export appears to be English-only. Kokoro on English fiction had 12 plausible lengths of 12 while dropping 25 words.
- **Amendment.** A combination passes only with all four: the length check, zero dropped words, a transcription round-trip at benchmark time (does a speech recogniser hear the text back?), and the owner's listening verdict.

**B2. The engine is already a field of a voice.**
- The voice library in the contract gives each voice its engine. There is no need for "engine" as a separate thing the app or the listener chooses.
- **Scenario.** The listener's default narrator is a Supertonic voice. The table is later updated because a permissive engine now passes. Volume 2 of a series silently gets a different engine and a whole new cast.
- **Amendment.** The engine follows the narrator voice the listener chose. Updating the app's defaults never changes the default of a listener who already has one.

**B3. Smaller points.**
- Any qualification must be tied to the exact pack, the runtime version and the text-normaliser version. Kokoro's failure came from a runtime change, not from its weights.
- An engine that only runs on an offload worker must never be a first choice, since offline is the default.
- "Mixing engines in one book is an explicit choice" adds an option whose export across two sample rates is undefined. Remove it.

### What the independent review confirmed holds

One engine per book; no mixing per passage; not trusting a pack's own language list; a re-render is offered, never silent. No change to the wire contract is needed, because keys already carry the engine.

## Resulting proposal: the engine follows the voice

Both reviews point the same way. The author recommends replacing the text of decision record 0014 with this design.

| Element | Design |
| --- | --- |
| What the listener chooses | A narrator voice, as already planned. Never an engine |
| What decides the engine | The chosen voice. The cast for that book is drawn from the same engine |
| Default | One default engine per language, used when the listener has not chosen a voice |
| When it is decided | At import, from the book's language, so fast start is unaffected |
| Mixed-language books | The engine is fixed per book and must be qualified for every language found in it; the language is set per utterance |
| Qualification | Lives with the voice module, per exact pack, runtime version and normaliser version. A language is advertised only after passing the four-part gate in B1, on a sample large enough to mean something |
| Style | Not used to choose an engine. Handled by the text normaliser and the per-take check with retry. It stays in the benchmark as a way to slice results |
| If an engine suits a book badly | The app records the share of flagged takes for the book; above a threshold it offers another voice, once |
| More engines | Arrive as optional voice packs. Picking one of their voices is how a listener gets a different engine, including one suited to a kind of book |
| Changing a default | A new decision record, with a listening verdict. It never changes what an existing listener already uses |
| Packs | Kept while any started book uses them; removal names the books that would stop |

**How this answers the owner's request.** Different models for different languages: yes, through a default per language and qualification per language. Different models for different kinds of book: yes, but by the listener picking a voice for that book, not by the app guessing the book's style.

**What it gives up.**
- The app never switches to a style-specialised engine on its own.
- A book cannot mix engines.
- A first-time listener hears the default engine unless they pick a voice.

**What it requires that does not exist yet.**
- A language tag per block from the document stage.
- A transcription step in the benchmark, and a much larger sample.
- A listening verdict from the owner on the current default.

## Decision

Accepted by the project owner on 2026-11-14: decision record 0014 was rewritten as "the engine follows the voice".
