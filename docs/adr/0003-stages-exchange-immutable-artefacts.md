---
status: superseded
date: 2026-11-14
---

# Stages are pure and exchange immutable, content-addressed artefacts

Superseded by [ADR 0007](0007-independent-repositories-and-contracts.md). The historical rationale below is retained; its purity, output-generation keys and shared-core assumptions are not current implementation requirements.

Each stage of the pipeline is a pure transformation from input artefacts to output artefacts, with no access to shared state. Results are stored under a key made of the stage, the implementation's identity, the parameters and the input ids. This was chosen so that a stage can be offloaded, scaled out, replaced, split or merged without its neighbours noticing, and so that finished work is never repeated or lost. The full contract is in [pipeline-contracts.md](../architecture/pipeline-contracts.md).

## Amended after design review (2026-11-14)

- Corrections are anchored to the source, not to ids a stage produces (decision record 0005).
- Character identity lives in a register outside the stages (decision record 0006).
- A result's key is the hash of exactly what the stage is handed, which is a small input made for it, plus an output-generation number that a model pack raises only when its output is meant to change. Keying on whole artefacts and exact versions was rejected because one small change then re-runs a chapter or re-renders a book.

## Considered options

- **Stages that read and write a shared database.** Simplest to write, but a stage then cannot move to another machine, and replacing one risks corrupting what others rely on.
- **A message bus with events between services.** Scales, but is far heavier than a phone app needs and makes "is this already done?" hard to answer.

## Consequences

- Anything a stage needs from elsewhere in the book must be passed in explicitly, which forces book-wide knowledge (the cast) into its own artefact.
- Storage grows with superseded artefacts; eviction is a required part of the design.
- A canonical encoding is needed so that the same content always hashes to the same id.
