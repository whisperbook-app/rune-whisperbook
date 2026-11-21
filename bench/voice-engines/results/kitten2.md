# Kitten TTS 2: transcription check (2026-11-21)

Kitten TTS 2 comes in two kinds:

- **Kitten TTS 2 Mini:** 82M parameters, Apache-2.0, ONNX int8.
- **Kitten TTS 2:** 1.7B parameters, Stellon Labs Community License. It is a speech language model and needs the 1 GB chatterbox-turbo decoder.

Both were run through the same check as Supertonic 3 and Pocket TTS ([roundtrip.md](roundtrip.md)):

- the first 300 sentences of *Pride and Prejudice* and of *Le Comte de Monte-Cristo*;
- Whisper large-v3-turbo int8 hears each take back;
- a take fails on an implausible length, or on 4 or more words in a row dropped or added.

Word error includes the recogniser's own mistakes.

## Setup

| | Mini | 1.7B |
| --- | --- | --- |
| Revision | `KittenML/kitten-tts-2-mini@8e89ae2` | `KittenML/kitten-tts-2@c93cb7c`, decoder `ResembleAI/chatterbox-turbo@749d1c1` |
| Runtime | kittenml 0.9.8, ONNX Runtime 1.32 int8, 3 CPU threads | kittenml 0.9.8, MLX on the Mac GPU (Apple only), preset `stable`, seed fixed per sentence |
| English voice | Eleanor | AudiobookNarratorFemale |
| French voice | Camille | FrenchDocumentary |
| Front end | English: Python normaliser, misaki, CMUdict, BART G2P, spaCy. French: eSpeak-ng only, no number normaliser | None (text in, codec tokens out); normaliser on for English only |
| Output | 24 kHz | 24 kHz |

Each model used one voice per language. Runner: [`kitten2.py`](../kitten2.py).

## 300 sentences

| Engine | Language | Failed | 95% upper bound | Word error, mean | Heard almost exactly | Short lines badly garbled | Speed on the Mac (M5) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Supertonic 3 | English | 0 | 1.0% | 1.7% | 94% | fine | 10x real time |
| Pocket TTS, Jan export | English | 9 | 5.2% | n/a | 84% | | 8x |
| **Kitten Mini** | English | 1 | 1.6% | 1.9% | 95% | 2% | 4.8x |
| **Kitten 1.7B** | English | 0 | 1.0% | 1.1% | 96% | 0% | 2.3x (GPU) |
| Supertonic 3 | French | 2 | 2.1% | 12.2% | 61% | 29% | 10x |
| Pocket TTS, April French | French | 10 | 5.6% | 10.9% | | 14% | 2.9x |
| **Kitten Mini** | French | 0 | 1.0% | 7.7% | 73% | 14% | 4.6x |
| **Kitten 1.7B** | French | 0 | 1.0% | 5.7% | 81% | 5% | 2.3x (GPU) |

**Short lines** are sentences under 40 characters; "badly garbled" means word error above 30%. **Heard almost exactly** means word error of 10% or less.

Lines of 40 characters or more were badly garbled in 0–2% of takes for both models.

The Mini's one English failure is #39, "You mistake me, my dear." The recogniser heard it twice. The take lasts 1.9 s, about the length of a single reading, so this is probably the recogniser repeating itself. The listening set includes it.

## French short lines, compared with Piper

These are the same 40 cases as [the Piper study](../../../docs/research/2026-11-14-french-tts-route.md): case IDs greater than 1, under 40 characters, the first 40 in source order. Kitten's figures come from the 300-sentence takes above.

| Engine | Mean word error | Flagged (above 30%) |
| --- | --- | --- |
| **Kitten 1.7B** | 6.88% | 2/40 |
| **Kitten Mini** | 9.45% | 4/40 |
| macOS Thomas | 9.41% | 4/40 |
| Piper Siwis | 13.49% | 7/40 |
| Piper Tom | 15.89% | 7/40 |
| Supertonic 3 (saved takes) | 21.47% | 11/40 |

What went wrong in the French takes:

- **Mini:** it misreads "Dantès" repeatedly; the recogniser heard "dans tes" (cases 190 and 265).
- **1.7B:** its misses are isolated words: "vu" heard as "jus" (case 49), and "Caderousse" as "cadrous" (case 242).
- **Both models:** "cargue" (case 22) came out as "carg".

## Numbers in French

These are the six probes from the Piper study, each read with digits and with the numbers written out:

