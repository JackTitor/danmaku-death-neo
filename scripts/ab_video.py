#!/usr/bin/env python3
"""Record the first N seconds of a stage on two builds and hstack them into one
captioned side-by-side video (ffmpeg), for eyeballing 60Hz-vs-120Hz differences.

Each build should be a --god --rng-fixed variant (invincible + deterministic) so
it plays the same stage unattended and the two recordings line up.

usage:
  python scripts/ab_video.py            # uses the default just-built APKs
  python scripts/ab_video.py --apk60 <a.apk> --apk120 <b.apk> --seconds 10
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = "jakiganicsystems.danmakudeath"
SPLASH = "jakiganicsystems.danmakudeath/.menu.SplashActivity"


def find_adb(override):
    for c in (override, os.environ.get("ADB"),
              r"C:/Users/Jack/AppData/Local/Android/Sdk/platform-tools/adb.exe",
              shutil.which("adb")):
        if c and Path(c).is_file():
            return c
    sys.exit("adb not found (pass --adb or set $ADB)")


def adb_run(adb, *a, binary=False):
    return subprocess.run([adb, *a], capture_output=True, text=(not binary)).stdout


def tap(adb, x, y):
    adb_run(adb, "shell", "input", "tap", str(x), str(y))


def top_activity(adb):
    out = adb_run(adb, "shell", "dumpsys", "activity", "activities")
    for line in out.splitlines():
        if "topResumedActivity" in line:
            import re
            m = re.search(r"([\w.]+/[\w.$]+)", line)
            return m.group(1) if m else line.strip()
    return "?"


def wait_activity(adb, needle, timeout=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if needle in top_activity(adb):
            return True
        time.sleep(0.4)
    return False


def record(adb, apk, label, outdir, seconds, fg, settle, taps):
    print("[%s] install %s" % (label, Path(apk).name))
    adb_run(adb, "install", "-r", "-d", str(apk))
    adb_run(adb, "shell", "am", "force-stop", PKG)
    adb_run(adb, "shell", "am", "start", "-n", SPLASH)
    # activity-verified navigation so both builds reach the SAME screen
    wait_activity(adb, "TitleActivity", 15)
    time.sleep(settle[0])
    for _ in range(4):
        tap(adb, *taps["title"])
        if wait_activity(adb, "StageSelectActivity", 3):
            break
        time.sleep(0.5)
    time.sleep(settle[1])
    for _ in range(4):
        tap(adb, *taps["stage"])
        if wait_activity(adb, "StageDetailActivity", 3):
            break
        time.sleep(0.5)
    time.sleep(settle[2])
    if "StageDetailActivity" not in top_activity(adb):
        print("[%s] WARN: not on StageDetail (%s)" % (label, top_activity(adb)))
    remote = "/sdcard/%s.mp4" % label
    adb_run(adb, "shell", "rm", "-f", remote)
    # start recording on the static StageDetail screen, then begin the stage after
    # a fixed lead so the game-start is at a known offset in the clip
    lead = 1.2
    adb_run(adb, "shell",
            "screenrecord --bit-rate 8000000 --time-limit %d %s >/dev/null 2>&1 &"
            % (seconds + 3, remote))
    time.sleep(lead)
    tap(adb, *taps["start"])            # START -> GameBase
    wait_activity(adb, "GameBase", 6)
    time.sleep(0.5)
    tap(adb, *taps["combat"])           # dismiss ready / begin combat
    print("[%s] recording ..." % label)
    time.sleep(seconds + 1.0)
    dst = Path(outdir) / ("%s.mp4" % label)
    adb_run(adb, "pull", remote, str(dst))
    adb_run(adb, "shell", "rm", "-f", remote)
    print("[%s] -> %s (%s bytes)" % (label, dst, dst.stat().st_size if dst.exists() else "MISSING"))
    return dst


def compose(fg, left, right, out, ltitle, rtitle, font, lead=1.2, seconds=10):
    out = Path(out)
    # copy the font beside the output and reference it by bare name (a Windows
    # drive colon in fontfile= breaks ffmpeg's filter parser)
    local_font = out.parent / "font.ttf"
    cand = Path("C:/Windows/Fonts") / font
    if cand.is_file():
        shutil.copyfile(cand, local_font)
        fontname = "font.ttf"
    else:
        fontname = font

    def dt(text):
        e = text.replace(":", r"\:")
        return ("drawtext=fontfile=%s:text='%s':x=14:y=14:"
                "fontsize=30:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=10"
                % (fontname, e))
    # trim both to the same stage window (start at `lead`, take `seconds`)
    trim = "trim=start=%s:duration=%s,setpts=PTS-STARTPTS" % (lead, seconds)
    fc = ("[0:v]%s,scale=-2:720,%s[l];[1:v]%s,scale=-2:720,%s[r];"
          "[l][r]hstack=inputs=2[v]" % (trim, dt(ltitle), trim, dt(rtitle)))
    cmd = [fg, "-hide_banner", "-y", "-i", str(left), "-i", str(right),
           "-filter_complex", fc, "-map", "[v]", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    print("[compose] %s" % " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(out.parent))
    if r.returncode:
        sys.exit("ffmpeg failed:\n%s" % r.stderr[-1500:])
    print("[compose] wrote %s" % out)


def main():
    d = ROOT / "build"
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk60", default=str(d / "danmaku_death-x86_64-stats-god-rngfix-fixed60.apk"))
    ap.add_argument("--apk120", default=str(d / "danmaku_death-x86_64-stats-god-rngfix-120hz.apk"))
    ap.add_argument("--outdir", default=str(d / "video"))
    ap.add_argument("--seconds", type=int, default=10)
    ap.add_argument("--adb")
    ap.add_argument("--font", default="arial.ttf")
    ap.add_argument("--compose-only", action="store_true",
                    help="reuse existing rec_60.mp4/rec_120.mp4 (skip recording)")
    args = ap.parse_args()
    ff = shutil.which("ffmpeg") or sys.exit("ffmpeg not found on PATH")
    adb = find_adb(args.adb)
    outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)

    # settle seconds: launch->title, title->stageselect, stageselect->detail
    settle = [9, 5, 5]
    taps = {"title": (540, 1095), "stage": (540, 278),
            "start": (540, 360), "combat": (540, 960)}

    if args.compose_only:
        l = outdir / "rec_60.mp4"
        r = outdir / "rec_120.mp4"
    else:
        l = record(adb, args.apk60, "rec_60", outdir, args.seconds, ff, settle, taps)
        r = record(adb, args.apk120, "rec_120", outdir, args.seconds, ff, settle, taps)
    if not (l.exists() and r.exists()):
        sys.exit("missing recording(s)")
    compose(ff, l, r, outdir / "compare_60_vs_120.mp4",
            "60Hz (reference)", "120Hz WIP", args.font,
            lead=1.2, seconds=args.seconds)


if __name__ == "__main__":
    main()
