"""Patch classes.dex for the 120 Hz port: fps constant + decoupled driver + rescale.

Size-preserving edits:

1. v.<clinit>: `const/16 v0, #60` -> `#120` (v.e, the simulation rate).
2. GameBase.onDrawFrame: the scheduling block (code units 0x0047..0x00f3)
   is replaced with a fixed-timestep driver (see below).
3. Frame->time divisors: every `int-to-double(frameCounter) / 60.0` is
   re-pointed at `120.0` so time-derived quantities advance at the correct
   real-time rate once the simulation ticks twice as often (see
   FRAME_TIME_DIVISORS below; the other `double 60.0` sites in the dex are
   amplitude/angle/bound scalings and are deliberately left alone).
4. Frame-counted durations: the screen-fade durations (ab.d/.e/.f) and the
   damage-flash ramp divisor + end threshold are doubled, because they are
   counted in frames and the simulation now ticks twice as often (see
   FADE_DURATIONS / FLASH_DIVISORS / FLASH_THRESHOLDS below).

The original GameBase.onDrawFrame does, once per vsync:

    c();                       // advance one simulation tick (w++)
    scene.a(gl);               // update + emit draw list
    ab.d();                    // fade overlay
    nativeOnDrawFrame();       // present

so the simulation always runs at the presentation rate (capped near 60 Hz by
the Thread.sleep above it).

This patch replaces only the scheduling block of onDrawFrame (code units
0x0047..0x00f3) with a fixed-timestep driver:

    now = uptimeMillis();
    if (v == 0) { v = now; w = 0; }
    for (int n = 0; n < 4; n++) {
        target = v + w * 1000 / v.e;
        if (now < target) break;
        c(); y++; c/a.a(); if (m != null) m.a(gl); ab.d();
        now = uptimeMillis();
    }
    if (!x) nativeOnDrawFrame();

The simulation therefore advances 1000/v.e times per second of wall clock while
GLSurfaceView presents on every vsync, at whatever rate the panel runs.

The rest of the method (texture create/delete bookkeeping at 0x0004..0x0046 and
0x00f4..0x0188) is left byte-identical, and the new block is padded to the same
173 code units, so no offset in the file moves.

usage: dexpatch.py <in.dex> <out.dex>
"""

import argparse
import hashlib
import struct
import sys
import zlib

# --- ids taken from dexdump of the original classes.dex ---------------------
M_UPTIME = 0x010C          # Landroid/os/SystemClock;.uptimeMillis:()J
M_GAMEBASE_C = 0x03B2      # Ljakiganicsystems/danmakudeath/GameBase;.c:()V
M_CA_BEGIN = 0x0946        # Ljakiganicsystems/danmakudeath/c/a;.a:()V
M_AB_D = 0x0461            # Ljakiganicsystems/danmakudeath/ab;.d:()V
M_AY_DRAW = 0x057E         # Ljakiganicsystems/danmakudeath/ay;.a:(GL10)V
M_NATIVE_DRAW = 0x03CA     # Ljakiganicsystems/danmakudeath/JniBridge;.nativeOnDrawFrame:()V

F_V = 0x012C               # GameBase.v:J     schedule anchor (uptimeMillis)
F_W = 0x012D               # GameBase.w:J     ticks since anchor
F_X = 0x012E               # GameBase.x:Z     paused (instance)
F_Y = 0x012F               # GameBase.y:I     ticks in current second
F_Z = 0x0130               # GameBase.z:I     ticks in current second
F_A = 0x0116               # GameBase.A:J     1 Hz clock
F_M = 0x0123               # GameBase.m:Lay;  current scene
F_G = 0x011D               # GameBase.g:LGL10; gl object
F_FPS = 0x0B8F             # v.e:I            frames per second

REGION_START = 0x0047
REGION_END = 0x00F4        # exclusive
TICK_BUDGET = 4

# --- Task 5: frame->time divisors (double 60.0 -> 120.0) --------------------
# Every entry below was verified against investigation/work/classes.dis: the
# numerator is an int-to-double of an int frame counter and the divisor is the
# double literal 60.0 (const-wide/high16 #404e). The simulation now ticks at
# 120/s, so the same real-time duration is reached after twice as many ticks;
# dividing by 120.0 keeps every time-derived quantity at its 60 Hz rate.
# 60.0 = 0x404E000000000000, 120.0 = 0x405E000000000000 -> only the high
# 16-bit code unit changes (0x404E -> 0x405E), so the file size is unchanged.
#
# The dex contains 19 `const-wide/high16 #404e` sites in total. The other ten
# are NOT frame->time conversions and are left untouched (see
# rescale-report.md): seven are oscillation amplitudes (cos/sin(phase)*60.0 in
# b/a.t, b/aa.t, b/u.t, b/y.t, b/w.t x2, b/y.f), one is a movement multiplier
# (b/w.f), one is a rejection-sampling bound (b/v.f), one is the angle
# Math.toRadians(60.0) in bb.<clinit>.
FRAME_TIME_DIVISORS = [
    (0x02BD0C, "ad.a(GL10)       ad.i / 60.0"),
    (0x02BD48, "ad.a(GL10)       ad.i / 60.0"),
    (0x02D326, "ae.a(GL10)       ae.i / 60.0"),
    (0x02D362, "ae.a(GL10)       ae.i / 60.0"),
    (0x03658E, "b.a.w.w()        (ad.a - 50) / 60.0"),
    (0x05FF8E, "firstaniv/c.a    firstaniv/c.i / 60.0"),
    (0x05FFCA, "firstaniv/c.a    firstaniv/c.i / 60.0"),
    (0x063C1A, "j.c.a(GL10)      j.c.i / 60.0"),
    (0x063C56, "j.c.a(GL10)      j.c.i / 60.0"),
]

# --- Task 6: frame-counted durations (screen fade + damage flash) -----------
# Unlike the frame->time divisors above, these are integer durations counted in
# frames.  The simulation now ticks twice as often, so each duration is DOUBLED
# (exact for these even values) to keep the same real-time length.  Every site
# was verified against investigation/work/classes.dis and re-confirmed in the
# patched dex with dexdump.
#
# Screen fade (class `ab`, static int fields .d/.e/.f).  `ab.b` is a per-frame
# counter; alpha = ab.b*255/ab.X and the fade ends when ab.b > ab.f, so each
# field is a frame count.  ab.f is initialised from the SAME `const/16 #20`
# register as ab.d (the `sput v1, ab.f` at 0x02b530/0x02b578 re-uses v1), so
# the two `#20` sites below rescale ab.d and ab.f together; the two `#10`
# sites rescale ab.e.  Encoded as const/16 (opcode 0x13, 16-bit LE literal at
# off+2); 20/40 and 10/20 all fit, so the edit is size-preserving.
FADE_DURATIONS = [
    (0x02B520, 20, 40, "ab.<clinit>  ab.d = 20, ab.f = 20"),
    (0x02B528, 10, 20, "ab.<clinit>  ab.e = 10"),
    (0x02B568, 20, 40, "ab.b()       ab.d = 20, ab.f = 20"),
    (0x02B570, 10, 20, "ab.b()       ab.e = 10"),
]

# Damage-flash intensity: `counter * 170 / 40` in ad.a(GL10) and j.c.a(GL10),
# gated by the hit-flash state (h == bf.f).  The counter ramps 0,1,2,... once
# per frame, so the divisor sets the ramp rate; combined with the end threshold
# below it also sets the peak.  Encoded as div-int/lit8 (opcode 0xdb); this dex
# stores the 8-bit literal in the fourth byte (off+3), confirmed empirically.
FLASH_DIVISORS = [
    (0x02BD84, 40, 80, "ad.a(GL10)   ad.a * 170 / 40"),
    (0x063C92, 40, 80, "j.c.a(GL10)  j.c.a * 170 / 40"),
]

