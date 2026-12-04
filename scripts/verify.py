#!/usr/bin/env python3
"""Run independent repository checks, then black-box integration; retain evidence."""
from __future__ import annotations

import concurrent.futures
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts/checks"


def cargo_home(owner: str) -> str:
    configured = os.environ.get("CARGO_HOME")
    if configured:
        return configured
    if owner == "voice":
        voice_cache = ROOT.parent / "whisperbook-voice/.cache/cargo"
        if voice_cache.exists():
            return str(voice_cache)
    return str(Path(tempfile.gettempdir()) / f"whisperbook-{owner}-cargo")


def check(owner: str) -> dict:
    repository = ROOT.parent / f"whisperbook-{owner}"
    environment = dict(os.environ, CARGO_HOME=cargo_home(owner))
    commands = [["cargo", "fmt", "--check"], ["cargo", "test", "--locked"],
                ["cargo", "clippy", "--locked", "--all-targets", "--", "-D", "warnings"],
                ["cargo", "build", "--locked"]]
    result = {"repository": owner, "checks": []}
    for index, command in enumerate(commands):
        started = time.monotonic()
        process = subprocess.run(command, cwd=repository, env=environment, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900)
        relative = f"{owner}-{index + 1}.txt"
        (OUTPUT / relative).write_text(process.stdout)
        result["checks"].append({"command": command, "exit_code": process.returncode,
                                 "elapsed_seconds": round(time.monotonic() - started, 3), "log": relative})
        if process.returncode:
            break
    return result


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(check, ["document", "cast", "voice", "conductor", "companion"]))
    passed = all(len(r["checks"]) == 4 and all(c["exit_code"] == 0 for c in r["checks"]) for r in results)
    for label, directory, command in [
        ("contracts", ROOT.parent / "whisperbook-contracts", [sys.executable, "tooling/validate.py"]),
        ("integration", ROOT, [sys.executable, "-m", "pytest", "--tb=short"]),
    ]:
        if not passed:
            break
        process = subprocess.run(command, cwd=directory, text=True, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=300)
        (OUTPUT / f"{label}.txt").write_text(process.stdout)
        results.append({"repository": label, "checks": [{"command": command,
            "exit_code": process.returncode, "log": f"{label}.txt"}]})
        passed &= process.returncode == 0
    report = {"passed": passed, "results": results}
    (OUTPUT / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": passed, "report": str(OUTPUT / "report.json")}))
    if not passed:
        for result in results:
            for item in result["checks"]:
                if item["exit_code"]:
                    print((OUTPUT / item["log"]).read_text()[-8000:])
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT,
                        help="Separate evidence directory; existing files in it may be replaced")
    OUTPUT = parser.parse_args().output.resolve()
    raise SystemExit(main())
