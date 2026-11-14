#!/usr/bin/env python3
"""Validate repository isolation without importing any processor implementation."""
from __future__ import annotations
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check() -> list[str]:
    manifest = json.loads((ROOT / "workspace.json").read_text())
    errors: list[str] = []
    roots = {name: (ROOT / entry["directory"]).resolve()
             for name, entry in manifest["repositories"].items()}
    for name, directory in roots.items():
        if not (directory / ".git").exists():
            errors.append(f"{name}: not an independent Git repository")
        if not directory.is_dir():
            continue
        for cargo in directory.rglob("Cargo.toml"):
            if any(part in {"target", ".toolchain", ".gradle", "build", ".cache"}
                   for part in cargo.relative_to(directory).parts):
                continue
            document = tomllib.loads(cargo.read_text())

            def dependencies(value: object, prefix: str = "") -> None:
                if not isinstance(value, dict):
                    return
                for key, item in value.items():
                    if key in {"dependencies", "dev-dependencies", "build-dependencies"} and isinstance(item, dict):
                        for dep, spec in item.items():
                            if isinstance(spec, dict) and "path" in spec:
                                target = (cargo.parent / spec["path"]).resolve()
                                if not target.is_relative_to(directory) and not target.is_relative_to(roots["contracts"]):
                                    errors.append(f"{name}: {dep} imports another implementation by path")
                            if dep.startswith("whisperbook-") and dep != "whisperbook-contracts":
                                errors.append(f"{name}: product dependency {dep} must cross a published interface")
                    else:
                        dependencies(item, prefix + key + ".")
            dependencies(document)
    contracts = roots["contracts"]
    for forbidden in ["src/lib.rs", "src/main.rs", "runtime", "sdk", "Cargo.toml"]:
        if (contracts / forbidden).exists():
            errors.append(f"contracts: production implementation found at {forbidden}")
    return errors


if __name__ == "__main__":
    failures = check()
    for failure in failures:
        print(failure, file=sys.stderr)
    print("Repository isolation: " + ("FAIL" if failures else "PASS"))
    raise SystemExit(bool(failures))
