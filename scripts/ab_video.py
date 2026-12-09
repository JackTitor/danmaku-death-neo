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
    # Deterministic timeline (identical on both builds): record starts at t=0,
    # START tapped at ~1.0s, combat begins at ~6.0s. Combat therefore sits at the
    # same clip offset in both recordings -> the side-by-side is time-aligned.
    adb_run(adb, "shell",
            "screenrecord --bit-rate 16000000 --size 720x1280 --time-limit %d %s >/dev/null 2>&1 &"
            % (seconds + 8, remote))
    time.sleep(1.0)
    tap(adb, *taps["start"])            # START -> GameBase / ready  (~t=1.0)
    time.sleep(5.0)
    tap(adb, *taps["combat"])           # begin combat               (~t=6.0)
    print("[%s] recording %ds ..." % (label, seconds))
    # wait past the time-limit so screenrecord finalizes the mp4 (moov atom)
    time.sleep(seconds + 4.0)
    dst = Path(outdir) / ("%s.mp4" % label)
    adb_run(adb, "pull", remote, str(dst))
    adb_run(adb, "shell", "rm", "-f", remote)
    print("[%s] -> %s (%s bytes)" % (label, dst, dst.stat().st_size if dst.exists() else "MISSING"))
    return dst


def detect_onset(fg, clip, tmp):
    """Return the combat-start time (s) in `clip` by finding the first tick of the
    centisecond HUD digits (crop is fixed at 1080x1920). Falls back to None."""
    import re
    tmp = Path(tmp)
    cmd = [fg, "-hide_banner", "-loglevel", "error", "-i", str(clip.resolve()),
           "-vf", "crop=56:47:533:96,signalstats,metadata=print:file=%s" % tmp.name,
           "-an", "-f", "null", "-"]
    subprocess.run(cmd, capture_output=True, text=True, cwd=str(tmp.parent))
    d = []
    t = None
    try:
        for line in open(tmp):
            m = re.search(r"pts_time:([\d.]+)", line)
            if m:
                t = float(m.group(1)); continue
            m = re.search(r"YDIF=([\d.eE+\-]+)", line)
            if m and t is not None:
                d.append((t, float(m.group(1)))); t = None
    except OSError:
        return None
    for i, (tt, v) in enumerate(d):
        if tt > 3.5 and v > 1.0:
            nxt = [vv for t2, vv in d if tt < t2 <= tt + 0.35]
            if nxt and max(nxt) > 2.0:
                return tt
    return None


def find_numpy_python(override):
    """Return a python executable that can import numpy (for timer_sync)."""
    for c in (override, os.environ.get("SYNC_PYTHON"),
              r"C:/Users/Jack/AppData/Local/Python/bin/python.exe",
              "python3", "python"):
        if not c:
            continue
        try:
            if subprocess.run([c, "-c", "import numpy"],
                              capture_output=True).returncode == 0:
                return c
        except OSError:
            pass
    return None


def timer_shift(py, a, b, outdir):
    """Green timer-digit cross-correlation -> trim_B = trim_A + shift."""
    import re
    if not py:
        return None
    script = Path(__file__).resolve().parent / "timer_sync.py"
    try:
        r = subprocess.run([py, str(script), str(a), str(b)],
                           capture_output=True, text=True, cwd=str(outdir))
    except OSError:
        return None
    m = re.search(r"SHIFT_SEC=(-?[\d.]+)", r.stdout)
    return float(m.group(1)) if m else None


def compose(fg, left, right, out, ltitle, rtitle, font, trim_l, trim_r, seconds=20):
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
    tl = "trim=start=%.3f:duration=%d,setpts=PTS-STARTPTS,fps=30" % (trim_l, seconds)
    tr = "trim=start=%.3f:duration=%d,setpts=PTS-STARTPTS,fps=30" % (trim_r, seconds)
    fc = ("[0:v]%s,scale=-2:720,%s[l];[1:v]%s,scale=-2:720,%s[r];"
          "[l][r]hstack=inputs=2[v]" % (tl, dt(ltitle), tr, dt(rtitle)))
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
    ap.add_argument("--pad-before", type=float, default=3.0,
                    help="seconds of stage intro to include before combat start")
    ap.add_argument("--adb")
    ap.add_argument("--sync-python",
                    help="python with numpy for timer-digit sync (auto-detected)")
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
    # auto-sync: trim each clip at its own combat-start (timer first tick)
    o60 = detect_onset(ff, l, outdir / "_onset_60.txt")
    o120 = detect_onset(ff, r, outdir / "_onset_120.txt")
    trim_l = max(0.0, (o60 if o60 is not None else 5.0) - args.pad_before)
    # exact sync: green timer-digit cross-correlation -> trim_r = trim_l + shift
    py = find_numpy_python(args.sync_python)
    sh = timer_shift(py, l, r, outdir)
    if sh is not None:
        trim_r = max(0.0, trim_l + sh)
        print("[sync] onsets %s/%s  timer_shift=%+.3fs -> trims %.3f/%.3f"
              % (o60, o120, sh, trim_l, trim_r))
    else:
        trim_r = max(0.0, (o120 if o120 is not None else 5.0) - args.pad_before)
        print("[sync] timer_sync unavailable (no numpy python); onset trims %.3f/%.3f"
              % (trim_l, trim_r))
    compose(ff, l, r, outdir / "compare_60_vs_120.mp4",
            "60Hz (reference)", "120Hz WIP", args.font,
            trim_l, trim_r, seconds=args.seconds)


if __name__ == "__main__":
    main()
