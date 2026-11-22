---
status: accepted
date: 2026-11-19
---

# The English speaker ranker ships with Qualcomm's NPU runtime, and full precision on the CPU is its fallback

Record [0002](0002-permissive-licences-restricted-allowed-for-now.md) covers models under restricted licences. This is the first time a **runtime library** under a proprietary licence would ship with the app.

- **The model:** the English speaker ranker is built in `whisperbook-speaker-model` to replace the Qwen character model for English books. It is v3, an Ettin 150M encoder (MIT) trained on PDNC (CC BY 4.0).
- **On the phone's NPU** (Hexagon HTP v73 on the owner's Nothing Phone (3), SM8735), it runs at 8-bit weights and 16-bit activations, with the residual stream on the CPU.
- **That build meets phase 2's check** (`whisperbook-speaker-model`, `docs/phase-2.md`):
  - items 1–5 of the margin against v3 pass;
  - item 6 was accepted by the owner: 11.7 ms per dialogue line, 0.38 GB peak per process, and 1.9–2.6 GB less free memory while loaded.
- **Two of those items pass narrowly:**
  - item 5: 99.04% of the test-novel lines get the same answer as v3, against 99%;
  - item 4: 52 clean lines right, against 45, but two validation lines from failing.
- **The runtime it needs:** the HTP needs Qualcomm AI Runtime (QAIRT) 2.44: `libQnnHtp*.so` and the Hexagon v73 skeleton.
- **The runtime's licence** (Qualcomm's AI Stack License) is proprietary and revocable. It allows distributing the software in object code "as incorporated in Your software application". It does not allow distributing it on its own, and it forbids reverse engineering.

The owner decided on 2026-11-19 ("Yes, bundle them"): the QAIRT runtime libraries ship with the app for the English speaker ranker.

## Considered options

- **The CPU only, at full precision (ONNX Runtime, MIT).** Kept as the fallback, not chosen as the main path.
  - It gives exactly v3's answers on every book.
  - Its speed on the phone is not measured. On the Mac's CPU it took 14–26 ms per line.
- **The CPU only, at 8 bits (dynamic quantisation).** Rejected: it failed the margin.
  - It gave the same answers as v3 on 93–97% of lines.
  - Its coverage fell under the floor.
  - It got 42 clean lines right against 45.
- **The NPU through QAIRT, with the full-precision CPU path as the fallback.** Chosen.

## What follows from the decision

- **Only the runtime ships.** That means the HTP libraries, the v73 skeleton and their stubs. The converters and the quantiser are build tools that stay on the developer's machine. Nothing from QAIRT is committed to a repository.
- **The manifest records it, as 0002 asks:**
  - the QAIRT version;
  - the licence, proprietary and revocable;
  - that it states no fee and no ban on commercial use;
  - the replacement: the full-precision CPU path.
- **The licence text travels with the app** alongside the other notices.
- **The NPU path is tied to its build:**
  - The compiled graphs are specific to the QAIRT version and to HTP v73.
  - A phone with another NPU, or with none, uses the CPU path until graphs are built and checked for it.
  - Only the owner's phone has been measured.
- **Switching paths changes some answers.** The NPU build agrees with v3 on about 99% of lines, and the CPU path agrees on all of them. A book analysed on one path and re-analysed on the other can see about 1% of lines change between a name and "unknown". No measured line changed to a different name.

## Not settled

- **Whether a separately installed model pack counts as "incorporated in" the app.** Record [0017](0017-the-french-voice-pack-keeps-both-voices-and-is-a-gpl-component.md) ships the French voices as a separate pack. Doing the same here may fall outside the grant, so the libraries may have to ship inside the APK itself. This is a reading of the licence, not legal advice.
- **How Cast reaches the NPU.** The owner chose the `ort` crate for Cast on 2026-11-19 ("Yes, use ort"). It loads the ONNX Runtime library the app already ships, for the CPU part and the full-precision fallback. The NPU calls still need a thin bridge to QNN's C API, as the phase-2 runner does, and that bridge is not designed yet.
- **The full-precision CPU path's speed and memory on the phone.**
- **Whether the narrow pass holds** when the 8-bit build is redone with other calibration scenes.

## Consequences

- If Qualcomm revokes the licence, or the project needs a fully permissive or closed-source distribution, the English speaker ranker falls back to the CPU path. Its answers stay valid, since they are v3's.
- Nothing here changes Cast's other profiles or languages. Replacing the Qwen character model for English books is phase 3's work, recorded when it lands.
