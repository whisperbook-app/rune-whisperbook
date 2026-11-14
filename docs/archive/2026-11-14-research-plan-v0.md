# Offline audiobook generator: approaches and architecture plan

Date: 2026-11-14 · Status: proposal for review, nothing implemented · Scope: fresh project

This plan starts from zero. The earlier Android app is used only as the source of the six lessons listed in section 1; none of its stack, pipeline or screens is assumed.

**How to read the evidence tags**

| Tag | Meaning |
| --- | --- |
| **[R]** | Reported by the research pass with a source (section 10). Two pivotal items were re-checked by hand: Rune's platforms and Pocket TTS's README. The rest is one pass, not cross-checked. |
| **[P]** | My proposal. Not a fact and not yet agreed. |
| **[U]** | Unknown. No reliable number found; a spike in section 7 is meant to answer it. |
| **[D]** | Decided by you on 2026-11-14. |

**Decisions taken so far [D]**

1. **Core language: Rust.** Reason given: growing traction, and language models now handle it well.
2. **Licence bar: permissive is enough, strict MIT is not required.** The project is not commercial for now. If it gains traction, the choice then is to switch models or pay for a licence, so every model's terms are recorded and each restricted model has a named permissive fallback.
3. **Word timing is not a hard constraint.** Broader highlighting (sentence or phrase) is acceptable; word-level is a bonus where it comes cheaply.
4. **Mobile first.** The Android phone app is the product. Desktop and web are a bonus, never the reason for a decision.
5. **The five experience rules (2.1) are agreed**, with one amendment: extra screens or steps are fine when they give a better experience, such as clearing ambiguities before generation starts.
6. **Few options, one interaction.** Do not overload the listener. Acting on text works by selecting it, then choosing from a menu.
7. **Use the Android platform** where it already solves the problem (progress notifications and the like).
8. **Contracts first.** Each stage of the pipeline gets a defined interface, input and output, so it can be offloaded, scaled out, replaced, split or merged. See [pipeline-contracts.md](../architecture/pipeline-contracts.md).
9. **This project is also a vehicle for working at staff-engineer level.** Section 9 says what that changes in how it is run.
10. **Corrections are anchored to the source by position and quoted text** (contract amendment 1, decision record 0005).
11. **Character identity is an anchored register, filled only when a character is heard** (contract amendment 2, decision record 0006). Arabic is left out of the tests for now.
12. **A result's key is built from exactly what its stage is handed**, plus an output-generation number in place of the exact model version (contract amendment 3).
13. **A correction changes only what was corrected.** A one-tap offer covers the rest of an exchange; no model is re-run (contract amendment 4).
14. **The conductor is a pure planner and a runner** (contract amendment 5, decision record 0007).
15. **Every take gets a light check before it is stored**, and "say it again" lets the listener replace one (contract amendment 6).
16. **Two kinds of offload: same engine first, stronger engine later**; only the phone records results, and only one request's inputs are ever sent (contract amendment 7, decision record 0008).

Companion documents: [pipeline contracts](../architecture/pipeline-contracts.md) · [decision records](../adr/) · [glossary](../../GLOSSARY.md)

---

## 1. Intent

Turn a PDF, an EPUB or a link into a multi-voice audiobook on the phone, offline, in a way that feels like opening a book and pressing play.

**The lessons this plan is built on (from the brief)**

1. Easy to use and easy to customise: default voice, remapping a passage to another character.
2. Highlight the word being read.
3. Survive real parsing errors: split words, paragraphs that continue across a page.
4. Feel fast even when generation is slow: streaming, chunking, batching, play as soon as something is ready, run in the background.
5. Changing a character's voice re-renders everything affected, in a sensible order: what comes next first, what was already heard last.
6. Plug and play: swap a model or parser easily, and offload generation when the phone is too weak.

**Goals [P]**

- Audio can start within seconds of import for an EPUB. No step is mandatory before listening; an optional step is offered when it prevents a bad listen.
- Mobile first: every decision is judged on the Android phone. Desktop and web are welcome side effects of the portable core.
- Every automatic decision (what is skipped, who speaks, which voice) is visible and reversible in one or two taps, at any time.
- Offline by default. The network is used only on an explicit listener action (fetching a link, downloading a model pack, pairing an offload worker).
- Each module can be replaced without touching the others.

**Non-goals for now [P]**

- DRM-protected books, accounts, a store, cloud sync.
- Arabic and scanned-page OCR in the first phases (both have a slot in the architecture and a later phase).
- Cloning a voice from audio the listener supplies (consent questions; see open decisions).

**Anti-goals: these would make it a failure even if it works [P]**

- Steps that are mandatory, long, or ask about things that do not change what is heard. (A short, skippable step that settles a real ambiguity is welcome **[D]**.)
- A screen full of options. Each screen has one main action.
- Settings that lock once audio exists.
- Cleaning that deletes text so a wrong guess cannot be undone.
- A model swap that requires changing the interface code.

---

## 2. The experience

### 2.1 Five rules [D]

1. **Import, then listen.** The book opens at the first real chapter; play gives audio in seconds. An optional quick check (2.5) may come first.
2. **Label, never delete.** Parsing gives every block a role and a spoken/skipped default. Skipped blocks stay in the book as thin markers.
3. **Always editable.** Nothing locks after generation.
4. **Changes roll forward first.** Re-render what is about to be heard, then the rest, then what was already heard.
5. **Quality improves ahead of the listener.** A fast pass makes the opening playable; slower analysis runs ahead of the playhead and in the background.