`24/1815`, `1969`, `35/7`, `12400/27`, `4.5/2011`, `100`

Both models kept every value, in both forms: 12 of 12 each.

The Mini gets this from eSpeak-ng's own French number reading. The 1.7B ran with its normaliser off for French.

## Speed and size where it matters

| | Mini | 1.7B |
| --- | --- | --- |
| Mac CPU | 4.6–4.8x faster than real time (3 threads) | 3.8x **slower** than real time (PyTorch, 3 threads, 12 sentences) |
| Mac GPU | not used | 2.3x faster (MLX) |
| Load time | 0.2 s | 9–12 s |
| Files for French | 82.7 MB model + 4.2 MB voices + eSpeak-ng data (already shipped for Piper) | 954 MB language model + 1065 MB decoder |
| Phone | 1.3x faster than real time (2 threads), 1.6–2.0x (4 threads, depending on how warm the phone is); see below | not viable: the C++ port's ternary kernels are x86-only (AVX2/VNNI); ARM falls back to scalar code |

## The Mini on the phone (French)

Measured on 2026-11-21 on the same phone as Supertonic 3: Nothing A024, Snapdragon 8s Gen 4, CPU only.

- **Inputs:** the same 12 French sentences as Supertonic 3's phone run (`texts.json`). The phonemes and voice rows were prepared on the Mac, so the timing covers the model only; eSpeak-ng's share is not included.
- **Runtime:** the ONNX Runtime 1.28.2 library the Android app already bundles, called from a small C runner ([`phone/kitten_mini_bench.c`](../phone/kitten_mini_bench.c)).
- **Model loading:** loaded once, as the app would.
- **Repeats:** each thread count ran the 12 sentences three times.

| | 2 threads | 4 threads | Supertonic 3, 2 threads |
| --- | --- | --- | --- |
| Speed, first pass | 1.0x real time | 1.7x | |
| Speed, later passes | 1.3x | 1.6x | 3.5x |
| Model load | 1.0 s | 1.3 s | |
| Peak memory | 567 MB | 568 MB | 325 MB |
| Battery temperature | 28 → 34 °C | 34 → 38 °C, thermal status 0 → 1 | |

The phone's output matches the Mac's:

- every chunk's phoneme durations are identical;
- the recogniser heard the same words in all 12 sentences (mean word error 10.6% against 10.3% on the Mac);
- the remaining differences are spellings: "Morel" for "Morrel", "18" for "dix-huit".

The Mini is faster than real time on the phone, but with a thin margin. Preparing a 10-hour book would take about 7.7 hours at 2 threads, against about 2.9 hours for Supertonic 3. It also uses about 1.7 times Supertonic's memory. Energy was not measured: the phone needs root for that.

Raw rows: [`phone-kitten-mini-raw.txt`](phone-kitten-mini-raw.txt). Scripts: `phone/kitten_mini_export.py` (Mac side) and `phone/kitten_mini_analyse.py`.

### The int4 export

The int4 export is `kitten_tts_2_mini_int4.onnx` from the same revision: 47.5 MB, against 82.7 MB for int8. Only its weights are stored in 4 bits, and they are expanded back when the model loads. kittenml 0.9.8 always loads the int8 graph, so `kitten2.py --weights int4` selects the other one.

The phone blocks were queued with `phone/kitten_mini_drive.sh`. Each block started only when the screen was off, nothing else was running from the test folder, thermal status was 0 and the battery was at 31 °C or below. Int8 was run again under the same conditions as a control, on 2 and on 4 threads.

| | int8 | int4 |
| --- | --- | --- |
| French, 300 sentences on the Mac: failed | 0 | 0 |
| Word error, mean | 7.7% | 7.4% |
| Heard almost exactly | 73% | 75% |
| Short lines badly garbled | 14% | 12% |
| Mac speed, 3 threads | 4.6x real time | 4.1x |
| Phone, 2 threads, first pass then later passes | 1.12x, then 1.29–1.34x | run 1: 0.99x, then 0.77–0.80x; run 2: 1.33x, then 1.44x |
| **Phone, 2 threads pinned to cpu2–3, later passes, two runs each** | **1.00–1.15x (run a); 1.16x (run b)** | **1.07x (run a); 1.07x (run b)** |
| Phone, 4 threads, all passes | 1.91–1.96x | 1.78–1.86x |
| Phone model load | 1.0–1.1 s | 0.8–2.2 s |
| Phone peak memory | 567 MB | 569 MB |
| Phone takes, word error over the 12 sentences | 10.6% | 11.0% (2 threads), 10.3% (4 threads) |

