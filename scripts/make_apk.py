"""Assemble the repacked APK from the extracted original plus the rebuilt native libs.

usage: make_apk.py out.apk [abi=path/to/libdanmakudeath.so ...]
"""
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import axml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "build", "extracted")
ORIGINAL_APK = os.environ.get("DD_ORIGINAL_APK") or os.path.join(ROOT, "danmaku_death.apk")
TARGET_SDK = 28
HTTP_LEGACY_LIB = "org.apache.http.legacy"

# Original files that belong to the old signature, and the lib dirs we replace.
SKIP_FILES = {"META-INF/CERT.RSA", "META-INF/CERT.SF", "META-INF/MANIFEST.MF"}
SKIP_PREFIXES = ("lib/",)


def patch_manifest(data):
    nodes, res_ids = axml.parse(data)
    out = []
    found_sdk = found_lib = False
    for node in nodes:
        if node.kind == axml.START:
            if node.name == "uses-sdk":
                for i, (ns, name, raw, dtype, dval) in enumerate(node.attrs):
                    if name == "targetSdkVersion":
                        print("manifest: targetSdkVersion %d -> %d" % (dval, TARGET_SDK))
                        node.attrs[i] = (ns, name, raw, dtype, TARGET_SDK)
                        found_sdk = True
            elif node.name == "application" and not found_lib:
                # targetSdk >= 28 drops the legacy Apache HTTP client from the
                # boot classpath; declaring the optional shared library puts it
                # back (the game's network code uses org.apache.http).
                out.append(node)
                out.append(axml.Node(
                    axml.START, line=node.line, ns=None, name="uses-library",
                    attrs=[(axml.ANDROID_NS, "name", HTTP_LEGACY_LIB,
                            axml.TYPE_STRING, HTTP_LEGACY_LIB),
                           (axml.ANDROID_NS, "required", None,
                            axml.TYPE_INT_BOOLEAN, 0)]))
                out.append(axml.Node(axml.END, line=node.line, ns=None,
                                     name="uses-library"))
                print("manifest: added <uses-library %s>" % HTTP_LEGACY_LIB)
                found_lib = True
                continue
        out.append(node)
    assert found_sdk, "targetSdkVersion not found"
    assert found_lib, "<application> not found"
    return axml.build(out, res_ids)


def main():
    out = sys.argv[1]
    abis = {}
    dex_path = None
    for arg in sys.argv[2:]:
        key, path = arg.split("=", 1)
        if key == "dex":
            dex_path = path
        else:
            abis[key] = path

    entries = []  # (name, bytes)
    for dirpath, dirnames, filenames in os.walk(SRC):
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, SRC).replace(os.sep, "/")
            if rel in SKIP_FILES or rel.startswith(SKIP_PREFIXES):
                continue
            with open(full, "rb") as f:
                data = f.read()
            if rel == "AndroidManifest.xml":
                data = patch_manifest(data)
            elif rel == "classes.dex" and dex_path:
                with open(dex_path, "rb") as f:
                    data = f.read()
                print("using patched dex %s (%d bytes)" % (dex_path, len(data)))
            entries.append((rel, data))

    # native libs: keep the original armeabi-v7a build, add the rebuilt ones
    v7a = os.path.join(SRC, "lib", "armeabi-v7a", "libdanmakudeath.so")
    with open(v7a, "rb") as f:
        entries.append(("lib/armeabi-v7a/libdanmakudeath.so", f.read()))
    for abi, path in abis.items():
        with open(path, "rb") as f:
            entries.append(("lib/%s/libdanmakudeath.so" % abi, f.read()))

    # Mirror the original APK's per-entry compression: aapt stores png/ogg/arsc
    # uncompressed so that Resources.openRawResourceFd() keeps working.
    with zipfile.ZipFile(ORIGINAL_APK) as orig:
        compress = {i.filename: i.compress_type for i in orig.infolist()}

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in entries:
            ctype = compress.get(name, zipfile.ZIP_DEFLATED)
            if ctype == zipfile.ZIP_STORED:
                info = zipfile.ZipInfo(name, date_time=(2026, 11, 18, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                z.writestr(info, data)
            else:
                z.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    print("wrote %s (%d entries, %d bytes)" % (out, len(entries), os.path.getsize(out)))


main()