### 2.2 The reader is the app

```text
┌──────────────────────────────┐
│ ‹ Library     Ch. 3   Cast   │
│                              │
│ Narrator                     │
│ The door opened.             │
│▐She stepped into the room.  ▌│  ← sentence being read
│                              │
│ Elsa                         │
│ "You are late," she said.    │
│                              │
│ ⋯ footnote skipped           │
│                              │
│ ▶  ━━━━●────   12 min ready  │
└──────────────────────────────┘
```

**Highlight [D]:** the sentence is the unit. A moving word emphasis inside it is an extra, shown only when an engine supplies or allows it.

**One way to act on text [D for the direction, P for the details]: select, then choose.**

```text
      ┌─────────────────────────────────────────┐
      │ Play from here │ Speaker │ Skip │  ⋮    │
      └─────────────────────────────────────────┘
 Elsa
▐"You are late," she said.▌   ← long-press selects the sentence;
                                 drag the handles to take more
```

- Long-press selects one sentence; the handles extend the selection to several sentences or blocks.
- The menu is Android's own text-selection toolbar, so it behaves the way listeners already know.
- At most three actions plus an overflow. Which three depends on what is selected.
- Long-press is invisible, so each important action also has a visible way in: tapping a speaker name opens the same menu for that passage.
- Every action is undone from a short "Undo" bar. No confirmation dialogs, except for deleting a book.
- Bulk changes are offered after the fact, in the undo bar ("Skipped. Skip all 212 like this?"), not as extra menu items.

| Selection | Menu, in order | Overflow |
| --- | --- | --- |
| Narration or speech | Play from here · Speaker · Skip | Say it again · Fix pronunciation · Join with previous · Copy |
| A skipped block | Read this · Always read these | Copy |
| Several sentences | Speaker (for all) · Skip · Play from here | Copy |

"Speaker" opens one sheet with the likeliest speakers first:

```text
┌─── Who says this? ───┐   ┌──────────── Cast ────────────┐
│ "You are late."      │   │ Narrator        Warm, calm ▸ │
│ ● Elsa      likely   │   │ Elsa      412 lines  Lyra  ▸ │
│ ○ Tom                │   │ Tom       280 lines  Hugo  ▸ │
│ ○ Narrator           │   │ The old man  9 lines   ?   ▸ │
│ ○ Someone else…      │   │ To check (2)                 │
└──────────────────────┘   └──────────────────────────────┘
```

**Three places, nothing else [P]**

| Place | Holds |
| --- | --- |
| Reader | The text, the player, and every action on a passage |
| Cast | People, their voices, merge or split, things to check |
| Contents | Chapters to include, how ready each one is |

Settings hold only defaults for new books. A single tap on the page shows or hides the player controls, as reading apps do.

Guidelines applied from the UX rule set: reveal options progressively, one primary action per screen, prefer system controls, never rely on a gesture alone, always offer undo, touch targets of at least 48 dp, never signal by colour alone (speaker names are text, not just a tint).

### 2.3 What is free to change and what costs a re-render [P]

The previous lock-in came from baking too much into the audio. Here only the voice itself is baked.

| Change | Cost |
| --- | --- |
| Playback speed, pause length between sentences and paragraphs, per-character volume, highlight style | None. Applied by the player at playback time |
| Include or skip a block or chapter | Only the newly included text is generated |
| Reassign one passage | That passage only |
| Change a character's voice | That character's lines |
| Change the narrator's voice | All narration (the largest case) |
| Fix how a word is pronounced | Sentences containing the word |
| Switch engine or quality tier | Everything, in the same forward-first order |

### 2.4 When it is slow [P]

- The player always shows how much is ready ahead; the contents sheet shows a readiness ring per chapter.
- If generation is slower than listening, the app says so once and offers: prepare ahead while charging, a lighter voice engine, or offload.
- Whole-book preparation and heavy analysis default to "while charging".

### 2.5 Quick check before listening

An extra step is welcome when it prevents a bad listen **[D]**. The design question is how to ask without bringing back the old wall of setup screens.

| Approach | For | Against |
| --- | --- | --- |
| Mandatory review before any audio | Fewest wrong voices at the start | Slow, and it asks about things most listeners do not care about |
| No step at all, fix while listening | Fastest start | A wrong main voice or a wrong starting point is heard before it can be fixed, then costs a re-render |
| **Optional check with a question budget** | Fast start stays available; the few costly ambiguities are settled first | Needs a ranking of what is worth asking |

**Pick [P]: one optional screen, at most three questions, ranked by impact** (lines affected × how unsure the analysis is).

```text
┌──────────────────────────────┐
│ The Long Road                │
│ 24 chapters                  │
│                              │
│ ┌──────────────────────────┐ │
│ │   ▶  Start listening     │ │  ← always available, uses best guesses
│ └──────────────────────────┘ │
│                              │
│ Quick check · 3 questions    │  ← optional
│                              │
│ Start at "Chapter 1"?        │
│   [ Yes ]  [ Choose… ]       │
│ Book language                │
│   [ English ]  [ Other… ]    │
│ Narrator voice               │
│   Warm, calm  ▸   ▶ sample   │
└──────────────────────────────┘
```

