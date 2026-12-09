#!/usr/bin/env python3
"""fetch_smali_tools.py — populate build/tools/ with the smali/baksmali jars
that scripts/smali_stage.py needs, so 120 Hz builds are reproducible.

Fetches from Maven Central / Google Maven:
  * smali 3.0.9 (assembler)          -> build/tools/smali-3.0.9-g.jar
  * smali-dexlib2 3.0.9              -> build/tools/smali-dexlib2-3.0.9.jar
  * smali-util 3.0.9                 -> build/tools/smali-util-3.0.9.jar
  * jcommander 1.72                  -> build/tools/jcommander-1.72.jar
  * antlr-runtime 3.5.2              -> build/tools/antlr-runtime-3.5.2.jar
  * guava 32.1.3-jre                 -> build/tools/guava-32.1.3-jre.jar

baksmali 3.0.9 is NOT published to a public Maven repo; it ships inside Android
Studio.  This script copies it (and dexlib2/util) out of an installed Android
Studio into build/tools/ if it finds one; otherwise pass --baksmali-jar, or drop
smali-baksmali-3.0.9.jar into build/tools/ yourself.
"""
import argparse
import os
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "build" / "tools"

MAVEN = {
    "smali-3.0.9-g.jar":
        "https://maven.google.com/com/android/tools/smali/smali/3.0.9/smali-3.0.9.jar",
    "smali-dexlib2-3.0.9.jar":
        "https://maven.google.com/com/android/tools/smali/smali-dexlib2/3.0.9/smali-dexlib2-3.0.9.jar",
    "smali-util-3.0.9.jar":
        "https://maven.google.com/com/android/tools/smali/smali-util/3.0.9/smali-util-3.0.9.jar",
    "jcommander-1.72.jar":
        "https://repo1.maven.org/maven2/com/beust/jcommander/1.72/jcommander-1.72.jar",
    "antlr-runtime-3.5.2.jar":
        "https://repo1.maven.org/maven2/org/antlr/antlr-runtime/3.5.2/antlr-runtime-3.5.2.jar",
    "guava-32.1.3-jre.jar":
        "https://repo1.maven.org/maven2/com/google/guava/guava/32.1.3-jre/guava-32.1.3-jre.jar",
}

AS_BAKSMALI = [
    r"C:/Data/Apps/Android Studio",
    r"C:/Program Files/Android/Android Studio",
    os.path.expanduser("~/Applications/Android Studio.app/Contents"),
    "/opt/android-studio",
]


def fetch(name, url):
    dst = TOOLS / name
    if dst.is_file() and dst.stat().st_size > 10000:
        print("  have %s" % name)
        return
    print("  GET %s" % name)
    try:
        with urllib.request.urlopen(url, timeout=90) as r, open(dst, "wb") as f:
            f.write(r.read())
    except Exception as e:
        sys.exit("error: failed to download %s: %s" % (name, e))
    if dst.stat().st_size < 10000:
        dst.unlink()
        sys.exit("error: %s looks empty/corrupt (%d bytes)" % (name, dst.stat().st_size))


def copy_baksmali(explicit):
    dst = TOOLS / "smali-baksmali-3.0.9.jar"
    if dst.is_file() and dst.stat().st_size > 10000:
        print("  have smali-baksmali-3.0.9.jar")
        return
    cands = [explicit] if explicit else []
    for base in AS_BAKSMALI:
        cands.append(os.path.join(base, "plugins", "android", "lib", "smali-baksmali-3.0.9.jar"))
    for c in cands:
        if c and Path(c).is_file():
            shutil.copy2(c, dst)
            print("  copied baksmali from %s" % c)
            return
    sys.exit("error: smali-baksmali-3.0.9.jar not found — install Android Studio, "
             "pass --baksmali-jar, or drop it into build/tools/")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--baksmali-jar", help="path to smali-baksmali-3.0.9.jar")
    args = ap.parse_args()
    TOOLS.mkdir(parents=True, exist_ok=True)
    print("fetching smali toolchain -> %s" % TOOLS)
    for name, url in MAVEN.items():
        fetch(name, url)
    copy_baksmali(args.baksmali_jar)
    print("done. scripts/smali_stage.py will use these automatically.")


if __name__ == "__main__":
    main()
