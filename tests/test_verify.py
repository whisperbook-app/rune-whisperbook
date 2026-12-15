"""Portability checks for scripts/verify.py."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify


def test_cargo_home_prefers_env_override(monkeypatch):
    monkeypatch.setenv("CARGO_HOME", "/custom/cargo-home")
    assert verify.cargo_home("document") == "/custom/cargo-home"
    assert verify.cargo_home("voice") == "/custom/cargo-home"


def test_cargo_home_falls_back_to_system_tempdir(monkeypatch, tmp_path):
    monkeypatch.delenv("CARGO_HOME", raising=False)
    monkeypatch.setattr(verify, "ROOT", tmp_path / "rune-whisperbook")
    expected_root = Path(tempfile.gettempdir())
    for owner in ["document", "cast", "voice", "conductor", "companion"]:
        resolved = Path(verify.cargo_home(owner))
        assert resolved == expected_root / f"whisperbook-{owner}-cargo"