- Every question has a preselected best guess and takes one tap.
- "Start listening" never waits for answers. Skipping costs nothing beyond a possible later fix.
- Ambiguities found later go to "To check" in the Cast sheet. They never interrupt playback.
- What qualifies as a question **[D]**: only what someone who has not read the book can answer. That means where the book starts, the narrator's voice, and the book's language when detection is unsure.
- Questions about who is who ("are Lizzy and Elizabeth the same person?") are never asked before listening. A first-time listener cannot answer them, and asking can give away the plot. They appear under "To check" once both names have been heard.
- **Spoiler rule [D]:** nothing learned from beyond the listening position is shown, asked, or used to merge characters.

### 2.6 Use what Android already gives

Mobile comes first **[D]**. The phone app should feel native, and the platform already solves several of this plan's problems. Items below are from memory of the platform and need checking against current documentation when built.

| Need | Android feature | Why it matters here |
| --- | --- | --- |
| Getting a book in | "Open with" and "Share" into the app for EPUB, PDF and links | Import without a file picker |
| Showing preparation | Ongoing notification with a progress bar; on Android 16, the progress-style live notification with one segment per chapter | Progress is visible outside the app, with pause and cancel |
| Playback everywhere | Media session: lock screen, headset buttons, Bluetooth, car, watch, output switcher, resume after reboot | No custom player surface to build for each |
| Acting on text | System text-selection toolbar | The selection menu in 2.2 comes for free and is familiar |
| Preparing ahead | Scheduled work with conditions: charging, battery not low, storage not low | "Prepare the whole book overnight" without custom logic |
| Staying cool | Thermal status and battery-saver signals | The scheduler slows or pauses before the phone throttles |
| Coming back | Home-screen widget and app shortcut to continue the current book | One tap from the home screen to audio |
| Accessibility | Screen reader, font scaling, predictive back, edge-to-edge | Expected behaviour, not optional polish |

---

## 3. Architecture at a glance

The core is an incremental, content-addressed pipeline: a small build system for audio. Each finished piece is stored under a key derived from its inputs, so "is this still valid?" is a key lookup and every finished piece is its own checkpoint.

```text
 Source file ─► Book document ─► Overlays ─────► Script ─► Audio store
 (private copy)  (blocks with     (roles, speakers,  (utterances     (audio + word
                 stable ids)      cast, voices,      with keys)      timings by key)
                                  pronunciations)
                       ▲               ▲                 │               ▲
                       │               │                 ▼               │
                    Parsers      Analysers and      Scheduler ──► Voice engines
                                 the listener       (priorities)   (local or remote)
                                                         ▲
                                                      Player ◄── playhead position
```

**Five ideas hold it together [P]**

1. **Stable addresses.** Every block has an id tied to its place in the source (EPUB location, or PDF page and box) plus a text fingerprint. Edits and audio survive a re-parse.
2. **Overlays with provenance.** Roles, speakers, character sheets and voices are stored beside the text, never inside it. Each entry records who decided it (rule, classifier, language model, remote, listener) and how confident it is. The listener always wins.
3. **Derived script.** An utterance is one sentence-sized piece with a key = hash(spoken text, voice, engine and its output generation, synthesis options). Nothing else identifies audio.
4. **One scheduler.** Analysis and synthesis are jobs in one queue ordered by distance from the playhead.
5. **Engines behind ports.** Parser, cleaner, attributor, voice engine and aligner are interchangeable implementations, each with a capability manifest; "remote" is just another implementation.

The interface, input and output of every block are specified in [pipeline-contracts.md](../architecture/pipeline-contracts.md). That document is the source of truth for the pipeline; this section is the summary.

### 3.1 Quality targets and how each is tested [P]

An architecture is judged by the qualities it protects. Each one below gets an automated check, so a later change that erodes it fails a test instead of being noticed by a listener. Numbers marked "set after" are deliberately not invented here.

| Quality | Target | Check |
| --- | --- | --- |
| Fast start | Time from import to first audio on the reference phone; number set after spike S1 | Timed end-to-end run on a fixed EPUB |
| No stalls | Playback underruns per hour of listening; number set after S1 | Soak test with generation throttled |
| Forward-first edits | After a voice change, that character's next line plays in the new voice | Scripted edit during playback |
| Replaceable stages | A new implementation touches only its own package and one registry entry | Shared contract test suite passes; diff check |
| Offload parity | The same request run locally and remotely yields interchangeable results | Same key, both accepted by the store |
| Nothing lost | Killing the process at any moment loses no finished work and needs no listener action to resume | Kill-and-resume test |
| Parsing fidelity | Word-level difference against the reference corpus; number set after S5 | Corpus run in the bench |
| Attribution accuracy | Share of correct speakers on the English and French gold sets; number set after S3 | Gold-set run in the bench |
| Offline by default | Zero network calls without an explicit listener action | Test run with networking denied |
| Energy | Energy per hour of audio generated; number set after S1 | Device measurement in the bench |

---

## 4. Module decisions

Each module lists the approaches considered, what each trades off, and the pick.

### 4.1 App shell and core language

Rune today is an MIT-licensed, GPU-rendered Rust UI framework for macOS, Windows, Linux and the web. It is pre-release (created 2026-10-22, no tagged release, "pin a rev of dev"), and has no Android or iOS target; mobile is at the end of its roadmap **[R, re-checked]**. It cannot host the phone app now.

