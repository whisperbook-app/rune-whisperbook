---
status: accepted
date: 2026-11-14
---

# Keep neural inference inside independently released processors

Voice implements Supertonic 3 INT8 with the sherpa-onnx C API and ONNX Runtime. Cast implements a quantized Qwen instruction model with llama.cpp. Android owns verified pack installation, native library assembly, process lifetimes and user-visible setup. Neither processor imports a sibling implementation, and no shared inference wrapper or transport SDK is introduced.

The [TTS research](../research/2026-11-14-neural-tts.md) retains the measured Supertonic pack. The [Cast research](../research/2026-11-14-local-cast-model.md) records the initial 1.7B model's failed semantic probes and the controlled 4B upgrade. These runtime choices do not claim that ONNX is unsuitable for all language models: it fits the selected speech export; GGUF and llama.cpp supply a working native route for the chosen LLM without requiring a new export.

## Boundaries

- Portable model dependencies remain full immutable ArtifactRefs. Role-to-file mappings and exact presets belong to the processor's private pack descriptor. Host installation paths never become portable identities.
- Voice includes exact runtime binaries, weights and output-affecting settings in synthesis identity. Conductor checks every explicitly supplied profile setting against the prepared render, with RFC 8785 equality and the existing top-level variant field.
- Cast outputs proposals over existing candidate and evidence IDs. Grammar and range validation constrain structure; they cannot establish that the evidence entails the chosen speaker. Explicit corrections remain authoritative. Mention extraction and descriptions are still rule based.
- Each processor may retain one private warm model. Grants are checked for every invocation. Android retains native library handles, runs import/inference and synthesis in separate worker processes, and can terminate a worker to enforce a hard deadline.
- The model setup UI offers verified local imports and explicit downloads. Inference does not fetch weights or call remote model services. Large weights stay out of source repositories and native runtime bundles.

## Verification boundary

Contract conformance, real inference, audio timeline integrity, semantic attribution and perceptual voice quality are different checks. The integration workspace retains authored model-evaluation results, whole-pipeline artifacts and Android offline execution evidence separately. A valid schema or nonempty waveform is insufficient evidence of correct speakers or high narration quality.

The tiny authored probes are development diagnostics, not a representative novel benchmark. Experimental attribution is opt-in, remains reviewable and correctable, and checks candidate names with the same local model before proposing speakers. Improvements can replace the private model or prompt while preserving the public operation and artifact contracts.

Selecting a companion must not substitute a different model. In the initial Android composition, Document may run remotely while selected neural Cast and Voice remain local. The existing companion transfer client has bounded artifact sizes and is not presented as supporting upload of the 2.5 GB language model. Processor interfaces remain portable; a remote neural deployment needs explicit host provisioning and routing support.
