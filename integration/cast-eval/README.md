# cast-eval: rules, Qwen v3 and one pass per scene, on labelled chapters

Results and reading: [docs/architecture/reviews/2026-11-18-cast-measurement.md](../../docs/architecture/reviews/2026-11-18-cast-measurement.md).

`<workspace>` is the folder holding the sibling checkouts: this repository's parent by default, or `WB_WORKSPACE`.

```sh
PY=<workspace>/whisperbook-contracts/.venv/bin/python   # has rfc8785 and jsonschema for ../handoff-e2e/wbhost.py
export PYTHONDONTWRITEBYTECODE=1        # WB_BIN_DIR defaults to wb-worktrees/.frozen-bins/r17
$PY measure.py --book en  --profile rules  --out out/en-rules.json
$PY measure.py --book frd --profile rules  --out out/frd-rules.json
$PY measure.py --book en  --profile neural --only 1,6,9 --out out/en-neural.json
$PY measure.py --book en  --profile neural --only 1,6,9 --keep keep.json --out out/en-neural-kept.json
llama-server -m <the pinned Qwen GGUF> -c 8192 -t 4 -ngl 0 --port 8091 &
python3 scene_pass.py --book en  --chapters chapter-1,chapter-6,chapter-9 --limit 53,50,50 --out out/en-scene.json
python3 scene_pass.py --book en  --titled --chapters chapter-1,chapter-6,chapter-9 --limit 53,50,50 --out out/en-scene-titled.json
python3 scene_pass.py --book frd --chapters chapter-1,chapter-4 --limit 75,75 --out out/frd-scene.json
python3 score.py                        # writes out/score.json
```

French runs mirror the English ones with `--book frd --only 1,4`.

- `gold.json`: the speaker of 303 dialogue spans, labelled by Claude from the text and not checked by a person.
- `keep.json`: the hand-cleaned candidate lists, an oracle.
- `sheet.py`: prints a chapter with its spans numbered, for labelling.
- `chapter_candidates.py <work>/<book>-rules`: the candidates in scope per chapter.

The model file is hard-linked into the work stores, never copied. Nothing here edits a processor.