| Approach | For | Against |
| --- | --- | --- |
| A. Rune everywhere | The framework you named; one Rust codebase | No mobile target today [R]; nothing for background services, media controls, storage |
| B. Kotlin Multiplatform + Compose Multiplatform | One language you write fluently; shared UI; iOS support stable since 2025 [R] | iOS glue for models and audio is hand-written; the pipeline cannot be reused from Python or by a Rune desktop app |
| **C. Rust core + thin native screens** | One pipeline for phone, desktop worker, server and Python evaluation; every candidate runtime has a C or Rust interface, so each engine is integrated once; Rune (Rust) can be adopted where it exists: desktop now, mobile when it ships | Two toolchains; the binding layer (UniFFI) and the Rust ONNX crate are pre-1.0 [R]; your Rust is AI-assisted |
| D. Flutter | Official sherpa-onnx package [R]; one UI codebase | Audio stack rests on community plugins [R]; third language; no Rune or Python reuse |
| E. React Native | Mature; on-device model libraries exist [R] | Long jobs need native modules anyway; the maintained audio player library went commercial [R] |
| F. Tauri mobile | Rust core, web UI | Web view for a reader with word-level highlighting and media controls is the less-travelled path [R] |

**Decided [D]: C, a Rust core.** My proposal for the rest **[P]**: Android first with Jetpack Compose screens, and a strict "commands in, events out" boundary so the screen layer is replaceable. Lesson 6 asks for offload and module swapping, and a portable core makes the phone, the offload worker and the evaluation harness run the same code. Platform services (foreground service, lock-screen controls, file picker) are written per platform under every option, so they do not separate the candidates.

Spike S4 no longer chooses the language. It proves the boundary (bindings, streamed audio, background generation) before the app is built on it.

### 4.2 Inference runtime

| Runtime | Role considered | Verdict |
| --- | --- | --- |
| ONNX Runtime (+ sherpa-onnx wrapper) | Voice engines, classifiers, layout model | **Pick: the one mandatory runtime.** MIT / Apache-2.0, Android, iOS, desktop [R]. sherpa-onnx already wraps Pocket TTS, Kokoro, Kitten and others [R] |
| llama.cpp | Small generative language model | **Optional second runtime**, only inside an optional language-model pack. MIT [R] |
| ExecuTorch | Could cover both voice and language models | Alternative behind the same port; needs separate model exports [R]. Revisit if phone accelerators matter |
| LiteRT-LM | Gemma 4 on phones | Fast (Google reports 52–56 tokens/s on GPU) but its Swift side was "early preview" [R]. Alternative behind the port |
| System models (Android built-in, Apple) | Free language model | **Excluded for the pipeline.** Android refuses calls from the background, including from a foreground service; context is about 4,000 tokens [R] |

Acceleration: default to the CPU path (XNNPACK), Qualcomm acceleration opt-in, Core ML on iOS. Android's NNAPI is deprecated since Android 15 and is avoided [R].

### 4.3 Ingestion

| Input | Approaches | Pick [P] |
| --- | --- | --- |
| EPUB | Readium toolkits (BSD-3, native per platform) · own reader in the core (zip + XML + HTML) · web view with foliate-js · `epub-rs` (GPL-3.0, excluded) [R] | **Own minimal reader in the core.** We only extract; we do not render publisher layouts. Honour `epub:type`, the navigation document and landmarks; fall back to heuristics because the markup is often missing [R]. Readium stays the fallback |
| PDF | PDFium (glyph boxes, no layout analysis) · `pdf_oxide` (Rust, reading-order features, young, self-reported speed) · MuPDF (AGPL, excluded) · document vision models (server-class) [R] | **PDFium for glyph boxes plus our own layout rules**; `pdf_oxide` compared in spike S5. Optional layout pack: Docling's Heron detector (42M parameters, Apache-2.0, about 43 MB as ONNX [R]) for multi-column pages. Vision parsers only in the offload tier |
| Link | Readability · Defuddle · Trafilatura (best on its own benchmark, F1 0.926, Python) [R] | Download once on explicit action. A linked EPUB or PDF goes to its parser; a web page goes through a readability-class extractor in the core. Which Rust implementation: **[U]** |
| Scanned pages | OCR | Deferred. The parser port has a slot for it; engine choice **[U]** |

### 4.4 Cleaning

| Approach | Tradeoff |
| --- | --- |
| Delete unwanted text during parsing | Simple, but a wrong guess is unrecoverable and the listener cannot see what happened |
| Let a language model rewrite the text clean | Handles odd cases; slow, can invent or drop words, and breaks the link between audio and source needed for highlighting |
| **Label each block with a role and a spoken default** | Mistakes are one tap to fix; needs a small amount of interface for skipped markers |

**Pick [P]: role labelling.** Roles: body, heading, footnote, page number, running header or footer, table, caption, contents, front matter, back matter, scene break.

| Problem | Technique | Evidence and risk |
| --- | --- | --- |
| Running headers, footers, page numbers | Repeated-line detection in the top and bottom bands across neighbouring pages, digits normalised, left/right page alternation handled | No published accuracy **[U]**. Known failure: removing a chapter title that legitimately repeats [R] |
| Split words at line or page end | 1) evidence inside the book (the joined form appears elsewhere), 2) small statistical classifier, 3) French protected patterns ("dit-il", "-t-", "peut-être") | Dictionary alone scores 66.9% balanced accuracy, logistic regression 92.4% in one English study [R]. French figure **[U]** |
| Paragraph continuing over a page | Join when the page ends without closing punctuation and the next body line continues (lower-case start, no indent, open quotation). Low-confidence joins are marked for one-tap correction | **[P]**, no figure found |
| Footnotes | Smaller type at the page foot plus a marker; `epub:type` in EPUB | **[P]** |
| Multi-column reading order | Recursive column cuts; layout pack when confidence is low | **[P]** |
| Front and back matter, headings without an outline | Landmarks, title patterns, position, type size; a small block classifier as tie-breaker later | **[P]** |

