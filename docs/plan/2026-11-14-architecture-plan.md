# Independent repositories and mobile audiobook pipeline

Accepted architecture, 2026-11-14. Implementation baseline: 0.1.0 development builds; contracts 1.0.0. This revision supersedes the shared-core and first-result-wins assumptions in the [archived research plan](../archive/2026-11-14-research-plan-v0.md). The archive records earlier research, not current model availability or validated performance.

The Android application composes independently built Rust modules through versioned JSON and C ABI boundaries. Every repository owns its implementation, dependencies, tests and release. Only schemas, interface semantics and fixtures are shared. No processor imports another processor or accesses the conductor database. A warm model or private cache is allowed; hidden mutable book state is not.

| Repository | Responsibility | Published boundary |
|---|---|---|
| whisperbook-contracts | JSON Schema 2020-12, normative semantics, examples, conformance vectors | Data and documentation only |
| whisperbook-document | Capture, extraction, reversible preparation, source maps, reattachment proposals | describe / execute, CLI and C ABI |
| whisperbook-cast | Segmentation, mentions, identity and attribution proposals, descriptions | describe / execute, CLI and C ABI |
| whisperbook-voice | Voice suggestions, engine realization, synthesis, timing, export | describe / execute, CLI and C ABI |
| whisperbook-conductor | Accepted book, cast, corrections, voices, scripts, readiness, scheduling and adoption | command / observe, planning operation, CLI and C ABI |
| whisperbook-android | Native reader, platform playback/lifecycle, local worker process, composition | Application and native composition adapter |
| whisperbook-companion | Pairing, authorized artifact transfer, durable remote execution and worker pool | HTTPS jobs/artifacts |
| This integration workspace | Architecture records, release manifests, end-to-end evidence | Developer tooling; no production SDK |

## Processing and ownership

A source snapshot is immutable. Extraction retains source text and locators; preparation classifies and maps text without destroying the source. Cast produces evidence-backed suggestions against explicit snapshots. The conductor alone accepts identities, corrections and voice assignments and derives the ordered script. Voice converts logical utterances to engine text and emits audio takes. Timing is an independent artifact bound to the exact take and audio digest. Export freezes its ordered selections.

A logical utterance survives unrelated book edits. A take is one rendering; several valid takes may correspond to the same requested work. A derivation key identifies the effective requested computation, while a SHA-256 artifact digest identifies actual bytes. The conductor selects a take. Worker completion order does not decide identity or voice.

The [pipeline contracts guide](../architecture/pipeline-contracts.md) identifies the normative schema repository and exact operation boundaries. Combining stages requires preserving coverage, source mapping, constraints and errors; matching a type name alone is insufficient. Separate repositories do not imply separate network services on a phone.

## Execution and recovery

The conductor owns requirements and adoption. Execution hosts own durable acceptance, attempts and cancellation. Workers use explicitly granted artifacts and publish results. The companion persists work independently of the phone connection. Result adoption checks the current affected utterance and placement, rather than rejecting useful work because an unrelated global revision changed.

Execution IDs are idempotent for an immutable request. Attempts are at least once; leases and increasing fencing tokens guard authoritative completion. Cancel and completion compete atomically. Events never advertise committed artifacts before durable storage. The HTTP history cursor differs from an attempt-local event sequence; expired history recovers from a snapshot.

Playback pins a take and attempt. Retrying a failed partial utterance starts at its boundary; another attempt's suffix cannot be spliced onto heard audio. Final PCM preserves the streamed sample timeline. Sentence highlighting uses real audio boundaries, not proportional word guesses. Unknown timing is not represented as measured word alignment.

## Android experience

The reader is the primary surface. Import opens the book, while audio preparation runs in a separate process under Android lifecycle rules. Ready passages can play before the book is complete; background playback uses the platform media session. The accepted script and actual heard ranges determine readiness. Seeking does not mark skipped passages heard.

Text, speaker and voice changes are saved independently from regeneration. The current take finishes at its boundary. Work is ordered as requested passage, contiguous readiness, remaining unheard passages, heard passages needing replacement, then optional preparation. Device conditions can limit expensive work. A different remote voice profile is an explicit choice.

PDF and EPUB support must preserve split paragraphs, page furniture and source anchors. Uncertain cleanup remains reversible. Ambiguous character attribution is unknown, and unsupported correction migration remains visible. The interface never requires a first-time listener to resolve plot knowledge before listening.

## Implemented baseline and limits

The initial modules implement all 15 operations against shared contracts. Document has text, HTML, EPUB spine and text-based PDF extraction; Cast uses conservative English/French rules. Voice has explicit installed-system speech adapters, a pinned external native-process adapter, and diagnostic tones for protocol tests. The phone uses installed offline Android voices; macOS system speech is separately labelled with its platform license. No bundled ONNX model or trained custom classifier is claimed by this baseline.

This is an architectural vertical slice with real parsing, speech and durable state. It does not establish neural voice quality, arbitrary PDF layout accuracy, OCR, word alignment or sustained thermal performance. Capabilities and errors must reflect actual implemented support. Model selection remains an independent adapter-and-benchmark change, not a reason to couple repositories.

Verification is recorded in the integration README and generated evidence under artifacts/. The five acceptance groups remain compatibility, corrections, execution, audio, and isolation/scale. Schemas and fixtures are common; executable conformance runners belong to each repository.