What the int4 phone takes show:

- every chunk's phoneme durations match the Mac's int4 output, 12 of 12;
- they differ from int8's in every chunk, because the weights differ;
- the control int8 takes match the Mac's int8 durations, 12 of 12.

Without pinning, Android chooses the cores, and that moved the 2-thread figures more than the weights did. The first int4 run on 2 threads ran at 0.8x; the battery stayed at 28 °C throughout it, while every other block warmed the phone by 4–7 °C.

The pinned run removes that variable. Blocks alternated int8, int4, int8, int4, all held to cpu2–3, the 3.0 GHz cores, with `CPUS=c`.

- **int4:** 59.9–61.0 s of generation per pass in all six passes.
- **int8:** 55.5–56.3 s, apart from the first two passes of its first block (107 s and 64 s), which were not explained. Pinned figures are lower than unpinned ones, probably because the 3.2 GHz core is left out.

Int4 is not faster:

- **Speed on the phone:** on the same cores it is about 8% slower than int8, and on 4 threads it is also behind.
- **Speed on the Mac:** it is slower there too.
- **Memory:** peak memory is the same, consistent with the weights being expanded at load.
- **Size:** it saves 35 MB in the pack. Int8 already fits the 100 MB budget: 82.7 MB model plus 4.2 MB of voices.

**Choice: int8.** Int4 is the fallback if the French pack runs out of room.

Raw rows: [`phone-kitten-mini-int4-raw.txt`](phone-kitten-mini-int4-raw.txt). Mac scores: [`roundtrip-kitten2-mini-int4-fr.json`](roundtrip-kitten2-mini-int4-fr.json).

## What this means under decision record 0014

1. **The 1.7B is the most accurate French engine measured here, but it can only run offloaded.** Lowest word error, and the fewest garbled short lines. It is slower than real time on a CPU and needs about 2 GB of files. Per ADR 0014 an offload-only engine is never a default, so the most it could be is an optional Mac or server voice for expressive fiction. Its licence caps revenue.
2. **The Mini is the candidate worth pursuing for French on the phone.**
   - **Accuracy:** it matches the macOS voice and beats Piper Siwis and Tom on short lines, keeps numbers, and dropped nothing in 300 sentences.
   - **Size:** its French files fit the 100 MB pack budget (ADR 0011).
   - **Licence:** French runs through the same GPL eSpeak-ng that the Piper route already ships.
3. **The Mini in English adds nothing over Supertonic 3.** The accuracy is equal, it is half the speed on the Mac, and the Python front end (spaCy, misaki, BART G2P) would have to be ported to Android.
4. **Owner's listening verdict, 2026-11-21: the Mini sounds good in French.** It was given on the seven French sentences of the listening set below, voice Camille. With this, the Mini in French passes all four parts of the ADR 0014 check on the Mac: length, nothing dropped, the recogniser round trip, and listening.
5. **On the phone it runs, but slowly.** 1.3x real time on 2 threads, against 3.5x for Supertonic 3, and 567 MB of memory. That is fine for listening as the audio is made. It is slow for preparing a whole book.
6. **Not yet shown for the Mini in French:**
   - a faster setup on the phone. The int4 export is not one: it keeps the accuracy and memory and is 35 MB smaller, but on the same cores it is about 8% slower (see above). Another ONNX Runtime execution provider is still untested;
   - a French pipeline outside Python: eSpeak-ng IPA into the Mini's vocabulary into ONNX Runtime, with the same phoneme mapping misaki applies;
   - the other seven French voices.

## Listening set

`samples/kitten2/listen/`: ten sentences, seven French and three English. Each is read by the Mini (b), then the 1.7B (c). The recogniser transcripts are in `index.md`. The French picks include:

- two long lines both models read cleanly;
- every short line one of them missed.

The Piper reference is the voice in the app; this host's sherpa-onnx 2.0.1 wheel cannot run Piper.

## Reproduce

```bash
cd bench/voice-engines
.venv-kitten/bin/python kitten2.py --model mini --lang fr --voice Camille --threads 3 \
    --sentences .cache/build/kitten-fr-300.json --out samples/kitten2/mini-fr
.venv/bin/python score_wavs.py --dir samples/kitten2/mini-fr --lang fr
```

Full per-take results: `roundtrip-kitten2-{mini,big}-{en,fr}.json`.
