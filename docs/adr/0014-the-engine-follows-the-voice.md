---
status: accepted
date: 2026-11-14
---

# The engine follows the voice

The project owner asked to consider different models for different languages and kinds of book. A first proposal, in which the app picked an engine per book from its language and style using a benchmark-gated table, was rejected after [review](../architecture/reviews/2026-11-14-engine-per-book-review.md). The accepted design: the listener never chooses an engine. They choose a narrator voice, and the voice determines the engine; the cast of that book is drawn from the same engine. Each language has one default engine for listeners who choose nothing. A book records the engine it was started with and keeps it.

This record was first numbered 0013; it was renumbered to avoid a clash with another record created the same day.

## Considered options

- **The app picks an engine from the book's language and style.** Rejected. Style is only known after analysis, but the engine must be fixed before the first sentence is heard. Style also varies within a book. And in the benchmark the differences that looked like style were really quotation marks, numbers and names, which are the text normaliser's job.
- **The listener picks an engine.** Rejected. They have no basis for the choice, and it is one more option on the screen.
- **One engine for everything.** Rejected. It ties the product to one upstream project and rules out a better engine for a given language.
- **An engine per passage or character.** Rejected. Voices do not carry between engines, and sample rates and loudness differ.

## Rules

- **Decided at import, from language.** The fast start is unaffected.
- **One engine per book, language per utterance.** The engine must be qualified for every language found in the book. A French novel with English dialogue is read by one engine that is told the language of each sentence.
- **Qualification has four parts.** An engine is offered for a language only after passing all of: plausible length for the text, no dropped words, a speech recogniser hearing the text back, and the owner's listening verdict. The sample must be large enough to mean something; zero failures in eight takes still allows a failure rate near one in three.
- **Qualification is tied to exact versions.** The model pack, the runtime and the text normaliser. A runtime update alone broke one engine in the benchmark.
- **A pack's own language list is not trusted.**
- **Style is not used to choose an engine.** It stays in the benchmark as a way to slice results. When a book suits its engine badly, the app sees it in the share of flagged takes and offers another voice, once.
- **More engines arrive as optional voice packs.** Picking one of their voices is how a book gets a different engine, including one suited to a kind of book.
- **Defaults never change under a listener.** Changing a language's default engine is a new decision record with a listening verdict, and it applies to listeners without a default voice only.
- **An engine that runs only on an offload worker is never a default.**
- **Packs are kept while a started book uses them.** Removing one names the books that would stop.

## Consequences

- The app never moves a book to a style-specialised engine on its own.
- A book cannot mix engines.
- A first-time listener hears the default engine unless they choose a voice.
- The document stage has to tag the language of each block, which it does not do yet.
- The benchmark needs a transcription step and a far larger sample before it can qualify anything. Today's results rank the engines; they do not qualify them.
- The owner has listened to the Supertonic 3 voice samples and judged that they sound correct (2026-11-14), which is one of the four parts of qualification. A transcription check on 300 sentences per language then qualified Supertonic 3 for English and found a defect in French (short lines and digits are mispronounced; see decision record 0012). English is a qualified default. French is a provisional default with a known defect and two mitigations.