# Damage-flash end thresholds: the flash ends when the per-frame counter
# reaches 40 (`const/16 #40; if-ne`), in ad.b and j.c.b.  This is the SAME
# 40-frame duration as the divisor above, encoded a second time.  Doubling only
# the divisor would leave the flash half as long AND half as bright (peak would
# be 40*170/80 = 85 instead of 170); both must be doubled together.  Encoded as
# const/16 (opcode 0x13, 16-bit LE literal at off+2); 40/80 both fit.
FLASH_THRESHOLDS = [
    (0x02C61E, 40, 80, "ad.b()       flash ends at ad.a == 40"),
    (0x0643E0, 40, 80, "j.c.b()      flash ends at j.c.a == 40"),
]

# --- Task 7: per-tick float rates in the b/ab bullet pattern ------------------
# The simulation ticks twice as often, so every per-tick RATE must be halved to
# keep the same real-time motion.  Halving an IEEE-754 single is EXACT and
# size-preserving: the exponent is simply decremented by one, i.e. subtract
# 0x0080 from the high 16-bit half-word of the float payload; the mantissa and
# the instruction width are untouched.  No precision is lost.
#
# Encoding (verified byte-exact against build/extracted/classes.dex):
#   const/high16 (0x15) stores its 16-bit operand at off+2 (LE16).
#   const        (0x14) stores a 32-bit LE literal at off+2; its HIGH half-word
#                       (the exponent) is at off+4.
#
# Scope: class jakiganicsystems/danmakudeath/b/ab — the only pattern class fully
# decoded so far.  b.ab.d:()V is the pattern initialiser (writes .s/.t/.v/.x);
# b.ab.f:()V holds the spawn-block speed literals.  The shared registers v6/v5/
# v4 (9.0/3.5/5.0) feed .s/.x/.v across all four switch branches, so halving
# them at their const sites rescales every branch at once.  The int cadence
# divisors .r/.u/.w gate on 'rem' over b.ab.e:J, which is a fixed random seed
# (aw.b(100), written once in b.ab.e:()V) rather than a frame counter, so they
# are left as-is (see report).  (No 0.98/0.375/0.2/0.035 constants exist in b/ab;
# those live in class o and are handled by patch_class_o.)
FLOAT_HALVINGS = [
    # b.ab.d:()V — pattern-initialiser speed + angular-rate literals
    (0x0379BC, "h16", 0x4110, "b.ab.d  .s = 9.0   (shared reg v6)"),
    (0x0379C0, "h16", 0x4060, "b.ab.d  .x = 3.5   (shared reg v5)"),
    (0x0379C4, "h16", 0x40A0, "b.ab.d  .v = 5.0   (shared reg v4)"),
    (0x0379F0, "h16", 0x4120, "b.ab.d  .s = 10.0"),
    (0x0379F8, "c",   0x4019, "b.ab.d  .t = 2.4   (speed)"),
    (0x037A06, "h16", 0x40D0, "b.ab.d  .v = 6.5"),
    (0x037A14, "c",   0x40A9, "b.ab.d  .x = 5.3"),
    (0x037A28, "c",   0x4026, "b.ab.d  .t = 2.6   (speed)"),
    (0x037A40, "c",   0x4096, "b.ab.d  .x = 4.7"),
    (0x037A54, "h16", 0x4040, "b.ab.d  .t = 3.0   (speed)"),
    (0x037A72, "h16", 0x4100, "b.ab.d  .s = 8.0"),
    (0x037A7A, "c",   0x4073, "b.ab.d  .t = 3.8   (speed)"),
    # b.ab.f:()V — spawn-block speed literals
    (0x037B7C, "c",   0x3FD3, "b.ab.f  speed = 1.65 (reg v11)"),
    (0x037C30, "h16", 0x4000, "b.ab.f  speed = 2.0"),
    (0x037C5E, "h16", 0x4000, "b.ab.f  speed = 2.0"),
]

# --- Pattern classes: per-tick float rates (continuation of the Task 7 audit) --
# Same transform as the b/ab block above (subtract 0x0080 from the high 16-bit
# half-word).  Each pattern class is traced field-by-field: a float that is
# integrated per tick or passed to a bullet spawner as a SPEED/RATE is halved;
# positions, angles, oscillator bounds, amplitudes and ratios are left alone.
#
# b/ac — float fields: .F oscillator state, .I/.K oscillator bounds, .c/.d spawn
#   positions (all left).  .L oscillator rate (set once in <init>, consumed in
#   g:()V as .F +/- .L between bounds .I/.K) and .w/.y bullet speeds (written per
#   difficulty in d:()V) are halved.  .w/.y are the speed argument of the p.a
#   spawn family: p.a(FFIFFI)Z computes vx=cos(angle)*speed, vy=-sin(angle)*speed,
#   which pins the .w/.y argument as the per-tick speed.  b/ac's f:()V/g:()V local
#   floats are angles (272.0/360.0), spawn offsets (37.5/30.0), spread angles
#   (174.5) and ratios (0.7/0.4/0.5/0.8) — none are per-tick rates.
PATTERN_FLOAT_HALVINGS = [
    # b/ac.<init> — oscillator rate
    (0x038034, "c",   0x3E99, "b/ac.<init>  .L = 0.3    (oscillator rate)"),
    # b/ac.d:()V — per-difficulty bullet speeds .w / .y (four switch branches)
    (0x0384F2, "c",   0x4013, "b/ac.d       .w = 2.3    (speed, branch 1)"),
    (0x038504, "h16", 0x40C0, "b/ac.d       .y = 6.0    (speed, branch 1)"),
    (0x03857A, "c",   0x402C, "b/ac.d       .w = 2.7    (speed, branch 2)"),
    (0x03858C, "h16", 0x40E0, "b/ac.d       .y = 7.0    (speed, branch 2)"),
    (0x0385AA, "h16", 0x4040, "b/ac.d       .w = 3.0    (speed, branch 3)"),
    (0x0385B6, "h16", 0x4110, "b/ac.d       .y = 9.0    (speed, branch 3)"),
    (0x0385D4, "h16", 0x4060, "b/ac.d       .w = 3.5    (speed, branch 4)"),
    (0x0385E0, "h16", 0x4130, "b/ac.d       .y = 11.0   (speed, branch 4)"),
]

# b/d — float fields: .z angular spread, .B angular spread, .D 0..1 speed-spread
#   ratio, .E rem-float modulo period, .c/.d absolute emitter origin, .L/.M spawn
#   offsets (all left).  .u/.A/.C are bullet SPEEDS loaded into arg3 of the proven
#   p.a(FFIFFI)Z spawner (which computes vx=cos(angle)*speed) — written per
#   difficulty in d:()V across four switch branches.  Three of those writes take
#   their value from register v3, set once at d() top to 4.0 (#4080) and read
#   only at the three `iput v3` speed stores, so halving v3 at source rescales
#   all three.  g:()V and j:()V additionally spawn with an inline 4.0 speed
#   literal.  g's 3.0/7.0 are aw.a() angle-jitter amplitudes (added to the angle
#   register, not the speed) and are left alone.  Ring emitter p.a(FFIFIFFI)V
#   (.G=8.0, 2.8) and p.e(FFIIFFI)V (2.6), the .q/1.0 countdown and the methods
#   m/n/o d$a.a(F) path are deferred pending separate tracing.
BD_FLOAT_HALVINGS = [
    # b/d.d:()V — per-difficulty bullet speeds .u / .A / .C
    (0x04024E, "c",   0x4046, "b/d.d   .u = 3.1    (speed, branch 1)"),
    (0x0402EC, "c",   0x4053, "b/d.d   .u = 3.3    (speed, branch 2)"),
    (0x040374, "h16", 0x4060, "b/d.d   .u = 3.5    (speed, branch 3)"),
    (0x040284, "c",   0x4066, "b/d.d   .A = 3.6    (speed, branch 1)"),
    (0x04031C, "c",   0x4073, "b/d.d   .A = 3.8    (speed, branch 2)"),
    (0x040410, "h16", 0x4090, "b/d.d   .A = 4.5    (speed, branch 4)"),
    (0x040326, "h16", 0x4090, "b/d.d   .C = 4.5    (speed, branch 2)"),
    (0x0403A4, "h16", 0x40A0, "b/d.d   .C = 5.0    (speed, branch 3)"),
    (0x040418, "h16", 0x40C0, "b/d.d   .C = 6.0    (speed, branch 4)"),
    # b/d.d:()V — shared register v3 (feeds .C/.A/.u in branches 1/3/4)
    (0x0401F8, "h16", 0x4080, "b/d.d   v3 = 4.0    (shared speed reg)"),
    # g:()V / j:()V — inline speed literals passed as arg3 of p.a(FFIFFI)Z
    (0x04067C, "h16", 0x4080, "b/d.g   speed = 4.0  (inline)"),
    (0x040B1C, "h16", 0x4080, "b/d.j   speed = 4.0  (inline)"),
    (0x040B5A, "h16", 0x4080, "b/d.j   speed = 4.0  (inline)"),
    (0x040B9C, "h16", 0x4080, "b/d.j   speed = 4.0  (inline)"),
]

