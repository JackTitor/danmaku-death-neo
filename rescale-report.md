# Rescale report — 60 Hz → 120 Hz port

This report lists every constant changed in `classes.dex` to keep the game
playing at the same real-time speed once the simulation ticks at 120 updates/s
instead of 60. It is the audit trail required by the port plan
(`.hermes/plans/2026-12-06_235157-60hz-to-120hz-port.md`, Tasks 5–7).

All edits are made by `scripts/dexpatch.py` and are **size-preserving** (the
patched `build/classes-120hz.dex` is byte-for-byte the same length as the
original, 1,013,332 bytes), so no offset in the file moves.

Offsets are **file offsets into `classes.dex`** (dexdump addresses), verified
against `investigation/work/classes.dis` and re-verified by disassembling the
patched dex with `dexdump`.

## Precision policy (from the plan)

| case | transform | status |
|---|---|---|
| Int per-frame rate/delta, **even** | halve | exact |
| Int per-frame rate/delta, **odd** | halve | ⚠️ truncates — flag, do not silently truncate |
| `div-int`/`rem-int` by a duration | double the divisor | exact (keeps the ratio) |
| Per-tick ms (`1000/v.e`) | never precompute | keep `anchor + w*1000/v.e` (1000/120 = 8 → 125 ticks/s if precomputed) |

A `double` divisor change such as `60.0 → 120.0` is **exact**: both values are
exactly representable in IEEE-754 binary64, and for a frame counter `n` the
120 Hz build reaches the same real-time instant after `2n` ticks, so
`2n / 120.0 == n / 60.0`. No integer truncation is involved.

---

## Task 5 — frame→time divisors (`double 60.0` → `120.0`)

The dex contains **19** `const-wide/high16 #404e` (the `double` literal 60.0)
sites. Each was inspected. **9 are frame→time divisors** — the pattern
`int-to-double vX (an int frame counter); const 60.0; div-double/2addr vX, vY`
— and were re-pointed at 120.0. The other **10 are not** frame→time conversions
(they are oscillation amplitudes, a movement multiplier, a comparison bound and
an angle) and were deliberately left at 60.0.

`60.0 = 0x404E000000000000`, `120.0 = 0x405E000000000000`; only the high 16-bit
code unit changes (`0x404E → 0x405E`), one byte per site.

### Patched (9) — all exact

| dex offset | method | converted quantity | original | new | transform | status |
|---|---|---|---|---|---|---|
| `0x02BD0C` | `ad.a(GL10)` | `ad.i / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |
| `0x02BD48` | `ad.a(GL10)` | `ad.i / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |
| `0x02D326` | `ae.a(GL10)` | `ae.i / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |
| `0x02D362` | `ae.a(GL10)` | `ae.i / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |
| `0x03658E` | `b.a.w.w()` | `(ad.a − 50) / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |
| `0x05FF8E` | `firstaniv.c.a(GL10)` | `firstaniv.c.i / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |
| `0x05FFCA` | `firstaniv.c.a(GL10)` | `firstaniv.c.i / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |
| `0x063C1A` | `j.c.a(GL10)` | `j.c.i / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |
| `0x063C56` | `j.c.a(GL10)` | `j.c.i / 60.0` | `60.0` | `120.0` | divisor `0x404E→0x405E` | exact |

### Skipped (10) — not frame→time, left at `60.0`

| dex offset | method | use of `60.0` | reason |
|---|---|---|---|
| `0x0362EC` | `b.a.t()` | `cos(phase) * 60.0` | oscillation **amplitude** (±60); frequency comes from the per-tick phase (Task 7) |
| `0x0374C6` | `b.aa.t()` | `cos(phase) * 60.0` | oscillation amplitude |
| `0x053022` | `b.u.t()` | `cos(phase) * 60.0` | oscillation amplitude |
| `0x05679A` | `b.y.t()` | `cos(phase) * 60.0` | oscillation amplitude |
| `0x054ED8` | `b.w.t()` | `cos(aw.b()*2π) * 60.0` | oscillation amplitude |
| `0x054F02` | `b.w.t()` | `sin(aw.b()*2π) * 60.0` | oscillation amplitude |
| `0x056592` | `b.y.f()` | `cos(toRadians(aw.c()*360)) * 60.0 + y.c` | oscillation amplitude (circular offset) |
| `0x054B54` | `b.w.f()` | loaded, then `mul-double` ×2 + `add-double` | movement **multiplier/offset**, not a divisor |
| `0x0543E8` | `b.v.f()` | `cmpl-double` against `60.0` / `250.0` | rejection-sampling **bound**, not a divisor |
| `0x05809C` | `bb.<clinit>()` | `Math.toRadians(60.0)` → `bb.a` | **angle** (60°), computed once at class load |

### Pre-existing `120.0` sites (untouched, for the record)

The original dex already contains two `const-wide/high16 #405e` (`120.0`)
constants that are unrelated to the rescale and were not modified:

| dex offset | method | use |
|---|---|---|
| `0x03AEFE` | `b.ae.g()` | loads `120.0`, feeds a `Math.cos` argument (amplitude/phase) |
| `0x0580D0` | `bb.<clinit>()` | `abs(toRadians(170)−toRadians(60)) / 120.0` → `bb.c`; one-time angle normalization, already `120.0` |

### Verification

- `scripts/dexpatch.py build/extracted/classes.dex build/classes-120hz.dex`
  prints `frame->time divisors rescaled: 9`.
- Output size unchanged: 1,013,332 bytes.
- Byte check: the 9 divisor offsets decode as opcode `0x19` + immediate
  `0x405E`; the 10 skipped offsets still decode as `0x19` + `0x404E`.
- `dexdump -d build/classes-120hz.dex` decodes all 9 as
  `const-wide/high16 … #405e` (120.0) and all 10 skipped as `#404e` (60.0).
- Bytes differing from the original: 293 = 284 (Task 1 driver + fps constant)
  + **9** (this task, one byte per divisor).

---

## Task 6 — frame-counted durations (screen fade + damage flash)

Frame-counted durations are integer frame counts, so doubling them is exact and
preserves the real-time length. The damage-flash duration turned out to be
encoded **twice** (an intensity divisor *and* an end-of-phase threshold), and a
second entity class `j.c` mirrors `ad` — so this task patches **8 sites**, not
the 4 the original note implied. Every site was verified against
`investigation/work/classes.dis` and re-decoded in the patched dex with `dexdump`.

