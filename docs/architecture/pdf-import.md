# Bounded PDF import

Document 1.1 removes the former 2,000-page rejection. It parses a PDF once and visits its declared pages explicitly. Extraction batches contain at most 32 pages or 1 MiB of extracted text, with bounded writes and cooperative cancellation checks. A failed page fails the extraction instead of silently publishing a prefix.

The batches are internal work units. They produce the existing immutable source, raw-book and reading-book artifacts, with one source coordinate system. Prepare still sees the whole extracted reading: cross-page joins, repeated furniture detection, source maps and reversible transformations retain their whole-book context. Blank pages count toward traversal progress; completing traversal does not establish extraction quality. PDF coverage remains explicitly partial.

## Progress and cancellation

The original Document C call/free pair remains available. An additive `wb_document_call_with_events` entry point accepts synchronous progress and cancellation callbacks. Progress uses the existing event schema, shares the final stream's contiguous sequence, and is replayed byte-for-byte in the returned event stream. Callback buffers are borrowed only for the duration of a callback; no exception crosses the C boundary.

Android scopes status updates and final activation to one import attempt. Cancelling retains the staged source for an explicit local retry and preserves existing books, takes and playback position. Late callbacks cannot reopen a terminal attempt. Native cancellation polling is throttled before crossing JNI; a separate worker-process stop remains the fallback for non-interruptible third-party parsing.

## Cast verification

Each Cast operation uses a private input session. It verifies the declared artifact closure once and reuses validated readings, segmentation, mentions and indexes within that operation. Cache keys retain complete artifact references; grants and cancellation are checked on reuse. Neither book authority nor accepted identities live in this cache.

The serialized JSON cache has a 32 MiB budget and the typed cache a shared 128 MiB budget. Entries can be evicted or processed without caching; those budgets introduce no new aggregate input-validity limit. They are cache accounting limits, not a process RSS guarantee: active inputs, parsing and output preparation also consume memory. Invocation-local weak references let a still-active validated input survive eviction without adding another strong owner. Evidence and block indexes avoid repeated linear searches; dialogue runs share their unchanged boundary analysis. Cast 1.0.2 preserves its 1.0.0 execution profiles, output ordering and artifact identities.

## Android reading views

The canonical reading and source maps remain in artifact storage. Android keeps an explicitly private reading view for display, avoiding eager materialization of source maps and transformation history. Source-anchored corrections retrieve the relevant mapping rows from the snapshot's exact reading reference and then the required raw blocks. These private views never replace portable artifact bytes or become processor inputs.

Dependency closure discovery also streams artifact references instead of constructing document trees. It preserves explicit-root traversal and verifies referenced bytes before discovering their dependencies, so planning synthesis does not recreate the import's large JSON allocation.

Full Conductor observations remain available for legacy whole-Script books. The reader uses a separate observation-view path with the same supported-version checks. Reading-cache lookup must be independent of JSON property order, and a book without an accepted reading must remain a valid intermediate state.

Snapshot construction and the native response envelope transfer owned JSON subtrees instead of repeatedly serializing them into new trees. The full response and snapshot/event consistency remain unchanged. Android serializes its in-process Conductor native calls and uses streamed library summaries, keeping simultaneous query allocation and inactive-book reading trees out of the reader's working set.

The Android call guard covers response decoding as well as the native call. One weakly held base reading view can be reused across hosts after full-reference, byte-integrity and envelope checks. It does not cache accepted characters, corrections, snapshots, cursors or book authority. Metadata reads check that their final reference still matches the reference used to load the view.

## Speech setup

Speech preparation plans one eligible selected chapter before generating its audio. Requested chapters take precedence; otherwise work follows the listening position and reading order. Attributed chapters awaiting a script and chapters awaiting Cast work share that ordering. Existing accepted audio remains usable while later chapters are prepared.

Each chapter's script still references the same global cast proposal and accepted voice assignment. Continuation stays bound to the book that requested it, respects later chapter-selection changes, and must not report the whole selection ready while script or audio work remains. Initial playback can use the earliest selected chapter's contiguous ready prefix without waiting for future chapter scripts; it cannot silently start beyond an earlier unprepared selected chapter.

Conductor 1.0.3 verifies evidence through a bounded, command-local input and index cache. Every supporting anchor is retained and validated; repeated evidence does not repeatedly load the same reading, raw book and source text. Full artifact references key the cache. Eviction and oversize bypass preserve validity, and a subsequent command starts with a fresh cache. This is separate from accepted book state and from Android's private display cache.

## Large chapters: candidate window interface

The measured 2,390-page source has a first chapter containing 75,117 utterances. Planning one whole chapter still produces an oversized Script and reader response, so chapter-level laziness alone is insufficient. The next integration uses the opt-in `conductor.script_windows.v1` interface in the unreleased Contracts 1.2 proposal. Runtime and phone acceptance for this addition remain pending.

`conductor.plan_window` emits an ordinary Script v1 with at most 64 consecutive utterances and 128 KiB of canonical UTF-8 metadata, plus a `script_fragment` manifest. The manifest binds the exact four planning inputs, original chapter, canonical ordinal interval and total. Window rows retain whole-plan IDs, text, voices and source ranges; a window never becomes a fabricated chapter. Voice consumes the inner frozen Script through its existing interface.

