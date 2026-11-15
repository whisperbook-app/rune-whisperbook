---
status: accepted
date: 2026-11-14
accepted_by_owner: 2026-11-15
---

# A passage the book voice cannot speak is read in the book language

The project owner delegated design calls for the night of 2026-11-14 ("make the right call"). This is the one call from that night that is hard to reverse, so it is recorded here. The owner reviewed and accepted it on 2026-11-15, with this reason: it suits the book. A French book is read with a French accent, including the passages it quotes in another language.

Decision record [0014](0014-the-engine-follows-the-voice.md) fixed one engine per book and one language per utterance. Once the document stage tags languages, a book can contain a language its voice cannot speak: the French default is a Piper voice that speaks French only, and a French novel can quote a paragraph of English. The first implementation withheld all voice work for such a book until the listener chose another voice, and where the gap was not detected in advance, the voice module refused the passage and preparation stopped there.

The accepted rule: a passage in a language the book voice cannot speak is read by the book voice in the book language. The script says so explicitly, and the app can tell the listener how many passages are affected. A book is blocked only when the voice cannot speak the book's own language.

## Considered options

- **Withhold all voice work until the listener picks another voice.** Rejected. One quoted paragraph would stop a whole book, and the only French voices today are French-only, so every French book with an English passage would stop.
- **Let the voice module fall back by itself.** Rejected. The module would then read text in a language nobody asked for, invisibly, and the same request would mean different things on different engines.
- **Only ask for language tags when the voice is multilingual.** Rejected. The tags describe the text, not the voice. Dropping them loses information that a later voice change, a second engine or an export needs.
- **Skip the passage.** Rejected by decision record 0004: nothing is deleted.

## Rules

- **The tag stays true to the text.** An utterance's language is always the language of its text.
- **The fallback is a second, explicit field.** When the book voice cannot speak that language, the conductor adds the language the engine is told to use. It is only ever the book language, and only the conductor sets it.
- **The voice module never falls back.** It reads in the language it is given and refuses one it does not support.
- **Tagging never makes a book worse than before tagging.** Before tags, such a passage was read in the book language. It still is.
- **The listener is told.** The conductor reports, per chapter, how many passages are read in another language than their text.
- **The book's own language has no fallback.** If the voice cannot speak it, voice work is withheld and the missing language is reported.
- **Each profile states its languages.** A module's language list is per operation today, which cannot tell a French-only engine from a multilingual one in the same module. Profiles gain their own list.

## Consequences

- A French book read by a French-only voice pronounces its English passages with French rules. The owner takes this as fitting the book rather than as a defect: the passage is heard with the accent of the book's language. Nobody has listened to a rendered example yet. A multilingual voice reads the passage in its own language instead.
- Changing the voice to one that speaks the passage's language re-renders only those passages, because the language given to the engine is part of a take's identity.
- The contract needs two additions (the second language field, languages per profile), and the voice module and conductor need to adopt them.
- The share of passages read in the wrong language is a signal the app can use to offer a multilingual voice, once, in the same way as the share of flagged takes.