### Screen fade — class `ab` (4 sites)

`ab.d/.e/.f` are static int fields set in both `ab.<clinit>` and `ab.b()`.
`ab.b` is a per-frame counter; alpha = `ab.b*255/ab.X` and the fade ends when
`ab.b > ab.f`, so each field is a frame count. `ab.f` is initialised from the
SAME `const/16 #20` register as `ab.d` (the `sput v1, ab.f` re-uses v1), so the
two `#20` sites rescale `ab.d` and `ab.f` together; the two `#10` sites rescale
`ab.e`.

| dex offset | method | field(s) | original | new | encoding | status |
|---|---|---|---|---|---|---|
| `0x02B520` | `ab.<clinit>` | `ab.d`, `ab.f` | `20` | `40` | `const/16` `0x13`, LE16 at off+2 | exact |
| `0x02B528` | `ab.<clinit>` | `ab.e` | `10` | `20` | `const/16` `0x13`, LE16 at off+2 | exact |
| `0x02B568` | `ab.b()` | `ab.d`, `ab.f` | `20` | `40` | `const/16` `0x13`, LE16 at off+2 | exact |
| `0x02B570` | `ab.b()` | `ab.e` | `10` | `20` | `const/16` `0x13`, LE16 at off+2 | exact |

### Damage flash — intensity divisor (2 sites)

`ad.a` and `j.c.a` each compute `counter * 170 / 40` while in the hit-flash state
(`h == bf.f`); the counter ramps 0,1,2,… once per frame, so the divisor sets the
ramp rate. `40 → 80` halves the real-time ramp rate to match the doubled tick
rate. Encoded as `div-int/lit8` (opcode `0xdb`); this dex stores the 8-bit
literal in the fourth byte (off+3), confirmed empirically via dexdump.

| dex offset | method | expression | original | new | encoding | status |
|---|---|---|---|---|---|---|
| `0x02BD84` | `ad.a(GL10)` | `ad.a * 170 / 40` | `40` | `80` | `div-int/lit8` `0xdb`, literal at off+3 | exact |
| `0x063C92` | `j.c.a(GL10)` | `j.c.a * 170 / 40` | `40` | `80` | `div-int/lit8` `0xdb`, literal at off+3 | exact |

The `mul-int/lit16 #170` at `0x02BD80` / `0x063C8E` is the peak-intensity scale
and is **not** changed.

### Damage flash — end threshold (2 sites)

`ad.b` and `j.c.b` end the flash when the per-frame counter reaches `40`
(`const/16 #40; if-ne`). This is the SAME 40-frame duration as the divisor above,
encoded a second time. Doubling only the divisor would leave the flash half as
long *and* half as bright (peak would be `40*170/80 = 85` instead of `170`), so
both must be doubled together. `40 → 80`, encoded as `const/16` (opcode `0x13`).

| dex offset | method | expression | original | new | encoding | status |
|---|---|---|---|---|---|---|
| `0x02C61E` | `ad.b()` | flash ends at `ad.a == 40` | `40` | `80` | `const/16` `0x13`, LE16 at off+2 | exact |
| `0x0643E0` | `j.c.b()` | flash ends at `j.c.a == 40` | `40` | `80` | `const/16` `0x13`, LE16 at off+2 | exact |

### Verification

- `scripts/dexpatch.py build/extracted/classes.dex build/classes-120hz.dex`
  prints `frame-counted durations rescaled: 8`.
- Output size unchanged: 1,013,332 bytes.
- Byte check vs the original: `0x02B522`/`0x02B56A` `14 00 → 28 00`,
  `0x02B52A`/`0x02B572` `0a 00 → 14 00`, `0x02BD87`/`0x063C95` `28 → 50`,
  `0x02C620`/`0x0643E2` `28 00 → 50 00` (8 bytes, one per site).
- `dexdump -d build/classes-120hz.dex` decodes all 8 to the new values:
  `const/16 … #40` / `#20` (fade), `div-int/lit8 … #int 80` (flash divisor),
  `const/16 … #80` (flash threshold).
- Bytes differing from the original: 301 = 293 (Tasks 1+2+5) + **8** (this task).

## Task 7 — per-frame rates & durations audit (in progress)

Audit the gameplay classes for remaining per-frame rates (bullet speeds, enemy
movement, spawn rates, animation speeds) and any other frame-counted durations.

**Transform rules** (precision policy): a per-tick *rate* is halved (first
order in the tick count); a per-tick *acceleration* is quartered; a per-tick
multiplicative *damping* factor is square-rooted; a frame-counted *duration* is
doubled. Halving an IEEE-754 single is exact and size-preserving — only the
exponent is decremented (subtract `0x0080` from the high 16-bit half-word of the
float payload), the mantissa and the instruction width are untouched.

### Class `b/ab` — bullet pattern (patched, 15 sites)

`jakiganicsystems/danmakudeath/b/ab` is a bullet-pattern class reached through a
vtable (registered in `be.<clinit>` via `const-class`; no `new-instance`
anywhere). Its pattern initialiser `b.ab.d:()V` writes the speed / angular-rate
literals; `b.ab.f:()V` holds the spawn-block speed literals. The simulation
ticks twice as often, so every per-tick rate here is halved.

`b.ab.d:()V` (pattern initialiser) — 12 sites:

| offset | op | before | after | field |
|---|---|---|---|---|
| `0x0379BC` | `const/high16` | 9.0 | 4.5 | `.s` (shared reg v6) |
| `0x0379C0` | `const/high16` | 3.5 | 1.75 | `.x` (shared reg v5) |
| `0x0379C4` | `const/high16` | 5.0 | 2.5 | `.v` (shared reg v4) |
| `0x0379F0` | `const/high16` | 10.0 | 5.0 | `.s` |
| `0x0379F8` | `const` | 2.4 | 1.2 | `.t` (speed) |
| `0x037A06` | `const/high16` | 6.5 | 3.25 | `.v` |
| `0x037A14` | `const` | 5.3 | 2.65 | `.x` |
| `0x037A28` | `const` | 2.6 | 1.3 | `.t` (speed) |
| `0x037A40` | `const` | 4.7 | 2.35 | `.x` |
| `0x037A54` | `const/high16` | 3.0 | 1.5 | `.t` (speed) |
| `0x037A72` | `const/high16` | 8.0 | 4.0 | `.s` |
| `0x037A7A` | `const` | 3.8 | 1.9 | `.t` (speed) |