Because published benchmarks are missing, the project needs its own measuring stick: a corpus of public-domain books that exist as both EPUB and PDF, where the EPUB text is the reference for the PDF parse, scored by word-level difference **[P]**.

### 4.5 Book tree

Book → part → chapter → section → block → sentence. Sources in order: EPUB navigation, PDF outline, heading detection. Sentence splitting is rule-based per language (abbreviations such as "M.", "Mme", "Dr.") because it defines both utterances and highlight units. The tree is editable: include or skip, rename **[P]**.

### 4.6 Characters and speaker attribution

Published results on the standard English benchmark (PDNC), all using a gold character list, so treat them as upper bounds **[R]**:

| Approach | Accuracy | Cost |
| --- | --- | --- |
| Rule sieve (original BookNLP) | about 63% | Seconds |
| Fine-tuned encoder, ModernBERT-large, joint scoring (Aug 2026) | 94.5% overall; 99.3% explicit, 95.5% anaphoric, 89.3% implicit | 0.43 s per novel on a server GPU |
| Llama-3-8B, zero-shot | 88.5–90.6% | 400–2,800 s per novel on a GPU |
| Small on-device model (0.3–4B) | **[U]**, no published numbers | Estimated 20–30 min for ambiguous quotes only, 1–2 h to read every paragraph of a 100k-word novel, with certain thermal throttling [R, inferred] |

Two findings shape the design. The best published result is a classifier, not a generative model **[R]**. And no French speaker-attribution corpus was found; French dialogue (guillemets, dashes, inserted "dit-il") breaks quote-mark methods **[R]**.

| Approach | For | Against |
| --- | --- | --- |
| Rules only | Instant, explainable | About 63%; weak on implicit speakers |
| Language model reads everything | Flexible; also yields character descriptions | Hours and heavy battery on a phone; small-model accuracy unknown |
| **Cascade** | Fast first answer, accuracy where needed, heavy model only on the residue | More parts; needs our own French data |

**Pick [P]: a cascade that always has an answer.**

1. **Segment** narration and speech with per-language rules (English quotes; French guillemets, dash turns, inserted speech verbs).
2. **Explicit speakers by rule** ("said Elsa"). This class is 98–99% solvable [R].
3. **Classifier** for anaphoric and implicit lines: a distilled encoder exported to ONNX, running on the mandatory runtime. Phone-size accuracy is **[U]** (spike S3).
4. **Language-model pack, optional**: character descriptions and the remaining low-confidence lines, while charging. Permissive candidates: Gemma 4 E2B (Apache-2.0, 2.58 GB, 25–56 tokens/s on flagships), Qwen3.5 2B (Apache-2.0), Phi-4-mini (MIT) [R]. Allowed under the licence decision but flagged as restricted: LFM2.5 1.2B (free under a revenue cap; 719 MB, 70 tokens/s on a flagship CPU, French listed) [R]. Its size and speed make it worth including in spike S3.
5. **Remote tier, optional**: a larger model on the offload worker.

Supporting decisions **[P]**:

- **Cast [D].** The cast is recomputed from scratch from whichever chapters have been analysed, so there is nothing to keep in step as chapters arrive. A permanent register holds only characters the listener has heard or acted on, and recognises them by the lines they speak in the source, not by name. A whole-book pass runs in the background to rank characters and spread voices; it never blocks listening and asks nothing. Merging is automatic only on strong evidence and only for characters not yet heard. Details in the contract, section 5.2.
- **Gender and age.** Pronoun and grammatical-gender majority with an agreement threshold (one study used 75% [R]), a name list only as a prior, "unknown" stays unknown and gets a neutral voice. Always overridable; binary labels and Western name lists are known biases [R].
- **Narrator.** Detect first or third person per chapter. If a first-person narrator can be tied to a character, link them. Changing-narrator books get a narrator per chapter.
- **Sticky voices.** A voice the listener has already heard never changes on its own. New evidence shows up as a quiet suggestion in the cast sheet.
- **After a correction [D].** Only the corrected passage changes. When the following lines look wrong in the same way, as in an exchange that alternates between two speakers, the undo bar offers to fix the rest in one tap. No model is re-run. Smarter re-scoring stays possible later through an input reserved in the contract.
- **French data.** A small hand-labelled French and English set first; large-model labelling on the desktop to train the classifier. Training happens off the phone.

### 4.7 Voice casting

| Approach | For | Against |
| --- | --- | --- |
| Nearest preset by gender and age | Simple, instant | Few voices; minor characters collide |
| Blend voice embeddings | More variety from few voices | Engine-specific; unpredictable results |
| Design a voice from a text description | Maps straight from a character sheet | Server-class model (Qwen3-TTS VoiceDesign, about 1.9B) [R] |
| Clone from a short reference clip | Unlimited voices on a small model | Quality depends on the clip; consent issues for real voices |

**Pick [P]: a voice is one self-contained record** (id, engine, preset or reference clip, attributes), and it is the only thing the rest of the system sees. First release: a curated set of permissively licensed voices, assigned to maximise contrast between characters who talk to each other, main characters first. Later: design a voice per character on the offload worker and send back a short reference clip that the phone engine clones. That last chain is untested **[U]**.

### 4.8 Voice engine

Strict MIT for both code and weights is rare: only the Chatterbox family qualifies and it is retired and unmaintained since August 2026 **[R]**.

