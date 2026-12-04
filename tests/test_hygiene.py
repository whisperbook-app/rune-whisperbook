"""Unit tests for scripts/check_hygiene.py (secrets, keystores, ADR links, lockfile)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_hygiene  # noqa: E402


def _make_clean_repo(tmp_path: Path) -> Path:
    root = tmp_path / "rune-whisperbook"
    (root / "docs/adr").mkdir(parents=True)
    (root / "docs/plan").mkdir(parents=True)
    (root / "docs/adr/0001-sample.md").write_text("# ADR 1\n", encoding="utf-8")
    (root / "docs/plan/design.md").write_text("See [ADR 1](../adr/0001-sample.md).\n", encoding="utf-8")
    ws = {
        "schema_version": 1,
        "contract_version": "2.0.0",
        "repositories": {
            "contracts": {"directory": "../whisperbook-contracts", "github": "whisperbook-app/whisperbook-contracts", "version": "2.0.0"}
        },
    }
    lock = {
        "schema_version": 1,
        "contract_version": "2.0.0",
        "repositories": {
            "contracts": {
                "directory": "../whisperbook-contracts",
                "github": "whisperbook-app/whisperbook-contracts",
                "version": "2.0.0",
                "commit": "a" * 40,
                "branch": "main",
                "dirty": False,
            }
        },
    }
    (root / "workspace.json").write_text(json.dumps(ws), encoding="utf-8")
    (root / "workspace.lock.json").write_text(json.dumps(lock), encoding="utf-8")
    subprocess.run(["git", "init", "-b", "main"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True, capture_output=True)
    return root


def test_clean_repo_passes_strict_hygiene(tmp_path):
    root = _make_clean_repo(tmp_path)
    errors, warnings = check_hygiene.check(root, ci_only=True, strict_keystores=True)
    assert errors == []
    assert warnings == []


def test_detects_untracked_keystore_strict_vs_warn(tmp_path):
    root = _make_clean_repo(tmp_path)
    (root / "whisperbook-upload.jks").write_bytes(b"fake-keystore")

    strict_errors, _ = check_hygiene.check(root, ci_only=True, strict_keystores=True)
    assert any("whisperbook-upload.jks" in err for err in strict_errors)

    warn_errors, warnings = check_hygiene.check(root, ci_only=True, strict_keystores=False)
    assert warn_errors == []
    assert any("whisperbook-upload.jks" in warn for warn in warnings)


def test_detects_tracked_secret_even_in_warn_mode(tmp_path):
    root = _make_clean_repo(tmp_path)
    (root / "service-account-play.json").write_text("{}\n", encoding="utf-8")
    subprocess.run(["git", "add", "service-account-play.json"], cwd=root, check=True, capture_output=True)

    errors, _ = check_hygiene.check(root, ci_only=True, strict_keystores=False)
    assert any("tracked secret/signing file" in err for err in errors)


def test_detects_broken_doc_link(tmp_path):
    root = _make_clean_repo(tmp_path)
    (root / "docs/plan/design.md").write_text("See [Missing](../adr/9999-missing.md).\n", encoding="utf-8")

    errors, _ = check_hygiene.check(root, ci_only=True, strict_keystores=True)
    assert any("broken relative link" in err and "9999-missing.md" in err for err in errors)


def test_real_repo_has_zero_tracked_secrets_and_valid_doc_links():
    assert check_hygiene.check_tracked_secrets(check_hygiene.ROOT) == []
    assert check_hygiene.check_doc_links(check_hygiene.ROOT) == []
