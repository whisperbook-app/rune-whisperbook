#!/usr/bin/env python3
"""Generate, verify, and resolve commit-pinned sibling repository snapshots (workspace.lock.json).

Uses only the Python standard library so CI workflows can resolve locked refs before installing packages.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LOCK_SCHEMA_VERSION = 1
SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
GITHUB_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def load_workspace(root: Path = ROOT) -> dict[str, Any]:
    return json.loads((root / "workspace.json").read_text(encoding="utf-8"))


def load_lockfile(root: Path = ROOT) -> dict[str, Any]:
    return json.loads((root / "workspace.lock.json").read_text(encoding="utf-8"))


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def read_repo_version(name: str, directory: Path) -> tuple[str | None, int | None]:
    """Read authoritative (version, optional_version_code) from a sibling repository."""
    version_file = directory / "VERSION"
    if name == "contracts" and version_file.is_file():
        return version_file.read_text(encoding="utf-8").strip(), None

    cargo = directory / "Cargo.toml"
    if cargo.is_file():
        parsed = tomllib.loads(cargo.read_text(encoding="utf-8"))
        pkg_version = parsed.get("package", {}).get("version")
        if isinstance(pkg_version, str):
            return pkg_version, None

    gradle = directory / "app/build.gradle.kts"
    if gradle.is_file():
        text = gradle.read_text(encoding="utf-8")
        vname = re.search(r'versionName\s*=\s*"([^"]+)"', text)
        vcode = re.search(r"versionCode\s*=\s*(\d+)", text)
        if not vname or not vcode:
            raise ValueError(f"{name}: missing versionName/versionCode in {gradle}")
        return vname.group(1), int(vcode.group(1))

    pyproject = directory / "pyproject.toml"
    if pyproject.is_file():
        parsed = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        proj_version = parsed.get("project", {}).get("version")
        if isinstance(proj_version, str):
            return proj_version, None
        return None, None

    if version_file.is_file():
        return version_file.read_text(encoding="utf-8").strip(), None

    return None, None


def generate(root: Path = ROOT) -> dict[str, Any]:
    """Capture exact HEAD commit SHAs, branches, dirty flags, and versions for all workspace repos."""
    workspace = load_workspace(root)
    repositories: dict[str, dict[str, Any]] = {}
    for name in sorted(workspace["repositories"]):
        spec = workspace["repositories"][name]
        directory = (root / spec["directory"]).resolve()
        if not directory.is_dir():
            raise FileNotFoundError(f"{name}: sibling repository not found at {directory}")
        if not (directory / ".git").exists():
            raise ValueError(f"{name}: not a Git repository at {directory}")

        commit = _git(directory, "rev-parse", "--verify", "HEAD")
        if not SHA1_RE.match(commit):
            raise ValueError(f"{name}: unexpected commit SHA {commit!r}")
        branch = _git(directory, "rev-parse", "--abbrev-ref", "HEAD")
        dirty = bool(_git(directory, "status", "--porcelain"))
        version, version_code = read_repo_version(name, directory)

        entry: dict[str, Any] = {
            "directory": spec["directory"],
            "github": spec.get("github") or f"whisperbook-app/{Path(spec['directory']).name}",
            "commit": commit,
            "branch": branch,
            "dirty": dirty,
        }
        if version is not None:
            entry["version"] = version
        if version_code is not None:
            entry["version_code"] = version_code
        if "binary" in spec:
            entry["binary"] = spec["binary"]
        repositories[name] = entry

    return {
        "schema_version": LOCK_SCHEMA_VERSION,
        "contract_version": workspace["contract_version"],
        "repositories": repositories,
    }


def format_lockfile(lock: dict[str, Any]) -> str:
    return json.dumps(lock, indent=2, sort_keys=True) + "\n"


def verify(
    root: Path = ROOT,
    *,
    ci_only: bool = False,
    strict_clean: bool = False,
    check_head: bool = False,
) -> list[str]:
    """Validate workspace.lock.json against workspace.json and (unless ci_only) sibling checkouts."""
    errors: list[str] = []
    workspace_path = root / "workspace.json"
    lock_path = root / "workspace.lock.json"

    if not workspace_path.is_file():
        return [f"Missing {workspace_path}"]
    if not lock_path.is_file():
        return [f"Missing {lock_path}; run scripts/workspace_lock.py generate --write"]

    workspace = json.loads(workspace_path.read_text(encoding="utf-8"))
    lock = json.loads(lock_path.read_text(encoding="utf-8"))

    if lock.get("schema_version") != LOCK_SCHEMA_VERSION:
        errors.append(
            f"workspace.lock.json: expected schema_version {LOCK_SCHEMA_VERSION}, got {lock.get('schema_version')!r}"
        )

    if lock.get("contract_version") != workspace.get("contract_version"):
        errors.append(
            f"contract_version mismatch: workspace.json has {workspace.get('contract_version')!r}, "
            f"workspace.lock.json has {lock.get('contract_version')!r}"
        )

    ws_repos = workspace.get("repositories", {})
    lock_repos = lock.get("repositories", {})
    if not isinstance(lock_repos, dict):
        return errors + ["workspace.lock.json: repositories must be an object"]

    missing = sorted(set(ws_repos) - set(lock_repos))
    extra = sorted(set(lock_repos) - set(ws_repos))
    if missing:
        errors.append(f"workspace.lock.json missing repositories: {', '.join(missing)}")
    if extra:
        errors.append(f"workspace.lock.json has unknown repositories: {', '.join(extra)}")

    for name in sorted(set(ws_repos) & set(lock_repos)):
        ws_entry = ws_repos[name]
        lock_entry = lock_repos[name]
        if not isinstance(lock_entry, dict):
            errors.append(f"{name}: lock entry must be an object")
            continue

        commit = lock_entry.get("commit")
        if not isinstance(commit, str) or not SHA1_RE.match(commit):
            errors.append(f"{name}: commit must be a 40-char lowercase hex SHA, got {commit!r}")

        github = lock_entry.get("github")
        if not isinstance(github, str) or not GITHUB_RE.match(github):
            errors.append(f"{name}: invalid github slug {github!r}")
        elif "github" in ws_entry and ws_entry["github"] != github:
            errors.append(f"{name}: github mismatch ({ws_entry['github']!r} vs {github!r})")

        if lock_entry.get("directory") != ws_entry.get("directory"):
            errors.append(f"{name}: directory mismatch ({ws_entry.get('directory')!r} vs {lock_entry.get('directory')!r})")

        if "binary" in ws_entry and lock_entry.get("binary") != ws_entry["binary"]:
            errors.append(f"{name}: binary mismatch ({ws_entry['binary']!r} vs {lock_entry.get('binary')!r})")

        if not isinstance(lock_entry.get("dirty"), bool):
            errors.append(f"{name}: dirty must be a boolean")
        elif strict_clean and lock_entry["dirty"]:
            errors.append(f"{name}: lockfile pin recorded dirty=true (commit changes and regenerate)")

        if "version" in ws_entry and lock_entry.get("version") != ws_entry["version"]:
            errors.append(
                f"{name}: version mismatch between workspace.json ({ws_entry['version']!r}) "
                f"and workspace.lock.json ({lock_entry.get('version')!r})"
            )

        if ci_only:
            continue

        directory = (root / ws_entry["directory"]).resolve()
        if not directory.is_dir() or not (directory / ".git").exists():
            errors.append(f"{name}: missing Git repository at {directory}")
            continue

        actual_version, actual_code = read_repo_version(name, directory)
        if actual_version is not None and lock_entry.get("version") != actual_version:
            errors.append(
                f"{name}: checkout version is {actual_version!r}, lockfile pins {lock_entry.get('version')!r}"
            )
        if actual_code is not None and lock_entry.get("version_code") != actual_code:
            errors.append(
                f"{name}: checkout versionCode is {actual_code}, lockfile pins {lock_entry.get('version_code')!r}"
            )
        if check_head:
            head = _git(directory, "rev-parse", "--verify", "HEAD")
            if head != commit:
                errors.append(f"{name}: checkout HEAD is {head}, lockfile pins {commit}")
        if strict_clean and _git(directory, "status", "--porcelain"):
            errors.append(f"{name}: sibling checkout has uncommitted changes")

    return errors


def resolve(name: str, override: str = "", root: Path = ROOT) -> str:
    """Resolve a repository ref: explicit non-empty override (except 'lock'), else locked commit SHA."""
    cleaned = (override or "").strip()
    if cleaned and cleaned.lower() != "lock":
        return cleaned
    lock = load_lockfile(root)
    repos = lock.get("repositories", {})
    if name not in repos:
        raise SystemExit(f"workspace_lock.py: unknown repository {name!r}")
    commit = repos[name].get("commit", "")
    if not isinstance(commit, str) or not SHA1_RE.match(commit):
        raise SystemExit(f"workspace_lock.py: invalid locked commit for {name!r}: {commit!r}")
    return commit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="rune-whisperbook root directory")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Generate workspace.lock.json from sibling checkouts")
    gen.add_argument("--write", action="store_true", help="Write directly to <root>/workspace.lock.json")

    ver = sub.add_parser("verify", help="Verify workspace.lock.json")
    ver.add_argument("--ci", action="store_true", help="Validate lockfile structure without sibling checkouts")
    ver.add_argument("--strict-clean", action="store_true", help="Fail if any repo is marked or observed dirty")
    ver.add_argument("--check-head", action="store_true", help="Fail if any sibling HEAD differs from lockfile")

    res = sub.add_parser("resolve", help="Print resolved ref for one repository")
    res.add_argument("repository", help="Repository key from workspace.lock.json (e.g. android, cast)")
    res.add_argument("--override", default="", help="Optional workflow_dispatch ref override")

    args = parser.parse_args(argv)
    root = args.root.resolve()

    if args.command == "generate":
        payload = format_lockfile(generate(root))
        if args.write:
            (root / "workspace.lock.json").write_text(payload, encoding="utf-8")
            print(f"Wrote {root / 'workspace.lock.json'}")
        else:
            sys.stdout.write(payload)
        return 0

    if args.command == "verify":
        failures = verify(
            root,
            ci_only=args.ci,
            strict_clean=args.strict_clean,
            check_head=args.check_head,
        )
        for failure in failures:
            print(failure, file=sys.stderr)
        print("Workspace lockfile: " + ("FAIL" if failures else "PASS"))
        return 1 if failures else 0

    if args.command == "resolve":
        print(resolve(args.repository, args.override, root))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
