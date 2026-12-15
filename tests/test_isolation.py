"""Unit tests for scripts/check_isolation.py (ADR 0007 + ADR 0023 guardrails)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_isolation  # noqa: E402


def _make_isolation_workspace(tmp_path: Path) -> Path:
    root = tmp_path / "rune-whisperbook"
    root.mkdir()
    for name in ("contracts", "document", "cast"):
        repo = tmp_path / f"whisperbook-{name}"
        (repo / ".git").mkdir(parents=True)
    workspace = {
        "schema_version": 1,
        "contract_version": "2.0.0",
        "repositories": {
            "contracts": {"directory": "../whisperbook-contracts"},
            "document": {"directory": "../whisperbook-document"},
            "cast": {"directory": "../whisperbook-cast"},
        },
    }
    (root / "workspace.json").write_text(json.dumps(workspace), encoding="utf-8")
    return root


def test_allows_clean_whisperbook_wire_crate_and_processor_dependency(tmp_path):
    root = _make_isolation_workspace(tmp_path)
    wire = tmp_path / "whisperbook-contracts/rust/whisperbook-wire"
    wire.mkdir(parents=True)
    (wire / "Cargo.toml").write_text(
        '[package]\nname = "whisperbook-wire"\nversion = "2.0.0"\n\n'
        '[dependencies]\nserde = "1"\nserde_json = "1"\nsha2 = { version = "0.10", features = ["asm"] }\n',
        encoding="utf-8",
    )
    (tmp_path / "whisperbook-document/Cargo.toml").write_text(
        '[package]\nname = "whisperbook-document"\nversion = "2.0.0"\n\n'
        '[dependencies]\nwhisperbook-wire = { path = "../whisperbook-contracts/rust/whisperbook-wire" }\n',
        encoding="utf-8",
    )
    assert check_isolation.check(root) == []


def test_rejects_sibling_processor_dependency(tmp_path):
    root = _make_isolation_workspace(tmp_path)
    (tmp_path / "whisperbook-cast/Cargo.toml").write_text(
        '[package]\nname = "whisperbook-cast"\nversion = "2.0.0"\n\n'
        '[dependencies]\nwhisperbook-document = { path = "../whisperbook-document" }\n',
        encoding="utf-8",
    )
    errors = check_isolation.check(root)
    assert any("whisperbook-document" in err for err in errors)


def test_rejects_heavy_runtime_or_db_dep_inside_whisperbook_wire(tmp_path):
    root = _make_isolation_workspace(tmp_path)
    wire = tmp_path / "whisperbook-contracts/rust/whisperbook-wire"
    wire.mkdir(parents=True)
    (wire / "Cargo.toml").write_text(
        '[package]\nname = "whisperbook-wire"\nversion = "2.0.0"\n\n'
        '[dependencies]\nrusqlite = "0.32"\nwhisperbook-cast = "1.0"\n',
        encoding="utf-8",
    )
    errors = check_isolation.check(root)
    assert any("rusqlite" in err for err in errors)
    assert any("whisperbook-cast" in err for err in errors)


def test_rejects_root_cargo_toml_in_contracts(tmp_path):
    root = _make_isolation_workspace(tmp_path)
    (tmp_path / "whisperbook-contracts/Cargo.toml").write_text('[package]\nname = "bad"\n', encoding="utf-8")
    errors = check_isolation.check(root)
    assert any("Cargo.toml" in err for err in errors)
