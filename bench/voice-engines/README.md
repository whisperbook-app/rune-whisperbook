# Voice-engine benchmark

Date: 2026-11-14 · Decision it feeds: [decision record 0012](../../docs/adr/0012-supertonic-3-first-neural-engine.md)

**Result: Supertonic 3 is the fastest and smallest engine tested and is reliable in English. In French it drops nothing, but it mispronounces short lines and digits, so French is not qualified yet.** Pocket TTS (January 2026 export) and Kokoro v1.0 each have a defect in this runtime that rules them out for novels today.

Full tables are in [results/summary.md](results/summary.md).

## Headline numbers

Phone: Nothing A024 (Snapdragon 8s Gen 4, 16 GB, Android 17), two threads, CPU only, quiet phone.

| | Supertonic 3 | Pocket TTS (Jan 2026 export) | Kokoro v1.0 |
| --- | --- | --- | --- |
| Speed on the phone | 3.5x faster than real time | 2.3x faster | Slightly slower than real time |
| Time to produce a typical sentence | 1.6 s (English), 2.0 s (French) | 1.7 s | 3.7 s |
| Peak memory on the phone | 325 MB | 623 MB | 442 MB |
| Model files | 139 MB | 199 MB | 157 MB |
| English, 12 sentences | 12 plausible | 10 plausible, 2 ran on | 12 plausible in length, 25 words dropped |
| French, 12 sentences | 12 plausible | 4 to 6 plausible | 2 plausible, 143 words dropped |
| Speed on the Mac (M5) | 10x faster than real time | 8x faster | 1.8x faster |
| Built-in voices | 10 | None; clones from a clip | 54 |
| Output | 44.1 kHz | 24 kHz | 24 kHz |
| Licence of the weights | OpenRAIL-M (use restrictions) | CC-BY-4.0; the packaged notes also say "non-commercial" | Apache-2.0 |

Sustained use: four passes of Supertonic 3 over about five minutes kept the same speed. Battery temperature rose from 37 to 39 °C and Android reported light throttling (status 1).

## Findings

1. **Pocket TTS, as packaged for this runtime, sometimes does not stop.** One or two English takes in twelve produced 20 to 35 seconds of audio for a one-line sentence. It happens at random, on different sentences each run, with a 10, 20 or 45 second reference clip alike. In French most takes do it, which fits this export being English-only. This is evidence about the January 2026 export in sherpa-onnx 2.0.1, not about Pocket TTS in general.
2. **Kokoro drops every word that is not in its dictionary.** sherpa-onnx 2.0 removed the pronunciation fallback, so in the English sentences it skipped "Bennet", "Netherfield", "Morris", "Bingley" and every word touching an opening quotation mark. In French it skipped 143 words. It was also the slowest of the three on the phone.
3. **Supertonic 3 had no flagged take** in any run: 72 takes on the Mac and 120 on the phone.
4. **The duration check works.** Every run-on and every truncated take in this data is caught by comparing audio length with text length: too long when the audio exceeds the text at 7 characters per second plus one second, too short above 28 characters per second. The one-second allowance matters: without it, very short lines such as "Attends." are flagged because of the silence around them.
5. **More threads did not help.** Four threads were no faster than two for Supertonic 3 on this phone.
6. **Loading is cheap when done once.** The phone test starts a new process per sentence, which costs about 0.9 s each time on a quiet phone. An app loads the model once.

## Engines by language and style

The project owner asked to consider different engines for different languages and kinds of book. This matrix was the evidence for that discussion; the outcome is [decision record 0014](../../docs/adr/0014-the-engine-follows-the-voice.md): the engine follows the voice the listener picks, with one default engine per language, and style is not used to choose an engine. Each engine was run on three styles in both languages: the classic fiction above (12 sentences), non-fiction with numbers, dates, percentages, abbreviations and acronyms (8), and rapid dialogue with very short turns and interruptions (8). "Cleaned" means quotation marks and turn dashes were removed first, as a text normaliser would. Full matrix: [results/styles.md](results/styles.md).

