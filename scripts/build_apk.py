#!/usr/bin/env python3
"""Build a Whisperbook debug APK or Play release bundle from the sibling checkouts, every native library verified.

Cross-compiles the four processor libraries for aarch64-linux-android, installs the checksum-pinned sherpa-onnx
runtime, packages the native bundle and installs it back through Android's own installer, runs Gradle, then checks
that the APK (or, with --release, the Android App Bundle) carries exactly those bytes. Without --qnn-sdk and
--qairt-from, Cast is built without its NPU and GPU speaker-ranker paths and the package carries no QAIRT libraries;
the CPU ranker and every other pack still work.

    uv run python scripts/build_apk.py --output artifacts/apk --android-sdk "$ANDROID_HOME"
    WHISPERBOOK_UPLOAD_STORE_PASSWORD=... uv run python scripts/build_apk.py --release \
        --sign-keystore upload.jks --sign-alias upload --output artifacts/play

A release build needs npu.request.email in whisperbook-android/local.properties (the Gradle file refuses one
without it). Signing passwords are read from WHISPERBOOK_UPLOAD_STORE_PASSWORD and, if the key has its own,
WHISPERBOOK_UPLOAD_KEY_PASSWORD; they never appear on a command line.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_native  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OWNERS = ("document", "cast", "voice", "conductor")
TARGET = "aarch64-linux-android"
NDK_VERSION = "27.1.12297006"
API_LEVEL = 26
ABI_LIBS = Path("app/src/main/jniLibs/arm64-v8a")
# Build type: (Gradle task, package Gradle writes, its native-library folder, file extension).
OUTPUTS = {
    "debug": (":app:assembleDebug", Path("app/build/outputs/apk/debug/app-debug.apk"), "lib/arm64-v8a/", "apk"),
    "release": (":app:bundleRelease", Path("app/build/outputs/bundle/release/app-release.aab"),
                "base/lib/arm64-v8a/", "aab"),
}
STORE_PASSWORD = "WHISPERBOOK_UPLOAD_STORE_PASSWORD"
KEY_PASSWORD = "WHISPERBOOK_UPLOAD_KEY_PASSWORD"
BRIDGE = "libwhisperbook_bridge.so"
SHERPA_RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
# Release archive: (archive SHA-256, {library inside .../arm64-v8a/: name installed in the APK}).
# The archive digests are the ones package_native.py records as runtime provenance.
RUNTIME_ARCHIVES = {
    "v2.0.1/sherpa-onnx-v2.0.1-android.tar.bz2": (
        "39003753ec293425ed56723ea9b972b98841a490af3311670c3060548d654330",
        {"libsherpa-onnx-c-api.so": "libsherpa-onnx-c-api.so", "libonnxruntime.so": "libonnxruntime.so"}),
    "v1.13.8/sherpa-onnx-v1.13.8-android.tar.bz2": (
        "2ff63469a71cb6009aa2e3ed5f4a670f8abdcbe4bb9ffd23776afc792a6b4f44",
        {"libsherpa-onnx-c-api.so": "libsherpa-onnx-piper.so"}),
}
CAST_REFUSALS = {unit: f"this build of Cast has no {unit} path".encode() for unit in ("NPU", "GPU")}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def host_tag(system: str | None = None) -> str:
    """The NDK's prebuilt toolchain folder; macOS hosts use darwin-x86_64 on Apple silicon too."""
    system = system or platform.system()
    tags = {"Darwin": "darwin-x86_64", "Linux": "linux-x86_64"}
    if system not in tags:
        raise SystemExit(f"build_apk.py: no NDK toolchain for host {system}")
    return tags[system]


