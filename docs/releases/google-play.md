# Releasing to Google Play

The [Android APK workflow](../../.github/workflows/apk.yml) builds a release bundle when you choose the `play-bundle` variant. It signs the bundle with the Play upload key and can upload it to a Play track. Play App Signing then re-signs it with the app signing key, which Google holds. Setting this up takes a one-time pass through Play Console and Google Cloud. After that, each release is one workflow run.

## One-time setup

1. **Choose the package name.** The release package is `com.whisperbook.modular`, the `applicationId` in [the Android Gradle file](https://github.com/whisperbook-app/whisperbook-android/blob/main/app/build.gradle.kts). Play never lets an app change its package name, so change it before the first upload if you want a different one.
2. **Create the upload key.** Keep the keystore and its password in your password manager. If they are lost, Play support can register a new upload key. The app signing key is not affected.

   ```bash
   keytool -genkeypair -keystore whisperbook-upload.jks -storetype PKCS12 -alias upload -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=Whisperbook upload"
   ```

3. **Add the repository secrets.** Each `gh secret set` asks for its value, or reads it from standard input.

   | Secret | Value |
   |---|---|
   | `PLAY_UPLOAD_KEYSTORE_BASE64` | `base64 -i whisperbook-upload.jks \| gh secret set PLAY_UPLOAD_KEYSTORE_BASE64` |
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
2. Run the workflow with `variant: play-bundle`, the track and the refs to ship. Keep `play_status: draft` until the app has passed its first review. Until then, the Play API accepts only draft releases, and you roll each one out from Play Console.
3. The run summary records the bundle's SHA-256 and every component's version and commit. The run's artifact keeps the bundle and `build-info.json` for 30 days.

## Production access

Personal developer accounts created after 13 November 2023 must run a [closed test](https://support.google.com/googleplay/android-developer/answer/14151465) before they can publish to production. The test needs at least 12 testers who stay opted in for the 14 days before you apply. Closed testing is the `alpha` track.

## What CI bundles do not carry

CI has neither the QAIRT SDK nor the QAIRT runtime libraries. A bundle built there runs Cast's English speaker ranker on the CPU only, and its NPU and GPU packs cannot be activated. To ship those paths, build locally with `--qnn-sdk` and `--qairt-from` and upload that bundle instead.
