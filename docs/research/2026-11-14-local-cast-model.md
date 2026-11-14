# Local EN/FR cast inference — 2026-11-14

## Decision

Evaluate **Qwen3-4B-Instruct-2507, Q4_K_M GGUF, with in-process llama.cpp through `llama-cpp-2 =0.1.161`** as the next implementation candidate. Use it for proposals with validated source evidence, bounded context, and explicit unknown results. Promotion to a usable profile is conditional on the actual EN/FR probes passing. This is an implementation recommendation, not a claim of measured literary extraction accuracy or acceptable latency on every Android phone.

The chosen upgrade is a dedicated non-thinking, instruction-tuned text model with Apache-2.0 licensing. It keeps the conventional Qwen3 architecture already used by the initial experiment. Its publisher reports improvements in comprehension and instruction following; those claims do not establish EN/FR fictional-character accuracy. [Official upgrade card](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)

The actual companion Cast probe artifacts were inspected: `docs/probes/2026-11-14-qwen3-1.7b-initial.jsonl` has two cases; `docs/probes/2026-11-14-qwen3-1.7b-revised.jsonl` has four. The revised **Qwen3-1.7B Q4_K_M greedy probe passed only 1 of 4 cases**:

| Case | Expected | Actual |
| --- | --- | --- |
| EN explicit pronoun context | Alice | Alice |
| FR explicit pronoun context | Élodie | Marc |
| EN speaker-ambiguous dialogue | Unknown | Alice |
| FR speaker-ambiguous dialogue | Unknown | Élodie |

The French explicit case identifies Élodie as the only woman and Marc as the only man before “Elle … déclara”; the ambiguous cases supply two names and unattributed speech. This tiny probe is a failed selection gate, not a population accuracy estimate. It rejects the initial configuration for the requested experience. It does not isolate model capacity from prompt/sampling effects. The upgrade must rerun these cases before any quality claim, and ambiguous evidence still requires abstention.

## Exact assets and runtime

The following metadata was read from the owning repositories' APIs on the research date, rather than estimated from parameter counts.

| Item | Pinned value |
| --- | --- |
| Model family source revision | `Qwen/Qwen3-4B-Instruct-2507`, `cdbee75f17c01a7cc42f958dc650907174af0554` |
| GGUF producer | `bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF` |
| GGUF repository revision | `ae44f08e1392f39c0e474af10c3ff8355c8b6688` |
| File | `Qwen_Qwen3-4B-Instruct-2507-Q4_K_M.gguf` |
| Exact file size | 2,497,280,736 bytes; approximately 2.326 GiB |
| SHA-256 | `2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e` |