The Conductor adopts manifests rather than replacing a chapter with each partial Script. Disjoint windows may arrive out of order. Contiguous coverage, available audio and heard ranges remain separate facts: a final tail does not fill earlier gaps, and automatic playback waits at an uncovered interval. Existing takes and corrections survive when their scoped inputs still match. A chapter already in window mode rejects whole-Script replacement; an unmarked Script v1 presented before that mode remains subject to the legacy interface's existing guarantees. Clients must submit window output through manifest adoption.

Bounded head, page and command-acknowledgement calls cap both item count and the entire canonical success response. Large command receipts remain durable artifacts instead of being echoed into Java. Revision-bound page cursors report an explicit reset when accepted state changes. The Android client must retain only a bounded working set rather than concatenating all pages into a full snapshot. These limits bound transport and Java delivery; native reading and accepted-state memory still require measurement.

The head separates a covered `playback_locator` from the nullable `planning_locator` for an exact pending gap or a selected chapter awaiting its opening. The latter survives restart and gives no coverage or heard credit. It lets the client prepare the listening position before backfilling earlier material.

Conductor 1.1.1 advertises `grants.dereferenced.v1` on the window operation and its profiles. This is a capability-only flag, never a required request feature. Window planning verifies its four direct JSON inputs once, including complete references, grants, bytes, canonical form and envelopes; it does not fetch their unused transitive graph. Legacy whole planning retains its existing validation. Android negotiates this per operation and profile, with a full-closure fallback for processors such as the pinned Voice release. Multi-root closure discovery shares one invocation-local visited set.

Character evidence stays complete in the immutable Cast snapshot and Conductor state. The ordinary reader does not request an indivisible native character row merely to display a label. Voice controls stream explicitly private character summaries from that exact verified Cast artifact, with bounded rows and retained strings; anchors remain available through their original artifact. Empty aliases also consume presentation budget.

Conductor 1.1.2 shares artifact verification across the roots of one acceptance command. Shared dependencies are checked once within that command; a bounded cache can retain future supplied-root documents and safely re-read them after eviction. This does not cache mutable book authority or relax grants, integrity, canonical form, headers or rollback. Android registers the three new planning inputs once, preserving the already accepted reading and requiring a fresh native basis proof before skipping later registration.

Conductor 1.1.3 adds a negotiated, exact utterance anchor to bounded pages. Its resolved cursor reports the position among current covered rows, separately from the source ordinal. Playback can locate an ended passage after the listening head moves, then traverse forward without collecting the book's pages. Revision changes and missing anchors remain explicit resets. Automatic queues must preserve chapter selection, excluded-passage continuity and missing-coverage barriers.

## Memory and validation ownership

Before the first Script, Android's screen explicitly requests bounded private head/page projections even while the native head correctly reports whole mode. It replaces one reading page at a time and streams character summaries when requested. The first fragment changes the observed mode through a fresh head. Legacy preparation workers keep their existing full snapshot format. UI commands use bounded acknowledgements; legacy UI observations start after the already observed event cursor instead of downloading unused history.

Core 1.1.5 keeps a private, bounded cache of context-free JSON decode proofs. Every access still performs the existing fresh full-reference grant, file, length and digest checks. Decoded trees fit a 128 MiB owned-memory accounting budget; oversized trees retain only bounded proof metadata and are parsed afresh. Identical verified bytes can reuse their previous canonical-form proof. Returned mutable values are isolated, and command semantics and dependency traversal are validated against current state.

Voice-binding metadata is reused only within its command. Take and timing validation share one command-local graph proof at their original validation points. With no text edits, script refresh avoids cloning and walking a second Reading while preserving malformed-state checks.

The dense PDF reading contains 80,366 mapping rows. Its 25.4 MB JSON expands substantially when represented as generic objects, so serialized-byte cache budgets are not process-memory guarantees. The candidate 1.1.6 ownership refinement borrows the already loaded Reading for anchor validation only after fresh full-reference, grant, digest, header and canonical-byte equality checks at the original lazy access point. A mismatched seed follows normal decoding. It retains no mutable book authority and does not change public artifacts, profiles or receipts. Device memory and startup acceptance remain separate gates.

## Classifier scope

The pinned experimental Qwen classifier in Cast 1.0.2 supports at most 1,024 dialogue spans and 32 chapter-scoped candidates. It rejects larger scopes before inference; batching eligible entities does not remove those limits. The measured large PDF exceeds both limits, so its import and first-speech acceptance use fast character attribution with the pinned neural TTS profile. Separate small English/French scenes exercise neural attribution. These are distinct acceptance boundaries.

The app keeps the chosen classifier profile and reports an actionable model-limit error. It does not silently switch profiles. For this large PDF, the user must select fast character analysis for a new import; a previously pinned book retains its profile. Scaling neural analysis requires a separately negotiated bounded-analysis lifecycle, not a higher page limit or a longer test timeout.

## Remaining bounds

Document still produces whole v1 source, raw-book and reading-book artifacts. The source/text/artifact byte budgets and 100,000 raw-block limit remain; bounded extraction does not imply unlimited book size. Reading begins after Document preparation and required Cast work complete. Progressive sharded reading manifests and audio before Document preparation finishes require a separate interface and lifecycle design.

The processor repositories remain independent. The integration workspace tests their published C ABI and contract artifacts; Android owns its display views and composition adapter.