Bad takes (ran on or cut short) and words the engine reported dropping:

| Language | Style | Supertonic 3 | Pocket TTS (Jan 2026 export) | Kokoro v1.0 |
| --- | --- | --- | --- | --- |
| English | Fiction | 0 of 12 | 2 of 12 raw; 0 of 12 cleaned | 25 words dropped raw; 8 cleaned (names) |
| English | Non-fiction | 0 of 8 | 0 of 8 | 28 words dropped (numbers), cleaned or not |
| English | Dialogue | 0 of 8 | 0 of 8 | 18 words dropped raw; 2 cleaned |
| French | Fiction | 0 of 12 | 3 of 12 (cleaned) | 133 words dropped |
| French | Non-fiction | 0 of 8 | 0 of 8 (cleaned) | 106 words dropped |
| French | Dialogue | 0 of 8 | 4 of 8 (cleaned) | 30 words dropped |

How the engines rank on this evidence. This is a ranking, not a qualification: the length check alone is too weak, and the sample too small, to declare an engine fit for a language.

| Language | Style | First choice | Possible second | Not usable today |
| --- | --- | --- | --- | --- |
| English | Fiction, dialogue | Supertonic 3 | Pocket TTS, only with cleaned text and the length check with retry, when cloned voices are wanted | Kokoro (drops names) |
| English | Non-fiction | Supertonic 3 | Pocket TTS | Kokoro (drops numbers) |
| French | Any | Supertonic 3 | None proven | Pocket TTS January export, Kokoro |

- **The first choice is the same in every cell.** That is why style was dropped as a way to choose an engine. Other engines enter as optional voice packs (the April 2026 Pocket TTS export with its French model, or a stronger engine on an offload worker for expressive fiction).
- **The whole matrix is 56 sentences, under two book pages.** Zero bad takes in 8 still allows a true failure rate of about 31%, and zero in 12 about 22%. Qualifying an engine needs a far larger sample, a check for dropped words, a speech recogniser hearing the text back, and a listening verdict.
- **Cleaning the text removed Pocket TTS's run-on takes in English** in this sample. Earlier repeats showed the problem is random, so one clean run of twelve is a lead, not proof.
- **Pocket TTS on French non-fiction produced takes of plausible length.** That does not show the French is intelligible; the export appears to be English-only.
- **Kokoro would need a full text normaliser** (numbers into words) and a pronunciation fallback for names before it could be offered for any style, and it was slower than real time on the test phone.
- **A plausible length does not prove a number was read correctly.** The non-fiction samples under `samples/styles/non-fiction/` are the ones to listen to for that.

## Transcription check

To go beyond length, each take was transcribed by a speech recogniser (Whisper large-v3-turbo) and compared with the text. A take fails when its length is implausible or when four or more words in a row are missing from, or added to, the transcript. Sentences: the first 300 of *Pride and Prejudice* and of *Le Comte de Monte-Cristo*, cleaned of quotation marks and dashes. Details: [results/roundtrip.md](results/roundtrip.md), [results/french-control.md](results/french-control.md), [results/probes.md](results/probes.md).

| Engine | Language | Failed | Failure rate (95% upper bound) | Recogniser word error, mean | Takes heard back almost exactly |
| --- | --- | --- | --- | --- | --- |
| Supertonic 3 | English | 0 of 300 | 0% (at most 1.0%) | 1.7% | 94% |
| Supertonic 3 | French | 2 of 300 | 0.7% (at most 2.1%) | 12.2% | 61% |
| Pocket TTS, Jan 2026 export | English | 9 of 300 | 3.0% (at most 5.2%) | n/a | 84% |

