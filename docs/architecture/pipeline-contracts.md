# Pipeline contracts v1

The normative contracts are in the independent [whisperbook-contracts repository](https://github.com/whisperbook-app/whisperbook-contracts/blob/main/README.md). This integration guide replaces the old shared-core vocabulary; [v0 is archived](../archive/2026-11-14-pipeline-contracts-v0.md). Exact fields live in schemas, and semantic rules live in that repository's docs. There is no shared executable transport, database, scheduler or inference SDK.

The current schema package is 1.1.0. Operation, artifact and implementation versions remain independent. Conductor snapshot 2 includes explicit chapter selection, correction activation/history and accepted character anchors; the original snapshot 1 remains frozen. Chapter selection and Undo use negotiated command features. This package version does not imply that older processor implementations support newly required behavior.

## Entry points

Processors expose `describe() -> Capabilities` and `execute(TypedRequest, ExecutionContext) -> EventStream`. The CLI adapter is `describe` or `execute --store PATH`, reading one invocation from stdin and writing NDJSON events to stdout. Native interfaces exchange UTF-8 JSON using independently versioned C ABI allocation/free pairs, never Rust object layouts. The host supplies storage, grants, cancellation and resource limits outside portable artifact identity.

The conductor exposes `command(BookCommand) -> DurableReceipt` and `observe(book_id, after_cursor) -> Snapshot + Events`. A receipt acknowledges a saved decision; regeneration completion is separate. The companion exposes durable HTTPS execution submission, observation, control, and artifact transfer. Local and remote implementations consume the same portable requests.

| Operation | Explicit input | Output | Owner |
|---|---|---|---|
| document.capture | Authorized captured bytes, metadata | SourceSnapshot | Document |
| document.extract | Snapshot and supported extraction profile | RawBook, extracted source text, locators/coverage | Document |
| document.prepare | RawBook, language and supported policy | ReadingBook, chapter structure, source map | Document |
| document.reconcile | Replacement reading, anchored corrections | Attached, ambiguous or unplaced proposals | Document |
| cast.segment | Reading, chapter, declared context | Speech/narration and sentence spans | Cast |
| cast.mentions | Reading, segmentation, context | Mentions and evidence | Cast |
| cast.reconcile | Mentions, accepted cast base, constraints | Identity/alias proposals | Cast |
| cast.attribute | Reading, segmentation, candidates, constraints/context | Attribution, alternatives, nullable confidence | Cast |
| cast.describe | Candidate and evidence | Supported description suggestions | Cast |
| voice.suggest | Candidates, exact catalogue, accepted constraints | Voice assignment proposal | Voice |
| conductor.plan | Effective reading, attribution, accepted voices/intentions | Ordered logical Script | Conductor |
| voice.prepare | Script utterance, exact voice profile/intentions | RenderRequest and RealizedTextMap | Voice |
| voice.synthesize | Realized request and declared dependencies | Durable audio chunks and committed Take | Voice |
| voice.timing | Exact take, realized request, requested support | Independent TimingTrack | Voice |
| voice.export | Frozen script/takes/timing and format | Export bytes and manifest | Voice |

Typed optional inputs are not permission to ignore semantics: realize supported intentions or return `unsupported`. Initial profiles advertise their supported scope. Capture's first wire adapter accepts inline UTF-8 or an authorized binary artifact; Android is responsible for user-authorized file/link acquisition. Fetching a URL again creates another snapshot.

## Identities and coordinates

`ArtifactRef` contains schema ID/version, SHA-256, media type and byte length, with no filesystem path or unrestricted URL. JSON metadata is RFC 8785 canonical JSON; binary identity is its exact bytes. Transfers verify digest and length. Artifact bytes remain immutable across decoding and serialization.

Text ranges are half-open UTF-8 byte ranges at valid character boundaries. Reading ranges are block-relative; raw source ranges address the pinned extracted source text. PDF/EPUB binary bytes are not text coordinates. Source maps preserve many-to-many provenance. Corrected readings preserve their original anchors and explicitly identify projections; unsupported/ambiguous reattachment is never guessed silently. Audio uses sample-frame ranges with an explicit rate and channel count.

Keep logical book/character/utterance IDs, derivation keys, artifact hashes, execution IDs and attempt IDs distinct. The [synthesis identity contract](https://github.com/whisperbook-app/whisperbook-contracts/blob/main/docs/protocol.md) projects effective engine text, actual engine voice, pinned adapter/model state, output settings, context and variant. Whole script hashes, display names, priorities and trace IDs do not invalidate unrelated audio. A key may have several takes; acceptance remains conductor policy.

## Revision and correction rules

Reading artifacts declare ordered coverage and completeness. Accepting a partial opening does not mark the whole book processed. Cast proposals carry the accepted snapshot on which they were based. A stale proposal needs reconciliation; changing an envelope revision does not make it current. Accepted character IDs and redirects persist independently of model suggestions.

Corrections retain original source snapshot, selected text, context, logical target and history. They are saved before regeneration. Replanning invalidates only affected semantic work. Prepared engine requests bind canonical synthesis keys only after realization. Late output can remain cached, but it cannot replace a take for changed requirements. A matching global revision is neither sufficient nor necessary for adoption.

## Event and storage rules

Every invocation has an execution and attempt identity. Event sequences begin at zero per attempt. One terminal completed/failed/cancelled event ends the stream. Required unknown semantics reject before processing. Declared artifact grants include exact transitive references, rather than blanket access to a host store.

Durable chunks are stored before publication, carry format/sample range, and belong to one attempt. A committed take preserves the heard timeline. Timing binds the exact take/audio variant. Retrying without a compatible engine checkpoint starts a fresh utterance. Compressed renditions need explicit timeline mappings; they cannot claim byte identity to PCM.

Host observation cursors are durable ledger positions, not portable event sequence numbers. Expired cursors recover from snapshots. Idempotent submit, lease fencing, CAS control and atomic terminal transitions are host-owned. Hosts may distribute independent jobs once their explicit dependencies are satisfied.

## Compatibility and delivery

Schemas use JSON Schema 2020-12. Unknown optional descriptive artifact metadata is tolerated where the schema permits it; unknown required semantics are rejected. Breaking coordinate, dependency, normalization or lifecycle changes require operation/schema version negotiation. Renaming a type does not establish compatibility.

Each module runs its own fixture tests. The integration workspace executes the real binaries, validates every event and referenced artifact, verifies canonical bytes and UTF-8/sample boundaries, and compares durable streamed PCM with final takes. HTTPS tests use real processors, certificate verification, duplicate submission, scoped transfer and restart recovery. Diagnostic audio only verifies the protocol; actual system-speech tests are reported separately.

The 1.0.0 Android candidate pins an explicit compatible source/binary tuple and retains processor/runtime bytes inside its APK. Focused module/JVM checks and native assembly were repeated after the latest changes. Full pipeline and app acceptance remain deferred at the owner's request; historical integration results are not described as a pass of the updated candidate.
