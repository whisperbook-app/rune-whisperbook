#!/usr/bin/env python3
"""Validate repository isolation across Whisperbook repositories (ADR 0007 + ADR 0023).

Rules enforced:
- Every repository in workspace.json is an independent Git repository.
- No processor may import any sibling processor crate by path or product name.
- Per ADR 0023, `whisperbook-contracts/rust/whisperbook-wire` is the single permitted shared
  pure-protocol crate (DTOs, JCS, strict JSON, CAS store, C ABI framing). If present, it must
  not depend on any sibling processor or heavy runtime/DB/HTTP crates.
- `whisperbook-contracts` must still never host root Cargo.toml, src/lib.rs, src/main.rs,
  runtime/, or sdk/.
"""
from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_CONTRACT_CRATES = {"whisperbook-contracts", "whisperbook-wire"}
FORBIDDEN_WIRE_DEPS = {
    "rusqlite",
    "sqlite",
    "ort",
    "onnxruntime",
    "sherpa-rs",
    "llama-cpp-2",
    "axum",
    "axum-server",
    "hyper",
    "tokio",
    "actix-web",
    "jni",
}
SKIPPED_DIRS = {"target", ".toolchain", ".gradle", "build", ".cache", ".venv", "node_modules"}


def _iter_dependencies(table: object):
    if not isinstance(table, dict):
        return
    for key, item in table.items():
        if key in {"dependencies", "dev-dependencies", "build-dependencies"} and isinstance(item, dict):
            for dep, spec in item.items():
                yield dep, spec
        else:
            yield from _iter_dependencies(item)


def check(root: Path = ROOT) -> list[str]:
    manifest = json.loads((root / "workspace.json").read_text(encoding="utf-8"))
    errors: list[str] = []
    roots = {
        name: (root / entry["directory"]).resolve()
        for name, entry in manifest["repositories"].items()
    }
    contracts = roots["contracts"]
    wire_root = (contracts / "rust" / "whisperbook-wire").resolve()

    for name, directory in roots.items():
        if not (directory / ".git").exists():
            errors.append(f"{name}: not an independent Git repository")
        if not directory.is_dir():
            continue

        for cargo in directory.rglob("Cargo.toml"):
            if any(part in SKIPPED_DIRS for part in cargo.relative_to(directory).parts):
                continue
            document = tomllib.loads(cargo.read_text(encoding="utf-8"))
            is_wire = name == "contracts" and cargo.parent.resolve().is_relative_to(wire_root)

            if name == "contracts" and not is_wire:
                errors.append(f"contracts: unexpected Cargo.toml outside rust/whisperbook-wire at {cargo.relative_to(contracts)}")

            for dep, spec in _iter_dependencies(document):
                if isinstance(spec, dict) and "path" in spec:
                    target = (cargo.parent / spec["path"]).resolve()
                    if is_wire:
                        if not target.is_relative_to(wire_root):
                            errors.append(f"contracts/whisperbook-wire: {dep} cannot import path outside whisperbook-wire")
                    elif not target.is_relative_to(directory) and not target.is_relative_to(wire_root):
                        errors.append(f"{name}: {dep} imports another implementation by path")

                if is_wire:
                    if dep.startswith("whisperbook-"):
                        errors.append(f"contracts/whisperbook-wire: forbidden sibling dependency {dep}")
                    if dep in FORBIDDEN_WIRE_DEPS:
                        errors.append(f"contracts/whisperbook-wire: forbidden runtime/DB/HTTP dependency {dep}")
                elif dep.startswith("whisperbook-") and dep not in ALLOWED_CONTRACT_CRATES:
                    errors.append(f"{name}: product dependency {dep} must cross a published interface")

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
