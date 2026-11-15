---
status: accepted
date: 2026-11-15
---

# The French voice pack keeps both voices and is distributed as a GPL component

Decision record [0002](0002-permissive-licences-restricted-allowed-for-now.md) covers permissive licences and restricted ones (non-commercial, use-restricted). The French route of record [0015](0015-french-piper-candidate.md) brought a third kind, copyleft, which 0002 does not cover:

- **The runtime.** Any Piper voice needs sherpa-onnx 1.13.8, which embeds the eSpeak-ng phonemizer under GPL-3.0-or-later. The runtime as a whole is therefore not Apache-only, whichever French voice is used.
- **The voices.** Siwis is CC-BY-4.0. Tom is AGPL-3.0.

The owner decided on 2026-11-15: both voices stay, and the French pack is distributed as a GPL component.

## Considered options

- **Siwis only.** Rejected. It removes the AGPL but not the GPL, and leaves French with a single voice, so a French book cannot have a multi-voice cast.
- **Supertonic 3 for French.** Rejected. It carries no copyleft, but on the matched 40-line comparison it had 21.5% word error against 13.5% (Siwis) and 15.9% (Tom).
- **Both Piper voices, accepted as copyleft.** Chosen.

## What follows from the decision

- **The pack states its licences truthfully.** Runtime: GPL-3.0-or-later through eSpeak-ng. Siwis: CC-BY-4.0, with attribution. Tom: AGPL-3.0. A manifest that records the runtime as Apache-2.0 is wrong and is corrected.
- **Notices and source travel with the pack.** The eSpeak-ng licence text, the pinned source revisions already recorded in the voice module, and the model cards.
- **The obligations start at distribution.** The current candidate is not a public distribution (0015). Private use carries none.

## Proposed by the design review, not yet confirmed by the owner

- **The pack is installed separately from the app,** with its own licence, so the modules stay MIT.
- **Tom is not used by a hosted offload service** unless that service's source is published. The AGPL adds one thing to the GPL: users who reach the software over a network must be offered its source.

## Consequences

- An app distributed with this pack is offered under GPL-compatible terms, with source. The modules are MIT, which is compatible. This is the design review's reading of the licences, not legal advice.
- Closed-source distribution, or distribution through the Apple App Store, needs another French route. Because audio is keyed by engine (0002), switching re-renders through the normal path.
- No permissive French replacement is known. The fallback without copyleft is Supertonic 3, whose weights are use-restricted (OpenRAIL-M) and whose French is measurably worse. Record 0002 asks each manifest to name its replacement; the French manifest names this one.
- Whether a model's licence extends to an app that loads it is unsettled. Keeping the pack separate limits the exposure if it does.