# --- Pattern classes batch 2 (b/h, b/j, b/n, b/q, b/y) ----------------------
# Each class's per-difficulty initialiser d:()V writes bullet SPEEDS (fields
# consumed as the speed arg of the p.a/p.b/p.c/p.d spawners — i.e. the cos/sin
# multiplier) and sometimes an angular RATE (a field incremented per tick and
# consumed as an angle).  Both are per-tick rates and are halved; angles,
# spread bounds, ratios, positions and colour/alpha stay.  Shared registers that
# feed only rate writes (e.g. b/h v2/v3, b/j v4/v5/v6, b/n v3) are halved once
# at source.  b/a has no bullet spawners (base class, HUD/effect only).
BATCH2_FLOAT_HALVINGS = [
    # b/h — per-tick bullet speeds .x/.y/.A
    (0x043E18, "c", 0x3FD9, "b/h.d .x=1.7 (shared v2, br1-3)"),
    (0x043E14, "h16", 0x40A0, "b/h.d .y/.A=5.0 (shared v3, br3)"),
    (0x043E56, "c", 0x4073, "b/h.d .y=3.8 (br1)"),
    (0x043E8E, "c", 0x4089, "b/h.d .y=4.3 (br2)"),
    (0x043EEC, "h16", 0x40E0, "b/h.d .y=7.0 (br4)"),
    (0x043E68, "h16", 0x4080, "b/h.d .A=4.0 (br1)"),
    (0x043E9C, "h16", 0x4090, "b/h.d .A=4.5 (br2)"),
    (0x043EFC, "h16", 0x40D0, "b/h.d .A=6.5 (br4)"),
    (0x043EE4, "h16", 0x4060, "b/h.d .x=3.5 (br4)"),
    # b/j — per-tick bullet speeds .B/.E/.G + inline ramp in f:()V
    (0x045E34, "h16", 0x4040, "b/j.d .B/.E=3.0 (shared v4)"),
    (0x045E28, "c", 0x4089, "b/j.d .E=4.3 (shared v6, br3-4)"),
    (0x045E2E, "c", 0x4046, "b/j.d .G=3.1 (shared v5, br3-4)"),
    (0x045ED6, "c", 0x404C, "b/j.d .B=3.2 (br2)"),
    (0x045F26, "h16", 0x4060, "b/j.d .B=3.5 (br3)"),
    (0x045F6A, "h16", 0x4080, "b/j.d .B=4.0 (br4)"),
    (0x045EF0, "c", 0x406C, "b/j.d .E=3.7 (br2)"),
    (0x045EB2, "c", 0x4019, "b/j.d .G=2.4 (br1)"),
    (0x045F00, "c", 0x402C, "b/j.d .G=2.7 (br2)"),
    (0x0464BC, "h16", 0x4040, "b/j.f inline speed 3.0"),
    (0x0464D8, "c", 0x4030, "b/j.f inline speed 2.76"),
    (0x0464F6, "c", 0x4021, "b/j.f inline speed 2.52"),
    (0x046514, "c", 0x4011, "b/j.f inline speed 2.28"),
    (0x046532, "c", 0x4002, "b/j.f inline speed 2.04"),
    (0x046550, "c", 0x3FE6, "b/j.f inline speed 1.8"),
    (0x04656E, "c", 0x3FC7, "b/j.f inline speed 1.56"),
    (0x04658C, "c", 0x3FA8, "b/j.f inline speed 1.32"),
    # b/n — per-tick bullet speed .x + angular rate .z + inline p.d speed
    (0x04BBDC, "h16", 0x4060, "b/n.d .x/.z=3.5 (shared v3)"),
    (0x04BC4C, "c", 0x4059, "b/n.d .x=3.4 (br1)"),
    (0x04BCCC, "h16", 0x4080, "b/n.d .x=4.0 (br3)"),
    (0x04BD04, "c", 0x4096, "b/n.d .x=4.7 (br4)"),
    (0x04BD3A, "c", 0x40A6, "b/n.d .x=5.2 (br5)"),
    (0x04BC56, "h16", 0x3F80, "b/n.d .z=1.0 (angular rate, br1)"),
    (0x04BCA0, "c", 0x3FB3, "b/n.d .z=1.4 (angular rate, br2)"),
    (0x04BCD4, "c", 0x4006, "b/n.d .z=2.1 (angular rate, br3)"),
    (0x04BD0E, "c", 0x4033, "b/n.d .z=2.8 (angular rate, br4)"),
    (0x04BDEA, "h16", 0x4040, "b/n.f p.d speed=3.0 (inline)"),
    # b/q — per-tick bullet speed .w + angular rate .r + inline p.a speeds
    (0x04DB70, "c", 0x3ECC, "b/q.<init> .r=0.4 (angular rate)"),
    (0x04DB92, "h16", 0x4060, "b/q.<init> .w=3.5 (speed)"),
    (0x04DECC, "c", 0x4073, "b/q.d .w=3.8 (speed)"),
    (0x04E11A, "h16", 0x4110, "b/q.f p.a speed=9.0 (inline)"),
    (0x04E210, "h16", 0x4080, "b/q.g p.a speed=4.0 (inline)"),
    (0x04E22A, "c", 0x40AC, "b/q.g p.a speed=5.4 (inline)"),
    # b/y — per-tick bullet speeds .E/.H + angular rates (.D step, .w step, .L step)
    (0x0562E6, "h16", 0x4080, "b/y.d .E=4.0 (speed, br1)"),
    (0x056316, "c", 0x4086, "b/y.d .E=4.2 (speed, br2)"),
    (0x05634A, "h16", 0x4090, "b/y.d .E=4.5 (speed, br3)"),
    (0x056380, "c", 0x40A9, "b/y.d .E=5.3 (speed, br4)"),
    (0x0562F8, "c", 0x4059, "b/y.d .H=3.4 (speed, br1)"),
    (0x05632C, "c", 0x4066, "b/y.d .H=3.6 (speed, br2)"),
    (0x056360, "c", 0x4076, "b/y.d .H=3.85 (speed, br3)"),
    (0x056392, "c", 0x4089, "b/y.d .H=4.3 (speed, br4)"),
    (0x055BEA, "c", 0x3DCC, "b/y.<init> .D=0.1 (per-tick osc step)"),
    (0x055F40, "c", 0x3F19, "b/y.a .w += 0.6 (angular rate)"),
    (0x056548, "h16", 0x4158, "b/y.f .L += 13.5 (angular rate)"),
]

