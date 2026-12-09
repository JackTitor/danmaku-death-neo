#!/usr/bin/env python3
"""Danmaku Death Neo — repack the original APK with the rebuilt arm64 library.

usage:
    python build.py [ORIGINAL_APK] [--ndk DIR] [--build-tools DIR] [--keystore PATH] [--hz {60,120}] [--abi {arm64-v8a,x86_64}] [--stats] [--god]

ORIGINAL_APK is the original, unmodified danmaku_death.apk; it defaults to
danmaku_death.apk at the repository root.

Prerequisites:
  * Python 3.8+ (stdlib only)
  * Android NDK with clang for aarch64-linux-android23. Located via --ndk,
    ANDROID_NDK_HOME / ANDROID_NDK_ROOT, or the ndk/ dir of an Android SDK.
  * Android SDK Build-Tools (zipalign + apksigner). Located via --build-tools,
    ANDROID_BUILD_TOOLS, or auto-detected under the Android SDK.
  * A Java runtime (apksigner) and a JDK keytool (generates the debug
    keystore on the first build). Found on PATH or via JAVA_HOME.

Signing keystore: --keystore flag, or a per-user cache that is generated on
first run and reused on every later build (stable key on one build machine):
%LOCALAPPDATA%\\danmaku-death-neo (Windows), ~/.local/share/danmaku-death-neo
(Linux), ~/Library/Application Support/danmaku-death-neo (macOS).

All build artifacts go to build/ at the repository root. The result is
build/danmaku_death-arm64.apk (arm64-v8a + the original armeabi-v7a
fallback, original classes.dex and resources). --hz 120 patches
classes.dex instead (v.e = 120 + fixed-timestep driver, scripts/dexpatch.py)
and produces build/danmaku_death-arm64-120hz.apk. --abi x86_64 builds and
packages for the emulator instead, and --stats adds -DDD_STATS -llog to the
native lib (ticks/s + presents/s measurement build), e.g.
build/danmaku_death-x86_64-stats-120hz.apk.

Runs on Windows, Linux and macOS.
"""
import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
EXTRACTED = BUILD / "extracted"
NATIVE = BUILD / "native"

ANDROID_API = 23  # min API level the native library is built for
IS_WIN = sys.platform == "win32"


def die(msg):
    sys.exit("error: " + msg)


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def version_key(name):
    """Sort key for version-ish directory names ('r30', '36.1.0', ...)."""
    return tuple(int(x) for x in re.findall(r"\d+", name)) or (0,)


# ---------------------------------------------------------------- discovery

def sdk_roots():
    roots = []
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(var):
            roots.append(Path(os.environ[var]))
    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA")
        if local:
            roots.append(Path(local) / "Android" / "Sdk")
    elif sys.platform == "darwin":
        roots.append(Path.home() / "Library" / "Android" / "sdk")
    else:
        roots.append(Path.home() / "Android" / "Sdk")
    seen, out = set(), []
    for r in roots:
        key = str(r).lower()
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


HOST_PREFIX = {"win32": "windows", "darwin": "darwin", "linux": "linux"}


