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


def test_cargo_environment_keeps_symbols_and_adds_a_build_id(tmp_path):
    bin_dir = build_apk.ndk_bin(tmp_path, "Linux")
    bin_dir.mkdir(parents=True)
    (bin_dir / "aarch64-linux-android26-clang").write_text("")
    env = build_apk.cargo_environment(tmp_path, None, system="Linux")
    flags = env["CARGO_TARGET_AARCH64_LINUX_ANDROID_RUSTFLAGS"].split()
    assert "link-arg=-Wl,--build-id=sha1" in flags and "link-arg=-Wl,-z,max-page-size=16384" in flags
    assert env["CARGO_PROFILE_RELEASE_STRIP"] == "debuginfo"


def make_elf(sections: dict[str, bytes]) -> bytes:
    """A minimal 64-bit little-endian ELF file holding these sections (plus the null one and .shstrtab)."""
    import struct
    names = b"\0" + b"".join(name.encode() + b"\0" for name in [*sections, ".shstrtab"])
    body, headers, offset = b"", [struct.pack("<IIQQQQIIQQ", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)], 64
    for name, data in [*sections.items(), (".shstrtab", names)]:
        headers.append(struct.pack("<IIQQQQIIQQ", names.index(name.encode() + b"\0"), 1, 0, 0,
                                   offset + len(body), len(data), 0, 0, 1, 0))
        body += data
    table = 64 + len(body)
    header = (b"\x7fELF\x02\x01\x01" + b"\0" * 9
              + struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 0, table, 0, 64, 56, 0, 64, len(headers),
                            len(headers) - 1))
    return header + body + b"".join(headers)


def gnu_build_id(identity: bytes) -> bytes:
    import struct
    return struct.pack("<III", 4, len(identity), 3) + b"GNU\0" + identity


def test_check_symbols_reads_the_symbol_table_and_build_id():
    library = make_elf({".text": b"code", ".symtab": b"symbols", ".note.gnu.build-id": gnu_build_id(b"\xab\xcd")})
    assert build_apk.check_symbols("libwhisperbook_cast.so", library) == "abcd"


@pytest.mark.parametrize("sections, missing", [
    ({".note.gnu.build-id": gnu_build_id(b"\x01")}, ".symtab"),
    ({".symtab": b"symbols"}, ".note.gnu.build-id"),
    ({".symtab": b"symbols", ".note.gnu.build-id": b"\0" * 12}, ".note.gnu.build-id"),
])
def test_check_symbols_refuses_a_library_play_could_not_symbolicate(sections, missing):
    with pytest.raises(SystemExit, match=f"no {missing}"):
        build_apk.check_symbols("libwhisperbook_cast.so", make_elf(sections))


def test_check_symbols_refuses_what_is_not_a_64_bit_elf_file():
    with pytest.raises(SystemExit, match="ELF"):
        build_apk.check_symbols("libwhisperbook_cast.so", b"\x7fELF\x01\x01" + b"\0" * 64)


def fake_ndk_tools(directory: Path) -> Path:
    """llvm-strip and llvm-objcopy stand-ins that insist on the Android Gradle plugin's own arguments."""
    import stat
    directory.mkdir()
    tools = {"llvm-strip": '[ "$1 $2" = "--strip-unneeded -o" ] || exit 9\n{ printf stripped:; cat "$4"; } > "$3"\n',
             "llvm-objcopy": '[ "$1" = --strip-debug ] || exit 9\n{ printf symbols:; cat "$2"; } > "$3"\n'}
    for name, script in tools.items():
        (directory / name).write_text("#!/bin/sh\n" + script)
        (directory / name).chmod((directory / name).stat().st_mode | stat.S_IEXEC)
    return directory


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in NDK tools are shell scripts")
def test_derived_libraries_strip_the_processors_and_keep_pinned_bytes(tmp_path):
    native = tmp_path / "jniLibs"
    native.mkdir()
    processors = {name: make_elf({".symtab": name.encode(), ".note.gnu.build-id": gnu_build_id(bytes([i]))})
                  for i, name in enumerate(build_apk.STRIPPED)}
    for name, data in {**processors, "libonnxruntime.so": b"pinned"}.items():
        (native / name).write_bytes(data)
    shipped, stripped = build_apk.derived_libraries(native, fake_ndk_tools(tmp_path / "bin"), tmp_path / "scratch")
    assert shipped["libonnxruntime.so"] == hashlib.sha256(b"pinned").hexdigest()
    assert set(stripped) == set(build_apk.STRIPPED)
    for i, (name, data) in enumerate(processors.items()):
        assert shipped[name] == stripped[name]["sha256"] == hashlib.sha256(b"stripped:" + data).hexdigest()
        assert stripped[name]["symbol_table_sha256"] == hashlib.sha256(b"symbols:" + data).hexdigest()
        assert stripped[name]["build_id"] == f"{i:02x}"
    assert not list((tmp_path / "scratch").iterdir())


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in NDK tools are shell scripts")
def test_derived_libraries_need_every_processor(tmp_path):
    native = tmp_path / "jniLibs"
    native.mkdir()
    (native / "libwhisperbook_cast.so").write_bytes(make_elf({".symtab": b"s"}))
    with pytest.raises(SystemExit, match="libwhisperbook_conductor.so"):
        build_apk.derived_libraries(native, fake_ndk_tools(tmp_path / "bin"), tmp_path / "scratch")


