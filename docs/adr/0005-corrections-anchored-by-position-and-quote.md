---
status: accepted
date: 2026-11-14
---

# Corrections are anchored to the source by position and quoted text

A listener's correction must survive a parser or analysis stage being replaced, so it cannot refer to ids those stages produce. Each correction stores where the passage sits in the source file and its exact words with a little context. Position is tried first, the words confirm it, a nearby search rescues a miss, and anything still unplaced is shown to the listener instead of applied.

## Considered options

- **Quoted text only.** Independent of every stage, but short repeated lines are ambiguous and every re-attach searches the whole book.
- **Source position only.** Cheap and exact while the parser is unchanged, but a parser that counts positions differently moves a correction to the wrong sentence with no way to notice.
- **Keep stage ids and require each new parser to supply an old-to-new mapping.** Makes every replacement carry migration work, which defeats replaceable stages.

## Consequences

- Position needs a definition per source type (EPUB, PDF, web page), and the quote must be stored in a normalised form.
- A matching threshold has to be tuned on real books and guarded by a test that swaps parsers.
- The interface needs a place for corrections that could not be placed.