# --- Pattern classes batch 3 (b/z, b/m$c→b/m, b/s$a) -----------------------
# b/z spawns via p.b(FFIFFFII)Z whose arg3 is o.i (speed) and arg4 is o.n
# (angle, o.a() does vx=cos(.n)·.i).  Speeds derive per-difficulty from .I/.J/.M
# and the .P aim-sweep rate.  b/m$c reads its speeds through b/m's c()/f()
# getters (= b/m.C / b/m.F), so those parent fields are halved.  b/s$a scales
# p.a speeds by a per-difficulty v11 and keeps per-tick .f/.j rates.
BATCH3_FLOAT_HALVINGS = [
    # b/z — speeds .I/.J/.M + .P aim rate + ring 7.0
    (0x056C94, "c", 0x3F8C, "b/z.<init> .P=1.1 (sweep rate, br1-3)"),
    (0x05733C, "c", 0x3F66, "b/z.d .I/.J=0.9 (shared v4, br1)"),
    (0x057342, "c", 0x3F4C, "b/z.d .M=0.8 (shared v3, br1-2)"),
    (0x057348, "h16", 0x3F80, "b/z.d .I/.J=1.0 (shared v2, br2)+.M br3"),
    (0x057436, "c", 0x3F86, "b/z.d .I=1.05 (br3)"),
    (0x057440, "c", 0x3F8C, "b/z.d .J=1.1 (br3)"),
    (0x057468, "c", 0x3F73, "b/z.d .I=0.95 (br4)"),
    (0x057472, "c", 0x3F99, "b/z.d .J=1.2 (br4)"),
    (0x05747C, "c", 0x3F93, "b/z.d .M=1.15 (br4)"),
    (0x057496, "c", 0x3FE6, "b/z.d .P=1.8 (sweep rate, br4)"),
    (0x05711A, "h16", 0x40E0, "b/z ring p.a speed=7.0 (inline)"),
    (0x057C36, "h16", 0x4248, "b/z.g ramp base +50 -> +25 (halve)"),
    # b/m (parent of b/m$c) — .C/.F speeds via c()/f() getters
    (0x04AC1C, "c", 0x4006, "b/m.d .C=2.1 (speed→.C getter)"),
    (0x04AC98, "c", 0x402C, "b/m.d .C=2.7"),
    (0x04AD16, "c", 0x4053, "b/m.d .C=3.3"),
    (0x04AB9A, "h16", 0x4060, "b/m.d .C=3.5 (shared v5)"),
    (0x04AC32, "h16", 0x4040, "b/m.d .F=3.0 (speed→.F getter)"),
    (0x04ACAE, "c", 0x4066, "b/m.d .F=3.6"),
    (0x04AD2C, "c", 0x4086, "b/m.d .F=4.2"),
    (0x04AB94, "c", 0x408C, "b/m.d .F=4.4 (shared v6)"),
    # b/s$a — speed scale v11 + inline p.b speeds + per-tick .f/.j rates
    (0x04F814, "h16", 0x3F00, "b/s$a speed scale 0.5"),
    (0x04FBDE, "h16", 0x3F40, "b/s$a speed scale 0.75"),
    (0x04FBF8, "h16", 0x3F80, "b/s$a speed scale 1.0"),
    (0x04FC02, "c", 0x3F99, "b/s$a speed scale 1.2"),
    (0x04F842, "c", 0x3F33, "b/s$a p.b speed 0.7"),
    (0x04FFC4, "h16", 0x4000, "b/s$a p.b speed 2.0"),
    (0x05005E, "h16", 0x4080, "b/s$a p.b speed 4.0"),
    (0x04FF44, "c", 0x3CF5, "b/s$a .f += 0.03 (alpha rate)"),
    (0x04FF84, "h16", 0x40A0, "b/s$a .j += 5.0 (rate)"),
]

# b/z.g burst ramp base = (sqrt(328000)+50)/.W.  To halve it, the sqrt argument
# drops 328000 -> 82000 (sqrt/2) and the +50 -> +25 (halving site above), so
# (sqrt(82000)+25) == (sqrt(328000)+50)/2 exactly.  328000 is used only here.
BZ_RAMP_SQRT = (0x057C28, 0x48A02800, 0x47A02800,
                "b/z.g sqrt(328000)->sqrt(82000) (half of ramp base)")

# b/d deferred items: the ring emitter and p.e spawn speeds (arg5/arg4 of
# p.a(FFIFIFFI)V / p.e(FFIIFFI)V = o.i speed) and the .q per-tick countdown.
# .E modulo gate left alone (its .e:J counter advances outside the dex).
BD2_FLOAT_HALVINGS = [
    (0x040AB4, "c", 0x4033, "b/d ring p.a speed = 2.8 (arg5)"),
    (0x040BDE, "c", 0x4026, "b/d.j p.e speed = 2.6 (arg4)"),
    (0x03FF30, "h16", 0x3F80, "b/d.a .q -= 1.0/tick (frame countdown)"),
]

