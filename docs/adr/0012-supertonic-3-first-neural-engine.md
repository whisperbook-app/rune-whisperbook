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

## What would change this decision

- The April 2026 Pocket TTS export proving reliable in both languages at acceptable speed on a phone. That needs a small runner built on ONNX Runtime, since the current runtime cannot load it.
- A measurement on a true mid-range phone showing Supertonic 3 slower than real time.