**Licence rule [D, wording mine]:** permissive models (MIT, Apache-2.0, CC-BY) are preferred. A restricted model (non-commercial, revenue-capped, use-restricted) may be used while the project is non-commercial when it is clearly better. Its pack manifest then carries a "blocks commercial use" flag and names the permissive model that would replace it. Because audio is keyed by engine, switching later re-renders through the normal path.

| Model | Licence (code / weights) | Size | French | Voices | Notes |
| --- | --- | --- | --- | --- | --- |
| **Pocket TTS** (Kyutai) | MIT / CC-BY-4.0, download behind a click-through | 100M | Yes | Built-in set plus cloning from a clip | Streams, about 200 ms to first audio, about 6x real time on a laptop CPU; a community port reports about 1x real time on a Pixel 8a **[R, re-checked]** |
| Kokoro-82M | Apache-2.0 / Apache-2.0 | 82M | One weak voice | 54, no cloning | Exposes durations, so real word timings in English [R] |
| Supertonic 3 | MIT / OpenRAIL-M (use restrictions) | 99M | Yes (and Arabic) | Presets only | Upstream archived September 2026, voice set frozen [R] |
| Phonon multilingual (Gradium, Oct 2026) | Permissive / **CC-BY-NC** | 40M, 64–75 MB | Yes | 37–102 voices | Vendor claims 24x real time on a flagship phone chip; no ONNX, ships its own Rust runtime. Secondary source only [R] |
| KittenTTS 2 | Custom revenue-capped licence, revocable | 7M–1.7B | Flagship only | 115 plus cloning | Small variants' French coverage unknown [R] |
| Qwen3-TTS 0.6B / 1.7B | Apache-2.0 / Apache-2.0 | 0.6–1.7B | Yes | Voice design by description, 3 s cloning, emotion by instruction | Server-class [R] |
| Kyutai TTS 1.6B | Permissive / CC-BY-4.0 | 1.8B | Yes | Cloning | Native word timestamps; needs a GPU [R] |

**Pick [P]**

- **On the phone:** Pocket TTS as the main engine (the only small permissive model with French, streaming and cloning). Kokoro as an English alternative. Supertonic only as a later Arabic option.
- **Restricted challenger:** Phonon multilingual joins spike S1. If its speed claim holds on a mid-range phone and Pocket TTS turns out near real time, it becomes the phone engine with Pocket TTS as the named permissive fallback. Its Rust runtime suits the Rust core.
- **Offload tier:** Qwen3-TTS, with Kyutai TTS 1.6B as the option when exact word timings matter.
- **Unknowns [U]:** Pocket TTS speed on a mid-range phone CPU (the one phone figure found is about real time, which is marginal), French quality with a cloned voice, whether the sherpa-onnx export covers French. Spike S1 decides.

Long-book practice **[R, partly inferred]**: split on sentence and paragraph boundaries, never by character count; compute each voice's embedding once and reuse it so cloned voices do not drift; one engine-independent text normaliser for English and French (numbers, dates, abbreviations, roman numerals); trim model silence; level every voice to one loudness target.

### 4.9 Follow-along highlighting

Word-level timing is not a hard requirement **[D]**. That removes the most expensive option from the critical path.

| Approach | For | Against |
| --- | --- | --- |
| **Sentence-exact** | Free with any engine: we synthesise sentence by sentence, so each sentence's start and end are known exactly | Coarser than karaoke-style highlighting |
| Words estimated inside the sentence | Free; adds a moving emphasis | Positions are estimates (weighted by syllables and punctuation); error **[U]** |
| Timings from the engine | Exact, free | Few small models expose them: Kokoro in English, Kyutai 1.6B on a server; Pocket TTS only via an untested community fork [R] |
| Forced alignment after synthesis | Works with any engine | The standard aligner model is non-commercial and about 630 MB (allowed under the licence rule, but heavy for a phone); the lighter option is experimental with no published accuracy [R] |

**Pick [P]: sentence-exact highlighting is the baseline and the only level the first phases must deliver.** Timing remains an engine capability with three levels (word, sentence, none). Real word timings are used whenever an engine provides them; an estimated sweep inside the sentence is a cheap optional extra; an aligner is a possible later pack, most naturally on the offload worker. Long sentences are split at clause punctuation for display so the highlighted span stays short. Timings are stored with the audio under the same key, which later allows export as a synchronised EPUB.

### 4.10 Scheduling, streaming and background work

One queue, one inference at a time by default (heat), switching between utterances.

| Priority | Work |
| --- | --- |
| P0 | The utterance at the playhead; voice previews |
| P1 | Look-ahead buffer, about the next two minutes |
| P2 | Rest of the chapter, then following chapters; each chapter's analysis runs before its synthesis |
| P3 | Whole-book preparation, when asked for or while charging |
| P4 | Re-rendering passages already heard after a change, most recent first |

Fast start **[P]**: open the book with models warm; attribute only the first page with rules; make the first utterance a single sentence; use engine streaming so playback starts before the sentence is finished. When nobody is listening, batch same-voice sentences for throughput.

Background limits apply to every framework **[R]**:

- **Android:** playback runs under a media-playback foreground service with no time cap, and generation rides along. Generation without playback falls under service types capped at 6 hours per 24 hours on Android 15+.
- **iOS:** the audio background mode keeps the app alive only while audio plays. The newer continued-processing task must be started by the listener in the foreground and can be ended abruptly; slowdowns in the background are reported.

Design consequence: every job is small and resumable. The content-addressed store gives that for free, since each finished utterance is already saved under its key.