The shared registers v6/v5/v4 (9.0/3.5/5.0) feed `.s`/`.x`/`.v` across all four
switch branches, so halving them at their const sites rescales every branch at
once.

`b.ab.f:()V` (spawn blocks) — 3 sites:

| offset | op | before | after | role |
|---|---|---|---|---|
| `0x037B7C` | `const` | 1.65 | 0.825 | speed (reg v11) |
| `0x037C30` | `const/high16` | 2.0 | 1.0 | speed |
| `0x037C5E` | `const/high16` | 2.0 | 1.0 | speed |

Left unchanged in `b/ab`: `.c`=580.0 / `.d`=90.0 (absolute spawn position,
truncated to int at every call site); the `180.0`/`120.0`/`240.0` degree angle
offsets; the `1.1` ratio.

**Deferred in `b/ab`:** the int cadence divisors `.r`/`.u`/`.w` — they gate on
`rem` over `.e:J`, which is a fixed random value per pattern instance (written
only by `b.ab.e:()V` from `aw.b(100)`), not a frame counter, so the "double the
divisor" reasoning is inverted and needs the caller cadence of `b.ab.e:()V` /
`b.ab.f:()V` established via the `b/a` vtable first. The `const/4` sites
`0x037A0E`/`0x037A3A` would also need promotion to `const/16` if ever doubled.

Verification: `dexpatch.py` exit 0, all 15 sites assert + patch, `dexdump -d`
rc=0, every site decodes to the halved value, output size unchanged (1,013,332
B), APK `classes.dex` byte-identical to `build/classes-120hz.dex`. Bytes
differing from the original now **326** = 301 (Tasks 1+2+5+6) + **25** (this
task; 10 sites change two bytes, 5 change one because the high byte does not
borrow).

### Class `b/ac` — bullet pattern (patched, 9 sites)

`jakiganicsystems/danmakudeath/b/ac` is the next bullet-pattern class traced —
same `d/e/f` skeleton and `a(GameBase;I)V` entry as `b/ab`, but a different
field layout, so it was classified field-by-field. Its floats split into
**rates** (halved) and **geometry** (left):

- **Rates (halve).** `.L` is the per-tick step of the `.F` oscillator: set once
  in `<init>`, consumed in `g:()V` as `.F ± .L` between the bounds `.I`/`.K`.
  `.w` and `.y` are the per-difficulty bullet **speeds**, written in `d:()V`
  (four packed-switch branches) and consumed as the speed argument of the `p.a`
  spawn family — `p.a(FFIFFI)Z` computes `vx = cos(angle)·speed`,
  `vy = −sin(angle)·speed`, which pins the `.w`/`.y` argument as the per-tick
  speed (an angle would feed the trig argument, not the multiplier).
- **Geometry (leave).** `.I`/`.K` oscillator bounds, `.c`/`.d` spawn positions,
  `.F` oscillator state. The `f:()V`/`g:()V` local floats are angles (272.0,
  360.0), spawn offsets (37.5, 30.0), a spread angle (174.5) and ratios
  (0.7/0.4/0.5/0.8) — none are per-tick rates.

`b/ac.<init>` — 1 site:

| offset | op | before | after | field |
|---|---|---|---|---|
| `0x038034` | `const` | 0.3 | 0.15 | `.L` (oscillator rate) |

`b/ac.d:()V` (pattern initialiser) — 8 sites, the `.w`/`.y` speed pair per
difficulty branch:

| offset | op | before | after | field |
|---|---|---|---|---|
| `0x0384F2` | `const` | 2.3 | 1.15 | `.w` (speed, branch 1) |
| `0x038504` | `const/high16` | 6.0 | 3.0 | `.y` (speed, branch 1) |
| `0x03857A` | `const` | 2.7 | 1.35 | `.w` (speed, branch 2) |
| `0x03858C` | `const/high16` | 7.0 | 3.5 | `.y` (speed, branch 2) |
| `0x0385AA` | `const/high16` | 3.0 | 1.5 | `.w` (speed, branch 3) |
| `0x0385B6` | `const/high16` | 9.0 | 4.5 | `.y` (speed, branch 3) |
| `0x0385D4` | `const/high16` | 3.5 | 1.75 | `.w` (speed, branch 4) |
| `0x0385E0` | `const/high16` | 11.0 | 5.5 | `.y` (speed, branch 4) |

**Deferred in `b/ac`:** the int fields `.B`=60 / `.C`=120 (set in `<init>`) —
their values match 1 s / 2 s frame counts at 60 Hz, but their consumption sites
are not yet traced, so they are **not** doubled here. The int cadence/dwell
counters (`.t`, `.J`/`.M`, `.v`, `.x`, `.z`) are left for the int RMW pass.

Verification: `dexpatch.py` exit 0, all 9 sites assert + patch, `dexdump -d`
rc=0, every site decodes to the halved value, output size unchanged (1,013,332
B). Bytes differing from the original after this task: **341** = 326
(Tasks 1+2+5+6+7) + **15** (this task; 6 sites change two bytes because the
halving borrows into the exponent half-word, 3 change one because it does not).

### Class `b/d` — bullet pattern (patched, 14 sites)

`jakiganicsystems/danmakudeath/b/d` is a richer pattern class: four difficulty
branches in `d:()V`, 24 `p.a(FFIFFI)Z` spawns (f×1, g×1, h×10, i×9, j×3), a ring
emitter and an inner-class spawn path. Floats were classified by **spawn-arg
role**, not magnitude: `p.a(FFIFFI)Z` is `(x, y, int, speed, angle, int)` with
`speed` proven to be the `cos/sin` multiplier.

- **Speeds (halve).** `.u`/`.A`/`.C` are the bullet speeds written per difficulty
  in `d:()V` and loaded into arg3 in methods `f`/`h`/`i`. Three of those writes
  take their value from register `v3`, set once at the top of `d()` to `4.0`
  (`#4080`) and read *only* at the three `iput v3` speed stores — so halving `v3`
  at source covers the `.C`/`.A`/`.u` branch values at once. `g:()V` and `j:()V`
  also spawn with an inline `4.0` speed literal.
- **Geometry (leave).** `.z`/`.B` angular spreads, `.D` a 0..1 speed-spread
  ratio, `.E` a `rem-float` modulo period, `.c`/`.d` absolute emitter origin,
  `.L`/`.M` spawn offsets, and `g`'s `3.0`/`7.0` `aw.a()` angle-jitter
  amplitudes (added to the angle register, not the speed).

