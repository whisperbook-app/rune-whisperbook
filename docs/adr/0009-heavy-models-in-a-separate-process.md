---
status: accepted
date: 2026-11-14
---

# Heavy models run in a separate process on the phone from the start

On Android, a model that exhausts memory inside the app's process is killed together with playback. The speech and attribution models therefore run in a worker process of their own, which speaks the same message format as a remote offload worker. The app's process keeps the planner, the runner, the store and playback.

## Considered options

- **Models inside the app's process at first, separated later.** Quicker to a first working version, but a model crash stops the audio, and the offload path would stay untested until late.

## Consequences

- Message passing and audio transfer between processes have to be built before the first working version.
- A local worker and a remote worker differ only in location, so everyday use exercises the offload path.
- Memory use is slightly higher.
