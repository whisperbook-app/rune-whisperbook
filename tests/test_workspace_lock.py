"""Unit tests for scripts/workspace_lock.py (standalone, no network required)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import workspace_lock  # noqa: E402


def _init_git_repo(path: Path, files: dict[str, str], *, leave_dirty: bool = False) -> str:
    path.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        target = path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=path, check=True, capture_output=True)
    if leave_dirty:
        (path / "uncommitted.txt").write_text("dirty\n", encoding="utf-8")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip()


def _make_workspace(tmp_path: Path, *, dirty_cast: bool = False) -> tuple[Path, dict[str, str]]:
    root = tmp_path / "rune-whisperbook"
    root.mkdir()
    shas = {
        "contracts": _init_git_repo(tmp_path / "whisperbook-contracts", {"VERSION": "2.0.0\n"}),
        "cast": _init_git_repo(
            tmp_path / "whisperbook-cast",
            {"Cargo.toml": '[package]\nname = "whisperbook-cast"\nversion = "2.1.0"\n'},
            leave_dirty=dirty_cast,
        ),
        "android": _init_git_repo(
            tmp_path / "whisperbook-android",
            {
                "app/build.gradle.kts": (
                    'android { defaultConfig { applicationId = "com.whisperbook.modular"\n'
                    '    versionCode = 141\n    versionName = "2.0.0"\n} }\n'
                )
            },
        ),
        "speaker_model": _init_git_repo(
            tmp_path / "whisperbook-speaker-model",
            {"pyproject.toml": "[tool.pytest.ini_options]\ntestpaths = ['tests']\n"},
        ),
    }
    workspace = {
        "schema_version": 1,
        "release_status": "candidate-validation",
        "contract_version": "2.0.0",
        "repositories": {
            "contracts": {
                "directory": "../whisperbook-contracts",
                "github": "whisperbook-app/whisperbook-contracts",
                "version": "2.0.0",
            },
            "cast": {
                "directory": "../whisperbook-cast",
                "github": "whisperbook-app/whisperbook-cast",
                "version": "2.1.0",
                "binary": "whisperbook-cast",
            },
            "android": {
                "directory": "../whisperbook-android",
                "github": "whisperbook-app/whisperbook-android",
                "version": "2.0.0",
            },
            "speaker_model": {
                "directory": "../whisperbook-speaker-model",
                "github": "whisperbook-app/whisperbook-speaker-model",
            },
        },
    }
    (root / "workspace.json").write_text(json.dumps(workspace, indent=2) + "\n", encoding="utf-8")
    return root, shas


def test_generate_and_verify_clean_workspace(tmp_path):
    root, shas = _make_workspace(tmp_path)
    lock = workspace_lock.generate(root)
    (root / "workspace.lock.json").write_text(workspace_lock.format_lockfile(lock), encoding="utf-8")

    assert lock["contract_version"] == "2.0.0"
    assert lock["repositories"]["contracts"]["commit"] == shas["contracts"]
    assert lock["repositories"]["cast"]["version"] == "2.1.0"
    assert lock["repositories"]["android"]["version"] == "2.0.0"
    assert lock["repositories"]["android"]["version_code"] == 141
    assert "version" not in lock["repositories"]["speaker_model"]
    assert all(entry["dirty"] is False for entry in lock["repositories"].values())

    assert workspace_lock.verify(root, ci_only=True, strict_clean=True) == []
    assert workspace_lock.verify(root, ci_only=False, strict_clean=True, check_head=True) == []


def test_verify_detects_dirty_repo_when_strict_clean(tmp_path):
    root, _ = _make_workspace(tmp_path, dirty_cast=True)
    lock = workspace_lock.generate(root)
    (root / "workspace.lock.json").write_text(workspace_lock.format_lockfile(lock), encoding="utf-8")

    assert lock["repositories"]["cast"]["dirty"] is True
    assert workspace_lock.verify(root, ci_only=True, strict_clean=False) == []
    strict_errors = workspace_lock.verify(root, ci_only=True, strict_clean=True)
    assert any("cast" in err and "dirty=true" in err for err in strict_errors)


def test_verify_catches_tampered_sha_and_version_drift(tmp_path):
    root, _ = _make_workspace(tmp_path)
    lock = workspace_lock.generate(root)
    lock["repositories"]["cast"]["commit"] = "not-a-sha"
    lock["repositories"]["android"]["version"] = "1.9.9"
    (root / "workspace.lock.json").write_text(workspace_lock.format_lockfile(lock), encoding="utf-8")

    errors = workspace_lock.verify(root, ci_only=True)
    assert any("cast" in err and "40-char" in err for err in errors)
    assert any("android" in err and "version mismatch" in err for err in errors)


def test_resolve_returns_locked_sha_or_override(tmp_path):
    root, shas = _make_workspace(tmp_path)
    lock = workspace_lock.generate(root)
    (root / "workspace.lock.json").write_text(workspace_lock.format_lockfile(lock), encoding="utf-8")

    assert workspace_lock.resolve("android", "", root=root) == shas["android"]
    assert workspace_lock.resolve("android", "  ", root=root) == shas["android"]
    assert workspace_lock.resolve("android", "lock", root=root) == shas["android"]
    assert workspace_lock.resolve("android", "feature/v2", root=root) == "feature/v2"

    with pytest.raises(SystemExit, match="unknown repository"):
        workspace_lock.resolve("nonexistent", "", root=root)


def test_real_workspace_lockfile_passes_ci_verification():
    assert workspace_lock.verify(workspace_lock.ROOT, ci_only=True) == []
