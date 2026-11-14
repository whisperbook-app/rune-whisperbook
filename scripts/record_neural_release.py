#!/usr/bin/env python3
"""Record the exact independently built development artifacts and their evidence."""
from __future__ import annotations

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

from package_native import ROOT, source_identity


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path: str) -> dict:
    return json.loads((ROOT / path).read_text())


def main() -> None:
    workspace = read("workspace.json")
    repositories = {}
    for owner, entry in workspace["repositories"].items():
        repository = (ROOT / entry["directory"]).resolve()
        identity = source_identity(repository)
        repositories[owner] = {"directory": entry["directory"], "version": entry["version"],
            "branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=repository, text=True).strip(),
            "commit": identity["commit"], "dirty": identity["dirty"],
            "remote_count": len(subprocess.check_output(["git", "remote"], cwd=repository, text=True).splitlines()),
            "source_tree_sha256": identity["tree_sha256"], "source_file_count": len(identity["files"])}
    checks = read("artifacts/checks/report.json")
    assert checks["passed"], "Final repository checks must pass"
    apk = ROOT.parent / "whisperbook-android/app/build/outputs/apk/debug/app-debug.apk"
    bundle = ROOT / "artifacts/releases/android-arm64/0.1.0-neural-dev/manifest.json"
    cast_config = json.loads(subprocess.check_output(
        [str(ROOT.parent / "whisperbook-cast/target/release/whisperbook-cast"), "neural-config"], text=True))
    with zipfile.ZipFile(apk) as archive:
        libraries = {name: hashlib.sha256(archive.read(name)).hexdigest()
                     for name in archive.namelist() if name.startswith("lib/") and name.endswith(".so")}
    evidence_paths = ["artifacts/neural-cast-final/report.json", "artifacts/neural-cast-name-context/report.json",
        "artifacts/neural-pipeline/en/report.json", "artifacts/neural-pipeline/fr/report.json",
        "artifacts/neural-final-authority/en/report.json", "artifacts/neural-final-authority/fr/report.json",
        "artifacts/neural-android/final-apk-manifest.json", "artifacts/neural-android/root-final-runtime-check.json",
        "artifacts/neural-android/physical-silent-v2-apk.json", "artifacts/neural-android/physical-silent-v2-metrics.json",
        "artifacts/neural-android/final-targeted-emulator.txt"]
    for path in evidence_paths:
        assert (ROOT / path).is_file(), path
    record = {"record_version": 1, "status": "development-uncommitted", "date": "2026-11-14",
        "repositories": repositories, "cast_configuration": cast_config,
        "cast_pack": json.loads((ROOT.parent / "whisperbook-cast/models/neural-qwen3-4b-instruct-q4-v2.json").read_text()),
        "voice_pack": json.loads((ROOT.parent / "whisperbook-voice/models/supertonic3-int8-2026-05-11.json").read_text()),
        "checks": {"path": "artifacts/checks/report.json", "sha256": digest(ROOT / "artifacts/checks/report.json"), "passed": True},
        "evidence": [{"path": path, "sha256": digest(ROOT / path)} for path in evidence_paths],
        "semantic_evaluation": {"development": read(evidence_paths[0])["summary"],
                                "contextual_names": read(evidence_paths[1])["summary"],
                                "general_accuracy_claim": False, "neural_cast_default": False},
        "apk": {"path": "../whisperbook-android/app/build/outputs/apk/debug/app-debug.apk",
                "sha256": digest(apk), "byte_length": apk.stat().st_size,
                "application_id": "com.whisperbook.modular.debug", "packaged_native_sha256": libraries},
        "native_bundle": {"path": str(bundle.relative_to(ROOT)), "sha256": digest(bundle)}}
    target = ROOT / "docs/releases/neural-2026-11-14.json"
    target.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"record": str(target), "apk_sha256": record["apk"]["sha256"]}))


if __name__ == "__main__":
    main()
