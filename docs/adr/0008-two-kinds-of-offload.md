---
status: accepted
date: 2026-11-14
---

# Two kinds of offload, same-engine first; only the phone records results

Offloading is seamless only when the worker runs the same voice engine as the phone, because only then is audio from either side interchangeable. The design therefore names two kinds. Same-engine offload, a faster machine doing the phone's work, is built first and is invisible to the listener. Stronger-engine offload is defined now and built later: the book then depends on the worker, the app renders far ahead while connected, and it says plainly how much is prepared.

Only the phone records which result belongs to a key, and a worker is sent only the inputs of the request it is asked to run.

## Considered options

- **Same engine only.** One simple behaviour and a book can always continue offline, but it rules out voices better than the phone can produce.
- **Stronger engine with fallback to the phone's voice.** Playback never stops, but voices the listener has already heard would change.
- **Workers as a shared cache that also record results.** Would let several devices reuse work, but two machines could then disagree about a key, and syncing stores would expose books the listener never opted in.

## Consequences

- With a stronger engine, playback can stop when the worker is out of reach and prepared audio runs out. The interface must make that visible before it happens.
- A worker cannot serve as a shared cache between devices.
