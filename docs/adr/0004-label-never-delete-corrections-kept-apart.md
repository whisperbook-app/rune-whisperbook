---
status: proposed
date: 2026-11-14
---

# Parsing labels text instead of deleting it, and corrections are stored apart from suggestions

Cleaning a book assigns each block a role and a spoken or skipped default; nothing is removed. Automatic decisions (roles, speakers, voices) are suggestions, and the listener's corrections are kept separately and applied on top. This was chosen because the previous attempt made parsing mistakes unrecoverable and locked settings once audio existed; here a wrong guess is one tap to fix and survives any re-analysis or model swap.

## Considered options

- **Delete unwanted text while parsing.** Smaller data and simpler screens, but a wrong guess cannot be undone without re-importing.
- **Let a language model rewrite the text clean.** Handles odd layouts, but can drop or invent words and breaks the link between audio and source text.
- **Store corrections inside the analysis results.** Fewer moving parts, but re-running a stage would overwrite what the listener decided.

## Consequences

- The reader has to show skipped blocks unobtrusively.
- Every later stage consumes an "effective view" (suggestions plus corrections), which the conductor must build.