`b/d.d:()V` — 10 sites (9 speed constants across the four branches + the shared
`v3`):

| offset | op | before | after | field |
|---|---|---|---|---|
| `0x04024E` | `const` | 3.1 | 1.55 | `.u` (speed, branch 1) |
| `0x0402EC` | `const` | 3.3 | 1.65 | `.u` (speed, branch 2) |
| `0x040374` | `const/high16` | 3.5 | 1.75 | `.u` (speed, branch 3) |
| `0x040284` | `const` | 3.6 | 1.8 | `.A` (speed, branch 1) |
| `0x04031C` | `const` | 3.8 | 1.9 | `.A` (speed, branch 2) |
| `0x040410` | `const/high16` | 4.5 | 2.25 | `.A` (speed, branch 4) |
| `0x040326` | `const/high16` | 4.5 | 2.25 | `.C` (speed, branch 2) |
| `0x0403A4` | `const/high16` | 5.0 | 2.5 | `.C` (speed, branch 3) |
| `0x040418` | `const/high16` | 6.0 | 3.0 | `.C` (speed, branch 4) |
| `0x0401F8` | `const/high16` | 4.0 | 2.0 | `v3` (shared speed reg, branches 1/3/4) |

`b/d.g`/`b/d.j` — 4 inline speed literals:

| offset | op | before | after | field |
|---|---|---|---|---|
| `0x04067C` | `const/high16` | 4.0 | 2.0 | `g` spawn speed |
| `0x040B1C` | `const/high16` | 4.0 | 2.0 | `j` spawn speed |
| `0x040B5A` | `const/high16` | 4.0 | 2.0 | `j` spawn speed |
| `0x040B9C` | `const/high16` | 4.0 | 2.0 | `j` spawn speed |

**Deferred item resolved (follow-up commit):** the ring emitter `p.a(FFIFIFFI)V`
speed `2.8`→`1.4` (`0x040AB4`, arg5), the `p.e(FFIIFFI)V` speed `2.6`→`1.3`
(`0x040BDE`, arg4), the `.q` frame countdown `1.0`→`0.5` (`0x03FF30`), and the
`d$a` 40-frame angular sweep (`.b += .h`, `.h=(360−.b)/40`, capped at `.j`=40)
— rescaled by doubling both the tick cap `40`→`80` (`0x03F9A0`) and the per-tick
step divisor `40.0`→`80.0` (`0x03FB2A`), so the sweep spans 80 ticks = the same
real time. Previously this subsection read "Deferred".

**Still deferred in `b/d`:** the `.E` `rem-float` modulo gate
(`0x040886`, period 40–68). It fires the 9-fan when `(float).e % .E == 0`, but
`.e:J` is **only ever reset to 0** in the dex (method `t`) — its per-frame
advance is external (native/JNI or superclass), so it can't be confirmed as a
per-frame vs per-ms counter without inspecting that code. Left unchanged to
avoid the `b/ab`-style false premise.

Verification: `dexpatch.py` exit 0, all 14 sites assert + patch, `dexdump -d`
rc=0 / 725 classes, every site decodes to the halved value, output size unchanged
(1,013,332 B). Bytes differing from the original now **360** = 341 + **19**
(this task; 5 sites borrow into the exponent half-word = 2 bytes each, 9 do not =
1 byte each). Patched-disassembly check confirms `.u`→1.55/1.65/1.75,
`.A`→1.8/1.9/2.25, `.C`→2.25/2.5/3.0, `v3`+inline→2.0, while the untouched
`.z`=2.5 angular spread and the method-`i` `5.0`/`4.0` fan constants remain.

### Classes `b/h`, `b/j`, `b/n`, `b/q`, `b/y` — bullet patterns (patched, 53 sites)

Same per-tick-rate treatment. Speeds = fields consumed as the speed arg of the
`p.a`/`p.b`/`p.c`/`p.d` spawners (`(FFIFFI)`→arg3, `(FFIIFFI)`→arg4,
`(FFIFIFFI)`→arg5), plus inline speed literals. Angular **rates** (a field/step
added or subtracted per tick and later clamped as an angle) are also halved;
absolute angles, spread bounds, ratios and positions stay.

| class | sites | what is halved |
|---|---|---|
| `b/h` | 9 | per-difficulty speeds `.x` (1.7 shared `v2`, 3.5), `.y` (3.8/4.3/7.0), `.A` (4.0/4.5/6.5, shared `v3`=5.0 for `.y`+`.A` br3) |
| `b/j` | 17 | speeds `.B` (3.0 shared `v4`/3.2/3.5/4.0), `.E` (3.7/4.3 shared `v6`/3.0), `.G` (2.4/2.7/3.1 shared `v5`) + inline `f()` ramp 3.0/2.76/2.52/2.28/2.04/1.8/1.56/1.32 |
| `b/n` | 10 | speed `.x` (3.4/3.5 shared `v3`/4.0/4.7/5.2) + angular rate `.z` (1.0/1.4/2.1/2.8, 3.5 shared `v3`) + inline `p.d` speed 3.0 |
| `b/q` | 6 | speed `.w` (3.5 `<init>`/3.8 `d`) + angular rate `.r`=0.4 + inline `p.a` speeds 9.0/4.0/5.4 |
| `b/y` | 11 | speeds `.E` (4.0/4.2/4.5/5.3), `.H` (3.4/3.6/3.85/4.3) + angular rates `.D`=0.1 step, `.w`+=0.6, `.L`+=13.5 |

`b/a` (base class) has **no** bullet spawners — its floats (4.0/10.0/9.0/6.0,
0.4) feed HUD/effect draw calls, so nothing is halved.

Verification: `dexpatch.py` exit 0, all 53 sites assert + patch, `dexdump -d`
rc=0 / 725 classes, size 1,013,332 B, differing bytes **440** = 360 + 80
(this batch; 28 sites borrow = 2 bytes, 25 do not = 1 byte).

### Class `o` — bullet integrator (patched, 22 sites)

`o.p` is alpha (faded `p -= 0.035` per tick in `e/f/g/a`), `o.q` is the fade
timer (`q -= 6` per tick, reset to 255 in `b()`), `o.k` is a scale decaying
`k *= 0.98` per tick in `a()`. All are per-tick, so all are rescaled:

