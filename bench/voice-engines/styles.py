#!/usr/bin/env python3
"""Run every engine on three styles of text (fiction, non-fiction, rapid dialogue)
in English and French, two threads, and write results/styles.json and styles.md.

    .venv/bin/python styles.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from summarize import flag  # noqa: E402

STYLES = {"fiction": "texts.json", "non-fiction": "texts-nonfiction.json", "dialogue": "texts-dialogue.json"}
RUNS = [  # engine, language, normalise first
    ("supertonic3-steps5", "en", False), ("supertonic3-steps5", "fr", False),
    ("supertonic3-steps5", "en", True), ("supertonic3-steps5", "fr", True),
    ("pocket-steps5", "en", False), ("pocket-steps5", "en", True), ("pocket-steps5", "fr", True),
    ("kokoro-v1.0", "en", False), ("kokoro-v1.0", "en", True), ("kokoro-v1.0", "fr", True),
]


def main():
    cache = HERE / "results" / "styles.json"
    out = json.loads(cache.read_text()) if cache.exists() else []
    done = {(r["style"], r["engine"], r["lang"]) for r in out if "error" not in r}
    out = [r for r in out if "error" not in r]
    for style, texts in STYLES.items():
        for engine, lang, norm in RUNS:
            label = engine + (" + cleaned text" if norm else "")
            if (style, label, lang) in done:
                continue
            samples = HERE / "samples" / "styles" / style / ("cleaned" if norm else "raw")
            cmd = [sys.executable, str(HERE / "bench.py"), "--texts", str(HERE / texts), "--samples", str(samples),
                   "--one", engine, lang, "2", "--save"] + (["--normalize"] if norm else [])
            p = subprocess.run(cmd, capture_output=True)
            stdout = p.stdout.decode("utf-8", errors="replace")
            stderr = p.stderr.decode("utf-8", errors="replace")
            line = [l for l in stdout.splitlines() if l.startswith("{")]
            if p.returncode != 0 or not line:
                out.append({"style": style, "engine": label, "lang": lang, "error": stderr[-300:]})
                print("FAILED", style, label, lang, file=sys.stderr)
                continue
            r = json.loads(line[-1])
            flags = [f for f in (flag(x["chars"], x["audio_s"]) for x in r["rows"]) if f]
            rec = {"style": style, "engine": label, "lang": lang, "n": len(r["rows"]), "rtf": r["rtf"],
                   "too_long": flags.count("too long"), "too_short": flags.count("too short"),
                   "words_skipped": stderr.count("OOV word skipped"), "audio_s": r["total_audio_s"]}
            out.append(rec)
            print(style, label, lang, rec["too_long"], rec["too_short"], rec["words_skipped"], file=sys.stderr)
            cache.write_text(json.dumps(out, indent=1))
    order = {s: i for i, s in enumerate(STYLES)}
    out.sort(key=lambda r: (order[r["style"]], r["lang"], r["engine"]))
    cache.write_text(json.dumps(out, indent=1))
    lines = ["# Engines by language and style", "",
             "Mac, two threads. \"Ran on\" and \"cut short\" are takes whose length is implausible for the text; "
             "\"words skipped\" is what the engine itself reported as unknown and dropped. "
             "\"Cleaned text\" means quotation marks and turn dashes were removed first, as a text normaliser would.", "",
             "| Style | Lang | Engine | Takes | Ran on | Cut short | Words skipped | Speed |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in out:
        if "error" in r:
            lines.append(f"| {r['style']} | {r['lang']} | {r['engine']} | failed | | | | |")
        else:
            lines.append(f"| {r['style']} | {r['lang']} | {r['engine']} | {r['n']} | {r['too_long']} | {r['too_short']} | "
                         f"{r['words_skipped']} | {r['rtf']:.2f} |")
    (HERE / "results" / "styles.md").write_text("\n".join(lines) + "\n")
    print((HERE / "results" / "styles.md").read_text())


if __name__ == "__main__":
    main()
