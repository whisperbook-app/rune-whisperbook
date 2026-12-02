#!/usr/bin/env python3
"""Join a session's saved ratings with its key and summarise per arm.

    python3 unblind.py out/sessions/<stamp> [results.json]

The results file defaults to results-<stamp>.json in the session folder, then in
~/Downloads. Writes <session>/results.md and prints it.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path


def main() -> None:
    session = Path(sys.argv[1])
    key = json.loads((session / "key.json").read_text())
    name = f"results-{key['session']}.json"
    candidates = [Path(sys.argv[2])] if len(sys.argv) > 2 else [session / name, Path.home() / "Downloads" / name]
    found = next((c for c in candidates if c.exists()), None)
    if found is None:
        raise SystemExit("no results file; looked at " + ", ".join(map(str, candidates)))
    results = json.loads(found.read_text())

    arms = list(key["arms"])
    scores: dict[str, dict[str, float | None]] = defaultdict(dict)
    flags: dict[str, defaultdict] = defaultdict(lambda: defaultdict(int))
    notes: list[str] = []
    for pid, letters in key["passages"].items():
        for letter, info in letters.items():
            r = results["ratings"].get(pid, {}).get(letter, {})
            arm = info["arm"]
            scores[arm][pid] = r.get("score")
            for f in r.get("flags", []):
                flags[arm][f] += 1
            if r.get("note"):
                notes.append(f"- **{arm}**, {pid} ({letter}): {r['note']}")

    passages = list(key["passages"])
    lines = [f"# Listening session {key['session']}", "", f"Ratings: `{found}`. Reference (100) = ElevenReader.", ""]
    lines.append("| Arm | " + " | ".join(passages) + " | Mean | Flags |")
    lines.append("|---|" + "---:|" * (len(passages) + 1) + "---|")
    for arm in sorted(arms, key=lambda a: -sum(v or 0 for v in scores[a].values())):
        vals = [scores[arm].get(p) for p in passages]
        rated = [v for v in vals if v is not None]
        mean = f"{sum(rated) / len(rated):.0f}" if rated else "–"
        cells = ["–" if v is None else str(v) for v in vals]
        fl = ", ".join(f"{k} ×{n}" for k, n in sorted(flags[arm].items())) or "none"
        lines.append(f"| {arm} | " + " | ".join(cells) + f" | {mean} | {fl} |")
    lines += ["", "## Arms", ""]
    for arm, info in key["arms"].items():
        eng = info.get("engine", {})
        lines.append(f"- **{arm}**: plan `{info['plan']}`, mix `{info['mix']}`, engine {eng.get('engine', '?')}, voice {eng.get('voice', '?')}")
    if notes or results.get("overall"):
        lines += ["", "## Notes", ""] + notes
        if results.get("overall"):
            lines += ["", f"Overall: {results['overall']}"]
    text = "\n".join(lines) + "\n"
    (session / "results.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
