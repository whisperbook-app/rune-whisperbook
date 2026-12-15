<img src="docs/assets/repository-icon.png" width="112" height="112" alt="" align="right">

# Whisperbook integration workspace

Whisperbook turns books into spoken stories on Android. This repository brings the independently released components together for integration tests, native packaging and release verification. Start here to trace a book through the system or reproduce a verification run.

Whisperbook is a personal experiment built with help from Claude Code and Codex. The project is source-only.

## From book to playback

Android imports a book and runs the processors locally. For an import where the reader enables a paired Companion, selected Document, Cast or Voice work can run on that server. Conductor owns the accepted cast, script and audio takes. Android plays the adopted takes with Media3.

![Book-to-audio workflow from Android import through text extraction, speaker proposals, script planning and synthesis to playback.](docs/assets/workflow.webp)

<details>
<summary>Workflow in text</summary>

1. **Import on Android.** Choose a local file or HTTPS link.
2. **Extract and prepare.** Document maps the text back to its source.
3. **Propose speakers.** Cast analyzes characters and dialogue.
4. **Plan the narration.** Conductor accepts decisions and writes the script.
5. **Render speech.** Voice creates audio takes and timing.
6. **Adopt and play.** Conductor adopts takes for Android’s Media3 player.

</details>

[Contracts](https://github.com/whisperbook-app/whisperbook-contracts) defines the wire formats and semantics used at these boundaries. [Pipeline contracts](docs/architecture/pipeline-contracts.md) maps the individual operations to their inputs and outputs.

## Repositories

| Repository | Role |
|---|---|
| [Android](https://github.com/whisperbook-app/whisperbook-android) | Kotlin/Compose reader, preparation, model setup and playback |
| [Document](https://github.com/whisperbook-app/whisperbook-document) | Text, HTML, EPUB and PDF extraction and reading preparation |
| [Cast](https://github.com/whisperbook-app/whisperbook-cast) | Speaker and character proposals for English and French fiction |
| [Conductor](https://github.com/whisperbook-app/whisperbook-conductor) | Accepted book state, narration planning and take adoption |
| [Voice](https://github.com/whisperbook-app/whisperbook-voice) | Voice suggestions, speech synthesis, timing and WAV export |
| [Companion](https://github.com/whisperbook-app/whisperbook-companion) | Optional HTTPS job host for processor work |
| [Contracts](https://github.com/whisperbook-app/whisperbook-contracts) | JSON schemas, protocol rules and conformance fixtures |
| [Speaker Model](https://github.com/whisperbook-app/whisperbook-speaker-model) | English speaker-ranker training, evaluation and export |

## Run the integration checks

Clone the sibling repositories alongside this one. [workspace.json](workspace.json) locates the checkouts and [workspace.lock.json](workspace.lock.json) pins their exact commit SHAs for CI and Android builds.

| Task | Command |
|---|---|
| Install test dependencies | `uv sync --group dev` |
| Refresh or verify pinned commit SHAs | `python3 scripts/workspace_lock.py verify --check-head` |
| Run workspace hygiene checks (secrets, doc links, lockfile) | `python3 scripts/check_hygiene.py --ci` |
| Verify model artifacts and repository isolation | `uv run pytest tests/test_model_artifacts.py tests/test_pipeline.py::test_independent_repositories` |
| Build local Rust components | `for m in document cast voice conductor companion; do cargo build --locked --manifest-path ../whisperbook-$m/Cargo.toml; done` |
| Run integration tests | `uv run pytest` |
| Generate diagnostic EN/FR evidence | `uv run python scripts/pipeline.py --output artifacts/pipeline` |
| Package the native C ABI bundle | `uv run python scripts/package_native.py` |
| Build a debug APK with verified native libraries | `uv run python scripts/build_apk.py --android-sdk "$ANDROID_HOME"` |

The [Android APK workflow](.github/workflows/apk.yml) runs `build_apk.py` on GitHub Actions: under Actions → Android APK → Run workflow, pick a ref for each component and download the APK, its SHA-256 and its build record from the run. That APK has no QAIRT libraries, so Cast's NPU and GPU speaker-ranker paths are absent. A local build adds them with `--qnn-sdk QAIRT_SDK --qairt-from DIR [DIR ...]`. An `ANDROID_DEBUG_KEYSTORE_BASE64` repository secret signs every CI APK with one debug key, so each new build installs over the previous one. The `play-bundle` variant builds a signed release bundle and can upload it to Google Play. See [Releasing to Google Play](docs/releases/google-play.md).

## Architecture and verification

- [Architecture plan](docs/plan/2026-11-14-architecture-plan.md), [decision records](docs/adr/), [glossary](GLOSSARY.md) and [implementation notes](IMPLEMENTATION.md)
- [Verification record](docs/verification.md), [neural verification](docs/verification-neural.md), [release gates](docs/releases/v1-release-gates.md) and [journal](docs/journal.md)

The [MIT licence](LICENSE) covers this repository. Models and runtimes have their own terms, including the [French Piper pack](docs/adr/0017-the-french-voice-pack-keeps-both-voices-and-is-a-gpl-component.md) and [Qualcomm QAIRT](docs/adr/0019-the-english-speaker-ranker-runs-on-qualcomm-npu-runtime.md). See the [speaker-model licence ledger](https://github.com/whisperbook-app/whisperbook-speaker-model/blob/main/LICENCES.md) and the [integration fixture sources](integration/handoff-e2e/README_books.md#sources).
