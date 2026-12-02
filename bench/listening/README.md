# Blind listening test against ElevenReader

Date: 2026-12-02. Findings and what they imply: [docs/research/2026-12-02-elevenreader-listening-test.md](../../docs/research/2026-12-02-elevenreader-listening-test.md). Question it answers: is Whisperbook's gap to ElevenReader mostly the **pipeline** (how takes are cut, joined and paused) or the **engine** (the voice model)? The answer decides whether to spend effort on pipeline fixes that also help the phone, or on a server-only engine on Companion (remote-engine design, part 3).

## Design

- **Text:** two passages from chapter 1 of *The Phantom of the Opera*, as shown in the owner's ElevenReader library. The text is public domain ([passages.json](passages.json)).
  - `opening` is narration with a few lines of speech.
  - `door` is dialogue-heavy, with short lines, a whisper and an interrupted reply.
- **Reference:** ElevenReader's own reading, with its "Brian" voice, played in the ElevenReader app. It scores 100. Its audio is not copied here.
- **One voice for every arm,** as ElevenReader reads with one narrator. Character voices are deliberately left out, so a change of timbre doesn't mix with the question.
- **Arms.** Each is a plan, an engine and a mix:

| Arm | Plan ([plan.py](plan.py)) | Engine | Mix ([render.py](render.py)) |
|---|---|---|---|
| `today` | Speech and narration are separate takes. One kind's sentences merge within a paragraph up to 400 bytes (Conductor `passages.v1`). Every take is followed by 250 ms. The text is as Voice's English normaliser leaves it ("MM.", quotation marks). | Supertonic 3, voice M1, 5 steps, seed 42, sherpa-onnx 2.0.1 | Voice 1.4.0 `fit_silence`: 40 ms before the first sound; after the last, 400 ms if the text ends a sentence, else 40 ms. |
| `smoothed` | The same speech/narration split. One kind's run in a paragraph is one take. Titles are spelled out. Quotation marks and dashes are removed. Pauses follow the structure: 180 ms inside a paragraph, 400 ms after a line ending in a colon, 650 ms between paragraphs. | Same | Trimmed to 40 ms both sides. Silences inside a take longer than 600 ms are cut to 420 ms. Speech level is matched across takes. |
| server arms | `smoothed` | Any adapter (see below) | `smoothed`, so that `smoothed` against a server arm isolates the engine |

- **Blinding** ([blind.py](blind.py)):
  - every clip of a passage is set to −18 LUFS, with peaks under −1 dBFS;
  - letters are random per passage;
  - the key is in the session's `key.json`, to open only after rating.

## Run

```sh
PY=../voice-engines/.venv/bin/python        # sherpa-onnx 2.0.1, the pinned Supertonic pack in ../voice-engines/.cache
$PY render.py --arm today
$PY render.py --arm smoothed
$PY blind.py today smoothed                 # prints out/sessions/<stamp>/index.html
```

1. Serve the sessions folder. The page loads audio over HTTP.
   - From Claude Code: the `listening-test` entry in `.claude/launch.json`.
   - Otherwise: `python3 -m http.server 8792 --directory out/sessions`.
2. Open `http://localhost:8792/<stamp>/`.
3. Score the clips, then press **Save results**; the file lands in `~/Downloads`.
4. Run `python3 unblind.py out/sessions/<stamp>`. It writes `results.md` next to the key.

## Adding a server engine

An adapter is any command that takes `--takes takes.json --out DIR` and writes `DIR/<id>.wav` for each take, plus `DIR/engine.json`. [synth_supertonic.py](synth_supertonic.py) is the reference. Run it from the engine's own environment:

```sh
$PY render.py --arm kyutai --plan smoothed --engine "/path/to/kyutai-venv/bin/python synth_kyutai.py --voice ..."
$PY blind.py today smoothed kyutai
```

## Server engines tried (2026-12-02)

