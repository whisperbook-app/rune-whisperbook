"""A composed release retains tested module identities across unrelated source changes."""
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_native


def released_base(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    modules = []
    for owner in ["document", "cast", "voice", "conductor"]:
        relative = f"lib/libwhisperbook_{owner}.so"
        target = base / relative
        target.parent.mkdir(exist_ok=True)
        data = f"released-{owner}".encode()
        target.write_bytes(data)
        modules.append({"module_id": f"whisperbook-{owner}", "version": "1.0.0",
                        "source": {"commit": f"pinned-{owner}", "dirty": False},
                        "files": [{"path": relative, "byte_length": len(data),
                                   "sha256": hashlib.sha256(data).hexdigest()}]})
    manifest = base / "manifest.json"
    manifest.write_text(json.dumps({"bundle_version": 1, "contract_version": "1.1.0",
                                   "target": "aarch64-linux-android", "modules": modules}))
    return manifest, hashlib.sha256(manifest.read_bytes()).hexdigest()


@pytest.mark.parametrize("tamper", ["manifest", "file"])
def test_composition_checks_trusted_base_before_creating_output(tmp_path, tamper):
    manifest, digest = released_base(tmp_path)
    if tamper == "manifest":
        manifest.write_bytes(manifest.read_bytes() + b" ")
    else:
        (manifest.parent / "lib/libwhisperbook_voice.so").write_bytes(b"changed")
    output = tmp_path / "out"
    with pytest.raises(ValueError, match="mismatch"):
        package_native.compose(output, manifest, digest, ["conductor"])
    assert not output.exists()


def test_only_selected_module_uses_current_source_and_built_bytes(tmp_path, monkeypatch):
    manifest, digest = released_base(tmp_path)
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "workspace.json").write_text(json.dumps({"contract_version": "1.2.0"}))
    conductor = tmp_path / "whisperbook-conductor"
    (conductor / "include").mkdir(parents=True)
    (conductor / "include/whisperbook_conductor.h").write_bytes(b"released-c-abi")
    (conductor / "LICENSE").write_bytes(b"license")
    (conductor / "Cargo.toml").write_text('[package]\nversion = "1.1.0"\n')
    native = tmp_path / "whisperbook-android/app/src/main/jniLibs/arm64-v8a"
    native.mkdir(parents=True)
    (native / "libwhisperbook_conductor.so").write_bytes(b"new-conductor")
    monkeypatch.setattr(package_native, "ROOT", root)
    calls = []

    def identity(repository):
        calls.append(repository)
        return {"commit": "new-core-commit", "dirty": False}

    monkeypatch.setattr(package_native, "source_identity", identity)
    output = tmp_path / "out"
    package_native.compose(output, manifest, digest, ["conductor"])
    result = json.loads((output / "manifest.json").read_text())
    baseline = json.loads(manifest.read_text())
    assert result["modules"][:3] == baseline["modules"][:3]
    assert result["modules"][3]["version"] == "1.1.0"
    assert result["modules"][3]["source"]["commit"] == "new-core-commit"
    assert calls == [conductor]
    assert (output / "lib/libwhisperbook_voice.so").read_bytes() == b"released-voice"
    assert (output / "lib/libwhisperbook_conductor.so").read_bytes() == b"new-conductor"
    assert result["base_bundle"] == {"sha256": digest, "replaced_modules": ["conductor"]}
    assert result["release_status"] == "local-committed"
    assert result["contract_version"] == "1.2.0"


def test_composition_rejects_symlink_ancestor_in_base_bundle(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    base = tmp_path / "base"
    base.mkdir()
    modules = []
    for owner in ["document", "cast", "voice", "conductor"]:
        relative = f"lib/libwhisperbook_{owner}.so"
        data = f"released-{owner}".encode()
        (outside / f"libwhisperbook_{owner}.so").write_bytes(data)
        modules.append({"module_id": f"whisperbook-{owner}", "version": "1.0.0",
                        "source": {"commit": f"pinned-{owner}", "dirty": False},
                        "files": [{"path": relative, "byte_length": len(data),
                                   "sha256": hashlib.sha256(data).hexdigest()}]})
    (base / "lib").symlink_to(outside)
    manifest = base / "manifest.json"
    manifest.write_text(json.dumps({"bundle_version": 1, "contract_version": "1.1.0",
                                   "target": "aarch64-linux-android", "modules": modules}))
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    output = tmp_path / "out"
    with pytest.raises(ValueError, match="symlink"):
        package_native.compose(output, manifest, digest, ["conductor"])
    assert not output.exists()


def test_package_raises_explicit_error_when_library_or_header_missing(tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "workspace.json").write_text(json.dumps({"contract_version": "1.2.0"}))
    monkeypatch.setattr(package_native, "ROOT", root)
    with pytest.raises(FileNotFoundError, match="Missing native library"):
        package_native.package(tmp_path / "out")

    native = tmp_path / "whisperbook-android/app/src/main/jniLibs/arm64-v8a"
    native.mkdir(parents=True)
    (native / "libwhisperbook_document.so").write_bytes(b"lib")
    with pytest.raises(FileNotFoundError, match="Missing C ABI header"):
        package_native.package(tmp_path / "out")
