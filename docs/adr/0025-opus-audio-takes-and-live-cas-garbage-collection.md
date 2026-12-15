---
status: accepted
date: 2026-12-04
amends: 0003, 0007
supersedes: WAV-only take storage and deferred storage eviction in v1-release-gates.md
---

# Opus audio takes, broadcast mastering, and live-book CAS garbage collection

In Whisperbook v1, every synthesized utterance was stored and transmitted as an uncompressed 44.1 kHz 16-bit mono PCM WAV:

- **Storage explosion:** 88.2 KB/s = 5.29 MB/min = **317.5 MB/hour**. A 15-hour novel consumes **4.75 GB** and a 60-hour omnibus (*The Chronicles of Amber*) consumes **~19 GB** in raw WAV takes alone.
- **Unreclaimable live-book storage leak:** Because Conductor's `receipts`, `Utterance::prior_takes`, `windows.historical`, and `accepted_artifacts` were append-only forever, changing a character's voice or regenerating takes leaked superseded WAVs permanently until `forget_book` deleted the entire book.
- **Export ceiling & loudness drift:** `voice.export` accumulated an entire chapter in a single in-memory `Vec<i16>` capped at 10 minutes (`26,460,000` frames), offered WAV only, applied no loudness normalization across voices/engines, and stacked `pause_after_ms` (250 ms) on top of Supertonic's baked 400 ms trailing silence (690 ms total vs. 440 ms during live playback).

With no backward-compatibility constraint (ADR 0022), Whisperbook v2 adopts compressed Opus takes, consistent mastering, streaming M4B/Opus export, and live-book CAS garbage collection from day one.

## Decision

1. **Ogg/Opus as the canonical audio take format:**
   - `voice.synthesize` outputs **Ogg/Opus (`media_type: "audio/ogg"`, `codecs=opus`)** encoded at **48 kHz** (Opus native rate, eliminating Piper Siwis's unfiltered 2× linear upsampling imaging via proper polyphase resampling to 48 kHz), **mono, 40 kbps VBR** (configurable 32–64 kbps in `semantic_settings`).
   - Storage drops **~17×** from 317.5 MB/hr to **~18 MB/hr** (15-hour novel ≈ 270 MB; 60-hour omnibus ≈ 1.1 GB), and Companion transfer bandwidth drops proportionally.
   - Media3 / ExoPlayer decodes Ogg/Opus natively and gaplessly on Android (API 26+ via Media3 / libopus), respecting Opus pre-skip and end-trim granule positions so `sample_frame` timing stays exact.
   - `voice.synthesize` returns both the Opus artifact and exact speech bounds/observations from in-memory PCM before encoding, eliminating the v1 quadruple WAV read/hash/decode pipeline.
2. **Deterministic audio mastering & unified silence policy:**
   - All engines (Supertonic, Piper, Kitten, external) apply a consistent post-synthesis stage in `whisperbook-voice` before Opus encoding:
     - Trim leading/trailing silence to a uniform **20 ms** floor (removing Supertonic's baked 400 ms tail so live playback and export share exact pacing).
     - Deterministic **integrated loudness normalization** to `-16 LUFS` (with `-1.0 dBTP` true-peak limiter) so switching speakers, changing voices mid-book, or mixing engines never jars the listener.
     - **5 ms** raised-cosine fade-in/fade-out at take boundaries to eliminate splice clicks.
   - Conductor plans context-aware `pause_after_ms` based on structure: dialogue-to-dialogue turn (~150 ms), narration↔dialogue (~250 ms), paragraph break (~450 ms), scene break (~800 ms), chapter heading (~1,000 ms).
3. **Streaming Audiobook Export (M4B / Opus):**
   - `voice.export` streams takes sequentially from CAS into an output file (zero full-book RAM buffering, removing the 10-minute ceiling), supporting **Ogg/Opus** and **M4B (AAC-LC / MP4 chapters + cover art + metadata)** across multi-chapter or full-book selections.
4. **Live-Book CAS Garbage Collection & Model Pack Uninstall:**
   - Conductor adds a `compact_book` command that:
     - Prunes superseded `prior_takes` older than the configurable Undo window (default: retain latest active take + last 2 undo revisions per utterance),
     - Prunes superseded `windows.historical` fragment trees and compacts old `receipts` into a checkpoint digest,
     - Returns the exact set of still-referenced artifact digests so the host store can safely unlink unreferenced CAS objects while the book stays in the library,
     - Runs `PRAGMA incremental_vacuum` after `compact_book` and `forget_book` to return SQLite freelist pages to the OS.
   - Android adds **Remove pack** on every model pack page (warning if any started book pins that pack, per ADR 0014 rule 30) and an optional *"Free heard chapter audio"* setting that evicts heard chapters' audio takes while preserving text, cast, corrections, and reading position.

## Considered options

- **Keep uncompressed WAV locally and compress only for Companion transfer.** Rejected. Still wastes 4.75–19 GB of phone flash per book/omnibus and complicates CAS digest identity between local and remote takes.
- **FLAC lossless compression.** Rejected. Still ~120–160 MB/hr (7–9× larger than Opus) with zero audible benefit for speech synthesis.
- **MP3 / AAC for individual utterance takes.** Rejected. MP3 encoder padding breaks gapless utterance chaining; Ogg/Opus has exact sample-accurate pre-skip/end-trim framing, superior speech fidelity at 32–48 kbps, and a royalty-free BSD license (`libopus` / `ogg`).

## Consequences

- `whisperbook-voice` adds a permissive static `opus` + `ogg` encoder dependency (and high-quality resampler such as `rubato` for 22.05/24/44.1 → 48 kHz) and an ITU-R BS.1770 loudness normalizer.
- Conductor `validation.rs` validates Ogg/Opus granule duration and `audio/ogg` media types instead of raw WAV headers.
- Companion remote-voice jobs transfer ~18× fewer bytes per utterance, dramatically improving mobile/Wi-Fi throughput.
