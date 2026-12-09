#!/usr/bin/env python3
"""Compare two captured frame sets (from scripts/diff_harness.py) and build an
HTML report: for each frame index, a side-by-side (60Hz | 120Hz), an absolute
difference image, and an SSIM score (1.0 == identical).

SSIM is computed with ffmpeg. SSIM is a *signal*, not a pass/fail verdict:
sub-pixel motion and float accumulation still lower it slightly even when the
rescaling is correct; a real 2x-unscaled value shows as a large structural
divergence that grows with time. Pair this with eyeballing the side-by-sides.

usage:
  python scripts/diff_compare.py --labels hz60:60Hz hz120:120Hz --outdir build/diff
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg not found on PATH")
    return exe


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def ssim(ff, a, b, downscale=False, gray=False):
    if downscale:
        g = ",format=gray" if gray else ""
        fc = "[0]scale=270:-2%s[x];[1]scale=270:-2%s[y];[x][y]ssim" % (g, g)
        r = run([ff, "-hide_banner", "-i", str(a), "-i", str(b),
                 "-filter_complex", fc, "-f", "null", "-"])
    else:
        r = run([ff, "-hide_banner", "-i", str(a), "-i", str(b),
                 "-lavfi", "ssim", "-f", "null", "-"])
    m = re.search(r"All:([0-9.]+)", r.stderr)
    return float(m.group(1)) if m else None


def make_pair(ff, a, b, sbs, diff):
    # side-by-side, each scaled to height 900
    run([ff, "-hide_banner", "-y", "-i", str(a), "-i", str(b),
         "-filter_complex",
         "[0]scale=-2:900[l];[1]scale=-2:900[r];[l][r]hstack=inputs=2", str(sbs)])
    # absolute difference
    run([ff, "-hide_banner", "-y", "-i", str(a), "-i", str(b),
         "-filter_complex", "[0][1]blend=all_mode=difference,scale=-2:900",
         "-frames:v", "1", str(diff)])


def load_meta(outdir, label):
    p = Path(outdir) / label / "meta.json"
    if not p.is_file():
        return None
    return json.loads(p.read_text())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default="hz60:60Hz,hz120:120Hz",
                    help="comma list label:display")
    ap.add_argument("--outdir", default=str(ROOT / "build" / "diff"))
    ap.add_argument("--window", type=float, default=2.5,
                    help="search +/- seconds in the other lane for the best match")
    args = ap.parse_args()
    ff = ffmpeg()
    outdir = Path(args.outdir)
    lanes = [lv.split(":", 1) for lv in args.labels.split(",")]
    (la, la_name), (lb, lb_name) = lanes[0], lanes[1]
    ma, mb = load_meta(outdir, la), load_meta(outdir, lb)
    if not ma or not mb:
        sys.exit("missing meta.json for %s/%s (run diff_harness.py first)" % (la, lb))

    rep = outdir / "report"
    rep.mkdir(parents=True, exist_ok=True)
    fa_list, fb_list = ma["frames"], mb["frames"]
    apath = lambda f: outdir / la / f["file"]
    bpath = lambda f: outdir / lb / f["file"]

    rows = []
    for fa_i in fa_list:
        ta = fa_i["elapsed"]
        best = (-1.0, None, None)  # (ssim, frame, dt)
        for fb_j in fb_list:
            dt = fb_j["elapsed"] - ta
            if abs(dt) > args.window:
                continue
            s = ssim(ff, apath(fa_i), bpath(fb_j), downscale=True, gray=True)
            if s is not None and s > best[0]:
                best = (s, fb_j, dt)
        if best[1] is None:
            print("frame %s: no candidate within +/-%.1fs" % (fa_i["idx"], args.window))
            continue
        s, bf, dt = best
        same = min(fb_list, key=lambda f: abs(f["elapsed"] - ta))
        s_same = ssim(ff, apath(fa_i), bpath(same), downscale=True, gray=True)
        sbs = rep / ("pair_%s_sbs.png" % fa_i["idx"])
        dif = rep / ("pair_%s_diff.png" % fa_i["idx"])
        make_pair(ff, apath(fa_i), bpath(bf), sbs, dif)
        rows.append({"idx": fa_i["idx"], "ta": ta, "tb": bf["elapsed"], "dt": dt,
                     "ssim": s, "ssim_same": s_same, "sbs": sbs.name, "diff": dif.name})
        print("frame %s  t=%.2f  best t=%.2f (dt=%+.2fs)  SSIM=%.4f  same=%s"
              % (fa_i["idx"], ta, bf["elapsed"], dt, s,
                 ("%.4f" % s_same) if s_same is not None else "n/a"))

    tick_a = (ma.get("ticks") or ["?"])[-1]
    tick_b = (mb.get("ticks") or ["?"])[-1]
    parts = ["<!doctype html><meta charset=utf-8><title>120Hz diff report</title>",
             "<style>body{background:#111;color:#ddd;font-family:system-ui,sans-serif}"
             "img{max-width:100%;border:1px solid #333;margin:2px}"
             ".row{margin:18px 0;border-top:1px solid #333;padding-top:8px}"
             ".hi{color:#8f8}.lo{color:#f88}table{border-collapse:collapse}"
             "td,th{padding:3px 8px;font-size:13px}</style>",
             "<h1>60Hz vs 120Hz frame diff</h1>",
             "<p><b>%s</b>: %s<br><b>%s</b>: %s</p>" % (
                 la_name, html.escape(tick_a), lb_name, html.escape(tick_b)),
             "<p>SSIM 1.0 = identical. Lower = divergence. Sub-pixel motion lowers it "
             "a little even when correct; a still-unscaled value drifts more over time.</p>",
             "<table><tr><th>#</th><th>t(60)</th><th>t(120)</th><th>SSIM</th></tr>"]
    for r in rows:
        cls = "hi" if (r["ssim"] or 0) >= 0.90 else "lo"
        parts.append("<tr><td>%d</td><td>%.2fs</td><td>%.2fs</td>"
                     "<td class='%s'>%s</td></tr>"
                     % (r["idx"], r["ta"], r["tb"],
                        cls, ("%.4f" % r["ssim"]) if r["ssim"] else "n/a"))
    parts.append("</table>")
    for r in rows:
        parts.append("<div class=row><h3>frame %d — %s | %s (SSIM %s)</h3>"
                     "<img src='%s'><br><small>absolute difference:</small>"
                     "<img src='%s'></div>"
                     % (r["idx"], la_name, lb_name,
                        ("%.4f" % r["ssim"]) if r["ssim"] else "n/a",
                        r["sbs"], r["diff"]))
    (rep / "index.html").write_text("".join(parts))
    print("\nreport: %s" % (rep / "index.html"))


if __name__ == "__main__":
    main()
