---
status: accepted
date: 2026-11-14
---

# Character identity is an anchored register, filled only when a character is heard

Amended by [ADR 0007](0007-independent-repositories-and-contracts.md): accepted identities live in the conductor and may be accepted explicitly before listening. Workers propose against frozen accepted snapshots. The historical heard-only policy below is not a restriction on the current interface; source evidence and persistent accepted identity remain required.

Character ids that depend on the order chapters are processed break corrections and heard voices on any rebuild. The cast is therefore fully derived and recomputed from whichever chapters are available, and a separate permanent register on the phone holds only characters the listener has heard or acted on. A register entry is recognised by the lines it is pinned to in the source, not by its name. Arabic is out of scope for the tests for now.

## Considered options

- **Analyse the whole book first.** Makes order irrelevant, but blocks listening on large or scanned books, treats finding names as finding people, and gives away the plot through what it shows and asks.
- **Ids computed from names.** Nothing to store, but an id changes whenever the main name changes, and people who share a name collide.
- **A register filled eagerly and matched by name.** Stable ids, but they can come to mean someone else when a group is split, and noise from provisional text becomes permanent.

## Consequences

- One person may speak in two voices until the listener, or strong evidence, merges them; a wrong merge is treated as the costly mistake.
- No question about who is who is asked before listening, and nothing beyond the listening position is shown or used to merge.
- Attribution results point at derived groups, so the register stays outside every stage.
- The matching step is unproven and is tested on two hard books (English and French) in the attribution spike.
