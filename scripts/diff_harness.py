#!/usr/bin/env python3
"""Capture a timed frame sequence from one (god+rng-frozen) build for
60Hz-vs-120Hz screenshot diffing.

Installs the given APK on the running emulator, navigates into a stage with a
settle-based (static-screen) tap sequence so both builds land on the same
screen regardless of animation speed, then screencaps a sequence of frames at
fixed offsets measured from the "begin combat" tap (t0).

Frames + meta.json are written to <outdir>/<label>/.

usage:
  python scripts/diff_harness.py --apk build/danmaku_death-x86_64-stats-god-rngfix.apk \
      --label hz60 --outdir build/diff
  python scripts/diff_harness.py --apk build/danmaku_death-x86_64-stats-god-rngfix-120hz.apk \
      --label hz120 --outdir build/diff

The build must be a --god --rng-fixed variant so the ship cannot die and the
RNG is deterministic; otherwise the two runs are not comparable.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_adb(override):
    if override:
        return override
    for cand in (os.environ.get("ADB"),
                 r"C:/Users/Jack/AppData/Local/Android/Sdk/platform-tools/adb.exe",
                 shutil.which("adb")):
        if cand and Path(cand).is_file():
            return cand
    sys.exit("adb not found; pass --adb or set $ADB")


def adb_run(adb, *args, binary=False):
    r = subprocess.run([adb, *args], capture_output=True,
                       text=(not binary))
    return r.stdout  # bytes when binary=True, str otherwise


def tap(adb, x, y):
    adb_run(adb, "shell", "input", "tap", str(x), str(y))


def top_activity(adb):
    out = adb_run(adb, "shell", "dumpsys", "activity", "activities")
    for line in out.splitlines():
        if "topResumedActivity" in line:
            m = re.search(r"([\w.]+/[\w.$]+)", line)
            return m.group(1) if m else line.strip()
    return "?"


def tick_lines(adb):
    out = adb_run(adb, "logcat", "-d", "-s", "danmaku-stats")
    return [l.strip() for l in out.splitlines() if "ticks/s" in l][-6:]


def screencap(adb, path):
    data = adb_run(adb, "exec-out", "screencap", "-p", binary=True)
    Path(path).write_bytes(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", required=True)
    ap.add_argument("--label", required=True, help="e.g. hz60 / hz120")
    ap.add_argument("--outdir", default=str(ROOT / "build" / "diff"))
    ap.add_argument("--adb")
    ap.add_argument("--pkg", default="jakiganicsystems.danmakudeath")
    ap.add_argument("--splash", default="jakiganicsystems.danmakudeath/.menu.SplashActivity")
    # settle-based navigation (seconds) + taps (x y)
    ap.add_argument("--settle", default="9,5,5,6",
                    help="settle seconds before each of title/stage/start/combat taps")
    ap.add_argument("--taps", default="540:1095,540:278,540:360,540:960",
                    help="title START, stage-001, START, begin-combat taps as x:y")
    ap.add_argument("--offsets", default="0.7,1.05,1.4,1.75,2.1,2.5,2.9,3.3,3.7,4.1,4.5,5.0,5.5,6.0,6.5,7.0,7.5,8.0,8.5,9.0,9.5,10.0",
                    help="comma list of capture offsets (s) from t0")
    args = ap.parse_args()

    apk = Path(args.apk)
    if not apk.is_file():
        sys.exit("apk not found: %s" % apk)
    adb = find_adb(args.adb)
    outdir = Path(args.outdir) / args.label
    outdir.mkdir(parents=True, exist_ok=True)
    for p in outdir.glob("*.png"):
        p.unlink()

    settles = [float(s) for s in args.settle.split(",")]
    taps = [tuple(int(v) for v in t.split(":")) for t in args.taps.split(",")]
    offsets = [float(s) for s in args.offsets.split(",")]

    print("[harness] install %s" % apk.name)
    adb_run(adb, "install", "-r", "-d", str(apk))
    adb_run(adb, "shell", "am", "force-stop", args.pkg)
    adb_run(adb, "logcat", "-c")
    adb_run(adb, "shell", "am", "start", "-n", args.splash)

    steps = ["title", "stage", "START", "begin-combat"]
    acts = []
    for sec, (x, y), name in zip(settles, taps, steps):
        time.sleep(sec)
        tap(adb, x, y)
        acts.append((name, top_activity(adb)))
        print("[harness] tapped %s (%d,%d) -> %s" % (name, x, y, acts[-1][1]))

    t0 = time.monotonic()
    frames = []
    for i, off in enumerate(offsets):
        now = time.monotonic() - t0
        wait = off - now
        if wait > 0:
            time.sleep(wait)
        elapsed = time.monotonic() - t0
        fn = "frame_%02d.png" % i
        screencap(adb, outdir / fn)
        frames.append({"idx": i, "target": off, "elapsed": round(elapsed, 3),
                       "file": fn, "bytes": (outdir / fn).stat().st_size})
        print("[harness] frame %d @ %.3fs (target %.1f)" % (i, elapsed, off))

    meta = {
        "label": args.label,
        "apk": apk.name,
        "frames": frames,
        "final_activity": top_activity(adb),
        "ticks": tick_lines(adb),
        "taps": [{"step": s, "activity": a} for s, a in acts],
    }
    (outdir / "meta.json").write_text(json.dumps(meta, indent=2))
    print("[harness] final activity: %s" % meta["final_activity"])
    for t in meta["ticks"][-3:]:
        print("[harness] %s" % t)
    print("[harness] wrote %d frames -> %s" % (len(frames), outdir))


if __name__ == "__main__":
    main()