# Per-tick periodic EFFECT gates: every-N-ticks emission driven by a confirmed
# per-tick counter (l.f spawn-age in m.c trails %6/%4/%6; o.r/3 age in o.c
# spark %16).  Doubling the rem modulus halves the firing frequency, matching
# the doubled tick rate -> identical real-time cadence at 120 Hz.  Only
# EQUALITY gates (%%N==0 or %%N==K) whose doubled modulus still fits the
# literal width are included; phase windows (%%N<K), dynamic thresholds and
# lit8-overflow gates are left untouched (see report).
REM_PERIOD_GATES = [
    (0x031ACA, "lit8", 2, 4, "avatar/Gekkou.draw %2->%4"),
    (0x032D62, "lit8", 2, 4, "avatar/Reimu.draw %2->%4"),
    (0x0331A4, "lit8", 3, 6, "avatar/Shinden.draw %3->%6"),
    (0x0332FA, "lit8", 3, 6, "avatar/Shinden.draw %3->%6"),
    (0x033312, "lit8", 3, 6, "avatar/Shinden.draw %3->%6"),
    (0x0336B4, "lit8", 4, 8, "avatar/SpaceShip.draw %4->%8"),
    (0x03381C, "lit8", 2, 4, "avatar/SpaceShip.draw %2->%4"),
    (0x0349D4, "lit8", 4, 8, "avatar/VicViper.draw %4->%8"),
    (0x034A7A, "lit8", 2, 4, "avatar/VicViper.draw %2->%4"),
    (0x0373F4, "lit8", 12, 24, "b/aa.f %12->%24"),
    (0x03832A, "lit8", 8, 16, "b/ac.a %8->%16"),
    (0x038796, "lit8", 15, 30, "b/ac.f %15->%30"),
    (0x038B2E, "lit8", 25, 50, "b/ac.g %25->%50"),
    (0x038B3C, "lit8", 50, 100, "b/ac.g %50->%100"),
    (0x038B84, "lit8", 7, 14, "b/ac.g %7->%14"),
    (0x03F0E8, "lit8", 5, 10, "b/c.f %5->%10"),
    (0x03F124, "lit8", 5, 10, "b/c.f %5->%10"),
    (0x03F186, "lit8", 5, 10, "b/c.f %5->%10"),
    (0x03F1EC, "lit8", 5, 10, "b/c.f %5->%10"),
    (0x03F23C, "lit8", 5, 10, "b/c.f %5->%10"),
    (0x03F28C, "lit8", 5, 10, "b/c.f %5->%10"),
    (0x04271C, "lit8", 40, 80, "b/f.f %40->%80"),
    (0x042A06, "lit8", 35, 70, "b/f.f %35->%70"),
    (0x042BDC, "lit8", 40, 80, "b/f.g %40->%80"),
    (0x042F3C, "lit8", 40, 80, "b/f.h %40->%80"),
    (0x042FB2, "lit8", 2, 4, "b/f.h %2->%4"),
    (0x04450A, "lit8", 60, 120, "b/h.f %60->%120"),
    (0x044540, "lit8", 60, 120, "b/h.f %60->%120"),
    (0x0449B8, "lit8", 6, 12, "b/i$a.a %6->%12"),
    (0x044B00, "lit8", 4, 8, "b/i$a.b %4->%8"),
    (0x046BEA, "lit8", 9, 18, "b/k.A %9->%18"),
    (0x046C14, "lit8", 10, 20, "b/k.A %10->%20"),
    (0x047058, "lit8", 12, 24, "b/k.y %12->%24"),
    (0x0470D4, "lit8", 2, 4, "b/k.z %2->%4"),
    (0x0470F8, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x047104, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x047110, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x04711C, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x047128, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x047134, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x047170, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x04717C, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x047188, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x047194, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x0471A0, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x0471CA, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x0471D6, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x0471E2, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x0471EE, "lit8", 10, 20, "b/k.z %10->%20"),
    (0x0472D0, "lit8", 7, 14, "b/k.a %7->%14"),
    (0x0477C4, "lit8", 2, 4, "b/k.e %2->%4"),
    (0x04B456, "lit8", 6, 12, "b/m.v %6->%12"),
    (0x04B50E, "lit8", 2, 4, "b/m.v %2->%4"),
    (0x048D9C, "lit8", 4, 8, "b/m$c.a %4->%8"),
    (0x049294, "lit8", 2, 4, "b/m$c.f %2->%4"),
    (0x0496C4, "lit8", 2, 4, "b/m$c.g %2->%4"),
    (0x04C06A, "lit8", 8, 16, "b/n.f %8->%16"),
    (0x04D06A, "lit8", 2, 4, "b/p.f %2->%4"),
    (0x04E890, "lit8", 3, 6, "b/r$a.a %3->%6"),
    (0x05134A, "lit8", 2, 4, "b/t.a %2->%4"),
    (0x051366, "lit8", 8, 16, "b/t.a %8->%16"),
    (0x0517E4, "lit8", 2, 4, "b/t.f %2->%4"),
    (0x051808, "lit8", 2, 4, "b/t.f %2->%4"),
    (0x051B2E, "lit8", 15, 30, "b/t.g %15->%30"),
    (0x052944, "lit8", 5, 10, "b/u.f %5->%10"),
    (0x052A30, "lit8", 7, 14, "b/u.g %7->%14"),
    (0x055C9A, "lit8", 4, 8, "b/y.a %4->%8"),
    (0x0564D6, "lit8", 16, 32, "b/y.f %16->%32"),
    (0x057630, "lit16", 150, 300, "b/z.f %150->%300"),
    (0x05765C, "lit8", 45, 90, "b/z.f %45->%90"),
    (0x05794E, "lit8", 2, 4, "b/z.f %2->%4"),
    (0x05E622, "lit8", 7, 14, "firstaniv/a.a %7->%14"),
    (0x05EA48, "lit8", 30, 60, "firstaniv/a.f %30->%60"),
    (0x05EAEA, "lit8", 2, 4, "firstaniv/a.f %2->%4"),
    (0x05F2FA, "lit8", 5, 10, "firstaniv/a.l %5->%10"),
    (0x062F78, "lit8", 40, 80, "j/a/b.f %40->%80"),
    (0x062FB8, "lit8", 2, 4, "j/a/b.f %2->%4"),
    (0x065C2C, "lit8", 6, 12, "m.c %6->%12"),
    (0x065CA6, "lit8", 4, 8, "m.c %4->%8"),
    (0x065CFA, "lit8", 6, 12, "m.c %6->%12"),
    (0x06EFDE, "lit8", 16, 32, "o.c %16->%32"),
]


# --- Class o: bullet integrator per-tick decays ----------------------------
# o.p = alpha (faded 0.035/tick in e/f/g/a), o.q = fade timer (q -= 6/tick,
# reset to 255 in b()), o.k = a scale decaying 0.98/tick (exponential decay, so
# 120 Hz needs sqrt(0.98) not a halving).  alpha and the timer are linear per-
# tick decrements -> halve; the exponential damping -> replace with sqrt.
O_ALPHA_HALVINGS = [
    (0x06D452, "c", 0x3D0F, "o.e alpha -= 0.035/tick"),
    (0x06D66C, "c", 0x3D0F, "o.f alpha -= 0.035/tick"),
    (0x06D7D8, "c", 0x3D0F, "o.g alpha -= 0.035/tick"),
    (0x06D812, "c", 0x3D0F, "o.a alpha -= 0.035/tick"),
]
# add-int/lit8 vX, vX, #-6  ->  #-3  (fade timer q -= 6/tick). opcode 0xd8,
# signed 8-bit literal at off+3.
O_Q_DECREMENTS = [
    0x06D462, 0x06D67C, 0x06D7E8, 0x06D944, 0x06DA88, 0x06DBA6, 0x06DD82,
    0x06DE84, 0x06DFFC, 0x06E032, 0x06E14A, 0x06E22E, 0x06E322, 0x06E402,
    0x06E458, 0x06E682, 0x06E722,
]
# const vX, #float 0.98 (#3f7ae148) -> sqrt(0.98) (#3f7d6d54); exponential
# per-tick damping, exact scaling for 120 Hz = sqrt factor.
O_DAMPING = (0x06E340, 0x3F7AE148, 0x3F7D6D54, "o.a o.k *= 0.98 -> sqrt(0.98)")


# ---------------------------------------------------------------------------
# Dalvik assembler (only the formats this patch needs)
# ---------------------------------------------------------------------------

class Asm:
    def __init__(self):
        self.units = []
        self.labels = {}
        self.fixups = []       # (unit_index, label)

    # -- emitting ----------------------------------------------------------
    def _emit(self, *units):
        self.units.extend(u & 0xFFFF for u in units)

    def label(self, name):
        assert name not in self.labels
        self.labels[name] = len(self.units)

    def _branch(self, *units, label):
        self.fixups.append((len(self.units) + len(units) - 1, label))
        self._emit(*units)

    # -- instructions ------------------------------------------------------
    def nop(self):
        self._emit(0x0000)

    def return_void(self):
        self._emit(0x000E)

    def move_result_wide(self, a):
        self._emit(0x000B | (a << 8))

    def move_result_object(self, a):
        self._emit(0x000C | (a << 8))

    def const4(self, a, lit):
        self._emit(0x0012 | (a << 8) | ((lit & 0xF) << 12))

    def const16(self, a, lit):
        self._emit(0x0013 | (a << 8), lit)

    def const_wide16(self, a, lit):
        self._emit(0x0016 | (a << 8), lit)

    def goto(self, label):
        self._branch(0x0029, 0, label=label)          # goto/16

    def if_z(self, op, a, label):
        self._branch(op | (a << 8), 0, label=label)

    def if_2(self, op, a, b, label):
        self._branch(op | (a << 8) | (b << 12), 0, label=label)

    def cmp_long(self, a, b, c):
        self._emit(0x0031 | (a << 8), b | (c << 8))

    def iget(self, a, b, field):
        self._emit(0x0052 | (a << 8) | (b << 12), field)

    def iget_wide(self, a, b, field):
        self._emit(0x0053 | (a << 8) | (b << 12), field)

    def iget_boolean(self, a, b, field):
        self._emit(0x0055 | (a << 8) | (b << 12), field)

    def iput_wide(self, a, b, field):
        self._emit(0x005A | (a << 8) | (b << 12), field)

    def sget(self, a, field):
        self._emit(0x0060 | (a << 8), field)

    def sget_wide(self, a, field):
        self._emit(0x0061 | (a << 8), field)

    def sget_object(self, a, field):
        self._emit(0x0062 | (a << 8), field)

    def sput(self, a, field):
        self._emit(0x0067 | (a << 8), field)

    def sput_wide(self, a, field):
        self._emit(0x0068 | (a << 8), field)

    def invoke(self, op, regs, method):
        n = len(regs)
        r = list(regs) + [0] * (5 - n)
        self._emit(op | (n << 12), method,
                   r[0] | (r[1] << 4) | (r[2] << 8) | (r[3] << 12))

    def invoke_static(self, method, regs=()):
        self.invoke(0x0071, regs, method)

    def invoke_direct(self, method, regs=()):
        self.invoke(0x0070, regs, method)

    def invoke_virtual(self, method, regs=()):
        self.invoke(0x006E, regs, method)

    def int_to_long(self, a, b):
        self._emit(0x0081 | (a << 8) | (b << 12))

    def add_int_2addr(self, a, b):
        # add-int/2addr is 12x: one unit, A = dest = lhs, B = rhs
        self._emit(0x00B0 | (a << 8) | (b << 12))

    def add_int_lit8(self, a, b, lit):
        # 22b: unit0 = op|AA<<8, unit1 = BB | (CC<<8)
        self._emit(0x00D8 | (a << 8), b | ((lit & 0xFF) << 8))

    def add_long_2addr(self, a, b):
        self._emit(0x00BB | (a << 8) | (b << 12))

    def mul_long_2addr(self, a, b):
        self._emit(0x00BD | (a << 8) | (b << 12))

    def div_long_2addr(self, a, b):
        self._emit(0x00BE | (a << 8) | (b << 12))

    # -- resolving ---------------------------------------------------------
    def assemble(self):
        for idx, name in self.fixups:
            target = self.labels[name]
            # Branch offsets are relative to the branch instruction itself,
            # which is the unit before the offset word (idx).
            off = target - (idx - 1)
            assert -32768 <= off <= 32767, (name, off)
            self.units[idx] = off & 0xFFFF
        return self.units