def release_bundle(path: Path, **overrides: bytes | None) -> Path:
    entries = {build_apk.MAPPING: b"com.whisperbook.modular.NativeBridge -> com.whisperbook.modular.NativeBridge:\n",
               build_apk.DEBUG_SYMBOLS + "libwhisperbook_cast.so.sym": b"cast symbols",
               build_apk.DEBUG_SYMBOLS + "libwhisperbook_bridge.so.sym": b"bridge symbols",
               "base/lib/arm64-v8a/libwhisperbook_cast.so": b"stripped cast"}
    entries.update(overrides)
    return make_apk(path, {name: data for name, data in entries.items() if data is not None})


def test_bundle_metadata_returns_the_mapping_and_every_symbol_table(tmp_path):
    bundle = release_bundle(tmp_path / "app.aab")
    mapping, tables = build_apk.bundle_metadata(
        bundle, {"libwhisperbook_cast.so": hashlib.sha256(b"cast symbols").hexdigest()})
    assert mapping.startswith(b"com.whisperbook.modular.NativeBridge")
    assert tables == {"libwhisperbook_cast.so.sym": b"cast symbols", "libwhisperbook_bridge.so.sym": b"bridge symbols"}


@pytest.mark.parametrize("override, problem", [
    ({build_apk.MAPPING: None}, "no R8 mapping"),
    ({build_apk.MAPPING: b""}, "no R8 mapping"),
    ({build_apk.DEBUG_SYMBOLS + "libwhisperbook_bridge.so.sym": None}, "no symbol table for libwhisperbook_bridge.so"),
    ({build_apk.DEBUG_SYMBOLS + "libwhisperbook_cast.so.sym": None}, "no symbol table for libwhisperbook_cast.so"),
    ({build_apk.DEBUG_SYMBOLS + "libwhisperbook_cast.so.sym": b"other"}, "changed symbol table for libwhisperbook_cast"),
])
def test_bundle_metadata_refuses_a_bundle_play_cannot_read_crashes_from(tmp_path, override, problem):
    bundle = release_bundle(tmp_path / "app.aab", **override)
    with pytest.raises(SystemExit, match=problem):
        build_apk.bundle_metadata(bundle, {"libwhisperbook_cast.so": hashlib.sha256(b"cast symbols").hexdigest()})


def test_symbols_zip_uses_the_gradle_layout_and_is_reproducible(tmp_path):
    tables = {"libwhisperbook_voice.so.sym": b"voice", "libwhisperbook_bridge.so.sym": b"bridge"}
    build_apk.write_symbols_zip(tmp_path / "a.zip", tables)
    build_apk.write_symbols_zip(tmp_path / "b.zip", dict(reversed(tables.items())))
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()
    with zipfile.ZipFile(tmp_path / "a.zip") as archive:
        assert archive.namelist() == ["arm64-v8a/libwhisperbook_bridge.so.sym", "arm64-v8a/libwhisperbook_voice.so.sym"]
        assert archive.read("arm64-v8a/libwhisperbook_voice.so.sym") == b"voice"