def cargo_environment(sdk: Path, qnn_sdk: Path | None, system: str | None = None) -> dict[str, str]:
    """The same cross-compilation settings as whisperbook-android/scripts/build-native.sh, host-independent."""
    ndk = sdk / "ndk" / NDK_VERSION
    bin_dir = ndk / "toolchains/llvm/prebuilt" / host_tag(system) / "bin"
    clang = bin_dir / f"{TARGET}{API_LEVEL}-clang"
    if not clang.is_file():
        raise SystemExit(f"build_apk.py: no NDK {NDK_VERSION} clang at {clang}")
    env = dict(os.environ)
    env.update({
        "CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER": str(clang),
        "CARGO_TARGET_AARCH64_LINUX_ANDROID_RUSTFLAGS":
            "-C link-arg=-Wl,-z,max-page-size=16384 -C link-arg=-Wl,-z,common-page-size=16384",
        "CC_aarch64_linux_android": str(clang),
        "CXX_aarch64_linux_android": str(bin_dir / f"{TARGET}{API_LEVEL}-clang++"),
        "AR_aarch64_linux_android": str(bin_dir / "llvm-ar"),
        "ANDROID_NDK_HOME": str(ndk), "ANDROID_NDK_ROOT": str(ndk), "ANDROID_API_LEVEL": str(API_LEVEL),
        "ANDROID_HOME": str(sdk), "ANDROID_SDK_ROOT": str(sdk),
    })
    env.pop("QNN_SDK_ROOT", None)  # A shell's QNN_SDK_ROOT may name another SDK; only --qnn-sdk counts.
    if qnn_sdk:
        env["QNN_SDK_ROOT"] = str(qnn_sdk)
    command_line_tools = Path("/Library/Developer/CommandLineTools/usr/lib")
    if (system or platform.system()) == "Darwin" and command_line_tools.is_dir():
        env.setdefault("LIBCLANG_PATH", str(command_line_tools))
    return env


def build_module(owner: str, repository: Path, env: dict[str, str], with_qairt: bool,
                 target_root: Path | None) -> Path:
    command = ["cargo", "build", "--locked", "--release", "--target", TARGET, "--lib",
               "--manifest-path", str(repository / "Cargo.toml")]
    if owner == "cast" and with_qairt:
        command += ["--features", "htp,gpu"]
    module_env = dict(env)
    target_dir = repository / "target"
    if target_root:
        target_dir = target_root / owner
        module_env["CARGO_TARGET_DIR"] = str(target_dir)
    print(f"build_apk.py: building {owner}", flush=True)
    subprocess.run(command, env=module_env, check=True)
    library = target_dir / TARGET / "release" / f"libwhisperbook_{owner}.so"
    if not library.is_file():
        raise SystemExit(f"build_apk.py: cargo left no {library}")
    if owner == "cast" and with_qairt:
        missing = missing_cast_paths(library.read_bytes())
        if missing:
            raise SystemExit(f"build_apk.py: {library} has no {' or '.join(missing)} path")
    return library


def missing_cast_paths(library: bytes) -> list[str]:
    """A path left out still compiles; Cast then carries its own refusal text for that path."""
    return [unit for unit, refusal in CAST_REFUSALS.items() if refusal in library]


def extract_arm64(archive: Path, members: dict[str, str]) -> dict[str, bytes]:
    """Read named arm64-v8a libraries straight from a release archive, without extracting anything to disk."""
    found: dict[str, list[bytes]] = {name: [] for name in members.values()}
    with tarfile.open(archive, "r:*") as tar:
        for member in tar:
            path = Path(member.name)
            if member.isfile() and path.parent.name == "arm64-v8a" and path.name in members:
                found[members[path.name]].append(tar.extractfile(member).read())
    for name, copies in found.items():
        if len(copies) != 1:
            raise SystemExit(f"build_apk.py: {archive.name} holds {len(copies)} arm64-v8a copies for {name}")
    return {name: copies[0] for name, copies in found.items()}


def pinned_runtime(name: str, data: bytes) -> bytes:
    expected = package_native.SHERPA_RUNTIME.get(name)
    if expected is None or sha256(data) != expected:
        raise SystemExit(f"build_apk.py: {name} does not match its sherpa-onnx pin")
    return data


def fetch(url: str, destination: Path, expected: str) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.is_file():
        part = destination.with_name(destination.name + ".part")
        print(f"build_apk.py: downloading {url}", flush=True)
        urllib.request.urlretrieve(url, part)
        part.replace(destination)
    if file_sha256(destination) != expected:
        destination.unlink()
        raise SystemExit(f"build_apk.py: {destination.name} does not match its archive pin")
    return destination


def runtime_libraries(runtime_from: Path | None, cache: Path) -> dict[str, bytes]:
    if runtime_from:
        return {name: pinned_runtime(name, (runtime_from / name).read_bytes())
                for name in package_native.SHERPA_RUNTIME}
    libraries = {}
    for release, (archive_sha, members) in RUNTIME_ARCHIVES.items():
        archive = fetch(SHERPA_RELEASES + release, cache / Path(release).name, archive_sha)
        libraries.update({name: pinned_runtime(name, data)
                          for name, data in extract_arm64(archive, members).items()})
    return libraries


