# handoff-e2e (round 2, re-run in round 3)

Round 3 (cast `582a644`, conductor `dc3d404`): the scenarios below still pass (`results-round3.md`); `voice.suggest` and `conductor.plan` now run once per chapter because every chapter's attribution names its own prefix `cast_candidates`. Character identity on two real novels: `README_books.md`, `run_books.py`.

End-to-end integration check of the five `handoff/*` worktrees (document, cast, voice, conductor, plus the contract
repository as a read-only schema source). It is a test harness: it never edits a processor, never commits, never
touches the network and never writes under `whisperbook-*`.

## Run

`<workspace>` is the folder holding the sibling checkouts: this repository's parent by default, or `WB_WORKSPACE`.

Build the four binaries first (debug, offline, own cargo home each):

```sh
W=<workspace>/wb-worktrees
for n in document-block-language:document cast-chapter-slices:cast voice-utterance-language:voice conductor-slices-language:conductor; do
  (cd $W/${n%%:*} && CARGO_HOME=$W/.cargo-homes/${n##*:} cargo build --offline)
done
```

Then (about 15 s, nothing else needed):

```sh
cd <workspace>/rune-whisperbook/integration/handoff-e2e
PYTHONDONTWRITEBYTECODE=1 <workspace>/whisperbook-contracts/.venv/bin/python run_e2e.py
# options: --only slice,whole-v1,whole-v2,piper-read-as,piper-blocked   --work DIR (keep the stores and per-call transcript)   --d-sample N   --out DIR
```

Outputs: `results/results.json` (machine-readable: per-scenario counts, findings, workarounds, worktree HEAD and
`git status --short` of all five worktrees) and a per-call transcript of every request/response under
`<work>/transcript/` (default work dir is a fresh temp dir; its path is printed). `results.md` is the written analysis
of the run recorded in it.

## Files

- `book_en.txt` English book with French passages (piper-blocked).
- `book_fr.txt` French two-chapter text: an English paragraph, two English quotes in French paragraphs (one `« »`, one `“ ”`),
  a three-word English quote (`« Good morning, madam »`), named dialogue in both chapters.
- `wbhost.py` the host: per-processor object stores, transitive grant closure, copying artefacts between stores,
  schema validation (contract `schemas/`, JSON Schema 2020-12 with `referencing`), RFC 8785 and SHA-256 verification of every
  output, event-sequence checks, conductor command/observe/work wrappers.
- `run_e2e.py` the scenarios and steps.

## What is validated on every call

Each Invocation against `invocation.schema.json` and the derivation projection against `derivation-identity.schema.json`;
every stdout line against `event.schema.json` plus sequence, single-terminal and id-echo checks; every JSON artefact
(outputs and host-authored ones) against `schemas/artifacts/*`; output bytes against ref (hash, length, canonical JCS);
every conductor command, receipt, observation (snapshot + events) and work view against the conductor schemas; every
`describe` against `capabilities.schema.json`. The conductor's derivation keys are recomputed (`SHA-256(JCS(projection))`)
and so are the voice synthesis keys (`synthesis-identity`), and the chapter slices (independent projection).

## Scenarios (round 2, validated against /wb-worktrees/contracts-round-2)

| name | what | purpose |
|---|---|---|
| `slice` | tagged FR book, reading v2, Cast slice mode, Script v2, diagnostic voice | steps a-e, negatives, read_as through a French-only diagnostic entry |
| `whole-v1` | reading v1, Cast without the slice feature | the old path |
| `whole-v2` | reading v2, Cast without slices | must give `analysis_mode: unavailable` and plan nothing |
| `piper-read-as` | tagged FR book, voice pinned to the French-only Piper entry | `read_as` policy; stops where model bytes are needed |
| `piper-blocked` | English book with French passages, same Piper entry | voice work withheld, `missing_languages` names `en` |

Every Cast request is dispatched exactly as the conductor planned it (`request`, grants untouched). Voice and conductor.plan grants are the
dereferenced sets of payloads.md, computed by the host because voice work items carry no grants.

## Host decisions and remaining workarounds

- Only the two Piper ones, both because no model files are installed: a host-authored `voice_assignment`, and a second attempt with a library listing `model_assets:[]`.
- A revised source is not a revision of an open book, so step e1 opens a second book over the edited source and reuses cached Cast results with identical derivation keys.
- Each processor has a private store; the host copies exactly each request's grants in and the outputs back (the host store is the conductor's store).
- The `profile` given to `open_book`/`set_cast_processor` is the capability entry minus `languages`/`features`.

## Not covered

Neural voices/Cast profiles, `voice.export`, `cast.describe`, `document.reconcile`, EPUB/PDF, the C/JNI adapters,
conductor restarts, concurrency, playback/heard-range commands, `set_chapter_selection`, `undo_correction`, Android.
Audio is the diagnostic tone only; nothing here says anything about speech quality. Language detection quality is
judged on one synthetic text.