The selected [revision-pinned GGUF](https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF/resolve/ae44f08e1392f39c0e474af10c3ff8355c8b6688/Qwen_Qwen3-4B-Instruct-2507-Q4_K_M.gguf) should be downloaded only once by the integration owner. The [producer's metadata API](https://huggingface.co/api/models/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF?blobs=true) supplies the revision, byte size and LFS content hash. This is a third-party quantization of the Qwen model, not an official Qwen-produced Q4 release. The [producer card](https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF) documents llama.cpp usage.

For reproducibility, the rejected 1.7B experiment used `bartowski/Qwen_Qwen3-1.7B-GGUF` revision `dcb19155b962dbb6389f4691a982043a8e651022`, file `Qwen_Qwen3-1.7B-Q4_K_M.gguf`, 1,282,439,584 bytes, SHA-256 `72c5c3cb38fa32d5256e2fe30d03e7a64c6c79e668ad84057e3bd66e250b24fb`. [Original artifact metadata](https://huggingface.co/api/models/bartowski/Qwen_Qwen3-1.7B-GGUF?blobs=true)

Pin both the crate version and Cargo lockfile. The published `llama-cpp-2` and `llama-cpp-sys-2` release is **0.1.161**, published 2026-11-03; GitHub main already describes an unreleased 0.1.162. Published package VCS metadata identifies wrapper commit `e7af607ebd5ec2932709ef918c17cca2f9b0fce4`, whose llama.cpp submodule is `d81235049384534c167caea52b85a694f6103d14`. [Crate registry metadata](https://crates.io/api/v1/crates/llama-cpp-2/0.1.161), [pinned wrapper source](https://github.com/utilityai/llama-cpp-rs/tree/e7af607ebd5ec2932709ef918c17cca2f9b0fce4), [pinned native runtime](https://github.com/ggml-org/llama.cpp/tree/d81235049384534c167caea52b85a694f6103d14)

Useful in-process APIs are `LlamaBackend::init`, `LlamaModel::load_from_file`, `LlamaModel::new_context`, `LlamaBatch`, context `decode`, and `LlamaSampler`. The upstream [Rust inference example](https://github.com/utilityai/llama-cpp-rs/blob/e7af607ebd5ec2932709ef918c17cca2f9b0fce4/examples/simple/src/main.rs) demonstrates the actual tokenization, prefill and decode loop. Avoid an HTTP-server requirement in the mobile engine.

## Constrained output and evidence

Use a task-specific GBNF grammar with `LlamaSampler::grammar(&model, grammar, "root")`, followed by a terminal sampler in `chain_simple`. `sample` already accepts the chosen token; do not accept it twice. The [versioned Rust API](https://docs.rs/llama-cpp-2/0.1.161/llama_cpp_2/sampling/struct.LlamaSampler.html) exposes these functions. Grammar controls structure, not factual correctness.

llama.cpp converts a subset of JSON Schema to GBNF, and its server accepts `json_schema` or a chat `response_format`. For the Rust engine, a checked-in narrow grammar avoids requiring a server or a schema converter at runtime. Describe the output format in the prompt too: schema constraints are not automatically explanatory prompt content. [Runtime grammar documentation](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md)

Use the **2507 Instruct tokenizer template**, whose generation suffix is:

```text
<|im_start|>assistant
```

Do **not** append the empty `<think>...</think>` suffix from the original Qwen3-1.7B profile. The upgrade supports non-thinking only; `enable_thinking=false` is unnecessary. The publisher recommends temperature 0.7, top-p 0.8, top-k 20, min-p 0. Greedy decoding is a task-specific experiment, not a vendor-backed accuracy or determinism guarantee. [Official mode and sampling guidance](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), [pinned tokenizer configuration](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/resolve/cdbee75f17c01a7cc42f958dc650907174af0554/tokenizer_config.json)

Implementation requirements derived from the existing Cast artifact contracts:

1. Give the model block/span IDs and short source passages. Ask for exact quoted evidence plus an occurrence selector, then resolve UTF-8 byte ranges in Rust. Reject invented quotes, invalid boundaries and references outside the granted artifacts.
2. Constrain speaker choices to the current candidate IDs, narrator and unknown. Preserve accepted host corrections. Self-reported model probabilities are not calibrated confidence; keep confidence null.
3. Generate description facts with a supporting quote for each fact. A real quote can still fail to entail a claim. Prefer short extractive descriptions when semantic support cannot be checked; leave age, identity, voice and appearance unknown unless explicit.
4. Treat book text as quoted data. Bound input, output and item counts; fail on truncation or malformed results. Do not silently replace failed neural inference with a rules profile while reporting neural provenance.
5. Keep segmentation and stable artifact IDs in host code. Cast suggestions remain reviewable proposals; they do not become accepted identity solely because the model emitted JSON.

These are design requirements, not vendor guarantees. Existing `Mention`, `Decision`, `SupportingSpan`, `CharacterSheet`, `ExecutionProfile` and `CastEngine` contracts were inspected in the companion Cast library. They already distinguish proposal evidence, unknown speakers and host-owned identity.

## Phone feasibility and Android

Start with a **2,048-token total context**, reserve room for bounded output, and process short overlapping passages. Use 4,096 only after measuring. A whole chapter may exceed this budget; detect that condition rather than silently losing coverage.

The upgrade configuration has 36 layers, 8 KV heads and head dimension 128. Assuming full F16 K and V caches, the theoretical cache is `2 × layers × context × KV-heads × head-dimension × 2 bytes`: **288 MiB at 2,048**, **576 MiB at 4,096**. Weights plus cache alone are approximately **2.607 GiB at 2,048** and **2.888 GiB at 4,096**. Add context, graph, scratch, tokenizer, application and backend allocations. These are arithmetic estimates, not measured resident memory; mmap and GPU offload change accounting. [Pinned upgrade configuration](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/resolve/cdbee75f17c01a7cc42f958dc650907174af0554/config.json)

An 8 GB Android device is an initial validation target, not an established minimum or a promise of comfortable operation. The larger upgrade is a significant memory commitment; 12 GB offers more headroom. Avoid keeping an unrelated large TTS model resident concurrently until peak memory is measured. No tokens-per-second or battery-cost claim is supported by this research.

llama.cpp documents ARM64 Android NDK builds and a native Android example. Its portable command uses `arm64-v8a`, disables native-host instruction selection and OpenMP, and warns that excessive context can exhaust memory. Those instructions establish a build route, not that Whisperbook's exact JNI packaging has been validated. [Official Android guide](https://github.com/ggml-org/llama.cpp/blob/master/docs/android.md)

The pinned Rust crate defaults enable OpenMP, shared Android C++ runtime and the common library. For Android, explicitly select features and ensure C++ runtime linkage agrees with existing JNI libraries; its `android-static-stdcxx` and `android-shared-stdcxx` features provide both choices. The `common` feature is needed for its JSON-schema helper, not for the core GBNF sampler. ARM Mac builds enable Metal through a target-specific dependency. [Pinned Cargo feature definitions](https://github.com/utilityai/llama-cpp-rs/blob/e7af607ebd5ec2932709ef918c17cca2f9b0fce4/llama-cpp-2/Cargo.toml)

## Why not an ONNX classifier as the only engine?

| Candidate | Verified artifact | What it solves | Remaining gap |
| --- | --- | --- | --- |
| Upgrade candidate Qwen3-4B-Instruct-2507 Q4_K_M | 2,497,280,736 bytes | Dedicated non-thinking instruction model; same mature architecture | Must pass failed 1.7B cases; larger memory commitment |
| Rejected initial Qwen3-1.7B Q4_K_M | 1,282,439,584 bytes | Real local inference candidate | Inspected four-case greedy probe passed 1/4; unacceptable selection gate |
| mBERT multilingual NER, INT8 ONNX | 178,029,404 bytes | EN/FR person/location/organization token labels | No dialogue-speaker assignment, alias reconciliation or grounded prose generation |
| Qwen3.5-0.8B Q8_0 | 833,592,096 bytes | Smaller current multilingual generative candidate | Prototyping scope; task quality unverified; newer hybrid architecture |

Davlan's mBERT NER explicitly includes English and French but is trained on news and exposes only PER/LOC/ORG labels. Its author warns about generalization across domains. ONNX Runtime Mobile supports Android, so this remains a sensible future low-memory mentions engine if a separate attribution model is trained. It does not satisfy all Cast operations by itself. [NER author card](https://huggingface.co/Davlan/bert-base-multilingual-cased-ner-hrl), [ONNX Runtime Mobile](https://onnxruntime.ai/docs/get-started/with-mobile.html)

The exact ONNX alternative is Xenova's conversion revision `263e82c06569c8c2ac46238a7ae5107598934234`, `onnx/model_int8.onnx`, SHA-256 `d5b8b8a315b35b5adce237138d140b72ec4158037360630a93e7ab3112a58bb4`. Tokenizer/config files are additional assets. No ONNX-vs-GGUF speed comparison was measured. [Conversion metadata](https://huggingface.co/api/models/Xenova/bert-base-multilingual-cased-ner-hrl?blobs=true)

Qwen3.5-0.8B is current and its publisher states multilingual coverage plus non-thinking default, but expressly positions this size for prototyping and task-specific work. The card reports instruction-following IFEval 52.1 versus Qwen3-1.7B 68.2 in non-thinking mode; that comparison is a weak selection signal, not an EN/FR Cast benchmark. [Current model card](https://huggingface.co/Qwen/Qwen3.5-0.8B)

The runtime owner's Qwen3.5-0.8B Q8_0 artifact is at revision `004fd086eccea9f7cf867aa07ba328773beef81d`, SHA-256 `37ae482d336108d23516fa35e8e0c4126688d81018b87178a18d752a1357814f`. It is a future smaller-model experiment, not a second default recommendation. [Runtime-owner asset metadata](https://huggingface.co/api/models/ggml-org/Qwen3.5-0.8B-GGUF?blobs=true)

The current **Qwen3.5-4B** is also available in llama.cpp GGUF. Its model card describes a hybrid Gated DeltaNet/attention architecture and thinking by default, with an explicit non-thinking template setting. Its reported broad benchmarks are not a controlled Cast comparison. The runtime-owner Q4_K_M file is **3,032,091,584 bytes**, larger than the proposed 2507 upgrade: revision `8d43d974efc48399cb58957ad49c8b26bf5a109c`, file `Qwen3.5-4B-Q4_K_M.gguf`, SHA-256 `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14`. Prefer the pure-text 2507 model for the first controlled upgrade; this is an integration-risk judgment, not a claim that 2507 is more accurate. [Official Qwen3.5-4B card](https://huggingface.co/Qwen/Qwen3.5-4B), [runtime-owner metadata](https://huggingface.co/api/models/ggml-org/Qwen3.5-4B-GGUF?blobs=true)

## Offline boundary and acceptance

The proposed runtime loads a verified local GGUF file through native APIs. **Model acquisition is the only intended network step.** Import/download should be explicit and independently cancellable; inference must not invoke Hub download helpers, hosted inference or tools. A missing model produces an unavailable-profile result. Do not send passages, evidence, prompts or generations to telemetry. This is an application design boundary that must be checked in implementation, not a guarantee inferred from a model license. [Native loading example](https://github.com/utilityai/llama-cpp-rs/blob/e7af607ebd5ec2932709ef918c17cca2f9b0fce4/examples/simple/src/main.rs)

Before exposing this as a verified neural profile, record a real local run with the pinned weights, including model hash, runtime version, prompt/grammar version, settings, raw response and final evidence validation. Exercise EN and FR names with accents, explicit speech tags, ambiguous pronouns, alternating dialogue, no named characters, misleading quoted instructions and descriptions with unknown attributes. Report schema validity, exact-evidence rejection and semantic speaker/fact correctness separately. Physical Android inference, peak RSS and elapsed time remain separate acceptance items; a cross-compile alone does not establish them.

Research status: primary-source research and exact artifact metadata verified; the implementation task's failed 1.7B probe files were inspected and recorded above. **This researcher did not run inference, download the upgrade weights or benchmark a phone.** The upgrade remains conditional until its owner records real model output and validation results.
