---
status: accepted
date: 2026-11-14
---

# Supertonic 3 is the first neural voice engine; Pocket TTS is the challenger

The project owner asked for the engine that is best on quality, speed and size and left the choice to the benchmark. Of the three engines that run today in the sherpa-onnx runtime, Supertonic 3 was the only one that read both English and French without dropping or inventing audio, and it was also the fastest and the smallest. It is therefore the engine to build the first neural voice adapter around. Measurements and method are in [bench/voice-engines](../../bench/voice-engines/README.md).

## Considered options

- **Pocket TTS, January 2026 export.** As fast as Supertonic and it can clone a voice from a short clip, but one or two English takes in twelve ran on for tens of seconds past the text, French mostly failed, and it used about twice the memory.
- **Kokoro v1.0.** Many voices and an Apache licence, but slower than real time on the test phone, and in this runtime version it skips every word missing from its English dictionary, which includes character names and all French.
- **Pocket TTS, April 2026 export.** Has a separate French model and may fix the run-on problem. Not tested: it does not load in the runtime used here, and its French model is about four times the size of the English one.

## Consequences

- Ten built-in voices and no cloning. A cast larger than ten shares voices, which fits the rule that minor speakers draw on a pool, but limits how distinct main characters can sound.
- The upstream project is archived, so there will be no new voices and no fixes. The weights carry use restrictions (OpenRAIL-M); under decision record 0002 the pack is flagged as restricted, with Pocket TTS named as the permissive replacement.
- Output is 44.1 kHz, about 320 MB per hour uncompressed, so compressed storage is needed on the phone.
- Each sentence is produced whole, with no partial audio. On the test phone a typical sentence took about two seconds, so playback needs a few sentences prepared ahead.
- Voice quality was first judged only by measurable proxies. On 2026-11-14 the project owner listened to the Supertonic 3 voice samples and judged that they sound correct. Which samples and which language were heard was not recorded; the ones suggested were two French voices. A later poor verdict would reopen this decision.

## Amended after the transcription check (2026-11-14)

A later check transcribed 300 book sentences per language with a speech recogniser. It confirmed English (no failure in 300) and qualified the claim about French. Supertonic 3 still drops and adds nothing in French, but it mispronounces short lines read on their own (38% of sentences under 40 characters came back badly garbled, while a control voice was heard correctly) and it misreads or drops digits. Reading a short line together with the sentence before it removed the garbling in a sample of 40, and writing numbers out fixed the years tested.

Supertonic 3 therefore stays the first engine and is qualified for English. For French it is the provisional default with a known defect, to be used with those two mitigations until either they are validated at scale or another French engine passes.

The April 2026 Pocket TTS French model was then tested on the Mac on the same 300 sentences. It garbled half as many short lines (14% against 29%) but lost text in 3.3% of takes against 0.7%, mostly undetected by the length check, and it is about three times slower and larger. It does not run on the phone yet. It is therefore the candidate optional voice for dialogue-heavy French, not a replacement default.

## What would change this decision

- The April 2026 Pocket TTS export proving reliable in both languages at acceptable speed on a phone. That needs a small runner built on ONNX Runtime, since the current runtime cannot load it.
- A measurement on a true mid-range phone showing Supertonic 3 slower than real time.
- The mitigations for French failing at scale, or a French engine passing the full check. Dialogue-heavy French fiction is where short lines are most common.
