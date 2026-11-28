# Benchmark, part 2: a quick estimate with no download, and voice in both

Written 2026-11-27. Extends [the benchmark design](2026-11-25-benchmark-design.md), which stays in force. Paths are relative to `/Users/chakib/Documents/code/ai/`. Each statement is marked **measured**, **decided** (by the owner), **proposed** (my call, open to correction), or **unknown**.

Approved by the owner on 2026-11-27 ("Approved"), with the proposals as written: the voice thresholds 0.5 and 1.0, and the GPU probe shipped as a DLC in the APK.

## Why

**Decided (owner, 2026-11-27):**

- "Make a smaller test that doesn't require downloading the big models, and based on that propose which settings fit best."
- "This should be just an estimation, and we keep the full testing with the current benchmark."
- "Include the voice generation in the benchmark as well."

Today the benchmark times only packs that are already installed (**measured**, 1.7.8). A listener has to download 325–605 MB per ranker pack before learning whether it helps. On the OnePlus 6T it did not: after 325 MB the GPU pack ran **5.8 times slower** than the CPU, warm (**measured**, Android `VERIFICATION.md`, 1.7.8). Voice is not timed at all; it was a non-goal of part 1.

What a phone holds before any download (**measured**, Android `main` 1.7.9):

| Bundled in the APK | Downloaded as a pack |
| --- | --- |
| ONNX Runtime (21 MB), QNN GPU (13 MB), QNN HTP v73 and its skeleton (13 MB), sherpa-onnx with Piper (8 MB) | Ranker CPU 605 MB, GPU 325 MB, NPU 589 MB |
| Rules-only Cast, the system voice | Supertonic 3 (English) 145 MB, Piper Siwis and Tom (French) 134 MB, Qwen3 4B 2.5 GB |

So every runtime is already on the phone. Only the weights are missing. A small graph shaped like the real model, run through the same runtime, can be timed without them.

## Goals

1. **Quick estimate:** in about 15 seconds, with no download and no book imported, the listener sees an estimated time per ranker pack and per voice engine on this phone, and what to download.
2. **Voice in both modes:** the quick estimate estimates it; the full benchmark measures it with the installed voice packs.
3. **The full benchmark keeps its measurements** as today. Its result replaces an estimate whenever both exist.
4. **The estimate says it is one**, with its range, everywhere it is shown, including the request email.

## Non-goals

- Replacing the full benchmark, or applying a setting from an estimate alone without the listener's tap.
- Estimating the NPU on a SoC outside `NPU_SOCS`. Its context binaries are built for v73; that stays a request.
- Qwen3 4B. It is French and English character analysis behind a 2.5 GB download; the ranker replaces it for English.
- Voice on a paired Companion server.

## Anti-goals

The work fails, even if it runs, if:

- The quick estimate changes the library, the open book, the pack selection or a setting. It imports nothing, so there is nothing to restore.
- It downloads anything.
- An estimate is shown as a measurement, or recommends a pack the full benchmark on the same phone would not.
- A probe is run on hardware the real pack would refuse (the NPU outside `NPU_SOCS`).

## The quick estimate

### How it estimates

**Proposed.** For each runtime, a **probe**: a slice of the real model, same shapes, run through the same code the pack uses. Then:

`estimated full time = probe time on this phone × (full time ÷ probe time on the reference phones)`

The ratio is fixed per path and shipped in the app. It comes from running both the probe and the full benchmark on the owner's A024 (SM8735) and OnePlus 6T (SDM845).

| Path | Probe | Runs through | Weights |
| --- | --- | --- | --- |
| Ranker CPU | One Ettin encoder layer (hidden 768, MLP 1152, 12 heads), bucket of 1,024 tokens, fp32 | Cast's ONNX Runtime session, `THREADS = 4`, as `src/ranker.rs` | None in the file. The graph takes them as inputs and the app fills them with random numbers at run time. Speed on the CPU does not depend on the values. File: a few KB |
| Ranker GPU | The same layer, fp16 | Cast's QNN GPU bridge (`ranker_adreno::Bridge`, as `examples/gpu_probe.rs`), first load and second load timed | Inside a DLC: about 5 M parameters, **about 10 MB** in fp16 (**unknown** until exported) |
| Ranker NPU | None | — | On a SoC in `NPU_SOCS` the estimate is the measured reference (A024: 4.6 s, **measured**). Elsewhere: "No NPU model for this phone yet", and the request button |
| English voice (Supertonic 3) | The same CPU probe, scaled to Supertonic's measured speed on the reference phones | — | None |
| French voice (Piper) | The same, scaled to Piper's | — | None |
| System voice | **Real synthesis**, not a probe: three sample sentences through Android `TextToSpeech.synthesizeToFile` | The engine the phone already has | None |

