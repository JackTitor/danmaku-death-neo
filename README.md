# Danmaku Death Neo

Port of **Danmaku Death** (`jakiganicsystems.danmakudeath`, versionCode 43 / 19.4)
to 64-bit-only Android devices. The published APK ships only 32-bit native code
(`armeabi`, `armeabi-v7a`, `mips`, `x86`), so it cannot be installed on modern
arm64-only phones. This repo contains a faithful `arm64-v8a` re-implementation
of the game's single native library (`libdanmakudeath.so`) plus the scripts that
repack the original APK around it. Everything else in the APK — `classes.dex`,
resources, assets — stays byte-identical to the original.

## Repository layout

| path | what |
| --- | --- |
| `build.py` | cross-platform build script (Windows / Linux / macOS), Python stdlib only |
| `src/libdanmakudeath.cpp` | the arm64 re-implementation of the native renderer |
| `src/texcoords.cpp` | generated texcoord table extracted from the original library |
| `scripts/make_apk.py` | assembles the repacked APK (manifest patch, lib swap, original compression) |
| `scripts/axml.py` | Android binary-XML reader/writer used by `make_apk.py` |
| `IDEA.md` | project goal |
| `investigation/` | local reverse-engineering workspace (decompilation, notes, experiments) — not committed |
| `build/` | all build artifacts — generated, not committed |

## Prerequisites

* **Python 3.8+** — stdlib only, nothing to pip-install.
* **Android NDK** with clang (tested with r30; any recent NDK with an
  `aarch64-linux-android23` target works). The script finds it via `--ndk`,
  `ANDROID_NDK_HOME` / `ANDROID_NDK_ROOT`, or the `ndk/` directory of an
  Android SDK installation.
* **Android SDK Build-Tools** (`zipalign` + `apksigner`). Found via
  `--build-tools`, `ANDROID_BUILD_TOOLS`, or auto-detected under the usual SDK
  locations (`%LOCALAPPDATA%\Android\Sdk` on Windows, `~/Android/Sdk` on
  Linux, `~/Library/Android/sdk` on macOS, or `ANDROID_HOME`).
* **Java** — a JRE/JDK on `PATH` or `JAVA_HOME` (needed by `apksigner`, and by
  `keytool` which generates the debug keystore on the first build).
* **The original, unmodified `danmaku_death.apk`** — not part of this repo.
  Place it at the repo root, or pass its path to the build script.

## Building

```
python build.py                          # uses ./danmaku_death.apk
python build.py path/to/danmaku_death.apk
python build.py --ndk C:\path\to\android-ndk-r30 --build-tools C:\path\to\build-tools\36.1.0
```

The script, in order:

1. locates the NDK, Build-Tools and Java, and sanity-checks the input APK;
2. extracts the original APK into `build/extracted`;
3. compiles `src/libdanmakudeath.cpp` + `src/texcoords.cpp` with the NDK
   clang for `aarch64-linux-android23` into `build/native/arm64-v8a/`;
4. resolves the signing keystore — `--keystore` flag, else a per-user cache
   that is generated on first run and reused on every later build (stable key
   on one machine): `%LOCALAPPDATA%\danmaku-death-neo` (Windows),
   `~/.local/share/danmaku-death-neo` (Linux),
   `~/Library/Application Support/danmaku-death-neo` (macOS);
   alias/pass `androiddebugkey` / `android`;
5. repacks the APK with `scripts/make_apk.py`: new `arm64-v8a` library, the
   original `armeabi-v7a` library kept as fallback, obsolete `armeabi` /
   `mips` / `x86` libraries dropped, `targetSdkVersion` raised 8 → 28
   (Android 14+ refuses to install lower), optional
   `org.apache.http.legacy` shared library declared (the game's network code
   needs it on targetSdk ≥ 28), per-entry zip compression mirrored from the
   original (required: the game reads `res/raw/*.ogg` via file descriptors);
6. `zipalign`s and signs the result (v1+v2+v3) and verifies the signature.

Output: **`build/danmaku_death-arm64.apk`**.

## Installing

```
adb install -r -d build/danmaku_death-arm64.apk
```

The APK is signed with the generated debug key, so it does **not** upgrade over
a Play Store install of the original (different signing key) and does not share
its data — uninstall the store version first if present. To sign with your own
key, pass `--keystore path/to/keystore`.

If the device already has a build signed with a *different* key, `adb install
-r` fails with `INSTALL_FAILED_UPDATE_INCOMPATIBLE`. To update in place and
keep the app's data (saves), sign with the keystore of the existing install:
drop it in as `build/debug.keystore` before building — the script skips
keystore generation when the file already exists.
