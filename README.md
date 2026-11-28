# Whisperbook integration workspace

Architecture records, release manifests and integration tests for Android-first, offline audiobook preparation built from seven independent repositories; this repository contains no shared product runtime.

## Repositories

Only contracts are common. Processors do not import sibling implementations; Android and Companion compose published interfaces.

```mermaid
flowchart TD
  android["Android: Kotlin reader, offline speech, playback"]
  companion["Companion: HTTPS execution, leases, worker pools"]
  conductor["Conductor: accepted cast, voices, scripts, adoption"]
  subgraph processors["Processors: describe / execute, CLI and C ABI"]
    document["Document: Text/HTML/EPUB/PDF extraction"]
    cast["Cast: EN/FR segmentation and attribution proposals"]
    voice["Voice: synthesis, timelines, WAV export"]
  end
  contracts["Contracts: schemas, semantics, conformance data"]
  android --> conductor
  android --> processors
  companion -->|"remote execution"| processors
  conductor -.-> contracts
  processors -.-> contracts
```

## Book pipeline

The conductor alone accepts identities, corrections and voice assignments and derives the ordered script ([pipeline contracts](docs/architecture/pipeline-contracts.md)).

```mermaid
flowchart LR
  cap["document.capture"] --> ext["document.extract"] --> prep["document.prepare"]
  prep --> seg["cast.segment"] --> men["cast.mentions"] --> rec["cast.reconcile"] --> att["cast.attribute"]
  att --> sug["voice.suggest"] --> plan["conductor.plan"]
  plan --> vprep["voice.prepare"] --> syn["voice.synthesize"] --> tim["voice.timing"] --> exp["voice.export"]
```

## Status

| Item | State |
|---|---|
| Android app | 1.0.2 passed local acceptance; nothing published or pushed ([notes](docs/releases/v1.0.2.md), [manifest](docs/releases/v1.0.2.json)) |
| English voices | Supertonic 3 INT8 through sherpa-onnx 2.0.1, ten presets |
| French voices | Piper Siwis and Tom through a separately loaded 1.13.8 C API ([ADR 0015](docs/adr/0015-french-piper-candidate.md)) |
| Neural Cast | Qwen3-4B-Instruct-2507 Q4_K_M through llama.cpp; experimental, opt-in; 8/10 core and 8/8 safety authored cases |

<p>
  <img src="docs/architecture/reviews/assets/2026-11-16-end-of-story/shelf-day.png" width="200" alt="Shelf with a book heard to the end">
  <img src="docs/architecture/reviews/assets/2026-11-16-voice-run/reading-while-playing.png" width="200" alt="Reader highlighting the passage being spoken">
</p>

## Commands

| Task | Command |
|---|---|
| Build each Rust repository | `for m in document cast voice conductor companion; do cargo build --locked --manifest-path ../whisperbook-$m/Cargo.toml; done` |
| Install test dependencies | `uv sync --group dev` |
| Focused suite (artifacts, isolation) | `uv run pytest tests/test_model_artifacts.py tests/test_pipeline.py::test_independent_repositories` |
| Full suite (needs processor debug executables) | `uv run pytest` |
| Diagnostic EN/FR evidence run | `uv run python scripts/pipeline.py --output artifacts/pipeline` |
| Package native C ABI bundle | `uv run python scripts/package_native.py` |

`workspace.json` locates the sibling checkouts. `artifacts/` is ignored by Git; authored fixtures live in `fixtures/`.

## Key docs
- [Accepted architecture](docs/plan/2026-11-14-architecture-plan.md), [ADRs](docs/adr/), [glossary](GLOSSARY.md), [implementation notes](IMPLEMENTATION.md)
- [Verification record](docs/verification.md), [neural verification](docs/verification-neural.md), [release gates](docs/releases/v1-release-gates.md)

History and detailed notes: [docs/journal.md](docs/journal.md)