1. **Supertonic 3 passes in English.** Nothing dropped or added in 300 sentences.
2. **Supertonic 3 drops nothing in French, but mispronounces short lines.** Of French sentences under 40 characters read on their own, 38% came back badly garbled ("Oui, balbutia le vieillard." heard as "Au début, le boulbouche…"). English short lines are fine.
3. **It is the engine, not the recogniser.** The same recogniser heard the macOS French voice correctly on the same sentences: 16% word error against 47% for Supertonic 3 on the thirty worst, and the two were equal (8% and 9%) on thirty others. All ten voices behave alike, and more synthesis steps do not help.
4. **Reading a short line together with the sentence before it removes the garbling** in this sample of 40 (0% badly garbled against 38% alone). Slowing down helps only partly. Merging is only possible when both sentences have the same voice.
5. **Digits are unsafe, above all in French.** English read most numbers correctly but misread "4.5% in 2011". French dropped "1815" entirely and garbled "1969" and "12 400". Writing the numbers out in words fixed the years but not "12 400".
6. **Pocket TTS still fails 3% of English takes with cleaned text.** The failures repeat a phrase after "Mr." or "Mrs.", which points at the abbreviation's dot. Spelling abbreviations out is the next thing to try.

What this means for qualification under decision record 0014:

| | English | French |
| --- | --- | --- |
| Supertonic 3 | Passes length, transcription and the owner's listening | Not qualified: short lines and digits are mispronounced. Usable with two mitigations, both still to be validated at scale: never synthesize a short line alone when a same-voice neighbour exists, and write numbers out first |
| Pocket TTS, Jan 2026 export | Not qualified: 3% failures | Not usable |

The owner's listening verdict was given on ten-second samples, which this check shows are the case that works. Pairs to listen to for the defect are in `samples/roundtrip/french-control/` (the same short sentence by Supertonic 3 and by the macOS voice).

## A French alternative: Pocket TTS, April 2026 export

Because Supertonic 3 mispronounces short French lines, the newer Pocket TTS export was tested. It has a separate French model (`french_24l`, 377 MB) and its own Python runner, which was read in full before use. It does not load in sherpa-onnx, so it ran on the Mac only. Voice: cloned from a ten-second French reference clip. Same 300 sentences, same recogniser.

| French, 300 sentences | Supertonic 3 | Pocket TTS, April French model |
| --- | --- | --- |
| Takes that dropped or added text | 2 (0.7%, at most 2.1%) | 10 (3.3%, at most 5.6%) |
| Of those, caught by the length check | 0 | 2 |
| Short lines (under 40 characters) badly garbled | 29% | 14% |
| Longer lines badly garbled | 4% | 7% |
| Recogniser word error, mean | 12.2% | 10.9% |
| Speed on the Mac | 10x faster than real time | 2.9x faster |
| Model size | 139 MB | 377 MB |
| On the phone | 3.5x faster than real time, measured | Cannot run yet; roughly real time by extrapolation |
| Voices | 10 built in | Any, cloned from a clip |

1. **It pronounces short French lines about twice as well.** "Oui, balbutia le vieillard." came back almost exactly.
2. **It stops at a mid-sentence exclamation or question mark** ("Patience ! dit Danglars, il se presse…" became "Patience."). Replacing such marks with a comma before synthesis removed this; the 300-sentence run used that rule (54 sentences changed).
3. **About 3% of takes still lose text, at random.** Part or all of the sentence comes out as non-speech. Retrying the ten failed sentences three times each succeeded 29 times out of 30, so a retry recovers them, but only if the failure is detected, and the length check caught just 2 of the 10.
4. **It is about three times slower and nearly three times larger** than Supertonic 3. The phone figure is an extrapolation from the older Pocket model's phone-to-Mac ratio, not a measurement.

Neither engine qualifies for French under decision record 0014. On this evidence:

- **Supertonic 3 stays the French default**, because it runs on the phone today with a wide speed margin and rarely loses text. Its short-line defect needs the merging rule.
- **Pocket TTS April is the better voice for dialogue-heavy French**, once three things exist: a runner for the phone (or use on an offload worker, where its speed is no concern), a per-take check that can detect lost text (a transcription comparison), and a retry.

