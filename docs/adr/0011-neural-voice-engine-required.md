---
status: accepted
date: 2026-11-14
---

# A neural voice engine is required; system voices are only a baseline

Voice quality matters to this product, so the project owner decided that narration and character voices must come from a neural speech model. The phone's installed system voices, which the first implemented slice uses, remain a protocol baseline and a last-resort fallback. They are not an acceptable voice for the product, and no claim about voice quality may rest on them.

## Considered options

- **System voices only.** No download and no model to run, but quality is limited, the set of distinct voices is small and differs from phone to phone, and a multi-voice cast is hardly possible.
- **Neural voices only through an offload worker.** Best quality, but the app would no longer work offline, which is the first goal of the project.

## Consequences

- A model pack of roughly 100 MB has to be shipped or downloaded, and generation costs battery and heat.
- Which engine is chosen depends on a benchmark on a mid-range phone that has not been run. The first candidate from the research is Pocket TTS (about 100M parameters, French and English, voice cloning from a short clip, a sherpa-onnx export exists); the only phone figure found is roughly real time on a Pixel 8a from a community port. Kokoro and Phonon are the comparison points. Licences follow decision record 0002.
- The voice contract must carry what a neural engine needs. Against the v1 contract that means: a reference clip or voice embedding as a voice asset, engine-specific settings in place of words per minute, the engine's native sample rate, and later real streaming. Details are in the [v1 reconciliation](../architecture/reviews/2026-11-14-v1-reconciliation.md).
- On Android the model must run inside the isolated worker process, not as a separately launched executable.
- Uncompressed audio at a neural engine's sample rate is about 170 MB per hour, so compressed storage becomes necessary on the phone.
