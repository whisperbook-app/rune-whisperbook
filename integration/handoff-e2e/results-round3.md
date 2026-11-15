# handoff-e2e, round 3 (run of 2026-11-15)

Heads: document 87fe59b, cast 582a644, voice 5ae2cd0, conductor dc3d404, contract `contracts-round-2` 40eee30.
`git status --short` is empty in all five worktrees afterwards (only `target/` build output; the release builds of cast, voice
and conductor were added for the book runs).

## Part 1: regression (`run_e2e.py`, five scenarios, about 15 s)

No blocker, no schema violation (every request, event, artefact, command, receipt, observation, work view and describe validated).
Four notes, unchanged from round 2: `adopt_take` refuses diagnostic takes (by design), a revised source cannot become a revision
of the open book, Piper `voice.suggest` and Script acceptance need the absent model bytes (two host workarounds, as before).

One harness change was needed, and it is host-side: the conductor now plans one `cast.reconcile` per chapter prefix and each
chapter's attribution names its own `cast_candidates`, so a `voice_assignment` built from chapter 1's candidates is refused for
chapter 2 (`conductor.plan` -> `invalid_input: dependency_mismatch: cast proposal differs`). `run_e2e.py` now calls `voice.suggest`
and `conductor.plan` once per chapter. Resulting slice scenario: 2+2+2+2 requests dispatched as planned, 12 + 14 utterances, 24/24
prepare/synthesize/timing, adopted 0 (diagnostic, by design). Step e1 now reuses all four chapter-1 results (segment, mentions,
reconcile, attribute) of the first book in the second book; only chapter 2's four run (round 2: chapter 1's reconcile and
attribute reran). A speaker correction plans one `cast.attribute` (chapter 2) with speaker-only constraints. Machine-readable:
`results/results-regression-r3.json`.

## Part 2: two novels

See `README_books.md` for what is real and what is stood in, and the report in the hand-off message; machine-readable results in
`results/books-<book>-<run>.json`, tables via `report_books.py`.

### Part 2 at a glance (details in the hand-off report; raw numbers in `results/books-*.json`)

| session | lines heard | cast requests | accepted at end | questions shown | heard-line changes without a command | refusals / crashes |
|---|---|---|---|---|---|---|
| en main | 1269 | 48 | 18 | 5 distinct (cap of 5 visible), all `same_label` "Mr"/"Mrs" | 0 | 0 |
| en progressive (each Script accepted just before its chapter) | 1269 | 48 | 18 | same 5 | 0 | 0 |
| en accept-all | 1269 | 48 | 13 | 5 merged | 0 (9 lines changed by merge) | 0 |
| fr main (text as downloaded) | 2552 | 48 | 3 | 0 | 0 | 0 |
| frd main (paragraph-initial `--` rewritten to `—`) | 2790 | 48 | 15 | 5 distinct, all `same_label` "M" | 0 | 0 |
| frd accept-all | 2790 | 48 | 12 | 4 merged (one "M" identity ends with Morrel, Villefort, Blacas and Noirtier) | 0 (17 lines changed by merge) | 0 |

Timing and storage, measured with 3 to 5 sessions running at once on 10 cores (a quiet English rerun was 8 to 25 % faster, same
shape): `conductor.plan` accept (`accept_artifacts` of a Script, recomputes identity) grows 0.05 -> 0.68 s (en, 13x), 0.18 -> 2.2 s
(fr), 0.30 -> 3.6 s (frd) from chapter 1 to 12; accepting one `render_request` costs about 0.28 ms per utterance in the book
(0.35 s en, 1.3 s fr when five sessions ran) whatever the chapter; the first heard line of a new character costs 0.7 s (en) to
3.9 s (frd) (`record_playback`); cast requests stay below 0.15 s (reconcile 0.02 -> 0.04/0.09 s, linear in the prefix). The
conductor database after the run: 320 MB (en), 1.2 GB (fr), 1.4 GB (frd), of which about 99 % are the `receipts` and `book_events`
tables (about 80 KB per command in en, 155 to 170 KB in fr/frd; the live state row is 3.5 MB en, 6.9 MB fr, 7.8 MB frd).