**Proposed:** one CPU probe serves the ranker and both neural voices. All three are CPU-bound ONNX Runtime work on the same cores, so one number per phone, scaled per engine, is the simplest estimate that can be checked. A separate probe per voice engine would need slices of each voice model, and those carry weights.

**Why not the rejected approach 3 of part 1.** Part 1 rejected "a standalone native timing test" because it "loads models differently from Cast". The probes here go through Cast's own session builder and GPU bridge, through a new entry point in Cast, so they share Cast's threads, providers and kernel cache. **Proposed.**

**The GPU probe catches the 6T case.** On the Adreno 630, the GPU loses because of per-graph overhead, not arithmetic (**unknown**; inferred from 157.7 s cold against 24.8 s CPU). A one-layer graph carries that overhead too. Whether it scales the same way as the 22-layer graph is the main thing calibration must show.

### What it recommends

**Proposed:**

| Setting | Rule |
| --- | --- |
| Which ranker pack to download | The fastest estimate. If its range overlaps another pack's, say "about the same" and suggest the smaller download |
| Neural voice or system voice for new books | Estimated real-time factor (generation time ÷ audio time) ≤ 0.5: neural. 0.5–1.0: neural, "a chapter may need to prepare before you listen". Above 1.0: system voice, "the neural voice would not keep up with listening here" |

The 0.5 threshold leaves room for Cast, the reader and thermal throttling sharing the CPU. In-app synthesis on the A024 has measured **4.9 s for 3.3 s of audio** during a busy import (`VERIFICATION.md`, chapter 2 timing log, phone dozing), against **0.28** in the command-line benchmark on a quiet phone (`bench/voice-engines`). **Proposed:** calibrate the voice ratio on the full benchmark's in-app runs, not on the command-line numbers.

Each row ends in an action the listener taps: "Download the CPU pack (605 MB)" opens Offline models at that pack; "Use the system voice for new books" switches the voice pack off through `ModelPacks.select`, as part 1's "Use …" button does. Nothing changes without the tap.

### The screen

**Proposed:**

```
Benchmark
  This phone: SDM845 (QTI) · Android 11

  [ Quick estimate ]          about 15 s · no download
  [ Full benchmark ]          installed packs only · a few minutes

  Quick estimate, 27 Nov                     estimate
  Characters (English)
    CPU    about 25 s  (20–31)               ← fastest
    GPU    about 140 s (100–190)
    NPU    no model for this phone yet
  Voice
    English, Supertonic 3   about 0.6× real time   keeps up
    French, Piper           about 0.4× real time   keeps up
    System voice            0.1× real time         measured

  Suggested: download the CPU pack (605 MB)    [ Open Offline models ]
             keep neural voices for new books
```

A full benchmark result replaces each estimate it covers, with its own label "measured".

### Where it runs

**Proposed:** in the `:import` worker, as part 1. The GPU probe loads QNN's GPU backend, which part 1 never measured outside SM8735 and SDM845, and a native crash must not take the screen down. Unlike part 1, there is no book to close or reopen. `running.json` only records the probe that was running, so the next launch can mark it "failed (crashed)".

The estimate is kept in `files/benchmark/estimate.json` with the app version and the calibration version. An estimate from an older calibration is shown as "out of date, run again".

### The NPU request

**Proposed:** the request email carries the quick estimate as well as any full result. More phones can report without a 600 MB download first.

## Voice in the full benchmark

**Proposed:**

- After the ranker runs, the sample book from the CPU run stays open a little longer and the first three passages are prepared with each installed voice pack, through `PreparationService`'s voice lane, the path an import uses. Reported: generation seconds, audio seconds, real-time factor.
- French: a short bundled French public-domain passage (about 10 sentences, *Le Comte de Monte-Cristo*, already used in `bench/voice-engines`) is imported once with Piper installed, then deleted, by part 1's isolation rules.
- The system voice is always measured, as the floor.
- The sample's takes are deleted with the sample book. The listener's own books and their takes are not touched.
- The voice packs are run one after the other, after all ranker packs, so Cast and voice do not compete for the CPU while timed.

