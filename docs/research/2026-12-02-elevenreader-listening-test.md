# What closes the gap to ElevenReader: a blind listening test

Checked 2026-12-02. It feeds remote engine part 3 ([design](../plan/2026-11-23-remote-engine-design.md): "a smarter Voice engine that only the server runs") and proposes a new part, a scene-sound layer. Harness, commands and raw measurements are in [bench/listening](../../bench/listening/README.md).

**Result.** One listener (the owner) scored blind against ElevenReader's reading of the same passage. Three things moved the score, and the pipeline fixes moved it least:

1. **A server voice engine** beat the best Supertonic version by 12 points.
2. **A scene-sound layer** of ambience and effects decided whether a reading felt close to ElevenReader at all.
3. **Delivery taken from the text** (whispered, cried, sighed) beat a flat reading. It now needs emotion from the scene and an engine that controls emotion on one consistent voice.

Listening stays offline in all three: the server prepares, and the phone plays adopted audio (ADR [0020](../adr/0020-companion-runs-cast-and-voice-for-phones-that-cannot.md), [0021](../adr/0021-processors-are-plug-and-play-and-a-book-pins-where-each-runs.md)).

## Method

- **Text:** *The Phantom of the Opera*, chapter 1, as in the owner's ElevenReader library (public domain).
  - "opening": mostly narration.
  - "door": dialogue-heavy, with a whisper, short lines and an interrupted reply.
- **Reference:** ElevenReader in its own app, read by its one narrator ("Brian"). It scores 100 and was not part of the blind set.
- **One voice per version,** as ElevenReader uses. Character voices were left out on purpose.
- **Blinding:** each clip set to −18 LUFS, random letters per session, the key opened only after scoring.
- **Versions compared:**
  - **today:** the app's pipeline reproduced from the code.
    - Cast's rule that any balanced quotation is speech.
    - Conductor `passages.v1`: up to 400 bytes per take, 250 ms after each.
    - Voice 1.4.0 `fit_silence`.
    - Supertonic 3, preset M1, 5 steps, seed 42, through sherpa-onnx 2.0.1's Python binding, not Voice's C path or a phone.
  - **smoothed:** the same engine with pipeline-only fixes:
    - one take per paragraph run;
    - French titles spelled out, quotation marks and dashes removed;
    - pauses by structure (180 / 400 / 650 ms);
    - long silences inside a take shortened;
    - level matched per take.
  - **kyutai:** `kyutai/tts-1.6b-en_fr` (CC-BY 4.0) with the smoothed plan. Its narrator is an Expresso recording (CC BY-NC 4.0).
  - **+sound layers:** see "Scene sound".
  - **delivery:** see "Delivery".

## Scores

The door passage was scored in every session. The opening was only flagged and annotated.

| Session | Question | Versions (score) |
|---|---|---|
| 1304 | Pipeline or engine? | kyutai **86** · smoothed 74 · today 69 |
| 1327 | Does a sound layer matter? | kyutai + sounds v1 **66** · kyutai, no sounds 4 |
| 1342 | Louder rustle, add breathing | sounds v2 **80** · sounds v1 56 |
| 1404 | Delivery from reporting verbs | delivery + v2 **63** · no delivery + v2 25 |
| 1433 | Remove the footsteps heard in v2 | delivery + v3 **76** · delivery + v2 29 |

- **Treat each session as a ranking, not as absolute numbers.**
  - The same clip without delivery (Kyutai + sounds v2) scored 80 in session 1342 and 25 in 1404.
  - Today's door scored 74 in an earlier partial session (its key was rebuilt from cached clip lengths) and 69 in 1304.
  - The judgement follows what is beside the clip and what the listener is attending to: the sounds in 1327, the voice in 1404.

The owner's notes, quoted:

| Session | Version | Note |
|---|---|---|
| 1304 | today, opening | "read mm instead of monsieur" |
| 1304 | kyutai, opening | "no pauses at all" |
| 1304 | kyutai, door | "some parts were very expressive others were flat … skips some commas or full stops or exclamation marks like Mother! Mother!" |
| 1327 | kyutai + sounds v1 | the background is good; the rustle after "Listen!" was too quiet; "missed hard breathing of the girl" |
| 1342 | sounds v2 | "no intonation when whispering, questions, crying" |
| 1404 | overall | "in both we hear the footsteps but the text says no footsteps" |
| 1433 | overall | "It's the ghost! cried → no crying but rather yelling; the same character but different voices" |

## Finding 1: the engine matters more than the pipeline

**Evidence.** Kyutai scored 12 points over the best Supertonic version. The pipeline fixes gained 0 to 5, within the spread between sessions.

They did measurably cut silence: 19.9 → 14.7 s on the opening, 20.7 → 15.8 s on the door. They also fixed one heard error: "MM." read as letters.

**Caveat.** Kyutai read with a recorded human narrator and Supertonic with a preset, so part of the 12 points may be timbre rather than engine.

**Cost on the first host** (Apple M5, 32 GB):

| Engine | Speed | Memory and licence |
|---|---|---|
| Supertonic 3 (CPU, 4 threads) | 243 s of audio in 38 s | Already on the phone |
| Kyutai 1.6B (MLX, bf16) | 222 s in 890 s, about 4× slower than real time | Fits. A 10-hour book would take about 40 hours, estimated from this one run. |
| Fish Audio Drama 3 (MLX 4-bit, 23.8 GB) | Did not run | Held 24 GB and thrashed swap; no take in 17 min, even with other apps closed. Its licence forbids hosting it as a service for third parties. |

**Implications for part 3** (proposal):
- **Host memory.** A server engine above about 4B parameters needs a host with more than 32 GB. The figure of 48 GB or more is an estimate, not a measurement.
- **Measurements still missing:** 8-bit quantisation and batching (Kyutai), French reading, and long-form stability over a chapter.
- **Licences.** Kyutai's weights are CC-BY 4.0. The Expresso voices are CC BY-NC 4.0: non-commercial use, with attribution. Serving them to other people's phones needs the same licence screen ADR 0020 already requires for Supertonic.

## Finding 2: a scene-sound layer is part of the gap

**Evidence.** The same Kyutai reading scored 4 without sounds and 66 with them (session 1327). Each fix to the sounds then won blind: v2 over v1 80–56, v3 over v2 76–29.

**What was built** (prototype, door passage):
- **Cues:** a background for the scene and three effects the text names (a rustle, a key and door, a slam), written by hand in place of a cue stage. Each effect sits in a pause, never over a word. A breathing layer runs under "Nothing was heard but the hard breathing of the girls".
- **Background:** generated by `mlx-community/stable-audio-3-small-sfx` (Stability AI Community Licence; non-commercial use allowed, outputs belong to the user). 110 s took about 3 s on the M5, with 3.9 GB peak memory.
- **Effects:** CC0 or public domain (Kenney RPG audio, OpenGameArt, Wikimedia Commons), less than 1 MB in all. The v3 silk rustle and breathing are generated.
- **Mix:**
  - the background sits 20 dB under speech in pauses and drops 6 dB more under speech;
  - it follows the scene ("an agonizing silence" lowers it 8 dB);
  - it loops with a crossfade.
- **Intelligibility:** Whisper's word error changes by at most 0.8 points with the sounds added.

**Lessons that should shape the design:**
- **A wrong sound is heard and costs more than a missing one.**
  - v2's generated breathing had thumps about 0.7 s apart (walking pace) and its rustle three short hits. The owner heard footsteps where the text says "There was no sound of footsteps."
  - Generated sounds need screening before use: count sharp transients and check for regular rhythm, and run speech recognition to catch syllables.
- **Prompts must not name the unwanted sound.** "no footsteps" in a prompt can produce footsteps. The model also ignores negative prompts at its distilled setting (CFG 1).
- **Effects the text names belong in the pauses next to them.** Placement was never criticised; level and choice of sound were.