- **4× alpha decay** `0.035` → `0.0175` (halve) — `e`/`f`/`g`/`a`.
- **17× fade timer** `add-int/lit8 …, #-6` → `#-3` (halve) — `e`,`f`,`g` and
  14 sites in `a()`.
- **1× exponential damping** `k *= 0.98` → `k *= 0.98994946` (= √0.98) — the
  decay is multiplicative, so 120 Hz needs the square root, **not** a halving
  (a halving would over-damp; the half-life is what must be preserved).
- Left alone: `o.b()V`'s `1.5`/`0.2`/`1.1`/`1.2` (one-time hit-scale / alpha
  presets) and `g`'s `0.375 × index` (per-bullet ring geometry), not per-tick
  rates.

Verification: 22 sites assert + patch; size 1,013,332 B; differing bytes **468**
= 440 + 28 (4 alpha = 2 B each since `0x3D0F`→`0x3C8F` borrows, 17 timer = 1 B
each, 1 damping = 3 B because the top exponent byte `0x3f` is unchanged);
`dexdump -d` rc=0 / 725 classes; patched dump shows `0.0175`×4 and
`const v1, #float 0.989949 // #3f7d6d54`.

### Classes `b/z`, `b/m$c`, `b/s$a` — bullet patterns (patched, 28 sites)

The three remaining classes. `b/z` and `b/s$a` fire through `p.b(FFIFFFII)Z` →
`o.a(FFIFFFII)V`, which stores **`o.i` = speed (arg3)** and **`o.n` = angle
(arg4)**; `o.a()` later does `vx = cos(.n)·.i`. So arg3 is a scalar speed, but
each call site computes it inline from a per-difficulty factor.

| class | sites | what is halved |
|---|---|---|
| `b/z` | 12 | speeds `.I`/`.J`/`.M` (written per difficulty; `.J`→`3.5·.J` base for 8 spawns, `.I`→`.I·(1.9+0.6i)`, `.M` is `v11` in `b/z.a(FFFF)V`), `.P` aim-sweep rate (`<init>` 1.1 + `d` 1.8), ring `p.a` speed 7.0, and the `g()` burst ramp base `(√328000+50)` → halved |
| `b/m$c` (via `b/m`) | 8 | `b/m$c` reads speeds through `b/m.c()`/`b/m.f()` getters = `b/m.C`/`b/m.F` (read *only* by those getters); halved per difficulty (`.C` 2.1/2.7/3.3/3.5, `.F` 3.0/3.6/4.2/4.4) |
| `b/s$a` | 9 | per-difficulty speed scale `v11` (0.5/0.75/1.0/1.2, ×jitter base), inline `p.b` speeds 0.7/2.0/4.0, and per-tick `.f += 0.03` (alpha) / `.j += 5.0` rates |

`b/z.g()` **burst ramp.** The `p.a(FFDFIIDFF)Z` spawn (`0x057CD4`) computes its
per-bullet speed as `i · (√328000 + 50) / (.W · .U)` (a linear fan, `i` =
0…`.U`−1). The base `(√328000+50)` is halved exactly by dropping the sqrt
argument `328000→82000` (one `const`, `0x057C28`, `÷4`) and the `+50→+25` offset
(`0x057C36`): `√82000+25 == (√328000+50)/2`, so every bullet in the fan keeps
its real-time speed at 120 Hz. Both constants are single-use.

Verification: `dexpatch.py` exit 0, all 29 halving sites + the sqrt const edit
assert + patch, `dexdump -d` rc=0 / 725 classes, size 1,013,332 B, differing
bytes **512** = 468 + 44.

### b/d follow-up: ring / p.e / .q / d$a sweep (patched, 5 sites)

Resolves the items deferred in the `b/d` section above: ring `p.a` speed
`2.8`→`1.4`, `p.e` speed `2.6`→`1.3`, `.q` countdown `1.0`→`0.5`, and the
`d$a` 40-frame sweep doubled (`40`→`80` cap, `40.0`→`80.0` step). Verified: exit
0, size 1,013,332 B, differing bytes **519** = 512 + 7, `dexdump -d` rc=0 / 725
classes.

### Periodic cadence gates: `rem` moduli (patched, 81 sites)

Every `rem-int` immediate-modulus gate whose dividend is a confirmed per-tick
counter (incremented `+1` inside a per-frame update method `a`/`f`/`g`/`h`/
`update`) was traced across the whole dex with correct full relative-path class
resolution. There are **92** such gates; doubling the modulus halves the firing
frequency, compensating 2× ticks → identical real-time cadence.

**Applied (81)** — all *equality* gates (`%N == 0` via `if-nez`, or `%N == K`
via `const K; if-ne…`, incl. the `%150 == 2·idx+1` phase) whose doubled modulus
still fits the instruction's literal width. Spans the pattern classes (`b/ac`,
`b/c`, `b/f`, `b/h`, `b/k`, `b/m$c`, `b/n`, `b/p`, `b/t`, `b/u`, `b/y`, `b/z`,
`firstaniv/a`, `j/a/b`), the avatar sprite-anim counters (`avatar/*.draw`), and
the `m.c`/`o.c` effect gates. Opcode `lit8` (`0xdc`, byte@+3) and the single
`lit16` (`0xd4`, half-word@+2 — `b/z %150→%300`) are both handled.

**Left unchanged (11), each documented:**

| gate(s) | reason |
|---|---|
| `b/af %500<220`, `b/w %700<350`, `firstaniv/a %120<60` | **phase window** `%N<K`: naive modulus-doubling changes the duty cycle; correct fix is `%2N<2K` **plus** the inner `rem-int/2addr` field period (`.R`/`.C`) doubled — cross-gate, left for a paired pass |
| `b/i$a %80` (vs `b/i.d()`), `b/q %7` (vs `.C`), `b/q$a %7`, `b/z %150` (`==2·idx+1`) | **dynamic threshold** — comparison operand is computed/field, so modulus-doubling alone isn't proven safe |
| `b/f %90`, `b/h %80`×2, `b/o %80`, `firstaniv/a %120` | **lit8 overflow** — `2N > 127` cannot stay in `rem-int/lit8` without a size-changing `lit16` rewrite |

**Explicitly untouched** (not per-tick counters — absolute/ms math): `ad.b`
`%3600`/`%60`/`%10`, `ad.k` `%1000` (HUD clock), `ae.a` digit math.

Verification: exit 0, size 1,013,332 B, differing bytes **601** (523 + 78 for
the 77 new gates), sha1 + adler32 valid, `dexdump -d` rc=0 / 725 classes.

