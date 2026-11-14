"""Verify artifact-only Android assembly rejects corruption before mutation."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("tampered", ["module", "runtime"])
def test_corrupt_bundle_cannot_partially_replace_installed_modules(tmp_path, tampered):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    destination = tmp_path / "installed"
    destination.mkdir()
    modules = []
    for owner in ["document", "cast", "voice", "conductor"]:
        filename = f"libwhisperbook_{owner}.so"
        data = ("fixture-" + owner).encode()
        (bundle / filename).write_bytes(data)
        (destination / filename).write_bytes(b"existing")
        modules.append({"module_id": f"whisperbook-{owner}", "files": [{"path": "lib/" + filename,
                         "byte_length": len(data), "sha256": hashlib.sha256(data).hexdigest()}]})
    (bundle / "lib").mkdir()
    for library in bundle.glob("*.so"):
        library.rename(bundle / "lib" / library.name)
    runtime = b"runtime fixture"
    (bundle / "lib/libonnxruntime.so").write_bytes(runtime)
    (destination / "libonnxruntime.so").write_bytes(b"existing")
    dependencies = [{"path": "lib/libonnxruntime.so", "byte_length": len(runtime),
                     "sha256": hashlib.sha256(runtime).hexdigest()}]
    manifest = bundle / "manifest.json"
    manifest.write_text(json.dumps({"bundle_version": 1, "target": "aarch64-linux-android",
                                    "contract_version": "1.0.0", "modules": modules,
                                    "native_dependencies": dependencies}))
    trusted = hashlib.sha256(manifest.read_bytes()).hexdigest()
    corrupt = "libwhisperbook_conductor.so" if tampered == "module" else "libonnxruntime.so"
    (bundle / "lib" / corrupt).write_bytes(b"tampered")
    result = subprocess.run([sys.executable, str(ROOT.parent / "whisperbook-android/scripts/install-native.py"),
        str(manifest), "--sha256", trusted, "--destination", str(destination)], capture_output=True, text=True)
    assert result.returncode != 0
    assert "mismatch" in result.stderr
    assert all(p.read_bytes() == b"existing" for p in destination.iterdir())