def pick_host_prebuilt(ndk):
    pre = ndk / "toolchains" / "llvm" / "prebuilt"
    if not pre.is_dir():
        return None
    names = sorted((p.name for p in pre.iterdir() if p.is_dir()),
                   key=version_key, reverse=True)
    if not names:
        return None
    matches = [n for n in names if n.startswith(HOST_PREFIX[sys.platform] + "-")]
    if not matches:
        matches = names  # single-platform NDK: use what is there
    if len(matches) > 1:
        machine = platform.machine().lower()
        arch = {"amd64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}.get(machine, machine)
        alt = {"aarch64": "arm64", "arm64": "aarch64"}.get(arch)
        exact = [n for n in matches if n.endswith("-" + arch) or (alt and n.endswith("-" + alt))]
        if exact:
            matches = exact
    return pre / matches[0]


def find_ndk(cli):
    candidates = []
    if cli:
        candidates.append(Path(cli))
    for var in ("ANDROID_NDK_HOME", "ANDROID_NDK_ROOT"):
        if os.environ.get(var):
            candidates.append(Path(os.environ[var]))
    for root in sdk_roots():
        ndk_dir = root / "ndk"
        if ndk_dir.is_dir():
            versions = [p for p in ndk_dir.iterdir() if p.is_dir()]
            candidates.extend(sorted(versions, key=lambda p: version_key(p.name), reverse=True))
    for cand in candidates:
        host = pick_host_prebuilt(cand)
        if host is None:
            continue
        cc = host / "bin" / ("clang++.exe" if IS_WIN else "clang++")
        if cc.is_file() and (host / "sysroot").is_dir():
            return cand, host, cc
    die("Android NDK not found. Pass --ndk <dir>, set ANDROID_NDK_HOME, or "
        "install it inside an Android SDK (tried: %s)"
        % ", ".join(str(c) for c in candidates) or "nothing")


def find_build_tools(cli):
    candidates = []
    if cli:
        candidates.append(Path(cli))
    if os.environ.get("ANDROID_BUILD_TOOLS"):
        candidates.append(Path(os.environ["ANDROID_BUILD_TOOLS"]))
    for root in sdk_roots():
        bt_dir = root / "build-tools"
        if bt_dir.is_dir():
            versions = [p for p in bt_dir.iterdir() if p.is_dir()]
            candidates.extend(sorted(versions, key=lambda p: version_key(p.name), reverse=True))
    zipalign = "zipalign.exe" if IS_WIN else "zipalign"
    apksigner = "apksigner.bat" if IS_WIN else "apksigner"
    for cand in candidates:
        if (cand / zipalign).is_file() and (cand / apksigner).is_file():
            return cand, cand / zipalign, cand / apksigner
    die("Android Build-Tools not found (need zipalign + apksigner). Pass "
        "--build-tools <dir> or set ANDROID_BUILD_TOOLS (tried: %s)"
        % ", ".join(str(c) for c in candidates) or "nothing")


def find_java_tool(name):
    found = shutil.which(name)
    if found:
        return Path(found)
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        p = Path(java_home) / "bin" / (name + (".exe" if IS_WIN else ""))
        if p.is_file():
            return p
    return None


# ------------------------------------------------------------------- steps

def sanity_check_apk(apk):
    with zipfile.ZipFile(apk) as z:
        names = set(z.namelist())
    missing = [n for n in ("AndroidManifest.xml", "classes.dex",
                           "lib/armeabi-v7a/libdanmakudeath.so") if n not in names]
    if missing:
        die("%s does not look like the original Danmaku Death APK "
            "(missing %s)" % (apk, ", ".join(missing)))


def extract(apk):
    if EXTRACTED.exists():
        shutil.rmtree(EXTRACTED)
    print("[2/6] extracting %s -> %s" % (apk, EXTRACTED))
    with zipfile.ZipFile(apk) as z:
        try:
            z.extractall(EXTRACTED, filter="data")  # Python >= 3.12
        except TypeError:
            z.extractall(EXTRACTED)


ABI_TARGET = {"arm64-v8a": "aarch64-linux-android",
              "x86_64": "x86_64-linux-android"}


def compile_native(host, cc, abi="arm64-v8a", stats=False):
    print("[3/6] compiling %s native library%s"
          % (abi, " with DD_STATS" if stats else ""))
    so = NATIVE / (abi + ("-stats" if stats else "")) / "libdanmakudeath.so"
    so.parent.mkdir(parents=True, exist_ok=True)
    cmd = [cc,
           "--target=%s%d" % (ABI_TARGET[abi], ANDROID_API),
           "--sysroot=%s" % (host / "sysroot"),
           "-shared", "-fPIC", "-O2", "-fno-exceptions", "-fno-rtti",
           "-Wall", "-Wextra", "-Wno-unused-parameter",
           "-static-libstdc++", "-Wl,--exclude-libs,ALL",
           "-Wl,-soname,libdanmakudeath.so"]
    if stats:
        cmd.append("-DDD_STATS")
    cmd += ["-o", so,
            ROOT / "src" / "libdanmakudeath.cpp",
            ROOT / "src" / "texcoords.cpp",
            "-lGLESv1_CM"]
    if stats:
        cmd.append("-llog")
    cmd.append("-lm")
    run(cmd)
    return so


def cache_keystore():
    """Per-user keystore cache: stable signing key on this build machine,
    surviving wipes of the gitignored build/ directory."""
    if IS_WIN:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "danmaku-death-neo" / "debug.keystore"


def resolve_keystore(explicit):
    """--keystore flag, else the per-user cache."""
    if explicit:
        return Path(explicit).resolve()
    return cache_keystore()


def make_keystore(keystore):
    if keystore.exists():
        print("[4/6] keystore: %s (existing)" % keystore)
        return
    print("[4/6] generating debug keystore %s" % keystore)
    keytool = find_java_tool("keytool")
    if keytool is None:
        die("keytool not found — install a JDK (or set JAVA_HOME) so the "
            "debug keystore can be generated, or place your own keystore at %s" % keystore)
    keystore.parent.mkdir(parents=True, exist_ok=True)
    run([keytool, "-genkeypair", "-keystore", keystore,
         "-storepass", "android", "-keypass", "android",
         "-alias", "androiddebugkey", "-keyalg", "RSA", "-keysize", "2048",
         "-validity", "10000", "-dname", "CN=Android Debug,O=Android,C=US"])


def package(so, apksigner, zipalign, keystore, abi="arm64-v8a", dex=None,
            suffix=""):
    print("[5/6] assembling APK")
    unsigned = BUILD / ("danmaku_death-unsigned%s.apk" % suffix)
    aligned = BUILD / ("danmaku_death-aligned%s.apk" % suffix)
    signed = BUILD / ("danmaku_death%s.apk" % suffix)
    env = dict(os.environ, DD_ORIGINAL_APK=str(ORIGINAL_APK))
    cmd = [sys.executable, ROOT / "scripts" / "make_apk.py", unsigned,
           "%s=%s" % (abi, so)]
    if dex:
        cmd.append("dex=%s" % dex)
    run(cmd, env=env)

    print("[6/6] zipalign + sign + verify")
    run([zipalign, "-f", "-p", "4", unsigned, aligned])
    run([apksigner, "sign",
         "--ks", keystore,
         "--ks-pass", "pass:android", "--key-pass", "pass:android",
         "--ks-key-alias", "androiddebugkey",
         "--v1-signing-enabled", "true",
         "--v2-signing-enabled", "true",
         "--v3-signing-enabled", "true",
         "--out", signed, aligned])
    run([apksigner, "verify", "--print-certs", signed])
    return signed


def main():
    global ORIGINAL_APK
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("apk", nargs="?", default=ROOT / "danmaku_death.apk",
                    help="original unmodified APK (default: %(default)s)")
    ap.add_argument("--ndk", help="Android NDK directory")
    ap.add_argument("--build-tools", help="Android SDK build-tools directory")
    ap.add_argument("--keystore",
                    help="signing keystore (default: the per-user cache, "
                         "generated on first run)")
    ap.add_argument("--hz", choices=["60", "120"], default="60",
                    help="simulation rate: 60 = original frame-coupled build; "
                         "120 = patched build (v.e = 120 + fixed-timestep "
                         "driver via scripts/dexpatch.py)")
    ap.add_argument("--abi", choices=["arm64-v8a", "x86_64"],
                    default="arm64-v8a",
                    help="native ABI to build and package (default: "
                         "%(default)s; use x86_64 for the emulator)")
    ap.add_argument("--stats", action="store_true",
                    help="build the native lib with -DDD_STATS -llog "
                         "(ticks/s + presents/s measurement build)")
    ap.add_argument("--god", action="store_true",
                    help="debug build: disable player death (invincible) so a "
                         "stage can run unattended")
    ap.add_argument("--rng-fixed", action="store_true",
                    help="diff build: freeze the RNG to constants (deterministic), "
                         "for frame-comparable 60Hz-vs-120Hz diffing")
    ap.add_argument("--fixed60", action="store_true",
                    help="diff baseline (use with --hz 60): decoupled fixed-timestep "
                         "60 ticks/s (driver only, no rescale) for wall-clock diffing")
    ap.add_argument("--no-smali-rescale", action="store_true",
                    help="BISECT: hz120 with dexpatch rescale but skip smali_stage "
                         "rescale EDITS (keeps --god/--rng-fixed)")
    ap.add_argument("--skip-smali-classes", default="",
                    help="BISECT: comma-sep class suffixes to drop from smali EDITS")
    args = ap.parse_args()

    ORIGINAL_APK = Path(args.apk).resolve()
    if not ORIGINAL_APK.is_file():
        die("original APK not found: %s\nPlace the unmodified danmaku_death.apk "
            "at the repository root or pass its path as the first argument." % ORIGINAL_APK)

    print("[1/6] locating toolchain")
    ndk, host, cc = find_ndk(args.ndk)
    bt_dir, zipalign, apksigner = find_build_tools(args.build_tools)
    print("  NDK:        %s" % ndk)
    print("  build-tools: %s" % bt_dir)
    if find_java_tool("java") is None:
        die("java not found on PATH or JAVA_HOME — needed by apksigner "
            "(install a JRE/JDK)")

    BUILD.mkdir(exist_ok=True)
    sanity_check_apk(ORIGINAL_APK)
    extract(ORIGINAL_APK)
    so = compile_native(host, cc, abi=args.abi, stats=args.stats)
    abi_label = {"arm64-v8a": "arm64", "x86_64": "x86_64"}[args.abi]
    suffix = ("-" + abi_label
              + ("-stats" if args.stats else "")
              + ("-god" if args.god else "")
              + ("-rngfix" if args.rng_fixed else "")
              + ("-fixed60" if args.fixed60 else "")
              + ("-120hz" if args.hz == "120" else ""))
    extras = args.god or args.rng_fixed
    extra_flags = (["--god"] if args.god else []) + \
                  (["--rng-fixed"] if args.rng_fixed else [])
    dex = None
    if args.hz == "120":
        raw = BUILD / "classes-120hz-bytepatched.dex"
        dex = BUILD / "classes-120hz.dex"
        print("[3b/6] patching classes.dex for 120 Hz (byte patches)")
        run([sys.executable, ROOT / "scripts" / "dexpatch.py",
             EXTRACTED / "classes.dex", raw])
        print("[3c/6] widening literals via smali (size-changing gates)")
        run([sys.executable, ROOT / "scripts" / "smali_stage.py", raw, dex]
            + (["--no-rescale"] if args.no_smali_rescale else [])
            + (["--skip-class", args.skip_smali_classes] if args.skip_smali_classes else [])
            + extra_flags)
    elif args.fixed60:
        # deterministic 60 Hz baseline: install the fixed-timestep driver at
        # v.e=60 but keep all original game values (no rescale) so it runs at a
        # decoupled 60 ticks/s and simulates exactly like the original @60fps.
        raw = BUILD / "classes-60fix-bytepatched.dex"
        dex = BUILD / "classes-60fix.dex"
        print("[3b/6] installing fixed-timestep driver at v.e=60 (driver only)")
        run([sys.executable, ROOT / "scripts" / "dexpatch.py",
             EXTRACTED / "classes.dex", raw, "--driver-only"])
        print("[3c/6] applying god/rng via smali (no rescale)")
        run([sys.executable, ROOT / "scripts" / "smali_stage.py", raw, dex,
             "--no-rescale"] + extra_flags)
    elif extras:
        # 60 Hz baseline for diffing: original dex + only god/rng patches (no rescale)
        dex = BUILD / "classes-60hz-debug.dex"
        print("[3c/6] building deterministic 60 Hz debug dex (--no-rescale + extras)")
        run([sys.executable, ROOT / "scripts" / "smali_stage.py",
             EXTRACTED / "classes.dex", dex, "--no-rescale"] + extra_flags)
    keystore = resolve_keystore(args.keystore)
    make_keystore(keystore)
    signed = package(so, apksigner, zipalign, keystore,
                     abi=args.abi, dex=dex, suffix=suffix)
    print("\ndone: %s (%d bytes)" % (signed, signed.stat().st_size))
    print("install with: adb install -r -d %s" % signed)


if __name__ == "__main__":
    main()