> **Correction:** an earlier draft of this section reported only **4** rem gates
> as the complete set. That scan used `split('/')[-1]` for class lookup, which
> mis-resolves classes whose leaf name collides (top-level `m` vs `b/m`, nested
> `b/*$*`). Re-running with full relative-path resolution found all 92.

### Window / dynamic / overflow gates — deep-dive (why the last 11 stay)

I traced each of the 11 to its per-difficulty initialisers to see if the window
*and* its inner field period could be doubled together. They cannot be, under
size-preservation — three independent structural blockers:

1. **Narrow-literal overflow.** Parameters are stored with `const/4` (opcode
   `0x12`, range −8…7) or `rem-int/lit8` (`0xdc`, range −128…127); doubling
   them (7→14, 80→160, 90→180, 120→240) overflows the encoding and needs a
   width-changing rewrite to `const/16`/`rem-int/lit16`, which shifts every
   following offset.
2. **A shared register couples two parameters.** In `b/af.d`, `v2 = 8`
   (`0x03BBE0`, `const/16`) feeds `.Q` in branch 2 **and** `.R` in branches
   3–4. `.Q` is an *angular divisor* (`v5 += 360.0/.Q` per tick; `v8=360.0` at
   `0x03B974`) and `.R` the *spawn period* (`.T % .R == 0`). Both must double,
   but they share `v2`, so doubling it corrupts whichever field it wasn't meant
   for.
3. **Per-branch partial edits are inconsistent.** Each difficulty branch sets
   its own value; because one branch hits a narrow literal, you can't double the
   others without leaving it 2× fast — non-uniform, worse than leaving intact.

`b/af` must-double-together table (representative):

| field | b1 | b2 | b3 | b4 | role |
|---|---|---|---|---|---|
| `.Q` (angular divisor) | `const/4 7` | `v2=8` | 12 | 14 | `angle += 360.0/.Q` per tick |
| `.R` (spawn period) | 11 | 10 | `v2=8` | `v2=8` | spawn when `.T % .R == 0` |
| window | `%500 < 220` (all branches) | | | | active-phase gate |

Identical pattern blocks `b/w` (`.C % .A/.B/.F`; `.B` branch is `const/4 7`) and
`firstaniv/a` (`rem-int/lit8 %120`, ×2). **Doing these requires dropping
size-preservation** — widen the literals and re-lay-out dex offsets (a separate,
larger effort). Left unchanged: these 3 boss patterns' phase/rotation runs ~2×
fast at 120 Hz.

The four *dynamic-threshold* gates fail the same way, each for its own reason:
`b/i$a %80` is `rem-int/lit8` (→160 overflow); `b/q %7 ≥ .C` and `b/q$a %7 <
a()` threshold against per-difficulty register **fields** (the class-table
coupling above — `.C` is written `v5/v3/v2` in `b/q.d`); and `b/z %150 ==
2·idx+1` is only clean if the element count `.G < 75` — otherwise `%300` would
**activate** elements with `150 ≤ 2·idx+1 < 300` that are dead at 60 Hz (`.D`
resets at `const/16 300`), a behaviour change, so it is left.

### Smali stage — size-changing edits (lit8 -> lit16)

Dropping size-preservation unlocks the gates blocked *only* by literal width.
`scripts/smali_stage.py` runs after `dexpatch.py`: it baksmali-disassembles the
byte-patched dex, applies a small text-edit table addressed by
(class, method, instruction-index) with a content assertion, and reassembles with
`smali` so the assembler recomputes every offset (the dex may change size).

Landed this way — the 4 lit8-overflow **equality** cadence gates (2N > 127):

| class.method | gate | before | after |
|---|---|---|---|
| `b/f.h` | `.t % 90 == 0` | `rem-int/lit8 #90` | `rem-int/lit16 #180` |
| `b/h.f` | `.C % 80 == 10` | `#80` | `#160` |
| `b/h.f` | `.C % 80 == 50` | `#80` | `#160` |
| `b/o.f` | `.s % 80 == 0` | `#80` | `#160` |

Verified: `dexdump -d` rc=0 / 725 classes; re-disassembling the reassembled dex
differs from the byte-patched dex in **only these 4 instruction lines** (all else
byte-identical in smali form). Toolchain: `scripts/fetch_smali_tools.py` vendors
smali 3.0.9 (assembler, Google Maven) + jcommander 1.72 + antlr 3.5.2 + guava
32.1.3-jre (Maven Central) + baksmali 3.0.9 (copied from Android Studio — the
only non-Maven piece) into `build/tools/` (gitignored). `build.py --hz 120` now
runs `dexpatch.py` then `smali_stage.py`.

##### b/af — window + angular divisor `.Q` + spawn period `.R`

`.Q` (`angle += 360.0/.Q` per tick; `v8 = 360.0`) and `.R` (`.T % .R == 0`)
both double, and register `v2 = 8` feeds `.Q` in branch 2 and `.R` in branches
3–4 — so doubling `v2` doubles all three correctly, no register split needed.

| site | before -> after |
|---|---|
| window `.T % 500 < 220` | `% 1000 < 440` |
| `v2` (b2.Q, b3.R, b4.R) | 8 -> 16 |
| b1.Q | 7 -> 14 (`const/4` -> `const/16`) |
| b1.R / b2.R | 11 -> 22 / 10 -> 20 |
| b3.Q / b4.Q | 12 -> 24 / 14 -> 28 |

The one `const/4`->`const/16` widening shifts later code by a unit; the assembler
renumbers switch labels/data (benign) and inserts one alignment `nop`. Verified:
`dexdump` rc=0 / 725 classes; semantic diff vs the byte-patched dex is exactly
these value edits plus that label renumbering.

##### b/w — done (per-tick confirmed; scratch-register surgery)

`b/a.a()` is a state machine: it dispatches `invoke-virtual …/b/a;.e/.f/.g/…` —
one state method per frame — so `b/w`'s `.C` (incremented in `f`/`g`) advances
once per tick. Confirmed, so the periods are safely rescalable. `.C` drives the
window `% 700 < 350` and the `.C % .A`/`% .B`/`% .F` gates; all double together:

| field | b1 | b2 | b3 | b4 | gate |
|---|---|---|---|---|---|
| window | `%700<350` -> `%1400<700` (all) | | | | active phase |
| `.A` | 140->280 | <- | <- | 100->200 | `.C % .A == 40` (40 unchanged) |
| `.B` | 12->24 | 10->20 | 7->14 | 4->8 | `.C % .B == 0` |
| `.F` | 4->8 | 3->6 | 2->4 | 2->4 | `.C % .F == 0` |

Shared regs `v2=3`/`v4=4` also feed the non-doubling `.G`, so the two `.F` stores
and one `.B` store that use a shared reg are redirected through scratch `v0`
(free at each point, verified). One `const/4`->`const/16` widening (`.B` b3) adds
a `nop` for switch-table alignment. Verified: dexdump rc=0 / 725 classes; only
b/af,b/f,b/h,b/o,b/w change; b/w diffs are the value edits + register-redirects +
benign label/alignment artifacts.

##### b/z — done (per-element phase `%150` -> `%300`)

`.D` is incremented in `f`/`g` (state methods -> per-tick). The last b/z gate,
`% 150 == 2·idx+1`, doubles to `% 300` (lit16). Loop bound `.G` is 12/15/20/26, so
`2·idx+1 <= 51 < 150`: every element already fires at `%150`, so `%300` activates
nothing previously dead — the earlier dead-element concern did not apply.
Verified: dexdump rc=0 / 725 classes; only the b/z `rem` changed.

##### b/q, b/q$a, b/i$a — done (nested child gates on parent fields)

`.A` (b/q), `X=b/i$b.b` (b/i$a) counters advance in the parent's per-frame `a()`
(b/a subclass), and each gate doubles a `rem` modulus plus its parent-field
threshold:

| gate | modulus | threshold (parent field, via getter) |
|---|---|---|
| `b/q.g` `(.A % 7) >= .C` | `%7 -> %14` | `.C` 4/3/2/2 -> 8/6/4/4 (scratch v0 in b/q.d) |
| `b/q$a.a` `(.j % 7) < b/q.a()` | `%7 -> %14` | b/q `.E` 3->6, 2->4 (getter returns .E) |
| `b/i$a.a` `(X%80) < b/i.d()` | `%80 -> %160` (lit16) | b/i `.B` 12/20/25/40/40 -> 24/40/50/80/80 |

`X%6==0` (b/i$a) was already doubled to `%12` in the 81-gate pass. Shared regs
(`v5/v3/v2` in b/q.d) that also feed non-per-tick `.u`/`.E` were redirected
through scratch `v0`. Because b/i overloads `d()` (getter vs setter),
`smali_stage` now addresses methods by full signature when the spec contains
`(`. Verified each: dexdump rc=0 / 725 classes, diffs are only the intended
value/scratch edits.

##### firstaniv — structurally blocklisted (dual clock)

`firstaniv/a` (b/a subclass, `.z` per-tick) is a *counter-meets-target pulse*:
the complementary windows `%120<60` and `(z+60)%120<60` only evaluate on ticks
where `.z == .C`, and `.C` advances by `(int)easing(.z, 11.75)` per catch, where
`easing = firstaniv/a.b(FF)F = r.a(x,y,0,100,(int)H)` — an unlerp→lerp
`lerp(x,y, clamp(H/100,0,1))` driven by a **per-frame global clock**
`firstaniv/c.H` (`+= 0.16`/frame, capped 100). So `.C` advances `22.75 -> 11.75`
as `H:0->100`, `.C` starts at 1. Exact real-time preservation needs `.z` to tick
at *half* rate (a structural change, not a value edit); the increment (`.C`) and
the window phases are coupled to two different clocks. Left as-is; runs ~2× fast.

### Field-modulus gates (`rem-int/2addr`, `counter % field`) — deeper dive

The previously-"pending" field-modulus bucket is **~35 gates across 10 b/a
subclasses**. Each class has several gates on one per-tick counter, so all of a
class's divisor fields must double together, and each divisor needs a
multi-role check.

Landed (c-per-difficulty divisors doubled; all equality or simple-phase gates on
per-tick counters; dexdump rc=0/725 each):

- **b/ae** — `.D%.H`==0, `.D%.Q`==Q-40, `.D%.Q`==Q-1. `.H` 70/120/70/47/37 and
  `.Q` 60/100/95/85/74 doubled; fixed `-40` phase → `-80` (Q-1 auto-scales).
- **b/c** — `.I%.H`==0, `.I%.Q`==0. `.H` 15/17/12/6/5, `.Q` 25/33/25/22/20.
- **b/m** — `.w%.x`==0, `.w%.y`==0. `.x` 6/8/7/6/5, `.y` 14/19/17/14/9.
- **b/g** — `.q%.w`==0, `.q%.y`==10/==20. `.w` 12/23/18/14/11, `.y`
  60/70/65/60/55; phase consts 10/20 → 20/40.