def build_block():
    a = Asm()

    # 1 Hz HUD clock (byte-identical to the original 0x0047..0x005f)
    a.invoke_static(M_UPTIME)
    a.move_result_wide(0)
    a.sget_wide(2, F_A)
    a.const_wide16(4, 1000)
    a.add_long_2addr(2, 4)
    a.cmp_long(0, 0, 2)
    a.if_z(0x3A, 0, "hud_done")            # if-ltz: now < A+1000 -> keep
    a.const4(0, 0)
    a.sput(0, F_Y)
    a.const4(0, 0)
    a.sput(0, F_Z)
    a.sget_wide(0, F_A)
    a.const_wide16(2, 1000)
    a.add_long_2addr(0, 2)
    a.sput_wide(0, F_A)
    a.label("hud_done")

    # paused (x != 0): the original returns before ticking or presenting
    a.iget_boolean(0, 9, F_X)
    a.if_z(0x39, 0, "done")                # if-nez: x -> return

    # anchor the schedule on first use (v == 0)
    a.invoke_static(M_UPTIME)
    a.move_result_wide(0)
    a.iget_wide(2, 9, F_V)
    a.const_wide16(4, 0)
    a.cmp_long(6, 2, 4)
    a.if_z(0x39, 6, "init")                # if-nez: v != 0 -> already anchored
    a.iput_wide(0, 9, F_V)
    a.iput_wide(4, 9, F_W)
    a.label("init")
    a.const4(8, 0)
    a.label("loop")

    # target = v + w * 1000 / fps ; if (now < target) present
    a.invoke_static(M_UPTIME)
    a.move_result_wide(0)
    a.iget_wide(2, 9, F_W)
    a.const_wide16(4, 1000)
    a.mul_long_2addr(2, 4)
    a.sget(4, F_FPS)
    a.int_to_long(4, 4)
    a.div_long_2addr(2, 4)
    a.iget_wide(4, 9, F_V)
    a.add_long_2addr(2, 4)
    a.cmp_long(4, 0, 2)
    a.if_z(0x3A, 4, "present")             # if-ltz: now < target

    a.const4(6, TICK_BUDGET)
    a.if_2(0x35, 8, 6, "present")          # if-ge: n >= 4

    # one simulation tick
    a.invoke_direct(M_GAMEBASE_C, (9,))
    a.sget(0, F_Y)
    a.const4(1, 1)
    a.add_int_2addr(0, 1)
    a.sput(0, F_Y)
    a.invoke_static(M_CA_BEGIN)
    a.sget_object(0, F_M)
    a.if_z(0x38, 0, "no_scene")            # if-eqz: m == null
    a.sget_object(0, F_M)
    a.sget_object(1, F_G)
    a.invoke_virtual(M_AY_DRAW, (0, 1))
    a.label("no_scene")
    a.invoke_static(M_AB_D)
    a.add_int_lit8(8, 8, 1)
    a.goto("loop")

    # present whatever the last tick emitted; duplicated frames are free
    a.label("present")
    a.invoke_static(M_NATIVE_DRAW)
    a.label("done")
    a.return_void()

    return a.assemble()


# ---------------------------------------------------------------------------
# DEX reading
# ---------------------------------------------------------------------------

def u2(data, off):
    return struct.unpack_from("<H", data, off)[0]


def u4(data, off):
    return struct.unpack_from("<I", data, off)[0]


def uleb(data, off):
    result = shift = 0
    while True:
        b = data[off]
        off += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, off
        shift += 7


def string(data, idx, header):
    soff = u4(data, header["string_ids_off"] + idx * 4)
    _, p = uleb(data, soff)          # utf16 length
    end = data.index(b"\0", p)
    return data[p:end].decode("utf-8", "replace")


def parse_header(data):
    magic = data[:8]
    assert magic.startswith(b"dex\n"), "not a dex file"
    return {
        "file_size": u4(data, 32),
        "string_ids_size": u4(data, 56),
        "string_ids_off": u4(data, 60),
        "type_ids_size": u4(data, 64),
        "type_ids_off": u4(data, 68),
        "method_ids_size": u4(data, 88),
        "method_ids_off": u4(data, 92),
        "class_defs_size": u4(data, 96),
        "class_defs_off": u4(data, 100),
    }


def find_method(data, header, class_desc, method_name, proto_shorty_hint=None):
    """Return (code_off, method_idx) for class_desc.method_name."""
    for i in range(header["class_defs_size"]):
        base = header["class_defs_off"] + i * 32
        class_idx = u4(data, base)
        type_idx = u2(data, header["type_ids_off"] + class_idx * 4)
        if string(data, type_idx, header) != class_desc:
            continue
        class_data_off = u4(data, base + 24)
        if not class_data_off:
            continue
        p = class_data_off
        for _ in range(4):
            _, p = uleb(data, p)
        # static + instance fields are skipped by their encoded sizes
        p = class_data_off
        sf, p = uleb(data, p)
        inf, p = uleb(data, p)
        dm, p = uleb(data, p)
        vm, p = uleb(data, p)
        for _ in range(sf + inf):
            _, p = uleb(data, p)
            _, p = uleb(data, p)
        for count in (dm, vm):
            midx = 0
            for _ in range(count):
                diff, p = uleb(data, p)
                _, p = uleb(data, p)
                code_off, p = uleb(data, p)
                midx += diff
                mbase = header["method_ids_off"] + midx * 8
                name_idx = u4(data, mbase + 4)
                if string(data, name_idx, header) == method_name:
                    return code_off, midx
    raise SystemExit("method %s.%s not found" % (class_desc, method_name))


def peek_code(data, code_off):
    registers = u2(data, code_off)
    ins = u2(data, code_off + 2)
    outs = u2(data, code_off + 4)
    tries = u2(data, code_off + 6)
    debug_off = u4(data, code_off + 8)
    insns_size = u4(data, code_off + 12)
    insns_off = code_off + 16
    return registers, ins, outs, tries, debug_off, insns_size, insns_off