Energy **[P]**: pause P3 and P4 on low battery or high device temperature; heavy analysis defaults to charging; the benchmark harness reports energy per hour of audio alongside speed.

### 4.11 Handling a change (lesson 5)

1. The edit changes one overlay entry.
2. The script is re-derived; utterances whose key changed are the affected set.
3. Any key already in the store is used instantly. Reverting to a previous voice costs nothing.
4. The rest is queued by position: next up (P0, P1), rest of the chapter and later chapters (P2), then already-heard passages, most recent first (P4).
5. The utterance playing right now finishes; the change applies from the next boundary.
6. Old audio stays until its replacement exists and for a grace period after, which gives undo. If the playhead reaches a line not yet re-rendered, the player buffers briefly rather than play the old voice, because the listener just asked for the change.
7. Export (single audio file with chapters, or synchronised EPUB) first completes whatever is missing.

### 4.12 Plug and play, and offload (lesson 6)

**Ports:** parser, block classifier, tree builder, cast builder, attributor, voice caster, voice engine, aligner, exporter. Each implementation ships a manifest: id and version, languages, capabilities (streaming, batching, timing level, cloning), memory and storage needs, licence, where it runs. Models come as packs that can be added and removed. A per-book profile names which implementations are in use.

| Offload approach | For | Against |
| --- | --- | --- |
| OpenAI-style HTTP endpoints (speech, chat) | Works with many existing servers | No word timings in the common speech endpoint; different voices from the phone engine [R] |
| **Own companion worker running the same core** | Produces the same keyed artefacts, so local and remote work mix seamlessly; same voices and timings; pairs over the local network | We build and maintain it |
| Hosted cloud service | No user hardware | Cost, privacy, an account; out of scope beyond the generic adapter |

