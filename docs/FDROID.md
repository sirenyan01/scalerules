# F-Droid build

ScaleRules provides a separate release configuration for F-Droid. It retains the application ID `io.github.teddybaerd.scalerules` and the VPN, connection rules, split tunneling and failover features. Unlike the GitHub release, the F-Droid configuration disables the built-in GitHub updater (UI, prompts and scheduling) and removes the APK installation permission and updater manifest components.

## Build from source

Use the source tag for the desired release (for 1.0.0: `v1.0.0`). The existing [CI workflow](../.github/workflows/foundation.yml) documents the toolchain: Go from `go.mod`, Java 21, Android compile SDK 37.2, build tools 36.0.0 and NDK 23.1.7779620. See the [upstream build instructions](UPSTREAM_README.md) for environment setup.

```sh
make libtailscale version
cd android
./gradlew --no-daemon assembleRelease -PFDROID=true -PSCALERULES_VERSION=1.0.0
```

The unsigned APK is produced at `android/build/outputs/apk/release/android-release-unsigned.apk` (relative to the repository root). Its expected version name is `1.0.0` and phone/tablet version code is `401000000`. The latter is deterministic, unlike the time-based GitHub version code. Store descriptions and changelogs are in `metadata/en-US` and `metadata/de-DE`.

F-Droid will need to review and build the source independently. The upstream CI test APK is signed with a disposable test key; it is not a distribution artifact. Do not share the GitHub signing key. An F-Droid-signed APK and a GitHub-signed APK generally cannot update one another when their certificates differ; choose a distribution channel and avoid uninstalling an existing installation without accounting for loss of local configuration.

See [F-Droid submission guide](https://f-droid.org/docs/Submitting_to_F-Droid_Quick_Start_Guide/) and [inclusion policy](https://f-droid.org/docs/Inclusion_Policy/). This build configuration does not imply acceptance into F-Droid.