def patch_fps_constant(buf, header):
    """v.e: 60 -> 120 in v.<clinit>. Size-preserving.

    `const/16 v0, #60` is code units 0x0013, 0x003C; 120 fits in 16 bits
    (0x78), so only the literal word changes — no offset in the file moves.
    """
    code_off, _ = find_method(buf, header, "Ljakiganicsystems/danmakudeath/v;",
                              "<clinit>")
    _, _, _, _, _, insns_size, insns_off = peek_code(buf, code_off)
    hits = []
    for i in range(insns_size):
        if (u2(buf, insns_off + i * 2) == 0x0013          # const/16 v0
                and u2(buf, insns_off + i * 2 + 2) == 0x003C):  # #60
            hits.append(i)
    if len(hits) != 1:
        raise SystemExit("expected exactly 1 'const/16 v0, #60' in v.<clinit>, "
                         "found %d" % len(hits))
    i = hits[0]
    struct.pack_into("<H", buf, insns_off + (i + 1) * 2, 0x0078)  # #120
    print("v.<clinit>: const/16 v0, #60 -> #120 (unit 0x%04x)" % i)
    return True


def patch_frame_time_divisors(buf):
    """Re-point the frame->time divisors from 60.0 to 120.0 (Task 5).

    Each site is `const-wide/high16 vN, #404e` (the double 60.0) used as the
    divisor of an int-to-double frame counter. We change only the high 16-bit
    code unit, 0x404E -> 0x405E (120.0), which is size-preserving. Before
    patching we assert the opcode and the old immediate, and afterwards we
    confirm no `#404e` divisor remains among the listed sites.
    """
    # Guard: the whole dex must contain exactly 19 const-wide/high16 #404e
    # sites (the verified set). A different count means the dex drifted.
    total = 0
    for off in range(len(buf) - 3):
        if buf[off] == 0x19 and u2(buf, off + 2) == 0x404E:
            total += 1
    if total != 19:
        raise SystemExit("expected 19 const-wide/high16 #404e sites, found %d"
                         % total)

    patched = 0
    for off, label in FRAME_TIME_DIVISORS:
        if buf[off] != 0x19:
            raise SystemExit("0x%06x: not const-wide/high16 (opcode 0x%02x)"
                             % (off, buf[off]))
        if u2(buf, off + 2) != 0x404E:
            raise SystemExit("0x%06x: expected divisor #404e, found 0x%04x"
                             % (off, u2(buf, off + 2)))
        struct.pack_into("<H", buf, off + 2, 0x405E)   # 60.0 -> 120.0
        patched += 1
        print("divisor 0x%06x: 60.0 -> 120.0   (%s)" % (off, label))

    if patched != len(FRAME_TIME_DIVISORS):
        raise SystemExit("patched %d of %d divisors"
                         % (patched, len(FRAME_TIME_DIVISORS)))
    print("frame->time divisors rescaled: %d (exact, size-preserving)" % patched)
    return patched


def patch_const16(buf, off, old, new, label):
    """Assert `const/16 vN, #old` at off and rewrite the literal to #new.

    const/16 is opcode 0x13 with a 16-bit little-endian literal in the second
    code unit (off+2..off+3).  Size-preserving.
    """
    if buf[off] != 0x13:
        raise SystemExit("0x%06x: not const/16 (opcode 0x%02x)" % (off, buf[off]))
    cur = u2(buf, off + 2)
    if cur != old:
        raise SystemExit("0x%06x: expected const/16 #%d, found #%d" % (off, old, cur))
    struct.pack_into("<H", buf, off + 2, new)
    print("const/16     0x%06x: #%d -> #%d   (%s)" % (off, old, new, label))


def patch_div_lit8(buf, off, old, new, label):
    """Assert `div-int/lit8 vA, vB, #old` at off and rewrite the literal to #new.

    div-int/lit8 is opcode 0xdb; this dex encodes the 8-bit literal in the
    fourth byte (off+3), confirmed empirically via dexdump.  Size-preserving.
    """
    if buf[off] != 0xDB:
        raise SystemExit("0x%06x: not div-int/lit8 (opcode 0x%02x)" % (off, buf[off]))
    cur = buf[off + 3]
    if cur != old:
        raise SystemExit("0x%06x: expected div-int/lit8 #%d, found #%d"
                         % (off, old, cur))
    buf[off + 3] = new
    print("div-int/lit8 0x%06x: #%d -> #%d   (%s)" % (off, old, new, label))


def patch_frame_durations(buf):
    """Double the frame-counted durations: screen fade + damage flash (Task 6).

    See FADE_DURATIONS / FLASH_DIVISORS / FLASH_THRESHOLDS above.  Every site
    is size-preserving (the doubled values still fit the same encoding) and is
    asserted against its original opcode + literal before patching, so a drifted
    dex fails loudly instead of silently corrupting.
    """
    for off, old, new, label in FADE_DURATIONS:
        patch_const16(buf, off, old, new, label)
    for off, old, new, label in FLASH_DIVISORS:
        patch_div_lit8(buf, off, old, new, label)
    for off, old, new, label in FLASH_THRESHOLDS:
        patch_const16(buf, off, old, new, label)
    total = len(FADE_DURATIONS) + len(FLASH_DIVISORS) + len(FLASH_THRESHOLDS)
    print("frame-counted durations rescaled: %d (exact, size-preserving)" % total)
    return total


def patch_float_halvings(buf, entries=None, note="per-tick float rates"):
    """Halve a set of per-tick float rates (exact, size-preserving).

    See FLOAT_HALVINGS / PATTERN_FLOAT_HALVINGS above.  Halving an IEEE-754
    single is exact and size-preserving (exponent decrement only), so no
    precision is lost and no instruction width changes.  Every site is asserted
    against its opcode and current high half-word before patching, so a drifted
    dex fails loudly.
    """
    if entries is None:
        entries = FLOAT_HALVINGS
    for off, kind, old_hi, label in entries:
        if kind == "h16":
            # const/high16 (0x15): 16-bit operand at off+2
            assert buf[off] == 0x15, \
                "0x%06x: expected const/high16 (0x15), got 0x%02x" % (off, buf[off])
            cur = struct.unpack_from("<H", buf, off + 2)[0]
            assert cur == old_hi, \
                "0x%06x: expected high=0x%04x, got 0x%04x" % (off, old_hi, cur)
            struct.pack_into("<H", buf, off + 2, old_hi - 0x0080)
        else:
            # const (0x14): 32-bit LE literal at off+2, high half at off+4
            assert buf[off] == 0x14, \
                "0x%06x: expected const (0x14), got 0x%02x" % (off, buf[off])
            cur = struct.unpack_from("<H", buf, off + 4)[0]
            assert cur == old_hi, \
                "0x%06x: expected high=0x%04x, got 0x%04x" % (off, old_hi, cur)
            struct.pack_into("<H", buf, off + 4, old_hi - 0x0080)
        print("float halving   0x%06x: high 0x%04x -> 0x%04x   (%s)"
              % (off, old_hi, old_hi - 0x0080, label))
    print("%s halved: %d (exact, size-preserving)" % (note, len(entries)))
    return len(entries)


def patch_int_lit8(buf, off, old, new, label):
    """Assert `add-int/lit8 vA, vB, #old` (0xd8) at off and rewrite the signed
    8-bit literal (at off+3) to #new.  Size-preserving."""
    if buf[off] != 0xD8:
        raise SystemExit("0x%06x: not add-int/lit8 (0x%02x)" % (off, buf[off]))
    cur = buf[off + 3]
    if cur != (old & 0xFF):
        raise SystemExit("0x%06x: expected lit8 #%d, found #%d"
                         % (off, old, cur - 256 if cur > 127 else cur))
    buf[off + 3] = new & 0xFF
    print("int lit8     0x%06x: #%d -> #%d   (%s)" % (off, old, new, label))


def patch_const32_float(buf, off, old_lit, new_lit, label):
    """Assert `const vA, #float` (0x14) with 32-bit LE literal old_lit at off+2
    and replace the literal with new_lit.  Size-preserving."""
    if buf[off] != 0x14:
        raise SystemExit("0x%06x: not const (0x%02x)" % (off, buf[off]))
    cur = struct.unpack_from("<I", buf, off + 2)[0]
    if cur != old_lit:
        raise SystemExit("0x%06x: expected literal 0x%08x, found 0x%08x"
                         % (off, old_lit, cur))
    struct.pack_into("<I", buf, off + 2, new_lit)
    print("const32 f    0x%06x: 0x%08x -> 0x%08x   (%s)"
          % (off, old_lit, new_lit, label))


