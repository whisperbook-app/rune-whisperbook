# Contract-first implementation handshake

Status: release verification in progress. This is the integration workspace, not a shared runtime.

## Ownership

Sibling repositories: `whisperbook-contracts`, `whisperbook-document`, `whisperbook-cast`, `whisperbook-voice`, `whisperbook-conductor`, `whisperbook-android`, `whisperbook-companion`. Each is an independent Git repository. Processor crates must not depend on sibling implementation crates. Hosts invoke released interfaces. No common authored runtime/SDK/store implementation. Third-party libraries and schema-generated DTOs are permitted.

The contracts owner publishes the normative schemas and examples first. Owners coordinate operation payloads with that owner before integration. Rust is the implementation default. Each repository owns its own tests and CLI/runtime glue. Completed features are committed locally after validation. Each Android commit bumps both application version fields. Repository creation and feature commits do not imply publishing or pushing.

## Transport-independent v1 baseline

Processors provide a library interface and CLI `describe` and `execute`. CLI execution reads one JSON invocation from stdin, emits JSON Lines events on stdout, diagnostics only on stderr, and receives a local artifact directory through `--store PATH` (never inside a portable request).

Invocation:

```json
{"execution_id":"execution-1","attempt_id":"attempt-1","request":{"operation_id":"document.extract","operation_version":1,"payload":{},"input_artifacts":[],"required_features":[],"execution_profile":{"profile_id":"default","adapter_id":"whisperbook-document","adapter_version":"0.1.0","model_assets":[],"settings":{}}}}
```

The actual payload is typed per operation. Operation IDs: `document.capture`, `document.extract`, `document.prepare`, `document.reconcile`, `cast.segment`, `cast.mentions`, `cast.reconcile`, `cast.attribute`, `cast.describe`, `voice.suggest`, `conductor.plan`, `voice.prepare`, `voice.synthesize`, `voice.timing`, `voice.export`. Capabilities advertise only implemented behavior. Unsupported formats/models/features return typed unsupported errors, never fabricated success.

ArtifactRef fields: `schema_id` (e.g. `whisperbook.source_snapshot`), `schema_version` (integer 1), `sha256` (64 lower-case hex), `media_type`, `byte_length`. Host storage layout for the initial CLI adapter is `STORE/objects/SHA256`. Writes are atomic and verified; referenced reads are checked against the request's explicit `input_artifacts` grants, including transitive dependencies. Artifact reference resolution is host-local, not part of content identity.

JSON artifacts carry `schema_id` and `schema_version`. Their stored bytes are RFC 8785 canonical JSON. Raw text is UTF-8, binary media is stored as exact bytes. All text ranges use half-open UTF-8 byte offsets; sample ranges use per-channel sample frames plus sample rate.

Events carry `execution_id`, `attempt_id`, monotonic `sequence` beginning at 0, and `type`. Types: `progress`, `artifact`, `audio_chunk`, `completed`, `failed`, `cancelled`. A completed event has `result` with `input_dependencies`, `output_refs`, `coverage` (`status`: `partial` or `complete`), `implementation_provenance`, and `quality_observations`. Failed/cancelled events carry `error` with `code`, `message`, and `retryable`. No debug logs on stdout.

ExecutionContext supplies declared artifact access, output writing, cancellation and limits. Processors do not read conductor/host databases. Artifact hash identifies bytes, derivation key identifies effective requested work, and execution/attempt IDs are independent. Compute may be stochastic. Required-feature negotiation must reject unsupported semantics. Existing content is never overwritten on a digest collision.

## First integrated path

Capture a source artifact -> extract raw book -> prepare reading book -> segment and attribute -> conductor accepts reading/cast/voices and plans an ordered script -> voice prepares a render request and realization map -> synthesize an actual take -> sentence timing/playback/export. Authored EN/FR fixtures are the primary conformance corpus. Diagnostic audio can test framing but must never be represented as a narration model or passing speech-quality evidence.

The conductor owns accepted logical IDs, corrections, listening state, voice assignments, scoped desired work and take adoption. Voice owns intended engine-text realization and media encoding. Timing is separate and binds the exact take/audio digest. Host state remains private. The companion owns its durable execution ledger, leases/fences, scoped artifacts and execution controls; book adoption stays with the conductor.

Android owns native platform interactions and composition, with a distinct application ID from the existing app. Use native Android playback/notifications and a separate process for inference. Do not disturb or modify the existing whisper-book repository.
