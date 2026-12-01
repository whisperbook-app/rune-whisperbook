# Whisperbook integration workspace

Architecture records, release manifests and integration tests for Android-first, offline audiobook preparation built from seven independent repositories; this repository contains no shared product runtime.

**About.** Whisperbook is a personal, experimental project, built with substantial help from AI coding agents (Claude Code and Codex); commits they helped write carry `Co-Authored-By` trailers. There is no app-store release and no APK is distributed. Working notes under `docs/` (plans, reviews, ADRs, journal) are written to "the owner", meaning the maintainer.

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
| Distribution | Source code on GitHub ([whisperbook-app](https://github.com/whisperbook-app)); no tagged releases; no APK distributed. The last locally accepted build was 1.0.2 ([notes](docs/releases/v1.0.2.md), [manifest](docs/releases/v1.0.2.json)) |
| Current versions | Android 1.8.19 (`develop`); Document 1.6.0; Voice 1.4.0 (`release/1.1`); Cast 1.10.1; Conductor 1.5.1; Companion 0.5.0; Contracts 1.2.0 (unreleased proposal). Others on `main` |
| English voices | Supertonic 3 INT8 through sherpa-onnx 2.0.1, ten presets |
| French voices | Piper Siwis and Tom through a separately loaded 1.13.8 C API ([ADR 0015](docs/adr/0015-french-piper-candidate.md)) |
| Speaker attribution | Optional downloaded packs; without them Cast's rules attribute speakers. English books use the English speaker ranker (Ettin 150M fine-tuned on PDNC; CPU, or Qualcomm NPU/GPU where supported, [ADR 0019](docs/adr/0019-the-english-speaker-ranker-runs-on-qualcomm-npu-runtime.md)) when its pack is on. Otherwise, and for French, Qwen3-4B-Instruct-2507 Q4_K_M through llama.cpp, experimental and opt-in |

No accuracy figure is claimed for novels. The Qwen figures in the dated notes come from small sets of authored cases, not novels: 8/10 core and 8/8 safety targets in the [v1.0.0 notes](docs/releases/v1.0.0.md) (profile v3), and 5/10 on ten targets with the earlier v2 profile in [neural verification](docs/verification-neural.md). No accuracy figure is given here for the English speaker ranker. On real novel chapters, profile v3 refused 4 of 5 chapters ([cast measurement](docs/architecture/reviews/2026-11-18-cast-measurement.md), labels by Claude, not checked by a person).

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

## Licences

The code and documents in this repository are MIT ([LICENSE](LICENSE)). Third-party models and runtimes keep their own licences: see [ADR 0002](docs/adr/0002-permissive-licences-restricted-allowed-for-now.md), [ADR 0017](docs/adr/0017-the-french-voice-pack-keeps-both-voices-and-is-a-gpl-component.md) (French voices: Siwis CC-BY-4.0, Tom AGPL-3.0, eSpeak-ng GPL-3.0-or-later), [ADR 0019](docs/adr/0019-the-english-speaker-ranker-runs-on-qualcomm-npu-runtime.md) (Qualcomm QAIRT, proprietary) and the [speaker-model licence ledger](https://github.com/whisperbook-app/whisperbook-speaker-model/blob/main/LICENCES.md). In the project's reading (not legal advice), an APK that combines the GPL-3.0 French runtime with Qualcomm's proprietary QAIRT libraries cannot be distributed as one app; that is one reason no APK is distributed. The book excerpts used as test inputs are public domain or written for the project ([sources](integration/handoff-e2e/README_books.md#sources)).
