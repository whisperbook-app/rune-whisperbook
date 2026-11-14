---
status: accepted
date: 2026-11-14
---

# Rust core, Android first

The pipeline, the store and the conductor are written as a portable Rust core. The Android phone app is the product; desktop and web are a bonus. Rust was chosen by the project owner for its growing traction and because language models now handle it well, and because one core can then serve the phone, an offload worker and the Python evaluation tooling.

## Considered options

- **Rune everywhere.** Rejected for now: Rune is desktop and web only, pre-release, with no Android or iOS target as of November 2026.
- **Kotlin Multiplatform with Compose Multiplatform.** One language and a shared interface, but the core could not be reused from Python, a Rust worker or a Rune desktop app.
- **Flutter, React Native, Tauri.** Each adds a third language or a web view, and none removes the need for native code for background work and media controls.

## Consequences

- The screen layer talks to the core through generated bindings; that boundary must be proven early (spike S4).
- Platform services (playback service, notifications, pickers) are written natively on Android.
- Rune remains an option for a desktop window, and for mobile if it ships.