## Kitten TTS 2 (November 2026)

KittenML's two models ran through the same 300-sentence check:

- **Kitten TTS 2 Mini:** 82M parameters, Apache-2.0, ONNX int8, 82.7 MB.
- **Kitten TTS 2:** a 1.7B speech language model that needs a 1 GB decoder.

Details: [results/kitten2.md](results/kitten2.md).

| French, 300 sentences | Supertonic 3 | Kitten Mini | Kitten 1.7B |
| --- | --- | --- | --- |
| Takes that dropped or added text | 2 | 0 | 0 |
| Recogniser word error, mean | 12.2% | 7.7% | 5.7% |
| Short lines (under 40 characters) badly garbled | 29% | 14% | 5% |
| On the phone | 3.5x faster than real time | 1.3x (2 threads), 1.6–2.0x (4 threads), measured | Not viable: it runs slower than real time even on the Mac CPU |

1. **The Mini is the strongest French candidate measured for the phone.**
   - **Accuracy:** it dropped no text in 300 sentences, garbled half as many short lines as Supertonic 3, and kept every number.
   - **Listening:** the owner's verdict on 2026-11-21 was that it sounds good (voice Camille).
   - **Decision record 0014:** on the Mac it passes all four parts.
2. **On the phone its margin is thin.**
   - **Speed and memory:** it is faster than real time, with a peak of 567 MB of memory against Supertonic 3's 325 MB.
   - **Not built yet:** a French front end outside Python (eSpeak-ng to the Mini's phoneme vocabulary, then ONNX Runtime).
3. **The int4 export (47.5 MB) is no faster.** It keeps the accuracy and uses the same memory, but on the same cores it is about 8% slower; int8 stays the choice.
4. **The 1.7B is the most accurate, but offload-only.** It needs about 2 GB of files, and its licence caps revenue.
5. **In English the Mini adds nothing over Supertonic 3.** The accuracy is equal, it is half the speed, and its front end would need porting.

## Limits of this benchmark

- **Voice quality was not measured by the benchmark.** Only length and loudness were. The project owner listened to the Supertonic 3 voice samples on 2026-11-14 and judged that they sound correct; the other engines have had no listening verdict. The audio is saved under `samples/` for listening: `samples/voices/supertonic3/` has every built-in voice in both languages, `samples/mac/` and `samples/phone/` have the test sentences per engine.
- **The phone is not mid-range.** A slower phone was not available. Supertonic 3's margin (3.5x) suggests it would stay faster than real time on a chip half as fast, but that is an inference, not a measurement.
- **Energy was not measured.** Battery current cannot be read on this phone without root.
- **The first phone run was disturbed.** Another job was reading large files on the phone at the time, so its timings are inflated. Both runs are in the summary; the verification run is the one to trust.
- **The phone tests cover only what loads in sherpa-onnx 2.0.1.** The April 2026 Pocket TTS French model was tested on the Mac only. Not tested at all: its English model, Phonon, and anything for an offload worker.
- **Small sample for speed and style.** Twelve sentences per language for fiction, eight for each other style, and one run per cell in the style matrix. The transcription check uses 300 sentences per run.
- **The transcription check is one book per language, one voice.** The control used a different kind of voice (the macOS system voice), which shows the recogniser can hear those sentences, not that every engine would.

## How it was run

| Piece | What it does |
| --- | --- |
| `texts.json` | Twelve English and twelve French sentences adapted from public-domain novels |
| `bench.py` | Mac: runs each engine through the sherpa-onnx Python package, one process per configuration |
| `phone/run.sh` | Phone: runs the sherpa-onnx command-line synthesizer once per sentence under `adb shell` |
| `phone/drive.sh` | Mac: drives the phone matrix over adb |
| `summarize.py` | Builds `results/summary.md` from the raw results |
| `texts-nonfiction.json`, `texts-dialogue.json` | Eight sentences per language for each extra style, written for this benchmark |
| `styles.py` | Mac: runs every engine on the three styles, raw and cleaned, and builds `results/styles.md` |
| `roundtrip.py` | Mac: synthesizes 300 book sentences, transcribes them and builds `results/roundtrip.md` |
| `french_control.py` | Mac: compares Supertonic 3 with the macOS French voice through the same recogniser |
| `probes.py` | Mac: short French lines read differently, and digits against written-out numbers |
| `pocket_april.py` | Mac, separate environment `.venv-pocket`: synthesizes with the April 2026 Pocket TTS export through its own runner |
| `score_wavs.py` | Mac: transcribes and scores the takes written by `pocket_april.py` and `kitten2.py` |
| `kitten2.py` | Mac, separate environment `.venv-kitten` (kittenml 0.9.8): synthesizes with the Kitten TTS 2 Mini or 1.7B |
| `phone/kitten_mini_export.py` | Mac: prepares the Mini's French model inputs for the phone, and a Mac reference |
| `phone/kitten_mini_bench.c` | Phone: runs the Mini through the app's ONNX Runtime library and times each sentence |
| `phone/kitten_mini_drive.sh` | Mac: queues phone runs until the phone is idle and cool, optionally pinned to chosen cores |
| `phone/kitten_mini_analyse.py` | Mac: turns the phone output into speed figures and WAVs for scoring |

Sources of the texts: `texts.json` and the 300-sentence runs use two public-domain novels, Jane Austen, *Pride and Prejudice* (Project Gutenberg #1342), and Alexandre Dumas, *Le Comte de Monte-Cristo*, tome I (Project Gutenberg #17989). `texts-nonfiction.json` and `texts-dialogue.json` are original sentences written for this benchmark.

```bash
.venv/bin/python bench.py && .venv/bin/python summarize.py
```

Downloads (kept under `.cache/`, ignored by git):

| File | Source |
| --- | --- |
| `sherpa-onnx` 2.0.1 Python package | PyPI |
| `sherpa-onnx-v2.0.1-android-aarch64-termux-static.tar.bz2` | GitHub, k2-fsa/sherpa-onnx v2.0.1 |
| `sherpa-onnx-pocket-tts-int8-2026-01-26.tar.bz2` | GitHub, k2-fsa/sherpa-onnx `tts-models` |
| `kokoro-int8-multi-lang-v1_0.tar.bz2` and `…-v1_1.tar.bz2` | GitHub, k2-fsa/sherpa-onnx `tts-models` |
| Supertonic 3 int8 | Copied from the earlier project's assets on this Mac |
| `sherpa-onnx-whisper-turbo.tar.bz2` (speech recogniser) | GitHub, k2-fsa/sherpa-onnx `asr-models` |
| `pg1342.txt`, `pg17989.txt` (book texts) | gutenberg.org |
| `KittenML/kitten-tts-2-mini` at `8e89ae2`, int8 and int4 graphs (under `.cache/hf`) | Hugging Face |
| `KittenML/kitten-tts-2` at `c93cb7c`, with the decoder `ResembleAI/chatterbox-turbo` at `749d1c1` | Hugging Face |
| `kittenml` 0.9.8 and its dependencies (in `.venv-kitten`) | PyPI, through uv |
| Pocket TTS `french_24l` model files and `pocket_tts_onnx.py` runner (about 394 MB) | Hugging Face, KevinAHM/pocket-tts-onnx |
| `onnxruntime`, `sentencepiece`, `scipy`, `huggingface_hub`, `safetensors` | PyPI |

Two archives turned out not to be needed: the first Android build (`…-termux-shared`) and Kokoro v1.1, which is the English and Chinese edition.

The Android binary needs a recent `libc++_shared.so`. It comes from Android NDK 30.0.16248370, installed through the SDK manager for this purpose.

The temporary folder on the phone (`/data/local/tmp/wb-bench`) was removed after the run.