def gradle_identity(build_file: str) -> tuple[str, str, int]:
    """(applicationId, versionName, versionCode) from app/build.gradle.kts."""
    found = [re.search(pattern, build_file) for pattern in
             (r'applicationId\s*=\s*"([^"]+)"', r'versionName\s*=\s*"([^"]+)"', r"versionCode\s*=\s*(\d+)")]
    if not all(found):
        raise SystemExit("build_apk.py: no applicationId/versionName/versionCode in app/build.gradle.kts")
    return found[0].group(1), found[1].group(1), int(found[2].group(1))


def check_package(package: Path, expected: dict[str, str], prefix: str = "lib/arm64-v8a/") -> None:
    """Every installed library must ship byte for byte, and the CMake bridge must be there too."""
    with zipfile.ZipFile(package) as archive:
        names = set(archive.namelist())
        problems = []
        for name, digest in sorted(expected.items()):
            entry = prefix + name
            if entry not in names:
                problems.append(f"missing {entry}")
            elif sha256(archive.read(entry)) != digest:
                problems.append(f"changed {entry}")
        if prefix + BRIDGE not in names:
            problems.append(f"missing {prefix}{BRIDGE}")
    if problems:
        raise SystemExit(f"build_apk.py: {package.name} check failed: " + "; ".join(problems))


def jarsigner() -> str:
    java_home = os.environ.get("JAVA_HOME")
    candidate = Path(java_home) / "bin/jarsigner" if java_home else None
    found = str(candidate) if candidate and candidate.is_file() else shutil.which("jarsigner")
    if not found:
        raise SystemExit("build_apk.py: no jarsigner (set JAVA_HOME to a JDK)")
    return found


def sign_bundle(bundle: Path, keystore: Path, alias: str) -> None:
    """Sign an App Bundle with the Play upload key; Play re-signs it with the app signing key."""
    if not os.environ.get(STORE_PASSWORD):
        raise SystemExit(f"build_apk.py: set {STORE_PASSWORD} to sign the bundle")
    command = [jarsigner(), "-keystore", str(keystore), "-storepass:env", STORE_PASSWORD,
               "-sigalg", "SHA256withRSA", "-digestalg", "SHA-256"]
    if os.environ.get(KEY_PASSWORD):
        command += ["-keypass:env", KEY_PASSWORD]
    subprocess.run([*command, str(bundle), alias], check=True)
    verified = subprocess.run([jarsigner(), "-verify", str(bundle)], capture_output=True, text=True)
    if verified.returncode != 0 or "jar verified." not in verified.stdout:
        raise SystemExit(f"build_apk.py: {bundle.name} signature does not verify:\n{verified.stdout}{verified.stderr}")


