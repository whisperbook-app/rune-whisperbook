#!/usr/bin/env python3
"""Workspace hygiene checks: signing keys, ADR/plan markdown links, and lockfile integrity.

Uses only the Python standard library so CI can run it immediately after checkout.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workspace_lock  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
KEYSTORE_SUFFIXES = {".jks", ".keystore", ".p12", ".pfx"}
TRACKED_SECRET_NAMES = {"id_rsa", "id_ed25519"}
TRACKED_SECRET_PATTERNS = (
    re.compile(r"(^|/)service[-_]?account.*\.json$", re.IGNORECASE),
    re.compile(r"\.(jks|keystore|p12|pfx)$", re.IGNORECASE),
)
LINK_RE = re.compile(r"\]\(([^)]+)\)")
SKIPPED_SCAN_DIRS = {".git", ".venv", ".toolchain", "target", "build", "artifacts", ".frozen-bins"}


def _git_tracked_files(root: Path) -> list[str]:
    if not (root / ".git").exists():
        return []
    out = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return [item for item in out.decode("utf-8", errors="replace").split("\0") if item]


def check_tracked_secrets(root: Path = ROOT) -> list[str]:
    """Fail if any keystore or credential file is tracked in git."""
    errors: list[str] = []
    for rel in _git_tracked_files(root):
        name = Path(rel).name
        if name in TRACKED_SECRET_NAMES or any(pat.search(rel) for pat in TRACKED_SECRET_PATTERNS):
            errors.append(f"tracked secret/signing file in git: {rel}")
    return errors


def find_untracked_keystores(root: Path = ROOT) -> list[Path]:
    """Locate any signing keystore files lingering anywhere inside the repository working tree."""
    found: list[Path] = []
    for path in sorted(root.rglob("*")):
        rel_parts = path.relative_to(root).parts
        if any(part in SKIPPED_SCAN_DIRS for part in rel_parts):
            continue
        if path.is_file() and path.suffix.lower() in KEYSTORE_SUFFIXES:
            found.append(path)
    return found


def check_doc_links(root: Path = ROOT) -> list[str]:
    """Verify relative markdown links in docs/adr/*.md and docs/plan/*.md resolve on disk."""
    errors: list[str] = []
    doc_files: list[Path] = []
    for sub in ("docs/adr", "docs/plan"):
        folder = root / sub
        if folder.is_dir():
            doc_files.extend(sorted(folder.glob("*.md")))

    for doc in doc_files:
        text = doc.read_text(encoding="utf-8")
        for match in LINK_RE.finditer(text):
            target = match.group(1).strip()
            if not target or target.startswith(("http://", "https://", "mailto:", "#", "file:")):
                continue
            path_part = target.split("#", 1)[0].strip()
            if not path_part:
                continue
            resolved = (doc.parent / path_part).resolve()
            if not resolved.exists():
                errors.append(f"broken relative link in {doc.relative_to(root)}: {target}")
    return errors


def check(
    root: Path = ROOT,
    *,
    ci_only: bool = False,
    strict_keystores: bool = True,
    strict_clean_lock: bool = False,
) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) across tracked secrets, keystores, doc links, and workspace.lock.json."""
    errors: list[str] = []
    warnings: list[str] = []

    errors.extend(check_tracked_secrets(root))

    for keystore in find_untracked_keystores(root):
        rel = keystore.relative_to(root)
        msg = (
            f"signing keystore present inside repository workspace: {rel} "
            f"(move outside repo, e.g.: mkdir -p ~/.config/whisperbook-signing && "
            f"chmod 700 ~/.config/whisperbook-signing && mv {keystore} "
            f"~/.config/whisperbook-signing/{keystore.name} && chmod 600 ~/.config/whisperbook-signing/{keystore.name})"
        )
        if strict_keystores:
            errors.append(msg)
        else:
            warnings.append(msg)

    errors.extend(check_doc_links(root))
    errors.extend(workspace_lock.verify(root, ci_only=ci_only, strict_clean=strict_clean_lock))
    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="rune-whisperbook root directory")
    parser.add_argument("--ci", action="store_true", help="CI mode: validate lockfile structure only; fail on any keystore")
    parser.add_argument("--warn-untracked-keystores", action="store_true",
                        help="Emit a warning instead of failing when an untracked keystore sits in a local checkout")
    parser.add_argument("--strict-clean", action="store_true", help="Fail if lockfile records dirty repositories")
    args = parser.parse_args(argv)

    errors, warnings = check(
        args.root.resolve(),
        ci_only=args.ci,
        strict_keystores=not args.warn_untracked_keystores,
        strict_clean_lock=args.strict_clean,
    )
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    print("Workspace hygiene: " + ("FAIL" if errors else "PASS"))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
