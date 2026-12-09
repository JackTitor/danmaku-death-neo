#!/usr/bin/env python3
"""Timer-digit sync helper (needs numpy). Prints SHIFT_SEC=<s>: the time to add
to rec_A's trim so rec_B lines up, i.e. trim_B = trim_A + SHIFT_SEC.
Cross-correlates the GREEN HUD timer digits (green-only mask ignores the blue
arcs / background that differ between builds). Requires numpy.
usage: timer_sync.py rec_A.mp4 rec_B.mp4 [crop w:h:x:y] [fps] [combat_start_s]
"""
import numpy as np
import subprocess
import sys

CROP = sys.argv[3] if len(sys.argv) > 3 else "crop=160:44:560:20"
FPS = int(sys.argv[4]) if len(sys.argv) > 4 else 30
COMBAT = float(sys.argv[5]) if len(sys.argv) > 5 else 6.0
W, H = 160, 44


def masks(path):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", path,
                    "-vf", "%s,fps=%d,format=rgb24" % (CROP, FPS),
                    "-f", "rawvideo", "-pix_fmt", "rgb24", path + ".tm.rgb"], check=True)
    a = np.fromfile(path + ".tm.rgb", dtype=np.uint8)
    a = a[: (len(a) // (W * H * 3)) * (W * H * 3)].reshape(-1, H, W, 3).astype(np.int16)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    return ((G > 110) & (G > R + 35) & (G > B + 35)).astype(np.float32)


A = masks(sys.argv[1])
B = masks(sys.argv[2])
t0 = int(COMBAT * FPS)
maxs = int(1.8 * FPS)
best = None
curve = {}
for sh in range(-maxs, maxs + 1):
    if sh >= 0:
        A2, B2 = A[t0: len(A) - sh], B[t0 + sh:]
    else:
        A2, B2 = A[t0 - sh:], B[t0: len(B) + sh]
    n = min(len(A2), len(B2))
    if n < FPS:
        continue
    d = np.abs(A2[:n] - B2[:n]).mean()
    curve[sh] = d
    if best is None or d < best[1]:
        best = (sh, d)
print("SHIFT_SEC=%.4f (frames=%d mismatch=%.4f)" % (best[0] / FPS, best[0], best[1]))
print("TOP6 " + str([(s, round(float(v), 4)) for s, v in sorted(curve.items(), key=lambda kv: kv[1])[:6]]))
