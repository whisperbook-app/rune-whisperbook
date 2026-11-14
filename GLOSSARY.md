# Whisperbook

Turning a book into a multi-voice audiobook on a phone, and listening to it while following the text.

## Language

### People

**Listener**:
The person using the app to hear and follow a book.
_Avoid_: User, reader

**Character**:
A person in the story who can speak.
_Avoid_: Persona, speaker (a speaker is a role in one passage, not a person)

**Heard**:
Actual audio sample ranges reported by playback. Seeking past a passage does not make it heard. Accepted character voices never change just because a later suggestion arrives.

**Narrator**:
The voice that tells the story outside of speech. May be one of the characters.

**Cast**:
All the characters of one work. A collection of stories has one cast per story.
_Avoid_: Roster, character list

### Text

**Book**:
What the listener imports, with its text and its audio. Usually one work, sometimes a collection of several.

**Work**:
One story with its own cast. A novel is one work; a collection of short stories is several.
_Avoid_: Document, publication

**Chapter**:
A named part of a book that the listener can include or leave out.

**Block**:
One piece of book text as laid out by the author or publisher: a paragraph, a heading, a footnote.
_Avoid_: Paragraph (a paragraph is one kind of block), and "block" for a pipeline step (that is a stage)

**Role**:
What a block is: body, heading, footnote, page number, running header, table, front matter.
_Avoid_: Type, label

**Skipped**:
A block that stays in the book but is not read aloud.
_Avoid_: Deleted, removed, cleaned

**Sentence**:
The unit that is highlighted while listening.

**Passage**:
Any stretch of text the listener selects, from one sentence to several blocks.
_Avoid_: Selection, segment

**Speech**:
A stretch of text spoken by a character.
_Avoid_: Quote, dialogue, line

**Narration**:
Text that is not speech.

### Decisions

**Attribution**:
The claim that a piece of speech is spoken by a given character.

**Suggestion**:
A proposed decision with evidence and uncertainty. Confidence may be unknown; an uncalibrated rule does not invent a probability.
_Avoid_: Guess, prediction

**Correction**:
A decision made by the listener. It always overrides a suggestion.
_Avoid_: Edit, override

**Anchor**:
What ties a correction to the book: where the passage sits in the source, and its words.
_Avoid_: Reference, pointer, id

**Ambiguity**:
A suggestion that is both uncertain and affects enough of the book to be worth asking about.

**Quick check**:
The optional step before listening where a few ambiguities are settled.
_Avoid_: Setup, review, wizard

### Sound

**Voice**:
A speaking identity that can be given to a character or the narrator.
_Avoid_: Speaker, preset

**Voice assignment**:
Which voice a character speaks with in a book.
_Avoid_: Casting, mapping

**Utterance**:
A logical, independently addressable passage, normally a sentence or phrase. Its identity is separate from a rendering or physical audio file.
_Avoid_: Chunk, segment

**Take**:
One rendering of an utterance, referencing audio and sample ranges. Several takes can be valid for the same requested work or share one physical file.
_Avoid_: Clip, segment, audio file

**Script**:
The ordered utterances of a chapter, each with its voice.
_Avoid_: Render plan, playlist

**Readiness**:
Contiguous playable audio ahead of the listening position, ending at the first missing or stale required take.
_Avoid_: Buffer, progress

**Derivation key**:
The effective requested computation, including exact output-affecting dependencies. It does not identify the output bytes or guarantee deterministic generation.

**Artifact digest**:
SHA-256 of actual immutable bytes. Multiple artifact digests may satisfy one derivation key.