def refuse_populated(native_dir: Path) -> None:
    installed = sorted(p.name for p in native_dir.glob("*.so")) if native_dir.is_dir() else []
    if installed:
        raise SystemExit(f"build_apk.py: {native_dir} already holds {len(installed)} libraries "
                         "(possibly a QAIRT build); pass --replace-installed to overwrite them")


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/apk")
    parser.add_argument("--android-sdk", type=Path,
                        default=os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT"))
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache/apk-runtime",
                        help="where downloaded sherpa-onnx archives are kept")
    parser.add_argument("--runtime-from", type=Path,
                        help="take the pinned sherpa-onnx libraries from this folder instead of downloading")
    parser.add_argument("--cargo-target-root", type=Path,
                        help="build each module in <root>/<module> instead of its repository's target folder")
    parser.add_argument("--qnn-sdk", type=Path, help="QAIRT SDK whose QNN headers Cast's NPU/GPU paths compile against")
    parser.add_argument("--qairt-from", type=Path, nargs="+", help="folders holding the five pinned QAIRT libraries")
    parser.add_argument("--replace-installed", action="store_true",
                        help="overwrite libraries already in whisperbook-android's jniLibs")
    parser.add_argument("--release", action="store_true", help="build the Play release bundle (.aab), not a debug APK")
    parser.add_argument("--sign-keystore", type=Path, help="Play upload keystore that signs the release bundle")
    parser.add_argument("--sign-alias", help="the upload key's alias in --sign-keystore")
    args = parser.parse_args(argv)
    if bool(args.qnn_sdk) != bool(args.qairt_from):
        parser.error("--qnn-sdk and --qairt-from go together: Cast's NPU/GPU paths need the QAIRT libraries")
    if bool(args.sign_keystore) != bool(args.sign_alias):
        parser.error("--sign-keystore and --sign-alias go together")
    if args.sign_keystore and not args.release:
        parser.error("only a --release bundle is signed with the upload key")
    if not args.android_sdk:
        parser.error("--android-sdk (or ANDROID_HOME) is required")
    with_qairt = bool(args.qnn_sdk)

    android = ROOT.parent / "whisperbook-android"
    repositories = {owner: ROOT.parent / f"whisperbook-{owner}" for owner in OWNERS}
    for repository in [android, *repositories.values()]:
        if not repository.is_dir():
            raise SystemExit(f"build_apk.py: missing sibling checkout {repository}")
    native_dir = android / ABI_LIBS
    if not args.replace_installed:
        refuse_populated(native_dir)
    # Recorded before the build: installing the bundle adds jniLibs/release-manifest.json to the tree.
    android_source = package_native.source_identity(android)
    android_source.pop("files")

    env = cargo_environment(args.android_sdk.resolve(), args.qnn_sdk.resolve() if args.qnn_sdk else None)
    target_root = args.cargo_target_root.resolve() if args.cargo_target_root else None
    built = {owner: build_module(owner, repository, env, with_qairt, target_root)
             for owner, repository in repositories.items()}
    runtime = runtime_libraries(args.runtime_from.resolve() if args.runtime_from else None, args.cache.resolve())

    native_dir.mkdir(parents=True, exist_ok=True)
    for library in built.values():
        (native_dir / library.name).write_bytes(library.read_bytes())
    for name, data in runtime.items():
        (native_dir / name).write_bytes(data)

    # Package the bundle, then install it the way a release is installed: Android verifies every byte.
    output = args.output.resolve()
    bundle = output / "native-bundle"
    if bundle.exists():
        raise SystemExit(f"build_apk.py: {bundle} already exists; choose an empty --output")
    packaged = package_native.package(bundle)
    subprocess.run([sys.executable, str(android / "scripts/install-native.py"), packaged["manifest"],
                    "--sha256", packaged["sha256"]], check=True)
    if with_qairt:
        subprocess.run([sys.executable, str(android / "scripts/install-qairt.py"), "--from",
                        *map(str, args.qairt_from)], check=True)

    build_type = "release" if args.release else "debug"
    task, built_package, prefix, extension = OUTPUTS[build_type]
    subprocess.run(["./gradlew", task, "--console=plain"], cwd=android, env=env, check=True)
    package = android / built_package
    libraries = {path.name: file_sha256(path) for path in sorted(native_dir.glob("*.so"))}
    check_package(package, libraries, prefix)

    application_id, version, code = gradle_identity((android / "app/build.gradle.kts").read_text())
    if build_type == "debug":
        application_id += ".debug"
    signed = bool(args.sign_keystore)
    name = (f"whisperbook-{version}-{build_type}{'' if with_qairt else '-no-qairt'}"
            f"{'-unsigned' if args.release and not signed else ''}.{extension}")
    (output / name).write_bytes(package.read_bytes())
    if signed:
        sign_bundle(output / name, args.sign_keystore.resolve(), args.sign_alias)
    apk_sha = file_sha256(output / name)
    (output / "SHA256SUMS").write_text(f"{apk_sha}  {name}\n")
    manifest = json.loads(Path(packaged["manifest"]).read_text())
    info = {
        "application_id": application_id, "app_version": version, "version_code": code,
        "build_type": build_type, "qairt": with_qairt, "upload_signed": signed if args.release else None,
        "package": {"file": name, "sha256": apk_sha, "byte_length": (output / name).stat().st_size},
        "native_bundle": {"manifest_sha256": packaged["sha256"], "release_status": manifest["release_status"],
                          "contract_version": manifest["contract_version"]},
        "android_source": android_source,
        "modules": [{"module_id": m["module_id"], "version": m["version"], "commit": m["source"]["commit"],
                     "dirty": m["source"]["dirty"]} for m in manifest["modules"]],
        "libraries": libraries,
    }
    (output / "build-info.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"package": str(output / name), "sha256": apk_sha, "qairt": with_qairt}))
    return info


if __name__ == "__main__":
    main()