The recommendation is the same rule as the estimate's, on measured numbers.

## Accuracy, and when the estimate may ship

**Proposed acceptance:** on the A024 and the 6T,

1. each estimate falls within ±30 % of the full benchmark on the same phone;
2. the estimate recommends the same ranker pack and the same voice choice as the full benchmark.

Both phones are the calibration phones, so passing on them shows only that the method is consistent, not that it predicts a third phone. **Unknown:** its error on an unseen phone. The range shown on screen comes from the spread between the two reference phones and is wide on purpose. A third phone, or the emulator as a deliberately odd case, would test it. The full benchmark stays the source of truth.

### Built: calibrated on the A024 only (2026-11-28, Android 1.8.6)

**Decided:** the owner chose the A024 alone ("use only the a024"); the 6T was not used. So each path has one ratio, and the range on screen is that ratio ±15 %, not the spread between two phones.

**Measured** (three rounds on 1.8.5, app stopped and phone idle 10 min before each, on battery; record in `whisperbook-android` `VERIFICATION.md` 1.8.6):

| Path | Probe (median ms) | Full benchmark | Ratio |
| --- | --- | --- | --- |
| CPU ranker | 122.8 | 8.85 s | 0.072095 |
| GPU ranker | 16.4 | 9.14–9.65 s | 0.55681 |
| NPU ranker | none | 4.3–5.6 s | measured 4.3 s |
| Supertonic 3 (English voice) | 122.8 (CPU probe) | real-time factor 0.303 | 0.002472 |

Acceptance as written passes on the A024: the worst error is 6.7 % with each round estimated from the other two rounds' ratio (NPU: −23 % against its slowest round, 5.6 s), and the estimate alone suggests the same ranker pack (NPU) and voice (neural) as the measurements. Being checked on the phone that calibrated it, this is run-to-run variation, not prediction.

## Left after the build

1. **A second phone.** Nothing yet shows how the A024's ratios carry to another SoC; the GPU estimate rests most on its ratio (the GPU probe is 7.5 times faster than the CPU probe on the A024 while the full GPU run is slower). The 6T, when the owner wants, is the planned check.
2. **The French voices:** no ratio until the pack (134 MB download) is on a calibration phone; the row reads "Not calibrated yet".
3. **The quick estimate's system voice** uses English and French sentences, the full benchmark's English only; on the A024 both are far below 0.5 (0.014–0.060 against 0.038–0.040), so the advice agrees, but the figures are not the same measurement.
4. **Merging:** the probe branches (`whisperbook-speaker-model`, `whisperbook-cast` 1.7.0) and Android `feature/quick-estimate` 1.8.0–1.8.6 wait for the owner. The A024's 1.7.9 came from the unmerged `feature/gpu-pack-download`; its GPU catalog entry differs from `main`'s, which is why the GPU pack had to be imported again for 1.8.x.

## Work, by repository

| Repository | What | Version |
| --- | --- | --- |
| `whisperbook-speaker-model` | Export the one-layer probes: weightless ONNX (CPU), fp16 DLC (GPU) from the same Ettin config | — |
| `whisperbook-cast` | `wb_cast_ranker_probe(path, bucket, repeats)`: runs a probe through the CPU session or the GPU bridge, returns first-run and warm times. JVM-free tests on the Mac for the CPU probe | minor |
| `whisperbook-android` | Quick estimate runner and calibration table; Benchmark screen with two buttons; voice step in the full runner; French sample; estimate in the request email | minor: 1.8.0 |
| `rune-whisperbook` | This design, then the plan, then the calibration record | — |

**Calibration needs the owner's two phones and a go-ahead per run.** Each needs the full benchmark with the CPU, GPU and voice packs installed and the quick estimate, three times, from cold.

## Left to decide

1. **The GPU probe's 10 MB in the APK.** The alternative is to build the layer at run time through QNN's graph API with app-made weights, which needs no file but more native code in Cast. **Proposed:** ship the DLC; it adds about 18 % to the 57 MB debug APK of 1.7.9 (**measured**, 2026-11-27).
2. **The voice thresholds** (0.5 and 1.0).
3. **Whether the quick estimate runs once on its own**, the first time Offline models opens, so the download buttons can show "about N s on this phone" beside each pack. **Proposed:** no; the listener taps it, as part 1.