def patch_class_o(buf):
    """Class o bullet integrator: halve linear per-tick decays, sqrt the
    exponential damping.  See O_ALPHA_HALVINGS / O_Q_DECREMENTS / O_DAMPING."""
    n = patch_float_halvings(buf, O_ALPHA_HALVINGS, "class o alpha decay")
    for off in O_Q_DECREMENTS:
        patch_int_lit8(buf, off, -6, -3, "o fade timer q -= 6 -> -3")
    off, old_lit, new_lit, label = O_DAMPING
    patch_const32_float(buf, off, old_lit, new_lit, label)
    total = n + len(O_Q_DECREMENTS) + 1
    print("class o integrator rescaled: %d sites (exact, size-preserving)" % total)
    return total


def patch_rem(buf, off, enc, old, new, label):
    """Assert a `rem-int` immediate-modulus instruction at off and rewrite its
    modulus old->new.  enc "lit8" = opcode 0xdc, signed byte at off+3;
    enc "lit16" = opcode 0xd4, signed half-word at off+2.  Size-preserving."""
    opc = 0xDC if enc == "lit8" else 0xD4
    if buf[off] != opc:
        raise SystemExit("0x%06x: expected rem-int/%s (0x%02x), found 0x%02x" % (off, enc, opc, buf[off]))
    if enc == "lit8":
        cur = struct.unpack_from("<b", buf, off + 3)[0]
        if cur != old:
            raise SystemExit("0x%06x: expected #%d, found #%d" % (off, old, cur))
        struct.pack_into("<b", buf, off + 3, new)
    else:
        cur = struct.unpack_from("<h", buf, off + 2)[0]
        if cur != old:
            raise SystemExit("0x%06x: expected #%d, found #%d" % (off, old, cur))
        struct.pack_into("<h", buf, off + 2, new)
    print("rem %-5s 0x%06x: #%d -> #%d   (%s)" % (enc, off, old, new, label))


def patch_h16(buf, off, old_hi, new_hi, label):
    """Assert `const/high16` (0x15) with high half-word old_hi at off+2 and
    rewrite it to new_hi (e.g. a float doubling 40.0->80.0).  Size-preserving."""
    if buf[off] != 0x15:
        raise SystemExit("0x%06x: not const/high16 (0x%02x)" % (off, buf[off]))
    cur = struct.unpack_from("<H", buf, off + 2)[0]
    if cur != old_hi:
        raise SystemExit("0x%06x: expected hi=0x%04x, found 0x%04x"
                         % (off, old_hi, cur))
    struct.pack_into("<H", buf, off + 2, new_hi)
    print("h16 float    0x%06x: 0x%04x -> 0x%04x   (%s)" % (off, old_hi, new_hi, label))


def patch_bd_extra(buf):
    """b/d deferred items: ring + p.e spawn speeds and the .q frame countdown
    (halve), plus d$a's 40-frame angular sweep (double both the tick cap and the
    per-tick step so the sweep takes 80 ticks = same real time).  The .E modulo
    gate is intentionally NOT touched (see report: .e:J's advance is external)."""
    n = patch_float_halvings(buf, BD2_FLOAT_HALVINGS, "b/d extra (ring/p.e/.q)")
    patch_const16(buf, 0x03F9A0, 40, 80, "b/d$a sweep tick cap 40 -> 80")
    patch_h16(buf, 0x03FB2A, 0x4220, 0x42A0, "b/d$a sweep step (360-b)/40 -> /80")
    print("b/d extras rescaled: %d sites" % (n + 2))
    return n + 2


def patch(data, driver_only=False):
    header = parse_header(data)
    code_off, midx = find_method(
        data, header, "Ljakiganicsystems/danmakudeath/GameBase;", "onDrawFrame")
    registers, ins, outs, tries, debug_off, insns_size, insns_off = peek_code(data, code_off)
    print("onDrawFrame: code_off=0x%x regs=%d ins=%d outs=%d tries=%d insns=%d"
          % (code_off, registers, ins, outs, tries, insns_size))
    assert insns_size == 404, "unexpected method size %d" % insns_size

    block = build_block()
    want = REGION_END - REGION_START
    print("new block: %d code units, slot %d" % (len(block), want))
    if len(block) > want:
        raise SystemExit("replacement is %d units, does not fit %d" % (len(block), want))
    block = block + [0x0000] * (want - len(block))

    buf = bytearray(data)
    if not driver_only:
        patch_fps_constant(buf, header)
        patch_frame_time_divisors(buf)
        patch_frame_durations(buf)
        patch_float_halvings(buf)
        patch_float_halvings(buf, PATTERN_FLOAT_HALVINGS, "pattern-class float rates")
        patch_float_halvings(buf, BD_FLOAT_HALVINGS, "b/d per-tick float rates")
        patch_float_halvings(buf, BATCH2_FLOAT_HALVINGS,
                             "pattern-class float rates batch2 (b/h b/j b/n b/q b/y)")
        patch_class_o(buf)
        patch_float_halvings(buf, BATCH3_FLOAT_HALVINGS,
                             "pattern-class float rates batch3 (b/z b/m b/s$a)")
        patch_const32_float(buf, *BZ_RAMP_SQRT)
        patch_bd_extra(buf)
        for off, enc, old, new, label in REM_PERIOD_GATES:
            patch_rem(buf, off, enc, old, new, label)
    else:
        # driver-only: install the fixed-timestep driver but leave v.e (=60) and
        # all game values untouched. Produces a DECOUPLED 60 ticks/s build that
        # simulates exactly like the original at 60fps but independent of the
        # render rate -- the deterministic baseline for 60-vs-120 frame diffing.
        print("driver-only build: fixed timestep at v.e=60 (original), rescale skipped")
    for i, unit in enumerate(block):
        struct.pack_into("<H", buf, insns_off + (REGION_START + i) * 2, unit)

    # The original try block covered the Thread.sleep at 0x0080..0x0083, which
    # no longer exists. Keep the try_item (this dexdump rejects tries_size = 0)
    # but move the protected range onto the HUD clock instructions at
    # 0x0047..0x0053, which is a whole number of instructions and never throws.
    # The handler becomes 'move-exception v0; return-void'; the old
    # printStackTrace + goto into the middle of the new block is nop'ed out.
    tries_off = insns_off + insns_size * 2
    if insns_size & 1:
        tries_off += 2
    struct.pack_into("<IHH", buf, tries_off, REGION_START, 13, 1)
    struct.pack_into("<H", buf, insns_off + 0x018A * 2, 0x000D)   # move-exception v0
    struct.pack_into("<H", buf, insns_off + 0x018B * 2, 0x000E)   # return-void
    for addr in range(0x018C, 0x0193):
        struct.pack_into("<H", buf, insns_off + addr * 2, 0x0000)

    # refresh checksum + signature
    buf[12:32] = hashlib.sha1(bytes(buf[32:])).digest()
    struct.pack_into("<I", buf, 8, zlib.adler32(bytes(buf[12:])) & 0xFFFFFFFF)
    return bytes(buf)


def main():
    ap = argparse.ArgumentParser(description="patch classes.dex for the 120 Hz port")
    ap.add_argument("in_dex")
    ap.add_argument("out_dex")
    ap.add_argument("--driver-only", action="store_true",
                    help="install only the fixed-timestep driver (keep v.e=60, skip "
                         "all rescale) -> a decoupled 60 ticks/s baseline for diffing")
    args = ap.parse_args()
    with open(args.in_dex, "rb") as f:
        data = f.read()
    out = patch(data, driver_only=args.driver_only)
    with open(args.out_dex, "wb") as f:
        f.write(out)
    print("wrote %s (%d bytes)" % (args.out_dex, len(out)))


if __name__ == "__main__":
    main()
