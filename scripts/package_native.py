#!/usr/bin/env python3
"""Package independently built C ABI modules; no shared source dependency."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHERPA_RUNTIME = {
    "libsherpa-onnx-c-api.so": "0eadae93c4d595a26584d7eebde7b397b9a36d01eee3ebc7262e0d34df2fce10",
    "libonnxruntime.so": "33847ad43bffe204699fd4a27f7f3603452a8cdaf2f9a44983a0bc31ffcf2da1",
    "libsherpa-onnx-piper.so": "c85e2382e2ca12b0513826be926eaccfea896b4cbf568182e287671ba526f80d",
}
PIPER_NOTICES = ("SHERPA-ONNX-1.13.8-LICENSE", "PIPER-PHONEMIZE-LICENSE", "ESPEAK-NG-COPYING")


def source_identity(repository: Path) -> dict:
    paths = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                                    cwd=repository).decode().split("\0")
    entries = []
    for relative in sorted(set(paths) - {""}):
        path = repository / relative
        if path.is_file() and not path.is_symlink():
            entries.append({"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    tree = hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    commit = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=repository,
                            capture_output=True, text=True)
    return {"tree_sha256": tree, "commit": commit.stdout.strip() if commit.returncode == 0 else None,
            "dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=repository)),
            "files": entries}


def package(destination: Path) -> dict:
    android = ROOT.parent / "whisperbook-android"
    workspace = json.loads((ROOT / "workspace.json").read_text())
    modules = []
    for owner in ["document", "cast", "voice", "conductor"]:
        repository = ROOT.parent / f"whisperbook-{owner}"
        library = android / "app/src/main/jniLibs/arm64-v8a" / f"libwhisperbook_{owner}.so"
        header = repository / "include" / f"whisperbook_{owner}.h"
        assert library.is_file() and header.is_file(), (library, header)
        files = []
        for source, relative in [(library, f"lib/{library.name}"), (header, f"include/{header.name}"),
                                 (repository / "LICENSE", f"licenses/{owner}.txt")]:
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            data = target.read_bytes()
            files.append({"path": relative, "sha256": hashlib.sha256(data).hexdigest(), "byte_length": len(data)})
        version = tomllib.loads((repository / "Cargo.toml").read_text())["package"]["version"]
        modules.append({"module_id": f"whisperbook-{owner}", "version": version,
                        "c_abi": {"call": f"wb_{owner}_call", "free": f"wb_{owner}_free"},
                        "source": source_identity(repository), "files": files})
    native_dependencies = []
    runtime_notices = []
    native_root = android / "app/src/main/jniLibs/arm64-v8a"
    present = [name for name in SHERPA_RUNTIME if (native_root / name).exists()]
    voice_version = next(m["version"] for m in modules if m["module_id"] == "whisperbook-voice")
    needs_piper = tuple(int(part) for part in voice_version.split(".")[:2]) >= (1, 1)
    required = set(SHERPA_RUNTIME) if needs_piper else set(SHERPA_RUNTIME) - {"libsherpa-onnx-piper.so"}
    if (present or needs_piper) and not required.issubset(present):
        raise ValueError("Incomplete sherpa-onnx native dependency set")
    for name in present:
        source = native_root / name
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != SHERPA_RUNTIME[name]:
            raise ValueError(f"Unpinned sherpa-onnx runtime bytes: {name}")
        relative = "lib/" + name
        (destination / relative).write_bytes(data)
        native_dependencies.append({"path": relative, "sha256": digest, "byte_length": len(data)})
    if native_dependencies:
        notices = ["SHERPA-ONNX-LICENSE"]
        if "libsherpa-onnx-piper.so" in present:
            notices.extend((*PIPER_NOTICES, "piper-sources.json"))
        for name in notices:
            data = (ROOT.parent / "whisperbook-voice/native" / name).read_bytes()
            relative = "licenses/runtime/" + name
            (destination / relative).parent.mkdir(parents=True, exist_ok=True)
            (destination / relative).write_bytes(data)
            runtime_notices.append({"path": relative, "sha256": hashlib.sha256(data).hexdigest(),
                                    "byte_length": len(data)})
    committed = all(module["source"]["commit"] and not module["source"]["dirty"] for module in modules)
    manifest = {"bundle_version": 1,
                "release_status": "local-committed" if committed else "development-uncommitted",
                "contract_version": workspace["contract_version"],
                "target": "aarch64-linux-android", "android_min_api": 26,
                "modules": modules, "native_dependencies": native_dependencies,
                "runtime_notices": runtime_notices}
    if native_dependencies:
        manifest["runtime_provenance"] = {"sherpa_onnx": {"version": "2.0.1",
            "library": "lib/libsherpa-onnx-c-api.so", "shared_onnxruntime": "lib/libonnxruntime.so",
            "source": "https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.1/sherpa-onnx-v2.0.1-android.tar.bz2",
            "archive_sha256": "39003753ec293425ed56723ea9b972b98841a490af3311670c3060548d654330"}}
        if "libsherpa-onnx-piper.so" in present:
            manifest["runtime_provenance"]["piper"] = {
                "version": "1.13.8", "library": "lib/libsherpa-onnx-piper.so",
                "original_filename": "libsherpa-onnx-c-api.so",
                "source": "https://github.com/k2-fsa/sherpa-onnx/releases/download/v1.13.8/sherpa-onnx-v1.13.8-android.tar.bz2",
                "archive_sha256": "2ff63469a71cb6009aa2e3ed5f4a670f8abdcbe4bb9ffd23776afc792a6b4f44",
                "source_commit": "11afbd009a7f8c08f4bcf2fc1b265d0df4670fbf",
                "licenses": ["Apache-2.0", "MIT", "GPL-3.0-or-later"],
                "source_provenance": "licenses/runtime/piper-sources.json",
                "shared_onnxruntime": "lib/libonnxruntime.so",
                "onnxruntime_bytes_match_2_0_1": True}
    destination.mkdir(parents=True, exist_ok=True)
    data = json.dumps(manifest, sort_keys=True, indent=2).encode() + b"\n"
    (destination / "manifest.json").write_bytes(data)
    (destination / "manifest.sha256").write_text(hashlib.sha256(data).hexdigest() + "  manifest.json\n")
    return {"manifest": str(destination / "manifest.json"), "sha256": hashlib.sha256(data).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/releases/android-arm64/1.0.0")
    print(json.dumps(package(parser.parse_args().output.resolve())))