**Pick [P]: the port fits both; build the companion worker as the real offload path, add the generic HTTP adapter after.** Offload is chosen per stage (parse, analyse, synthesise) and per book, is off by default, and states plainly what leaves the phone (the book's text) and where it goes. There are two kinds of offload **[D]**. With the same engine on a faster machine, local and remote results are interchangeable and leaving the worker's reach is invisible; this is built first. With a stronger engine, the book depends on the worker: the app renders far ahead while connected, says plainly how much is prepared, and never swaps in the phone's voice. That kind is designed now and built later. The companion is a headless worker first, because mobile is the product **[D]**. A desktop window for it is a bonus, and the natural place to try Rune, which runs on desktop today.

### 4.13 Storage

SQLite in the core for the book document, overlays and job state; files for sources and audio. Audio is stored per utterance in Opus at 24–32 kbit/s, about 11–14 MB per hour, so a ten-hour book is roughly 110–145 MB (arithmetic, not measured). Eviction removes already-heard chapters first; books can be pinned **[P]**.

---

## 5. Project split

One repository with separate packages first, because the interfaces will move early; split into repositories once they settle **[P]**.

| Package | Contents | Useful on its own |
| --- | --- | --- |
| Book document | Parsers, cleaning, tree, command-line tool, reference corpus | Clean text from messy PDFs |
| Cast | Cast building, attribution rules, classifier, character sheets; Python training and evaluation alongside | Speaker attribution for English and French |
| Voice | Engine ports, voice library, text normaliser, timings, audio store | Long-form narration with any engine |
| Conductor | The planner (pure: what should exist, in what order, where), the runner (carries it out), the player timeline | The heart of the app |
| Android app | Compose screens, playback service, pickers | The product |
| Companion | Desktop or server worker, optional Rune window | Offload |
| Bench | Parse quality, attribution accuracy, speed, time to first audio, energy | Evidence for every swap |

---

## 6. Phases

Each phase ends with something usable.

| Phase | Outcome |
| --- | --- |
| 0. Spikes | The unknowns in section 7 answered; main voice engine fixed; core boundary proven |
| 1. Listen in seconds | EPUB → one narrator → streaming playback, sentence highlighting, background playback, resumable generation, speed and pauses at playback time |
| 2. Cast | Dialogue segmentation, cast building, rules plus classifier, cast sheet, speaker fix, voice change with forward-first re-render, undo |
| 3. Any book | PDF and links, skipped-block markers, one-tap parsing fixes, contents editing, parse confidence |
| 4. Smarter | Optional language-model pack: character descriptions, residual lines, narrator persona, voice suggestions |
| 5. More power | Companion offload, designed voices, heavier engines, export |
| 6. Reach | iOS, Arabic, scanned pages |

---

## 7. Spikes and what each decides

| Spike | Question | Decides |
| --- | --- | --- |
| S1 Voice on a phone | Pocket TTS, Kokoro and Phonon on a mid-range Android phone: speed against real time, time to first audio, French quality (with a cloned voice for Pocket TTS), memory, energy | Main engine; whether offload is a convenience or a necessity |
| S2 Word timing (optional, not blocking) | Error of estimated word positions against an aligner used as a ruler on the desktop, English and French | Whether the estimated word sweep is worth shipping |
| S3 Attribution | Rules vs a distilled classifier vs Gemma 4 E2B vs Qwen3.5 2B vs LFM2.5 1.2B on a small hand-labelled English and French set: accuracy, time, energy. Also the cast binding step on two hard books (*Wuthering Heights*, *Le Comte de Monte-Cristo* in French). Arabic is out of scope for the tests **[D]** | Shape of the cascade; whether the language-model pack earns its size; whether binding by anchored lines works; how many attribution errors are clean alternations that the one-tap offer would fix |
| S4 Core boundary | Rust core to Compose through generated bindings; streamed audio into the system player with lock-screen controls; generation under a foreground service | How the boundary is built; exposes any blocker before the app depends on it |
| S5 PDF cleaning | Ten hard PDFs (two columns, footnotes, running headers, split words; both languages), PDFium plus rules vs `pdf_oxide`, scored against the EPUB of the same book | PDF library; whether the layout pack is needed early |

---

## 8. Open decisions

Settled items are listed under "Decisions taken so far". Still open:

1. **Screens on Android.** Native Jetpack Compose over the Rust core. I read your points on mobile first and on using the Android platform as pointing here, but you have not said it in so many words.
2. **Artefact encoding.** How the pipeline's inputs and outputs are written down (see the contracts document, "Open points").
3. **Baseline model delivery.** Ship one voice engine inside the app so it works in airplane mode from the first launch, or keep the app small and download on first run.
4. **Cloning from the listener's own audio.** Left out of the first release in this plan.
5. **The quick check (2.5).** Whether three questions is the right budget, and which questions qualify.

---

## 9. Running this as a staff-level project

The goal you set **[D]**: use this project to practise working at the architecture level. What that changes **[P]**:

1. **Decisions are written, with their alternatives.** Hard-to-reverse choices get a short decision record in `docs/adr/`: what was chosen, what was rejected, what it costs. You make the call; my job is to lay out the options and argue against your choice before it is recorded.
2. **Contracts before code.** A block's interface is reviewed and agreed before anything is built behind it. The contracts document is the thing to defend in a design review.
3. **Qualities are tests.** The table in 3.1 turns "fast", "replaceable" and "offline" into checks that can fail.
4. **Unknowns become experiments.** Each spike in section 7 states the question, the measurement and the decision it feeds, before it starts.
5. **A shared vocabulary.** `GLOSSARY.md` fixes the words (listener, passage, utterance, take, script) so documents, code and conversations mean the same thing.

Seams are added only where two real implementations exist; elsewhere a plain module with a stable output is enough. Knowing where not to put an abstraction is part of the exercise.

---

## 10. Sources

Framework and runtimes
- Rune: https://github.com/anomalyco/rune · https://github.com/anomalyco/rune/issues/803
- Android foreground services: https://developer.android.com/develop/background-work/services/fgs/service-types · https://developer.android.com/develop/background-work/services/fgs/timeout
- Android NNAPI migration: https://developer.android.com/ndk/guides/neuralnetworks/migration-guide
- iOS background tasks: https://developer.apple.com/documentation/backgroundtasks/bgcontinuedprocessingtask
- Android built-in model limits: https://developers.google.com/ml-kit/genai
- ONNX Runtime: https://onnxruntime.ai/docs/execution-providers/ · sherpa-onnx: https://github.com/k2-fsa/sherpa-onnx
- ExecuTorch: https://github.com/pytorch/executorch · LiteRT-LM: https://developers.google.com/edge/litert-lm/overview · llama.cpp: https://github.com/ggml-org/llama.cpp
- Compose Multiplatform: https://github.com/JetBrains/compose-multiplatform/releases

Voice engines and timing
- Pocket TTS: https://github.com/kyutai-labs/pocket-tts · https://huggingface.co/kyutai/pocket-tts · https://k2-fsa.github.io/sherpa/onnx/tts/pocket.html
- Kokoro: https://huggingface.co/hexgrad/Kokoro-82M
- Supertonic: https://github.com/supertone-oss-archive/supertonic · https://huggingface.co/Supertone/supertonic-3
- KittenTTS: https://github.com/KittenML/KittenTTS
- Qwen3-TTS: https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign · https://arxiv.org/pdf/2601.15621v1
- Kyutai TTS 1.6B: https://huggingface.co/kyutai/tts-1.6b-en_fr
- Chatterbox: https://github.com/resemble-ai/chatterbox
- Aligners: https://www.github.com/MahmoudAshraf97/ctc-forced-aligner · https://huggingface.co/tatsu020/mms-300m-fa-onnx
- Timestamps at synthesis time: https://arxiv.org/abs/2601.21337
- Remote speech API with captions: https://github.com/remsky/Kokoro-FastAPI

Parsing and attribution
- Quote attribution: https://arxiv.org/abs/2608.02359 · https://arxiv.org/html/2406.11380v3 · https://arxiv.org/abs/2408.09452 · https://github.com/gasmichel/ModernBookNLP_QA
- French: https://arxiv.org/abs/2306.15634 · https://aclanthology.org/2025.crac-1.5 · https://lattice-8094.github.io/propp/step_by_step_processing
- De-hyphenation study: https://ad-publications.informatik.uni-freiburg.de/theses/Bachelor_Mari_Hernaes_2019.pdf
- Large-scale book cleaning: https://arxiv.org/abs/2608.19026
- Web extraction benchmark: https://trafilatura.readthedocs.io/en/latest/evaluation.html
- Small models: https://ai.google.dev/gemma/docs/core/model_card_4 · https://huggingface.co/Qwen/Qwen3.5-2B · https://huggingface.co/microsoft/Phi-4-mini-instruct · https://docs.liquid.ai/lfm/help/model-license
- Phone thermal behaviour: https://arxiv.org/html/2603.23640v1
- Existing generators: https://github.com/Finrandojin/alexandria-audiobook · https://github.com/prakharsr/audiobook-creator · https://github.com/DrewThomasson/VoxNovel · https://github.com/snehaapratap/audiobard · https://github.com/DrewThomasson/ebook2audiobook
