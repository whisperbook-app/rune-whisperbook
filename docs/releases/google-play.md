# Releasing to Google Play

The [Android APK workflow](../../.github/workflows/apk.yml) builds a release bundle when you choose the `play-bundle` variant. It signs the bundle with the Play upload key and can upload it to a Play track. Play App Signing then re-signs it with the app signing key, which Google holds. Setting this up takes a one-time pass through Play Console and Google Cloud. After that, each release is one workflow run.

## One-time setup

1. **Choose the package name.** The release package is `com.whisperbook.modular`, the `applicationId` in [the Android Gradle file](https://github.com/whisperbook-app/whisperbook-android/blob/main/app/build.gradle.kts). Play never lets an app change its package name, so change it before the first upload if you want a different one.
2. **Create the upload key outside any Git workspace.** Keep the keystore and its password in your password manager (and never inside `rune-whisperbook/` or another repository tree; `scripts/check_hygiene.py --ci` fails if any keystore exists inside the repo). If the upload key is lost, Play support can register a new one without affecting Play's app signing key.

   ```bash
   mkdir -p ~/.config/whisperbook-signing && chmod 700 ~/.config/whisperbook-signing
   keytool -genkeypair -keystore ~/.config/whisperbook-signing/whisperbook-upload.jks -storetype PKCS12 -alias upload -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=Whisperbook upload"
   chmod 600 ~/.config/whisperbook-signing/whisperbook-upload.jks
   ```

3. **Add the repository secrets.** Each `gh secret set` asks for its value, or reads it from standard input.

   | Secret | Value |
   |---|---|
   | `PLAY_UPLOAD_KEYSTORE_BASE64` | `base64 -i ~/.config/whisperbook-signing/whisperbook-upload.jks \| gh secret set PLAY_UPLOAD_KEYSTORE_BASE64` |
   | `PLAY_UPLOAD_KEYSTORE_PASSWORD` | the keystore password |
   | `PLAY_UPLOAD_KEY_ALIAS` | `upload` |
   | `PLAY_UPLOAD_KEY_PASSWORD` | only if the key has its own password (a PKCS12 keystore uses one password for both) |
   | `NPU_REQUEST_EMAIL` | the address the app offers for NPU model requests; it is compiled into the public bundle, and the workflow stops before building if it is not an email address |
   | `PLAY_SERVICE_ACCOUNT_JSON` | the service account key from step 6 |

4. **Create the app in Play Console.** Use the same package name. In App content, fill in the privacy policy, data safety, content rating and target audience. Declare the foreground-service types the manifest uses, `dataSync` and `mediaPlayback`.
5. **Upload the first bundle by hand.** The Play API cannot create a release for an app that has never had one. Run the workflow with `variant: play-bundle` and `play_track: none`. Download the `.aab` from the run, then upload it to Internal testing in Play Console. This is also where you accept Play App Signing.
6. **Give the workflow publishing access.** In Google Cloud, enable the Google Play Android Developer API and create a service account with a JSON key. In Play Console, under Users and permissions, invite the service account's email and grant it release permissions for this app. Store the JSON key as `PLAY_SERVICE_ACCOUNT_JSON`.

## Each release

1. Bump `versionCode` and `versionName` in whisperbook-android. Play refuses a version code it has already seen.
2. Commit every sibling repository and refresh the pinned SHAs with `python3 scripts/workspace_lock.py generate --write` (verify clean pins with `python3 scripts/workspace_lock.py verify --strict-clean --check-head`).
3. Run the workflow with `variant: play-bundle`, the track, and leave ref inputs empty to build exact commits from `workspace.lock.json` (or fill a ref input to override one component). Keep `play_status: draft` until the app has passed its first review. Until then, the Play API accepts only draft releases, and you roll each one out from Play Console.
4. The run summary records the bundle's SHA-256 and every component's version, commit, and whether it came from `workspace.lock.json` or an override. The run's artifact keeps the bundle, `build-info.json`, `mapping.txt` and `native-debug-symbols.zip` for 30 days.

## What the bundle gives Play for crash reports

A release build is shrunk and obfuscated by R8. The bundle carries the two files Play Console asks for when it warns about a missing deobfuscation file or missing native debug symbols. Play uses them for crash and ANR reports.

- **The R8 mapping** is at `BUNDLE-METADATA/com.android.tools.build.obfuscation/proguard.map`. The upload step also sends it as the version's deobfuscation file (`mappingFile`).
- **Native symbol tables** (`ndk.debugSymbolLevel = "SYMBOL_TABLE"`) are at `BUNDLE-METADATA/com.android.tools.build.debugsymbols/arm64-v8a/`. They cover the four processor libraries and the JNI bridge. Play did not read them from the bundle (1.8.22 kept the missing-symbols warning), so the upload step also sends them as `native-debug-symbols.zip` (`debugSymbols`). Play reports their crashes with function names, but no file or line numbers. The processors are built with a GNU build ID, which a tombstone prints beside each frame.

Gradle strips the processors and the bridge with the NDK's `llvm-strip --strip-unneeded`. `build_apk.py` runs the same NDK tools on the verified native bundle, and refuses the build unless every shipped processor and its symbol table match those outputs byte for byte. `build-info.json` keeps the verified digests under `libraries` and the shipped ones under `stripped_libraries`. The pinned sherpa-onnx, onnxruntime and QAIRT libraries ship as they are, and the app checks them against their pins. They were stripped by their publishers, so the bundle has no symbols for them.

`mapping.txt` and `native-debug-symbols.zip` in the run's artifact are copies taken from the bundle. To read a Java or Kotlin stack trace yourself, run `retrace mapping.txt trace.txt` (Android command-line tools). The zip holds the symbol tables for native tools such as the NDK's `ndk-stack`. For a bundle uploaded by hand, also upload that run's `native-debug-symbols.zip` in Play Console: App bundle explorer → the version → Downloads → Native debug symbols. It must come from the same run as the bundle, because the symbols are matched by build ID.

## Production access

Personal developer accounts created after 13 November 2023 must run a [closed test](https://support.google.com/googleplay/android-developer/answer/14151465) before they can publish to production. The test needs at least 12 testers who stay opted in for the 14 days before you apply. Closed testing is the `alpha` track.

## What CI bundles do not carry

CI has neither the QAIRT SDK nor the QAIRT runtime libraries. A bundle built there runs Cast's English speaker ranker on the CPU only, and its NPU and GPU packs cannot be activated. To ship those paths, build locally with `--qnn-sdk` and `--qairt-from` and upload that bundle instead.
