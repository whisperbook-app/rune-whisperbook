# Voice-engine benchmark

Date: 2026-11-14 · Decision it feeds: [decision record 0012](../../docs/adr/0012-supertonic-3-first-neural-engine.md)

**Result: Supertonic 3 is the only tested engine that read English and French reliably, and it was also the fastest and smallest.** Pocket TTS (January 2026 export) and Kokoro v1.0 each have a defect in this runtime that rules them out for novels today.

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

## Limits of this benchmark

- **Voice quality was not measured by the benchmark.** Only length and loudness were. The project owner listened to the Supertonic 3 voice samples on 2026-11-14 and judged that they sound correct; the other engines have had no listening verdict. The audio is saved under `samples/` for listening: `samples/voices/supertonic3/` has every built-in voice in both languages, `samples/mac/` and `samples/phone/` have the test sentences per engine.
- **The phone is not mid-range.** A slower phone was not available. Supertonic 3's margin (3.5x) suggests it would stay faster than real time on a chip half as fast, but that is an inference, not a measurement.
- **Energy was not measured.** Battery current cannot be read on this phone without root.
- **The first phone run was disturbed.** Another job was reading large files on the phone at the time, so its timings are inflated. Both runs are in the summary; the verification run is the one to trust.
- **Only what loads in sherpa-onnx 2.0.1 was tested.** Not tested: the April 2026 Pocket TTS export (it has a separate French model, about four times larger than the English one, and needs its own runner), Phonon, and anything for an offload worker.
- **Small sample.** Twelve sentences per language for fiction, eight for each other style, and one run per cell in the style matrix.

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

Two archives turned out not to be needed: the first Android build (`…-termux-shared`) and Kokoro v1.1, which is the English and Chinese edition.

The Android binary needs a recent `libc++_shared.so`. It comes from Android NDK 30.0.16248370, installed through the SDK manager for this purpose.

The temporary folder on the phone (`/data/local/tmp/wb-bench`) was removed after the run.