**Shape of the work** (proposal, a new part after part 3):
1. **A cue stage.** On Companion, a language model reads a scene and returns its ambience and the sounds the text names. Each cue is anchored by position and quote (ADR [0005](../adr/0005-corrections-anchored-by-position-and-quote.md)).
2. **Audio for each cue.** First from a small CC0 library, then from a generator on Companion. Generated sounds pass the screening above.
3. **Mixing in the player.** The phone lays the sounds under the adopted takes, so listening stays offline.

The layer should be quiet, sparse and a setting; whether it's on by default is the owner's call. A book pins it like its other choices (ADR 0021).

## Finding 3: delivery has to come from the scene, on one voice

**Evidence.** Seven quoted lines were each given a style from their reporting clause and read by the same Expresso speaker's recording in that style:
- "whispered" → whisper
- "very loudly" → projected
- "quavering" → confused
- "sighed" → calm
- "cried" → fast

The narration was unchanged. This won 63 to 25 (session 1404). By measurement, the fast lines are 20–30 % shorter, the whisper less voiced, and the projected line pitched almost twice as high.

The mix had to keep a per-style level after level matching (whisper −9 dB, projected +3). Without it, a whisper plays as loud as speech.

**Limits found** (session 1433):
- **The verb is not the emotion.** In the 1911 translation, "little Jammes had cried" means she called out. The scene is fear ("with every mark of real terror"), and this speaker has no fearful recording. A word list cannot choose a delivery; the scene's emotion has to be read.
- **Swapping the reference recording changes the timbre.** One character sounded like several people.
- **Recognition on whispers.** Whisper heard the whispered "Listen!" as "La Femme". Recognisers are weak on whispers, but this may hide a garbled take.

**Implications** (proposal):
- Cast, or a language-model stage on Companion, outputs a delivery for each line from the scene, both emotion and manner. It goes into the Script as a field of the utterance, a contracts change.
- Voice needs an engine that takes that delivery as a control (instructions or inline tags) on one fixed voice. Kyutai's open model has no such control. Drama 3 has inline cues but does not fit the first host. Other candidates are not yet checked for this.

## Finding 4: pipeline fixes to ship anyway

These help the phone and the server alike. They are small:
- **Read French titles in English text.** Voice's English normaliser leaves "MM." and "M." as they are, and Supertonic spells them. This was heard by the owner.
- **Pauses that follow the text.**
  - Every version drew pause flags, Kyutai included ("no pauses at all", "skips … Mother! Mother!").
  - Today's app gives about 0.7 s after every sentence-ending take and about 0.33 s after the others, whatever the structure: Voice's 400 ms or 40 ms tail, plus the Conductor's 250 ms and the next take's 40 ms lead.
  - Sentence takes with planned pauses would also let a server engine respect punctuation.
- **Level matching that keeps intended differences** (a whisper, a raised voice) once delivery exists.

## Recommended order (proposal)

1. **Normaliser fix in Voice** (titles). Small, and heard.
2. **Part 3 design: an engine with emotion control on a consistent voice.** Size the host, measure French and a full chapter, and check licences for serving other phones. Delivery (finding 3) is part of this choice, not a separate project.
3. **Scene-sound layer design:** the cue stage, library, generator and player mixing.
4. **Pauses by structure** in the Conductor/Voice plan, measured again with the chosen engine.

## Limits of this evidence

- **One listener,** the owner, scoring one passage. The opening was annotated, not scored.
- **English only.** French, the language where Supertonic is weakest, was not tested.
- **One voice** throughout; character voices were left out.
- **Supertonic not on the phone.** Its audio came from the Python binding on a Mac, not the app or a phone.
- **ElevenReader heard in its app,** from memory of its reading, not in the blind set.
- **Scores drift between sessions** (see "Scores").
- **Not measured:** energy per hour of audio on the server, long-form stability, and what a listener with no project involvement prefers.
