"""Unit checks for scripts/build_apk.py; no toolchain, network or sibling checkout needed."""
from pathlib import Path
import hashlib
import io
import sys
import tarfile
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_apk


def make_tar(path: Path, files: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:bz2") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def test_extract_arm64_takes_only_the_arm64_copy_and_renames_it(tmp_path):
    archive = make_tar(tmp_path / "runtime.tar.bz2", {
        "jniLibs/armeabi-v7a/libsherpa-onnx-c-api.so": b"arm32",
        "jniLibs/arm64-v8a/libsherpa-onnx-c-api.so": b"arm64",
        "jniLibs/arm64-v8a/libsherpa-onnx-jni.so": b"unused",
    })
    assert build_apk.extract_arm64(archive, {"libsherpa-onnx-c-api.so": "libsherpa-onnx-piper.so"}) == {
        "libsherpa-onnx-piper.so": b"arm64"}


@pytest.mark.parametrize("files", [{}, {"a/arm64-v8a/libonnxruntime.so": b"1", "b/arm64-v8a/libonnxruntime.so": b"2"}])
def test_extract_arm64_refuses_a_missing_or_ambiguous_library(tmp_path, files):
    archive = make_tar(tmp_path / "runtime.tar.bz2", files)
    with pytest.raises(SystemExit, match="arm64-v8a copies"):
        build_apk.extract_arm64(archive, {"libonnxruntime.so": "libonnxruntime.so"})


def test_pinned_runtime_refuses_other_bytes_and_unknown_names(monkeypatch):
    monkeypatch.setattr(build_apk.package_native, "SHERPA_RUNTIME",
                        {"libonnxruntime.so": hashlib.sha256(b"good").hexdigest()})
    assert build_apk.pinned_runtime("libonnxruntime.so", b"good") == b"good"
    with pytest.raises(SystemExit, match="pin"):
        build_apk.pinned_runtime("libonnxruntime.so", b"bad")
    with pytest.raises(SystemExit, match="pin"):
        build_apk.pinned_runtime("libother.so", b"good")


def test_every_runtime_library_has_exactly_one_archive_source():
    installed = [name for _, members in build_apk.RUNTIME_ARCHIVES.values() for name in members.values()]
    assert sorted(installed) == sorted(build_apk.package_native.SHERPA_RUNTIME)


def test_host_tag_covers_ci_and_mac_hosts():
    assert build_apk.host_tag("Linux") == "linux-x86_64"
    assert build_apk.host_tag("Darwin") == "darwin-x86_64"
    with pytest.raises(SystemExit):
        build_apk.host_tag("Windows")


def test_gradle_identity_reads_id_name_and_code():
    text = ('defaultConfig {\n    applicationId = "com.whisperbook.modular"\n'
            '    versionCode = 135\n    versionName = "1.8.21"\n}')
    assert build_apk.gradle_identity(text) == ("com.whisperbook.modular", "1.8.21", 135)
    with pytest.raises(SystemExit):
        build_apk.gradle_identity("defaultConfig {}")


def test_missing_cast_paths_reads_the_refusal_text():
    assert build_apk.missing_cast_paths(b"...ranker...") == []
    assert build_apk.missing_cast_paths(b"this build of Cast has no GPU path") == ["GPU"]


def make_apk(path: Path, entries: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


def test_check_apk_accepts_identical_bytes_and_requires_the_bridge(tmp_path):
    digest = hashlib.sha256(b"lib").hexdigest()
    good = make_apk(tmp_path / "good.apk", {"lib/arm64-v8a/libwhisperbook_cast.so": b"lib",
                                            "lib/arm64-v8a/libwhisperbook_bridge.so": b"bridge"})
    build_apk.check_package(good, {"libwhisperbook_cast.so": digest})
    no_bridge = make_apk(tmp_path / "no-bridge.apk", {"lib/arm64-v8a/libwhisperbook_cast.so": b"lib"})
    with pytest.raises(SystemExit, match="libwhisperbook_bridge.so"):
        build_apk.check_package(no_bridge, {"libwhisperbook_cast.so": digest})


def test_check_apk_names_changed_and_missing_libraries(tmp_path):
    apk = make_apk(tmp_path / "app.apk", {"lib/arm64-v8a/libwhisperbook_cast.so": b"stripped",
                                          "lib/arm64-v8a/libwhisperbook_bridge.so": b"bridge"})
    with pytest.raises(SystemExit, match="changed lib/arm64-v8a/libwhisperbook_cast.so; missing"):
        build_apk.check_package(apk, {"libwhisperbook_cast.so": hashlib.sha256(b"lib").hexdigest(),
                                  "libwhisperbook_voice.so": "0" * 64})


def test_refuse_populated_protects_an_existing_native_install(tmp_path):
    build_apk.refuse_populated(tmp_path / "absent")
    (tmp_path / "libQnnHtp.so").write_bytes(b"x")
    with pytest.raises(SystemExit, match="--replace-installed"):
        build_apk.refuse_populated(tmp_path)


def test_qnn_sdk_and_qairt_libraries_go_together():
    with pytest.raises(SystemExit):
        build_apk.main(["--android-sdk", "/sdk", "--qnn-sdk", "/qairt"])


def test_cargo_environment_ignores_a_shell_qnn_sdk(monkeypatch, tmp_path):
    bin_dir = tmp_path / "ndk" / build_apk.NDK_VERSION / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "aarch64-linux-android26-clang").write_text("")
    monkeypatch.setenv("QNN_SDK_ROOT", "/some/other/sdk")
    env = build_apk.cargo_environment(tmp_path, None, system="Linux")
    assert "QNN_SDK_ROOT" not in env
    assert env["CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER"] == str(bin_dir / "aarch64-linux-android26-clang")
    assert build_apk.cargo_environment(tmp_path, Path("/qairt"), system="Linux")["QNN_SDK_ROOT"] == "/qairt"


def test_check_package_reads_an_app_bundle_under_base(tmp_path):
    bundle = make_apk(tmp_path / "app.aab", {"base/lib/arm64-v8a/libwhisperbook_cast.so": b"lib",
                                             "base/lib/arm64-v8a/libwhisperbook_bridge.so": b"bridge"})
    build_apk.check_package(bundle, {"libwhisperbook_cast.so": hashlib.sha256(b"lib").hexdigest()},
                            build_apk.OUTPUTS["release"][2])
    with pytest.raises(SystemExit, match="missing lib/arm64-v8a/libwhisperbook_cast.so"):
        build_apk.check_package(bundle, {"libwhisperbook_cast.so": hashlib.sha256(b"lib").hexdigest()})


@pytest.mark.parametrize("argv", [
    ["--sign-keystore", "upload.jks"],
    ["--sign-alias", "upload", "--release"],
    ["--sign-keystore", "upload.jks", "--sign-alias", "upload"],
])
def test_signing_needs_a_keystore_an_alias_and_a_release(argv):
    with pytest.raises(SystemExit):
        build_apk.main(["--android-sdk", "/sdk", *argv])


@pytest.mark.skipif(not __import__("shutil").which("keytool"), reason="needs a JDK")
def test_sign_bundle_signs_with_passwords_from_the_environment_only(tmp_path, monkeypatch):
    import subprocess
    keystore = tmp_path / "upload.jks"
    monkeypatch.setenv(build_apk.STORE_PASSWORD, "throwaway-test-password")
    monkeypatch.delenv(build_apk.KEY_PASSWORD, raising=False)
    subprocess.run(["keytool", "-genkeypair", "-keystore", str(keystore), "-storetype", "PKCS12",
                    "-storepass:env", build_apk.STORE_PASSWORD, "-alias", "upload", "-keyalg", "RSA",
                    "-keysize", "2048", "-validity", "1", "-dname", "CN=test"], check=True, capture_output=True)
    bundle = make_apk(tmp_path / "app.aab", {"base/manifest/AndroidManifest.xml": b"manifest"})
    build_apk.sign_bundle(bundle, keystore, "upload")
    with zipfile.ZipFile(bundle) as archive:
        assert any(name.startswith("META-INF/") and name.endswith(".RSA") for name in archive.namelist())
    monkeypatch.delenv(build_apk.STORE_PASSWORD)
    with pytest.raises(SystemExit, match=build_apk.STORE_PASSWORD):
        build_apk.sign_bundle(bundle, keystore, "upload")
