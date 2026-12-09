#!/usr/bin/env python3
"""smali_stage.py — apply small, size-changing edits to a dex via smali.

The byte-level patcher (dexpatch.py) is limited to size-preserving rewrites.
Some rescales need to widen a literal (rem-int/lit8 -> lit16, const/4 ->
const/16) or otherwise change instruction width, which shifts every downstream
offset.  This stage handles exactly those: it disassembles the (already
byte-patched) dex with baksmali, applies a small table of text edits to the
smali, and reassembles with smali — the assembler recomputes all offsets, so the
dex is valid at any size.

Edits are addressed by (class, method-name, old-line, new-line, expected count);
the old line is a regex matched against a whole instruction line so a mismatch
aborts rather than corrupting.

usage:
    python scripts/smali_stage.py IN.dex OUT.dex [--smali-cp CP]

Requires (Java on PATH / JAVA_HOME):
  * baksmali + smali 3.0.9 (dexlib2, util), guava, jcommander 1.72,
    antlr-runtime 3.5.2.  Resolved from --smali-cp, $SMALI_CP, or jars found in
    build/tools plus an Android Studio install.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IS_WIN = sys.platform == "win32"

# ---------------------------------------------------------------------------
# Edit table: (class, method_name, old_regex, new_replacement, expected_count)
#   old_regex matches one whole (stripped) instruction line; \1 = indent,
#   \2,\3 = the register operands, so the rewrite keeps them.
#   These are the lit8-overflow EQUALITY cadence gates (2N > 127): doubling the
#   modulus is the exact real-time-preserving transform, but it needs lit16.
# ---------------------------------------------------------------------------
# Edit table — addressed by (class, method-name, instruction-index within the
# method, expected stripped line, replacement stripped line).  The index is
# stable because dexpatch.py never adds/removes instructions, and the expected-
# line assertion aborts on any drift rather than corrupting.
EDITS = [
    # --- 4 lit8-overflow EQUALITY gates (lit8 -> lit16) ---
    ("jakiganicsystems/danmakudeath/b/f", "h", 40,
     "rem-int/lit8 v0, v0, 0x5a", "rem-int/lit16 v0, v0, 0xb4"),   # .t %90 -> %180
    ("jakiganicsystems/danmakudeath/b/h", "f", 345,
     "rem-int/lit8 v0, v0, 0x50", "rem-int/lit16 v0, v0, 0xa0"),   # .C %80==10 -> %160
    ("jakiganicsystems/danmakudeath/b/h", "f", 368,
     "rem-int/lit8 v0, v0, 0x50", "rem-int/lit16 v0, v0, 0xa0"),   # .C %80==50 -> %160
    ("jakiganicsystems/danmakudeath/b/o", "f", 34,
     "rem-int/lit8 v0, v0, 0x50", "rem-int/lit16 v0, v0, 0xa0"),   # .s %80 -> %160
    # --- b/af: phase window + angular divisor .Q + spawn period .R ---
    #   window (.T % 500 < 220) -> (% 1000 < 440)
    ("jakiganicsystems/danmakudeath/b/af", "z", 9,
     "rem-int/lit16 v0, v0, 0x1f4", "rem-int/lit16 v0, v0, 0x3e8"),
    ("jakiganicsystems/danmakudeath/b/af", "z", 10,
     "const/16 v1, 0xdc", "const/16 v1, 0x1b8"),
    #   v2 = 8 -> 16 : doubles b2.Q and b3.R/b4.R together (both .Q the angular
    #   divisor and .R the spawn period must double, and v2 feeds exactly these)
    ("jakiganicsystems/danmakudeath/b/af", "d", 0,
     "const/16 v2, 0x8", "const/16 v2, 0x10"),
    #   b1.Q 7 -> 14  (const/4 widened to const/16)
    ("jakiganicsystems/danmakudeath/b/af", "d", 25,
     "const/4 v0, 0x7", "const/16 v0, 0xe"),
    #   b1.R 11 -> 22 ; b2.R 10 -> 20 ; b3.Q 12 -> 24 ; b4.Q 14 -> 28
    ("jakiganicsystems/danmakudeath/b/af", "d", 27,
     "const/16 v0, 0xb", "const/16 v0, 0x16"),
    ("jakiganicsystems/danmakudeath/b/af", "d", 43,
     "const/16 v0, 0xa", "const/16 v0, 0x14"),
    ("jakiganicsystems/danmakudeath/b/af", "d", 52,
     "const/16 v0, 0xc", "const/16 v0, 0x18"),
    ("jakiganicsystems/danmakudeath/b/af", "d", 62,
     "const/16 v0, 0xe", "const/16 v0, 0x1c"),
    # --- b/w: phase window + .A/.B/.F periods.  Shared regs v2/v4 also feed the
    #     non-doubling .G, so the two .F stores and one .B store that use a
    #     shared reg are redirected through scratch v0 (free at each point). ---
    #   window .C % 700 < 350 -> % 1400 < 700
    ("jakiganicsystems/danmakudeath/b/w", "g", 79,
     "rem-int/lit16 v0, v0, 0x2bc", "rem-int/lit16 v0, v0, 0x578"),
    ("jakiganicsystems/danmakudeath/b/w", "g", 80,
     "const/16 v1, 0x15e", "const/16 v1, 0x2bc"),
    #   .A: v5 140 -> 280 (b1..b3) ; b4 const 100 -> 200
    ("jakiganicsystems/danmakudeath/b/w", "d", 1,
     "const/16 v5, 0x8c", "const/16 v5, 0x118"),
    ("jakiganicsystems/danmakudeath/b/w", "d", 58,
     "const/16 v0, 0x64", "const/16 v0, 0xc8"),
    #   .B: 12->24, 10->20, 7->14 (const/4 widen), b4 v4=4 -> scratch 8
    ("jakiganicsystems/danmakudeath/b/w", "d", 27,
     "const/16 v0, 0xc", "const/16 v0, 0x18"),
    ("jakiganicsystems/danmakudeath/b/w", "d", 38,
     "const/16 v0, 0xa", "const/16 v0, 0x14"),
    ("jakiganicsystems/danmakudeath/b/w", "d", 52,
     "const/4 v0, 0x7", "const/16 v0, 0xe"),
    ("jakiganicsystems/danmakudeath/b/w", "d", 62,
     "iput v4, p0, Ljakiganicsystems/danmakudeath/b/w;->B:I",
     "const/16 v0, 0x8\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/w;->B:I"),
    #   .F: b1 v4=4 -> scratch 8 ; b2 v2=3 -> scratch 6 ; v6 2->4 (b3,b4)
    ("jakiganicsystems/danmakudeath/b/w", "d", 31,
     "iput v4, p0, Ljakiganicsystems/danmakudeath/b/w;->F:I",
     "const/16 v0, 0x8\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/w;->F:I"),
    ("jakiganicsystems/danmakudeath/b/w", "d", 42,
     "iput v2, p0, Ljakiganicsystems/danmakudeath/b/w;->F:I",
     "const/16 v0, 0x6\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/w;->F:I"),
    ("jakiganicsystems/danmakudeath/b/w", "d", 0,
     "const/4 v6, 0x2", "const/4 v6, 0x4"),
    # --- b/z: leftover per-element phase gate %150 == 2*idx+1 -> %300.
    #     .G <= 26 so 2*idx+1 <= 51 < 150: no element is dead at %150, so %300
    #     activates nothing new (the earlier dead-element worry did not apply). ---
    ("jakiganicsystems/danmakudeath/b/z", "f", 177,
     "rem-int/lit16 v0, v0, 0x96", "rem-int/lit16 v0, v0, 0x12c"),
    # --- b/q: window (.A % 7) < .C  ->  (.A % 14) < 2*.C.  .C per-diff 4/3/2/2 -->
    #     8/6/4/4; v5/v3/v2 also feed .u/.E (spawn params / a() getter, not
    #     per-tick), so each .C store is redirected through scratch v0. ---
    ("jakiganicsystems/danmakudeath/b/q", "g", 13,
     "rem-int/lit8 v0, v0, 0x7", "rem-int/lit8 v0, v0, 0xe"),
    ("jakiganicsystems/danmakudeath/b/q", "d", 65,
     "iput v2, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I",
     "const/16 v0, 0x4\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I"),
    ("jakiganicsystems/danmakudeath/b/q", "d", 51,
     "iput v2, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I",
     "const/16 v0, 0x4\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I"),
    ("jakiganicsystems/danmakudeath/b/q", "d", 41,
     "iput v3, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I",
     "const/16 v0, 0x6\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I"),
    ("jakiganicsystems/danmakudeath/b/q", "d", 31,
     "iput v5, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I",
     "const/16 v0, 0x8\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I"),
    # --- b/q$a: child gate (.j % 7) < b/q.a(parent); parent a() returns .E.
    #     %7->%14 and parent .E 3->6 (b1), 2->4 (b2); 0 stays. .E stores share
    #     v3/v2 with .u/.C, so redirect through scratch v0 in b/q.d. ---
    ("jakiganicsystems/danmakudeath/b/q$a", "a", 48,
     "rem-int/lit8 v0, v0, 0x7", "rem-int/lit8 v0, v0, 0xe"),
    ("jakiganicsystems/danmakudeath/b/q", "d", 40,
     "iput v2, p0, Ljakiganicsystems/danmakudeath/b/q;->E:I",
     "const/16 v0, 0x4\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->E:I"),
    ("jakiganicsystems/danmakudeath/b/q", "d", 30,
     "iput v3, p0, Ljakiganicsystems/danmakudeath/b/q;->E:I",
     "const/16 v0, 0x6\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->E:I"),
    # --- b/i$a: gate (X%12==0) && (X%80 < b/i.d(parent)); d() returns .B.
    #     %80 -> %160 (lit8->lit16) and parent .B 12/20/25/40/40 -> 24/40/50/80/80.
    #     b/i .B stores are const/16 v0 (own scratch) so no sharing; full-sig
    #     addressing because b/i overloads d() (getter d(b/i)I vs setter d()V). ---
    ("jakiganicsystems/danmakudeath/b/i$a", "a()V", 88,
     "rem-int/lit8 v0, v0, 0x50", "rem-int/lit16 v0, v0, 0xa0"),
    ("jakiganicsystems/danmakudeath/b/i", "<init>()V", 20,
     "const/16 v0, 0x28", "const/16 v0, 0x50"),
    ("jakiganicsystems/danmakudeath/b/i", "d()V", 28,
     "const/16 v0, 0xc", "const/16 v0, 0x18"),
    ("jakiganicsystems/danmakudeath/b/i", "d()V", 55,
     "const/16 v0, 0x14", "const/16 v0, 0x28"),
    ("jakiganicsystems/danmakudeath/b/i", "d()V", 65,
     "const/16 v0, 0x19", "const/16 v0, 0x32"),
    ("jakiganicsystems/danmakudeath/b/i", "d()V", 74,
     "const/16 v0, 0x28", "const/16 v0, 0x50"),
    # --- b/ae: .D%dH==0, .D%dQ==Q-40, .D%dQ==Q-1 (all equality; divisor fields
    #     single-role, const-set). Double .H 70/120/70/47/37 and .Q
    #     60/100/95/85/74; the Q-40 phase becomes -80 (Q-1 auto-scales). ---
    ("jakiganicsystems/danmakudeath/b/ae", "<init>()V", 30, "const/16 v0, 0x46", "const/16 v0, 0x8c"),
    ("jakiganicsystems/danmakudeath/b/ae", "<init>()V", 42, "const/16 v0, 0x3c", "const/16 v0, 0x78"),
    ("jakiganicsystems/danmakudeath/b/ae", "d()V", 92, "const/16 v0, 0x78", "const/16 v0, 0xf0"),
    ("jakiganicsystems/danmakudeath/b/ae", "d()V", 118, "const/16 v0, 0x46", "const/16 v0, 0x8c"),
    ("jakiganicsystems/danmakudeath/b/ae", "d()V", 127, "const/16 v0, 0x2f", "const/16 v0, 0x5e"),
    ("jakiganicsystems/danmakudeath/b/ae", "d()V", 135, "const/16 v0, 0x25", "const/16 v0, 0x4a"),
    ("jakiganicsystems/danmakudeath/b/ae", "d()V", 152, "const/16 v0, 0x64", "const/16 v0, 0xc8"),
    ("jakiganicsystems/danmakudeath/b/ae", "d()V", 164, "const/16 v0, 0x5f", "const/16 v0, 0xbe"),
    ("jakiganicsystems/danmakudeath/b/ae", "d()V", 176, "const/16 v0, 0x55", "const/16 v0, 0xaa"),
    ("jakiganicsystems/danmakudeath/b/ae", "d()V", 187, "const/16 v0, 0x4a", "const/16 v0, 0x94"),
    ("jakiganicsystems/danmakudeath/b/ae", "g()V", 97, "add-int/lit8 v1, v1, -0x28", "add-int/lit8 v1, v1, -0x50"),
    # --- b/c: .I%dH==0, .I%dQ==0 (equality; divisors single-role). Double .H
    #     15/17/12/6/5 and .Q 25/33/25/22/20 (const/4 6,5 -> const/16). ---
    ("jakiganicsystems/danmakudeath/b/c", "<init>()V", 31, "const/16 v0, 0xf", "const/16 v0, 0x1e"),
    ("jakiganicsystems/danmakudeath/b/c", "d()V", 29, "const/16 v0, 0x11", "const/16 v0, 0x22"),
    ("jakiganicsystems/danmakudeath/b/c", "d()V", 50, "const/16 v0, 0xc", "const/16 v0, 0x18"),
    ("jakiganicsystems/danmakudeath/b/c", "d()V", 71, "const/4 v0, 0x6", "const/16 v0, 0xc"),
    ("jakiganicsystems/danmakudeath/b/c", "d()V", 92, "const/4 v0, 0x5", "const/16 v0, 0xa"),
    ("jakiganicsystems/danmakudeath/b/c", "<init>()V", 42, "const/16 v0, 0x19", "const/16 v0, 0x32"),
    ("jakiganicsystems/danmakudeath/b/c", "d()V", 32, "const/16 v0, 0x21", "const/16 v0, 0x42"),
    ("jakiganicsystems/danmakudeath/b/c", "d()V", 53, "const/16 v0, 0x19", "const/16 v0, 0x32"),
    ("jakiganicsystems/danmakudeath/b/c", "d()V", 75, "const/16 v0, 0x16", "const/16 v0, 0x2c"),
    ("jakiganicsystems/danmakudeath/b/c", "d()V", 96, "const/16 v0, 0x14", "const/16 v0, 0x28"),
    # --- b/m: .w%dX==0, .w%dY==0 (equality; single-role). Double .x 6/8/7/6/5
    #     and .y 14/19/17/14/9 (const/4 6,7,6,5 -> const/16). ---
    ("jakiganicsystems/danmakudeath/b/m", "<init>()V", 32, "const/4 v0, 0x6", "const/16 v0, 0xc"),
    ("jakiganicsystems/danmakudeath/b/m", "d()V", 23, "const/16 v0, 0x8", "const/16 v0, 0x10"),
    ("jakiganicsystems/danmakudeath/b/m", "d()V", 54, "const/4 v0, 0x7", "const/16 v0, 0xe"),
    ("jakiganicsystems/danmakudeath/b/m", "d()V", 83, "const/4 v0, 0x6", "const/16 v0, 0xc"),
    ("jakiganicsystems/danmakudeath/b/m", "d()V", 115, "const/4 v0, 0x5", "const/16 v0, 0xa"),
    ("jakiganicsystems/danmakudeath/b/m", "<init>()V", 34, "const/16 v0, 0xe", "const/16 v0, 0x1c"),
    ("jakiganicsystems/danmakudeath/b/m", "d()V", 25, "const/16 v0, 0x13", "const/16 v0, 0x26"),
    ("jakiganicsystems/danmakudeath/b/m", "d()V", 56, "const/16 v0, 0x11", "const/16 v0, 0x22"),
    ("jakiganicsystems/danmakudeath/b/m", "d()V", 85, "const/16 v0, 0xe", "const/16 v0, 0x1c"),
    ("jakiganicsystems/danmakudeath/b/m", "d()V", 117, "const/16 v0, 0x9", "const/16 v0, 0x12"),
    # --- b/g: .q%dW==0 (.w), .q%dY==10 / ==20 (.y, phase consts double too). ---
    ("jakiganicsystems/danmakudeath/b/g", "<init>()V", 11, "const/16 v0, 0xc", "const/16 v0, 0x18"),
    ("jakiganicsystems/danmakudeath/b/g", "d()V", 23, "const/16 v0, 0x17", "const/16 v0, 0x2e"),
    ("jakiganicsystems/danmakudeath/b/g", "d()V", 46, "const/16 v0, 0x12", "const/16 v0, 0x24"),
    ("jakiganicsystems/danmakudeath/b/g", "d()V", 53, "const/16 v0, 0xe", "const/16 v0, 0x1c"),
    ("jakiganicsystems/danmakudeath/b/g", "d()V", 60, "const/16 v0, 0xb", "const/16 v0, 0x16"),
    ("jakiganicsystems/danmakudeath/b/g", "<init>()V", 15, "const/16 v0, 0x3c", "const/16 v0, 0x78"),
    ("jakiganicsystems/danmakudeath/b/g", "d()V", 63, "const/16 v0, 0x46", "const/16 v0, 0x8c"),
    ("jakiganicsystems/danmakudeath/b/g", "d()V", 70, "const/16 v0, 0x41", "const/16 v0, 0x82"),
    ("jakiganicsystems/danmakudeath/b/g", "d()V", 76, "const/16 v0, 0x3c", "const/16 v0, 0x78"),
    ("jakiganicsystems/danmakudeath/b/g", "d()V", 83, "const/16 v0, 0x37", "const/16 v0, 0x6e"),
    ("jakiganicsystems/danmakudeath/b/g", "g()V", 8, "const/16 v1, 0xa", "const/16 v1, 0x14"),
    ("jakiganicsystems/danmakudeath/b/g", "g()V", 19, "const/16 v1, 0x14", "const/16 v1, 0x28"),
    # --- b/n: int timeline (.t thresholds) + divisor fields (.u/.v).  Floats
    #     already rescaled in batch2.  .u br0 uses v5=50, shared with .B br3=50
    #     (a count, not a period) -> redirect .u store via scratch v0=100. ---
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 26,
     "iput v5, p0, Ljakiganicsystems/danmakudeath/b/n;->u:I",
     "const/16 v0, 0x64\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/n;->u:I"),
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 44, "const/16 v0, 0x2d", "const/16 v0, 0x5a"),   # .u 45->90
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 55, "const/16 v0, 0x23", "const/16 v0, 0x46"),   # .u 35->70
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 69, "const/16 v0, 0x1e", "const/16 v0, 0x3c"),   # .u 30->60
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 82, "const/16 v0, 0x1b", "const/16 v0, 0x36"),   # .u 27->54
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 27, "const/16 v0, 0xb4", "const/16 v0, 0x168"),  # .v 180->360
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 46, "const/16 v0, 0xaa", "const/16 v0, 0x154"),  # .v 170->340
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 57, "const/16 v0, 0x91", "const/16 v0, 0x122"),  # .v 145->290
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 71, "const/16 v0, 0x82", "const/16 v0, 0x104"),  # .v 130->260
    ("jakiganicsystems/danmakudeath/b/n", "d()V", 84, "const/16 v0, 0x78", "const/16 v0, 0xf0"),   # .v 120->240
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 120, "const/16 v1, 0x2b", "const/16 v1, 0x56"),  # phase 43->86
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 127, "const/16 v1, 0x56", "const/16 v1, 0xac"),  # phase 86->172
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 132, "const/16 v1, 0x12c", "const/16 v1, 0x258"),# .t<300->600
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 142, "const/16 v1, 0x5a", "const/16 v1, 0xb4"),  # .t<90->180
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 149, "const/16 v1, 0x3c", "const/16 v1, 0x78"),  # .t<60->120
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 191, "const/16 v1, 0x58", "const/16 v1, 0xb0"),  # .t>=88->176
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 208, "const/16 v1, 0x64", "const/16 v1, 0xc8"),  # .t<100->200
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 215, "const/16 v1, 0x78", "const/16 v1, 0xf0"),  # .t<120->240
    ("jakiganicsystems/danmakudeath/b/n", "f()V", 235, "const/16 v1, 0x14", "const/16 v1, 0x28"),  # .t<20->40
    # --- b/j: int timeline (.w thresholds) + divisor fields (.y/.F/.D/.I) +
    #     missed mirror floats .H (x-sweep) and .z accumulator.  v3=3 shared by
    #     .y br1 & .F br2/br3 (all double -> one const edit); .D br3 uses v2=25
    #     shared with .A (leave .A) -> scratch v0. div-int2 phase auto-scales. ---
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 3, "const/4 v3, 0x3", "const/16 v3, 0x6"),
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 23, "const/4 v0, 0x4", "const/16 v0, 0x8"),    # .y br0
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 60, "const/4 v0, 0x2", "const/16 v0, 0x4"),    # .y br2
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 77, "const/4 v0, 0x2", "const/16 v0, 0x4"),    # .y br3
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 32, "const/4 v0, 0x7", "const/16 v0, 0xe"),    # .F br0
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 51, "const/4 v0, 0x5", "const/16 v0, 0xa"),    # .F br1
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 29, "const/16 v0, 0x64", "const/16 v0, 0xc8"), # .D br0
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 47, "const/16 v0, 0x50", "const/16 v0, 0xa0"), # .D br1
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 67, "const/16 v0, 0x37", "const/16 v0, 0x6e"), # .D br2
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 85,
     "iput v2, p0, Ljakiganicsystems/danmakudeath/b/j;->D:I",
     "const/16 v0, 0x32\n    iput v0, p0, Ljakiganicsystems/danmakudeath/b/j;->D:I"),             # .D br3 25->50
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 38, "const/16 v0, 0xc", "const/16 v0, 0x18"),  # .I br0
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 57, "const/16 v0, 0xa", "const/16 v0, 0x14"),  # .I br1
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 74, "const/16 v0, 0x8", "const/16 v0, 0x10"),  # .I br2
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 91, "const/4 v0, 0x4", "const/16 v0, 0x8"),    # .I br3
    ("jakiganicsystems/danmakudeath/b/j", "f()V", 78, "const/16 v1, 0xa", "const/16 v1, 0x14"),  # .w<10->20
    ("jakiganicsystems/danmakudeath/b/j", "f()V", 141, "const/16 v1, 0x28", "const/16 v1, 0x50"),# .w<40->80
    ("jakiganicsystems/danmakudeath/b/j", "f()V", 213, "const/16 v1, 0x1cc", "const/16 v1, 0x398"),# .w<460->920
    ("jakiganicsystems/danmakudeath/b/j", "f()V", 297, "const/16 v1, 0x6e", "const/16 v1, 0xdc"),# .w<110->220
    #   .H (x-sweep rate) halve: 7/6/5.5/5.5 -> 3.5/3/2.75/2.75
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 36, "const/high16 v0, 0x40e00000    # 7.0f", "const/high16 v0, 0x40600000    # 3.5f"),
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 55, "const/high16 v0, 0x40c00000    # 6.0f", "const/high16 v0, 0x40400000    # 3.0f"),
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 72, "const/high16 v0, 0x40b00000    # 5.5f", "const/high16 v0, 0x40300000    # 2.75f"),
    ("jakiganicsystems/danmakudeath/b/j", "d()V", 89, "const/high16 v0, 0x40b00000    # 5.5f", "const/high16 v0, 0x40300000    # 2.75f"),
    #   .z aim accumulator rate: 4.0 + rand*1.0 -> 2.0 + rand*0.5
    ("jakiganicsystems/danmakudeath/b/j", "f()V", 59, "const/high16 v1, 0x40800000    # 4.0f", "const/high16 v1, 0x40000000    # 2.0f"),
    ("jakiganicsystems/danmakudeath/b/j", "f()V", 62, "const/high16 v3, 0x3f800000    # 1.0f", "const/high16 v3, 0x3f000000    # 0.5f"),
    # --- b/v: FULL inverse-timestep rescale (2-state machine).  periods .z/.T/.ac,
    #     counts .B/.M/.ae, durations .af + .I>=30/35/50 -> x2; per-frame rate .v
    #     -> half; per-frame/iteration multipliers .y/.S/.ab -> sqrt; .Y ramp 0.4->0.2.
    #     LEAVE .J (feeds .O which auto-scales with .M), .Q/.P absolute/random,
    #     .w/.x growing scale (flagged uncertain). ---
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 36, 'const/4 v0, 0x6', 'const/16 v0, 0xc'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 73, 'const/4 v0, 0x5', 'const/16 v0, 0xa'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 92, 'const/4 v0, 0x5', 'const/16 v0, 0xa'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 115, 'const/4 v0, 0x5', 'const/16 v0, 0xa'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 0, 'const/4 v6, 0x3', 'const/16 v6, 0x6'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 262, 'const/4 v0, 0x4', 'const/16 v0, 0x8'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 282, 'const/4 v0, 0x4', 'const/16 v0, 0x8'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 303, 'const/4 v0, 0x4', 'const/16 v0, 0x8'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 39, 'const/4 v0, 0x7', 'const/16 v0, 0xe'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 76, 'const/4 v0, 0x7', 'const/16 v0, 0xe'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 95, 'const/4 v0, 0x6', 'const/16 v0, 0xc'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 118, 'const/4 v0, 0x7', 'const/16 v0, 0xe'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 131, 'const/16 v0, 0x9', 'const/16 v0, 0x12'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 173, 'const/16 v0, 0xa', 'const/16 v0, 0x14'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 200, 'const/16 v0, 0xb', 'const/16 v0, 0x16'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 227, 'const/16 v0, 0xc', 'const/16 v0, 0x18'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 265, 'const/4 v0, 0x7', 'const/16 v0, 0xe'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 285, 'const/16 v0, 0x8', 'const/16 v0, 0x10'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 306, 'const/16 v0, 0x8', 'const/16 v0, 0x10'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 324, 'const/16 v0, 0xa', 'const/16 v0, 0x14'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 267, 'const/16 v0, 0x3c', 'const/16 v0, 0x78'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 287, 'const/16 v0, 0x32', 'const/16 v0, 0x64'),
    ("jakiganicsystems/danmakudeath/b/v", "f()V", 110, 'const/16 v1, 0x32', 'const/16 v1, 0x64'),
    ("jakiganicsystems/danmakudeath/b/v", "f()V", 172, 'const/16 v1, 0x23', 'const/16 v1, 0x46'),
    ("jakiganicsystems/danmakudeath/b/v", "f()V", 220, 'const/16 v1, 0x1e', 'const/16 v1, 0x3c'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 28, 'const v0, 0x40266666    # 2.6f', 'const v0, 0x3fa66666    # 1.3f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 65, 'const v0, 0x402ccccd    # 2.7f', 'const v0, 0x3faccccd    # 1.35f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 84, 'const v0, 0x402ccccd    # 2.7f', 'const v0, 0x3faccccd    # 1.35f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 107, 'const v0, 0x40333333    # 2.8f', 'const v0, 0x3fb33333    # 1.4f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 34, 'const v0, 0x3f8f5c29    # 1.12f', 'const v0, 0x3f877664    # 1.0583f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 71, 'const v0, 0x3f8f5c29    # 1.12f', 'const v0, 0x3f877664    # 1.0583f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 90, 'const v0, 0x3f8f5c29    # 1.12f', 'const v0, 0x3f877664    # 1.0583f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 113, 'const v0, 0x3f91eb85    # 1.14f', 'const v0, 0x3f88aaa6    # 1.06771f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 148, 'const v0, 0x3f8ccccd    # 1.1f', 'const v0, 0x3f863f5e    # 1.04881f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 191, 'const v0, 0x3f8ccccd    # 1.1f', 'const v0, 0x3f863f5e    # 1.04881f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 218, 'const v0, 0x3f8ccccd    # 1.1f', 'const v0, 0x3f863f5e    # 1.04881f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 245, 'const v0, 0x3f8ccccd    # 1.1f', 'const v0, 0x3f863f5e    # 1.04881f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 260, 'const v0, 0x3f970a3d    # 1.18f', 'const v0, 0x3f8b0b29    # 1.08628f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 280, 'const v0, 0x3f9851ec    # 1.19f', 'const v0, 0x3f8ba1ab    # 1.09087f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 301, 'const v0, 0x3f9ae148    # 1.21f', 'const v0, 0x3f8ccccd    # 1.1f'),
    ("jakiganicsystems/danmakudeath/b/v", "d()V", 320, 'const v0, 0x3f947ae1    # 1.16f', 'const v0, 0x3f89dc37    # 1.07703f'),
    ("jakiganicsystems/danmakudeath/b/v", "g()V", 62, 'const v1, 0x3ecccccd    # 0.4f', 'const v1, 0x3e4ccccd    # 0.2f'),
    # --- ad.k: the global "+1 per frame" ANIMATION clock (ad.b()V @0x2c012). It
    #     feeds the HUD timer (ad.b(III) formats ad.k), the background quads
    #     (ad.m=ad.k, ad.l=be.a(GameBase.n,ad.k)), and the j effects -- all authored
    #     at 60fps. At 120Hz it advanced 2x, so the whole background, the stage-start
    #     entry/animation, and the timer all ran double speed. Fix: tick ad.k at
    #     60/s by incrementing it only on alternate frames (parity toggle in ad.par),
    #     which restores the timer + background + start-animation together. This
    #     replaces the earlier ad.b(III) p3/2 timer hack (removed: with ad.k now at
    #     60-rate it would have made the timer half-speed).
    #     NOTE(revisit-later): this is a blanket "easy" fix for the shared 60fps
    #     animation clock. A full audit of the OTHER per-frame movers (o objects,
    #     x particle velocities, per-type o.a() branches) is still owed -- some
    #     background bullets/particles may still be 2x; see rescale-report.md.
    ("jakiganicsystems/danmakudeath/ad", "b()V", 14,
     "sget v2, Ljakiganicsystems/danmakudeath/ad;->k:I",
     "sget v2, Ljakiganicsystems/danmakudeath/ad;->par:I\n    xor-int/lit8 v2, v2, 0x1\n    sput v2, Ljakiganicsystems/danmakudeath/ad;->par:I\n    if-eqz v2, :par_skip\n    sget v2, Ljakiganicsystems/danmakudeath/ad;->k:I"),
    ("jakiganicsystems/danmakudeath/ad", "b()V", 16,
     "sput v2, Ljakiganicsystems/danmakudeath/ad;->k:I",
     "sput v2, Ljakiganicsystems/danmakudeath/ad;->k:I\n    :par_skip"),

    # --- at (player weapon): the volley cadence is gated on `at.p % 5 == 0`
    #     where at.p is a per-frame counter. At 120fps that fires 2x; % 10 restores
    #     the 60fps wall-clock volley rate. Gates in the 4 weapon modes b/c/e/f. ---
    ("jakiganicsystems/danmakudeath/at", "b", 93, "const-wide/16 v3, 0x5", "const-wide/16 v3, 0xa"),
    ("jakiganicsystems/danmakudeath/at", "c", 21, "const-wide/16 v2, 0x5", "const-wide/16 v2, 0xa"),
    ("jakiganicsystems/danmakudeath/at", "e", 9,  "const-wide/16 v2, 0x5", "const-wide/16 v2, 0xa"),
    ("jakiganicsystems/danmakudeath/at", "f", 21, "const-wide/16 v2, 0x5", "const-wide/16 v2, 0xa"),
    # --- ao (player bullet): velocity magnitude .s = 16.0 px/frame at 60fps.
    #     ao.b() advances position by .c/.d (= direction * .s) each frame, so at
    #     120fps bullets travel 2x fast. Halve .s to 8.0 -> same px/s. ---
    ("jakiganicsystems/danmakudeath/ao", "<clinit>", 0,
     'const/high16 v0, 0x41800000    # 16.0f',
     'const/high16 v0, 0x41000000    # 8.0f'),
    # --- z (background dust/galaxy layer): per-frame scroll + scale steps were
    #     un-halved, so the galaxy scrolled/zoomed 2x at 120fps. Halve them.
    #     (0.08 scroll d/e, 0.004 scale f/g -> 0.04 / 0.002) ---
    ("jakiganicsystems/danmakudeath/z", "a", 1, 'const v4, 0x3b83126f    # 0.004f', 'const v4, 0x3b03126f    # 0.002f'),
    ("jakiganicsystems/danmakudeath/z", "a", 2, 'const-wide v2, 0x3fb47ae147ae147bL    # 0.08', 'const-wide v2, 0x3fa47ae147ae147bL    # 0.04'),
    # --- bb.e: enemy-object/emitter update (drift bb.d+=bb.h, sin phase bb.l+=bb.c,
    #     o-pool proximity firing, bb.g lifetime). Authored per 60fps frame; run it
    #     every other tick (parity in bb.bep) so at 120Hz the galaxies' downward
    #     drift, the moon's circular motion, the 0.98 damping and the spawn cadence
    #     all return to 60-rate. (The scripted slam is gameplay-timeline, unaffected.)
    ("jakiganicsystems/danmakudeath/bb", "e()V", 0,
     "const/4 v9, 0x0",
     "sget v0, Ljakiganicsystems/danmakudeath/bb;->bep:I\n    xor-int/lit8 v0, v0, 0x1\n    sput v0, Ljakiganicsystems/danmakudeath/bb;->bep:I\n    if-eqz v0, :bep_run\n    return-void\n:bep_run\n    const/4 v9, 0x0"),
    # --- b/a.b(I): stage-bg/galaxy scroll + stage-script sequencer (base of
    #     b/aa stage bg and firstaniv intro). b/a.g += p1 per tick IS the galaxy
    #     scroll; crossing b/a.f[i] advances galaxy layers and stage segments (last
    #     layer = stage-end transition). Authored for 60fps, so at 120Hz it runs 2x.
    #     Gate every other tick via parity (bap) so the rate matches 60Hz WITHOUT
    #     truncating p1 — a plain p1>>1 turned p1=1 into 0, freezing the script so
    #     the boss never reached its damage/death phase (immortal). This halves
    #     galaxy scroll + intro animation + stage pacing, and keeps the boss hittable.
    ("jakiganicsystems/danmakudeath/b/a", "b(I)V", 0,
     "iget-object v0, p0, Ljakiganicsystems/danmakudeath/b/a;->j:Ljakiganicsystems/danmakudeath/b/ag;",
     "sget v0, Ljakiganicsystems/danmakudeath/b/a;->bap:I\n    xor-int/lit8 v0, v0, 0x1\n    sput v0, Ljakiganicsystems/danmakudeath/b/a;->bap:I\n    if-eqz v0, :bap_run\n    return-void\n:bap_run\n    iget-object v0, p0, Ljakiganicsystems/danmakudeath/b/a;->j:Ljakiganicsystems/danmakudeath/b/ag;"),
]


# ------------------------------------------------------------------------ jars
def _win(p):
    """Native Windows path for a Java -cp argument (MSYS /c/... is not translated)."""
    if not IS_WIN:
        return str(p)
    p = str(p)
    m = re.match(r"^/([a-zA-Z])/(.*)$", p)
    if m:  # /c/Data/... -> C:/Data/...
        return m.group(1).upper() + ":/" + m.group(2)
    return p


def find_classpath(override):
    if override:
        return override
    if os.environ.get("SMALI_CP"):
        return os.environ["SMALI_CP"]

    tools = ROOT / "build" / "tools"
    picks = []

    def add(p):
        if p and Path(p).is_file() and str(p) not in picks:
            picks.append(str(p))

    # assembler + deps (Maven Central) from build/tools
    for name in ("smali-3.0.9-g.jar", "jcommander-1.72.jar", "antlr-runtime-3.5.2.jar"):
        add(tools / name)
    # baksmali + dexlib2 + util 3.0.9 — prefer vendored build/tools, else Android Studio
    for name in ("smali-baksmali-3.0.9.jar", "smali-dexlib2-3.0.9.jar", "smali-util-3.0.9.jar"):
        add(tools / name)
    if not (tools / "smali-baksmali-3.0.9.jar").is_file():
        as_lib = None
        for base in (os.environ.get("ANDROID_STUDIO_HOME", ""),
                     r"C:/Data/Apps/Android Studio",
                     r"C:/Program Files/Android/Android Studio"):
            if base and (Path(base) / "plugins" / "android" / "lib" / "smali-baksmali-3.0.9.jar").is_file():
                as_lib = Path(base) / "plugins" / "android" / "lib"
                break
        if as_lib:
            for name in ("smali-baksmali-3.0.9.jar", "smali-dexlib2-3.0.9.jar", "smali-util-3.0.9.jar"):
                add(as_lib / name)
    # JRE guava (the Android-flavoured guava lacks Lists.newArrayList)
    for pat in (r"C:/Data/Apps/ghidra_*/Ghidra/Framework/*/lib/guava-*.jar", "build/tools/guava-*.jar"):
        g = sorted(glob.glob(str(ROOT / pat)) if not pat[1:3] == ":/" else glob.glob(pat))
        if g:
            add(g[0])
            break
    if not picks:
        sys.exit("error: no smali jars found; pass --smali-cp or set SMALI_CP")
    return ";".join(_win(j) for j in picks)


def find_java():
    j = shutil.which("java")
    if j:
        return j
    jh = os.environ.get("JAVA_HOME")
    if jh:
        p = Path(jh) / "bin" / ("java.exe" if IS_WIN else "java")
        if p.is_file():
            return str(p)
    sys.exit("error: java not found on PATH or JAVA_HOME")


def run(cp, main, args):
    cmd = [find_java(), "-cp", cp, main] + args
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stdout + "\n" + r.stderr + "\n")
        sys.exit("error: %s failed (rc=%d)" % (main, r.returncode))
    return r


# ---------------------------------------------------------------------- stages
def disassemble(cp, dex, outdir):
    run(cp, "com.android.tools.smali.baksmali.Main", ["d", str(dex), "-o", str(outdir)])


def assemble(cp, smalidir, outdex):
    run(cp, "com.android.tools.smali.smali.Main", ["a", str(smalidir), "-o", str(outdex)])


def smali_methods(text):
    """Yield (start_line, end_line, full_sig, [instr line indices]) for each .method.
    full_sig is e.g. 'd()V' — a method spec matches it exactly when the spec
    contains '(', else by bare name (single-overload methods)."""
    lines = text.split("\n")
    cur = None
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith(".method"):
            cur = [i, None, s.split()[-1], []]
        elif s.startswith(".end method") and cur:
            cur[1] = i
            yield cur
            cur = None
        elif cur is not None and s and not s.startswith((".", ":", "#")):
            cur[3].append(i)
    # (indices are into the full lines list)


# --- GOD MODE (debug builds only, enabled via --god): neutralize the player hit
#     test so the ship can never die. ad.n()Z returns 1 on any bullet/beam
#     collision with the player hitbox; forcing its initial v0 to 0 makes every
#     return path yield 0 (no hit) -> the DYING/GAMEOVER sequence in ad.b() never
#     starts. Intended for unattended runs / screenshot diffing, not release.
GOD_EDITS = [
    ("jakiganicsystems/danmakudeath/ad", "n", 0, "const/4 v0, 0x1", "const/4 v0, 0x0"),
]


# --- RNG freeze (diff builds only, enabled via --rng-fixed): replace the three
#     public Mersenne-Twister entry points with constants so the simulation is
#     fully deterministic AND independent of call count. This is what lets a
#     60Hz and a 120Hz run be compared frame-for-frame: at the same game-time
#     both feeds identical values to the game even though 120Hz calls the RNG
#     ~2x as often. Derivations (aw.a(I)/a(F)/c(I)/d) call these, so freezing
#     the three primitives covers everything.
#     (class_path, exact .method declaration line, new body lines)
RNG_FREEZE = [
    ("jakiganicsystems/danmakudeath/aw", ".method public static final b()D",
     ["    .locals 2",
      "    const-wide v0, 0x3fe0000000000000L    # 0.5",
      "    return-wide v0"]),
    ("jakiganicsystems/danmakudeath/aw", ".method public static final c()F",
     ["    .locals 1",
      "    const/high16 v0, 0x3f000000    # 0.5f",
      "    return v0"]),
    ("jakiganicsystems/danmakudeath/aw", ".method public static b(I)I",
     ["    .locals 2",
      "    div-int/lit8 v0, p0, 0x2",
      "    return v0"]),
]


# --- extra static fields to inject into a class's smali before assembly ---
FIELDS = {
    "jakiganicsystems/danmakudeath/ad": [".field public static par:I"],
    "jakiganicsystems/danmakudeath/bb": [".field public static bep:I"],
    "jakiganicsystems/danmakudeath/b/a": [".field public static bap:I"],
}


def inject_fields(smali_dir):
    """Insert FIELDS lines into each class .smali (before its first .method)."""
    n = 0
    for cls, flines in FIELDS.items():
        path = Path(smali_dir) / (cls + ".smali")
        if not path.is_file():
            sys.exit("error: %s not found (field inject)" % path)
        lines = path.read_text(encoding="utf-8").split("\n")
        for i, l in enumerate(lines):
            if l.strip().startswith(".method"):
                lines[i:i] = flines
                n += len(flines)
                break
        path.write_text("\n".join(lines), encoding="utf-8")
    return n


def replace_methods(smali_dir):
    """Replace whole .method bodies in RNG_FREEZE. Returns count replaced."""
    total = 0
    for cls, decl, body in RNG_FREEZE:
        path = Path(smali_dir) / (cls + ".smali")
        if not path.is_file():
            sys.exit("error: %s not found (rng-freeze)" % path)
        lines = path.read_text(encoding="utf-8").split("\n")
        start = next((i for i, l in enumerate(lines) if l.strip() == decl), None)
        if start is None:
            sys.exit("error: rng-freeze decl not found: %r in %s" % (decl, path))
        end = next((j for j in range(start + 1, len(lines))
                    if lines[j].strip() == ".end method"), None)
        if end is None:
            sys.exit("error: rng-freeze .end method not found for %r" % decl)
        lines = lines[:start + 1] + body + lines[end:]
        path.write_text("\n".join(lines), encoding="utf-8")
        total += 1
        print("  rng-freeze %s  %s" % (cls, decl.strip()))
    return total


def apply_edits(smali_dir):
    total = 0
    # Process per (class, method) in DESCENDING instruction-index order: a
    # multi-line edit (iput -> const+iput) inserts a line, which would shift the
    # indices of later instructions in the same method; going high->low keeps
    # every remaining index valid.
    for cls, meth, idx, expect, new in sorted(EDITS, key=lambda e: (e[0], e[1], -e[2])):
        path = Path(smali_dir) / (cls + ".smali")
        if not path.is_file():
            sys.exit("error: %s not found" % path)
        text = path.read_text(encoding="utf-8")
        lines = text.split("\n")
        hits = []
        for (_s, _e, fsig, ins) in smali_methods(text):
            if "(" in meth:
                if fsig != meth:
                    continue
            elif fsig.split("(")[0] != meth:
                continue
            if idx < len(ins) and lines[ins[idx]].strip() == expect:
                hits.append(ins[idx])
        if len(hits) != 1:
            sys.exit("error: %s.%s[%d]: expected 1 instruction %r, found %d"
                     % (cls, meth, idx, expect, len(hits)))
        li = hits[0]
        indent = re.match(r"^(\s*)", lines[li]).group(1)
        lines[li] = indent + new
        path.write_text("\n".join(lines), encoding="utf-8")
        total += 1
        print("  edit %s.%s[%d]: %r" % (cls, meth, idx, new))
    return total


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("in_dex")
    ap.add_argument("out_dex")
    ap.add_argument("--smali-cp", help="full Java classpath for baksmali/smali")
    ap.add_argument("--keep", action="store_true", help="keep the disassembled smali dir")
    ap.add_argument("--god", action="store_true",
                    help="debug build: disable player death (invincible)")
    ap.add_argument("--rng-fixed", action="store_true",
                    help="diff build: freeze the RNG to constants (deterministic)")
    ap.add_argument("--no-rescale", action="store_true",
                    help="skip the 120Hz rescale edits (apply only --god/--rng-fixed); "
                         "used to build a deterministic 60Hz baseline")
    ap.add_argument("--skip-class", default="",
                    help="BISECT: comma-sep class suffixes to drop from EDITS")
    args = ap.parse_args()

    global EDITS
    if args.no_rescale:
        EDITS = []
        FIELDS.clear()
    if args.skip_class:
        _sk = tuple(s.strip() for s in args.skip_class.split(",") if s.strip())
        _before = len(EDITS)
        EDITS = [e for e in EDITS if not e[0].endswith(_sk)]
        print("[smali] BISECT skip %s: %d -> %d edits"
              % (args.skip_class, _before, len(EDITS)))
    if args.god:
        EDITS = EDITS + GOD_EDITS
        print("[smali] GOD MODE: player death disabled (%d extra edit, %d total)"
              % (len(GOD_EDITS), len(EDITS)))

    cp = find_classpath(args.smali_cp)
    work = Path(tempfile.mkdtemp(prefix="smali_stage_"))
    smali_dir = work / "smali"
    try:
        print("[smali] disassembling %s" % args.in_dex)
        disassemble(cp, args.in_dex, smali_dir)
        n = sum(1 for _ in smali_dir.rglob("*.smali"))
        print("[smali] %d classes" % n)
        _nf = inject_fields(smali_dir)
        print("[smali] injected %d field line(s)" % _nf)
        print("[smali] applying %d edit-spec(s)" % len(EDITS))
        edited = apply_edits(smali_dir)
        print("[smali] %d instruction lines edited" % edited)
        if args.rng_fixed:
            nf = replace_methods(smali_dir)
            print("[smali] RNG FROZEN: %d methods replaced (deterministic)" % nf)
        print("[smali] assembling")
        assemble(cp, smali_dir, args.out_dex)
        print("[smali] wrote %s (%d bytes)" % (args.out_dex, os.path.getsize(args.out_dex)))
        if args.keep:
            print("[smali] kept smali at %s" % smali_dir)
            return
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