Deferred (each needs per-site work that static doubling can't do safely):

- **b/v** — `.z` clean but `.T`/`.ac` stored from shared `v6` reused across
  `<init>/d/f/g` feeding possibly non-period fields; doubling only `.z` would
  misalign the three `.I%` gates → left whole.
- **b/e** — `.p` partly `iput`-shared with `.u` (needs scratch).
- **b/j** — one gate does `div-int 2` on `.D`; `.y/.F/.D/.I` multi-divisor.
- **b/n** — `.u` has a non-const (if-lt) store.
- **b/p** — `.I` has an `iput-wide .H` (shared float) store.
- **b/u** — second gate divisor is computed `(int)(10.0/.O)` (would double the
  `10.0` const, but `.O` multi-role unverified).

All confirmed equality or simple-phase gates on per-tick counters; tractable
class-by-class but a substantial batch (not bulk-appliable safely).

### Still pending

- **7 `rem` gates remain** — 3 phase windows, 4 dynamic-threshold. (The 4
  lit8-overflow equality gates — `b/f %90`, `b/h %80`x2, `b/o %80` — are now
  **done** via the smali stage above.)
- **Field-modulus cadence** (`rem-int/2addr`, `<counter> % <field> == 0` in
  `b/af`, `b/w`, `b/z`, …): the period is a per-difficulty FIELD set in each
  class initialiser; doubling requires editing those field inits too — pairs
  with the window gates above.
- `b/d` `.E` modulo gate (`0x040886`): `.e:J` advances outside the dex, so the
  9-fan's firing period can't be rescaled without confirming that counter's
  semantics (per-frame vs per-ms).
- The ~270 int read-modify-write counters (type/scale buckets like `o.f`, age
  counters compared to per-difficulty fields, state-machine steps): not
  rescalable at the RMW site; the rescalable subset was the periodic `rem`
  gates handled above.

---

## Full audit of the 6 never-rescaled pattern classes

These 6 (`b/n, b/j, b/e, b/p, b/u, b/v`) were registered pattern classes that had
**only** had a handful of literal `%` gates byte-patched — their per-frame *int
timeline*, *divisor fields*, and (for 4 of them) *movement floats* were never
rescaled. Audit results:

### DONE + verified (dexdump rc=0/725, diff = intended lines only)

- **b/n** — `.t` state-machine durations `300/90/60/100/120/20/>=88` doubled;
  `.u` divisors `45/35/30/27->2x`, `.v` `180/170/145/130/120->2x`, phases
  `43/86->86/172`. `.u` br0 shared `v5`(=50, also `.B` br3=count) -> scratch
  `v0=100`. Left `GameBase.p<29` (difficulty), sprite sizes, `.B` counts; floats
  trusted from batch 2.
- **b/j** — `.y` `4/3/2/2->8/6/4/4` (one `v3=3->6` covers `.y` br1 + `.F` br2/3),
  `.F` `7/5->14/10`, `.D` `100/80/55/25->200/160/110/50` (`.D` br3 scratch: `v2`
  shared with `.A`), `.I` `12/10/8/4->24/20/16/8`; `.w` thresholds
  `10/40/460/110->20/80/920/220`; the `div-int 2` phase auto-scales. **batch 2
  had missed the mirror-rate floats**: `.H` (x-sweep) `7/6/5.5/5.5->
  3.5/3/2.75/2.75` and the `.z` aim accumulator `4.0+rand*1.0->2.0+rand*0.5`.

### Remaining 4 — audited but NOT blindly rescaled (entangled rate systems)

Correctly rescaling these requires separating, per field, **speed vs per-frame
geometric decay vs derived rate**, which cannot be verified without runtime and
where a wrong guess silently corrupts aim/geometry:

- **b/v** — a *two-state* machine (`.E`, `.ag` enums), 100+ fields. Int cadence
  is clear (`% .z`, `% .T`, `% .ac`, `.I` durations `30/35/50`, `.M`/`.ae`/`.af`
  counts — all doubleable). But bullet speed `.x<-.w` (`3.0/3.5/3.7`) is multiplied
  *every frame* by geometric decay `.x*=.y`(`1.12`), `.R*=.S`(`1.1`), and `.N`
  has `.N+=.O` with `.O=30.0/.J*1.3/(.M-1)` — halving the initial speed without
  sqrt-ing the decays and halving the derived `.O` leaves it wrong.
- **b/u** — 39 float-op sites; `.z=37` divisor + a **computed** divisor
  `(int)(10.0/.O)` + `.u` counter. Same speed/geometry entanglement.
- **b/p** — rate fields `.v/.O/0.07/.D` decrements + `sin/cos` angle integration +
  spawn speed `.E*.F`; needs per-rate (not per-type) treatment.
- **b/e** — `.o % .q` timeline with ~20 event thresholds + a `.m` countdown,
  interleaved with sprite `const/16` coords (`480/465/450`, sizes) that must
  **not** move.

Doing these 4 blind (no runtime) risks subtly freezing/over-rotating aim or
scaling a sprite position, undetectable statically. They need a per-rate deep
dive (identify each accumulator's per-frame delta and halve it, sqrt multiplicative
decays, double time thresholds) — the same care as `b/j`'s `.H`/`.z` but across
far more fields, ideally cross-checked on the emulator/logic.

APK rebuilt with b/n + b/j (see `build/danmaku_death-arm64-120hz.apk`).


## Revisit later — "easy fix" applied (ad.k 60fps clock)

Applied a blanket fix: `ad.k` (the global +1/frame animation clock in `ad.b()V`) is
now ticked at **60/s** at 120Hz via a parity toggle (new static field `ad.par`),
which fixed, in one shot: the HUD timer, the background quads (`ad.m=ad.k`,
`ad.l=be.a(n,ad.k)`), the stage-start entry animation, and the `j` effects. The
old `ad.b(III)` `p3/2` timer hack was removed (with ad.k at 60-rate it would have
halved the timer).

**Still owed (come back to this):**
- Full audit of the OTHER per-frame movers that are NOT `ad.k`-driven and may still
  be 2x at 120Hz: `o` moving objects (background bullets/effects, velocity `.i/.j`
  per-type branches in `o.a()`), `x` particle velocities (`.f/.g`), and any other
  per-frame `+=` animations. The `o` velocity is set across ~20 spawn constructors
  (65 store sites), so it was deliberately not bulk-halved yet.
- Observed still differing in the A/B video at t=10s: the radial blue light-ray /
  orb-ring **rotation phase** (right extends higher) — likely another un-halved
  per-frame animation or a genuine rescale gap; needs identifying and halving.

## Boss HP drains ~1.2× fast at 120 Hz — caused by the still-2× moon, verify later

Measured against the HUD timer (depletion ∝ timer, per the intended design):
- 60 Hz baseline: green boss-HP bar depletes ~**3.6 %/s**
- 120 Hz (b/a untouched): ~**4.4 %/s** — i.e. ~**+20 %** damage/kill-rate

**Root cause is the moon, not a separate value.** DPS in this game is
**distance-dependent** — closer boss = more damage (fire-rate or per-shot, same
effect). The 120 Hz moon circular/entry movement is still ~2× (unfixed — see the
`ad.k` note above and the A/B video), so the boss spends more time in the
close/high-DPS zone, inflating average DPS by ~20 %. Once the moon movement is
fixed to 60-rate, this should resolve on its own.

**Decision (user, 2026-12-09):** +20 % is acceptable *for now* — do NOT chase it
independently; re-verify after the moon movement is fixed and the build is mostly
correct.

### Related: `b/a` needs NO rescale (do not edit)
`b/a.b(I)` is the stage-script sequencer (base of `b/aa` stage bg + `firstaniv`
intro); it receives a proper per-frame delta `p1`, so its rate is already ≈correct
at 120 Hz. Earlier attempts were both wrong:
- `shr-int/lit8 p1, p1, 0x1` → `p1=1` became `0` → script froze → **boss immortal**.
- parity halving → script ran at half rate → boss HP drained half as fast =
  **"health doubled"**.
Leave `b/a` untouched.