Both use one narrator voice: `expresso/ex04-ex01_narration_001_channel2_686s.wav` from `kyutai/tts-voices` at `323332d3`. It comes from the [Expresso](https://speechbot.github.io/expresso/) dataset, CC BY-NC 4.0, so it is for non-commercial use only. Its transcript is in [voices/](voices/). The voice was chosen as the male storytelling clip, by estimated pitch (about 142 Hz) and content.

| Arm | Model | Environment | Result on the M5 (32 GB) |
|---|---|---|---|
| `kyutai` | `kyutai/tts-1.6b-en_fr` at `f6543960`, CC-BY 4.0, 4.07 GB. Runner defaults, bf16. | `.venvs/kyutai` (moshi-mlx 0.3.0) | Rendered: 222 s of audio in 890 s, about 4× slower than real time. No take failed. |
| `drama3` | `mlx-community/fish-audio-drama-3-4bit` at `2b0c8028`, Fish Audio Community Licence, 23.8 GB. Cloned from the same clip. | `.venvs/mlxaudio` (mlx-audio 0.6.9) | **Did not fit.** The model held 24 GB and thrashed swap; after 17 minutes it had produced no take. It needs a host with more memory (48 GB or more is an estimate, not measured). |

```sh
uv venv .venvs/kyutai --python 3.12 && uv pip install --python .venvs/kyutai/bin/python moshi-mlx huggingface_hub soundfile
$PY render.py --arm kyutai --plan smoothed --engine "$PWD/.venvs/kyutai/bin/python synth_kyutai.py"
```

- Weights live in `../voice-engines/.cache/hf` and are read offline.
- moshi-mlx's older `huggingface_hub` needs `refs/main` in each Kyutai repo's cache folder, set to the pinned revision.

## Result, session 20261202-1304 (owner, one listener)

The door passage was scored; the opening was flagged but not scored. ElevenReader = 100.

| Arm | Door | Flags and notes |
|---|---:|---|
| kyutai | **86** | Door: flat in places, pauses. "Some parts were very expressive, others were flat; it seems to skip some commas, full stops or exclamation marks, like Mother! Mother!" Opening: "no pauses at all". |
| smoothed | 74 | Door: none. Opening: pauses, flat, volume. |
| today | 69 | Door: seams, pauses. Opening: misread, "read mm instead of monsieur". |

- Today's version scored 74 on the door in an earlier, partial session (key rebuilt in `out/sessions/20261202-1216-recovered.json`). So one score moves by about ±5.
- **Reading:**
  - The engine moved the score more (+12 over smoothed) than the pipeline fixes did (+0 to +5, within that spread).
  - Kyutai's remaining faults are pauses at punctuation and uneven expression.
- **Limits:**
  - One listener and one scored passage.
  - Kyutai used a recorded human narrator, Supertonic a preset voice, so part of the gap may be timbre rather than engine.

## Scene ambience prototype (door passage)

ElevenReader lays background sounds under some scenes. This layer tests the same idea, kept apart from the voice question: an arm's voice track with and without the sounds, and the same pauses in both.

- **Cues** ([ambience/door.cues.json](ambience/door.cues.json)), written by hand in place of a future cue stage.
  - **Background:** a backstage room tone at 20 dB under the speech in pauses. It drops a further 6 dB while someone speaks, and 8 dB more through "An agonizing silence now reigned".
  - **Effects:** three, each placed in a pause and never over a word: a rustle of silk behind the door, the key and the door opening, and the door slammed.
- **Background generated** by [gen_ambience.py](gen_ambience.py) with `mlx-community/stable-audio-3-small-sfx` at `ca6c3871` (Stability AI Community Licence). 110 s took about 3 s, with 3.9 GB peak memory.
  - Of three seeds, seed 3 was kept by measurement, not by ear: loudness range 5.9 LU, lowest peaks.
  - Whisper heard no speech in any of them, only its usual "Thank you." on silence.
- **Effects** live in `.cache/sfx/` (git-ignored):

| Sound | File | Licence | SHA-256 |
|---|---|---|---|
| Silk | Kenney RPG audio `cloth1.ogg`, `cloth3.ogg` (opengameart.org `RPGsounds_Kenney.zip`) | CC0 (licence.txt in the pack) | zip `3ae398ad…` |
| Key and door | opengameart.org `door_open_1.mp3` | CC0 | `f67b69fc…` |
| Door slam | Wikimedia Commons `Closing_an_old_door.ogg` | Public domain | `340796b5…` |

```sh
.venvs/mlxaudio/bin/python gen_ambience.py ambience/door.cues.json --seeds 1 2 3
$PY ambience.py --arm kyutai --cues ambience/door.cues.json --bed out/ambience/beds/door-seed3.wav
$PY blind.py --passages door kyutai+gaps kyutai+amb
```

Speech recognition is unaffected: Whisper's word error changes by at most 0.8 points with the sounds added (today 3.1 → 3.9 %, smoothed 7.8 → 7.8 %, Kyutai 4.3 → 4.3 %).

### Result, session 20261202-1327 (Kyutai, door, ElevenReader = 100)

| Arm | Score | Note |
|---|---:|---|
| `kyutai+amb` (v1) | **66** | "The background noise is good, but when they said listen … the noise was very low so we couldn't hear it." Expression flat despite "signs of crying". "Missed hard breathing of the girl." |
| `kyutai+gaps` | 4 | "No sound effect." |

- The voice track without sounds is the same audio that scored 86 the session before.
- With ElevenReader's scene sounds as the reference, a reading with none was judged far from it. The scale moved to the sound layer.

### v2 ([ambience/door.cues.v2.json](ambience/door.cues.v2.json))

- **Rustle:** 12 dB louder (−18), lowpass at 4.5 kHz instead of 2.5 kHz, a third cloth sound, and a 2.2 s pause.
- **Breathing:** a new layer from "An agonizing silence" to "Listen!", generated with `--layer breathing`.
  - Seed 2 was kept because Whisper heard only "Oh" in it. Seeds 1 and 3 were heard as rhythmic "hey"/"oh" syllables, a risk of sounding uncanny.
- **Check:** Whisper's word error is 3.5 % with v2, against 4.3 % with v1.
- **Session:** `20261202-1342` compares v1 and v2 blind.

### Result, session 20261202-1342

| Arm | Score | Note |
|---|---:|---|
| `kyutai+amb2` (v2) | **80** | Flat: "no intonation when whispering, questions, crying, etc." |
| `kyutai+amb` (v1) | 56 | Seams, flat: "the pause after listen is gone, and there is no hard breathing"; "Jammes whispering listen but we hear the same intonation". |

- v1 scored 66 in the previous session, so one score moves by about ±10. v2 still leads clearly.
- What's left is delivery: whispered, questioning and crying lines are read in one tone.
- The text names each delivery in its reporting clause ("whispered:", "in a quavering voice, asked:", "said very loudly:", "cried", "sighed").
  - Cast already finds these clauses for attribution.
  - Kyutai's voice bank has the narrator (Expresso `ex01`) in other styles: whisper, projected, confused, calm and more.

```sh
.venvs/mlxaudio/bin/python gen_ambience.py ambience/door.cues.v2.json --layer breathing --seeds 1 2 3
$PY ambience.py --arm kyutai --cues ambience/door.cues.v2.json --bed out/ambience/beds/door-seed3.wav \
    --layer breathing=out/ambience/beds/door-breathing-seed2.wav --tag 2
```

## Delivery from reporting clauses (Kyutai, door)

The `delivery` plan in [plan.py](plan.py) gives each quoted line a style.

- **Rules.** The style comes from the narration that reports the line, nearest first:
  1. the sentence after the line in its paragraph;
  2. a previous paragraph ending in a colon;
  3. the sentence before the line.
- **Mapping.** The first clause with a delivery word wins:
  - whisper → `whisper`
  - loudly, shout → `projected`
  - quaver, trembl → `confused`
  - sigh, murmur → `calm`
  - cried, exclaim → `fast`
  - "said" leaves the narrator's voice.
- **On the door passage:**
  - "It's the ghost!" little Jammes had cried → `fast`
  - whispered: "Listen!" → `whisper`
  - in a quavering voice, asked: "Who's there?" → `confused`
  - said very loudly: "Is there any one…" → `projected`
  - Meg's two cried lines → `fast`
  - sighed: "Mother! Mother!" → `calm`
- **Voices.** [synth_kyutai.py](synth_kyutai.py) reads each styled line with the same Expresso speaker (`ex01`) recorded in that style, from `kyutai/tts-voices` at `323332d3`, CC BY-NC 4.0.
- **Level.** The mix keeps a per-style offset after level matching (whisper −9 dB, calm −3, confused −2, fast +1, projected +3); matching alone would play a whisper as loud as speech.
- **Reuse.** `--reuse kyutai` copied the 12 unchanged narration takes, so only the 7 styled lines were synthesised.

Measured before listening (plain → styled):
- "fast" lines are 20–30 % shorter;
- the whisper's voiced share drops from 0.66 to 0.45;
- the projected line's pitch rises from 156 to 293 Hz;
- Whisper's word error is unchanged (3.5 %).

One risk: Whisper hears the whispered "Listen!" as "La Femme". Recognisers do poorly on whispers, so it may still sound right, but it may be garbled. Kyutai's runner fixes its seed, so drawing another take would need a runner change.

```sh
$PY render.py --arm kyutai-delivery --plan delivery --passages door --reuse kyutai --engine "$PWD/.venvs/kyutai/bin/python synth_kyutai.py"
$PY ambience.py --arm kyutai-delivery --cues ambience/door.cues.v2.json --bed out/ambience/beds/door-seed3.wav \
    --layer breathing=out/ambience/beds/door-breathing-seed2.wav --tag 2
$PY blind.py --passages door kyutai+amb2 kyutai-delivery+amb2
```

Session `20261202-1404` compares, blind, v2 ambience with and without delivery.

### Result, session 20261202-1404

| Arm | Score | Flags |
|---|---:|---|
| `kyutai-delivery+amb2` | **63** | pauses |
| `kyutai+amb2` | 25 | none |

- Overall note: "in both we hear the footsteps but the text says no footsteps."
- The same `kyutai+amb2` scored 80 the session before. Scores only compare within a session; across sessions they drift with what is beside them.
- **Where the footsteps came from.** Counting sharp transients (more than 12 dB over the local median):
  - v2's breathing layer: 31 in 30 s, about 0.7 s apart, which is walking pace;
  - its rustle: 6 hits in 2 s;
  - the background bed: 3 in 110 s.

### v3 ([ambience/door.cues.v3.json](ambience/door.cues.v3.json))

- **Breathing.** A new prompt asks for close, shallow breaths, and the prompts no longer name the unwanted sound. Seed 12 of five has 8 transients a minute (v2's had 62).
- **Silk.** The rustle is one generated silk swish (seed 21 of four, no transients), not three cloth hits.
- **Effect.** In the sound layer alone, transients between 5 s and 26 s fall from 12 to 4, and from 18 to 10 over the passage.
- **Session.** `20261202-1433` compares, blind, v2 and v3 sounds with delivery.

### Result, session 20261202-1433

| Arm | Score |
|---|---:|
| `kyutai-delivery+amb3` | **76** |
| `kyutai-delivery+amb2` | 29 |

- **Owner's note:** "It's the ghost! cried → no crying but rather yelling, we have the same character but different voices, confusing crying with shouting."
- **The footsteps fix worked.**
- **Delivery has two limits.**
  - **The verb is not enough.** In the 1911 translation, "had cried" means "called out". The scene asks for fear ("with every mark of real terror"), and the narrator (`ex01`) has no fearful recording. Choosing a delivery needs the scene's emotion as well as the verb, and an engine that can render that emotion.
  - **Swapping the reference voice per style changes timbre,** so one character sounds like several people. Delivery should come from the same voice under a style or emotion control, not from another recording.

```sh
.venvs/mlxaudio/bin/python gen_ambience.py ambience/door.cues.v3.json --layer breathing --seeds 11 12 13 14 15
.venvs/mlxaudio/bin/python gen_ambience.py ambience/door.cues.v3.json --layer silk --seeds 21 22 23 24
$PY ambience.py --arm kyutai-delivery --cues ambience/door.cues.v3.json --bed out/ambience/beds/door-seed3.wav \
    --layer breathing=out/ambience/beds/door-breathing-seed12.wav --layer silk=out/ambience/beds/door-silk-seed21.wav --tag 3
```

## Measured before listening (2026-12-02)

A silence is a run of 10 ms frames whose peak is under 1 % of the take's peak, which is Voice's own threshold. Runs of 150 ms or more are counted.

| Arm | Passage | Length | Silences | Median | 90th percentile | Longest | Total silence |
|---|---|---:|---:|---:|---:|---:|---:|
| today | opening | 126.9 s | 46 | 320 ms | 745 ms | 1530 ms | 19.9 s |
| today | door | 102.2 s | 48 | 385 ms | 720 ms | 880 ms | 20.7 s |
| smoothed | opening | 121.4 s | 39 | 390 ms | 530 ms | 810 ms | 14.7 s |
| smoothed | door | 96.9 s | 38 | 360 ms | 720 ms | 730 ms | 15.8 s |

- Untrimmed Supertonic takes carry a median 475 ms of silence before the speech and 585 ms after it. Voice 1.4.0's trim removes most of it.
- Inside today's takes, silences reach 870 ms. This is where Supertonic joins the sentences of one take.
- These figures are silence only. They say nothing about prosody, and the listening is what decides.

## Limits

- **Not the app's own audio.** The takes come from the Python binding of the same sherpa-onnx version, model pack and settings as Voice, not from Voice's C path or a phone. Bytes may differ; the remote-engine checks found that the Mac's and the phone's audio already differ.
- **Speech/narration split approximated.** The split follows Cast's rule: any balanced double quotation is speech. One exception: short quotations with no sentence punctuation ("dancing") stay narration. This flatters `today`.
- **Small sample.** Two passages and one listener. It gives a direction, not a qualification.
