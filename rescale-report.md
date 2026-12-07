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

## Task 6 — frame-counted durations (pending)

Double the known frame-counted durations (doubling an integer is exact):
screen fade `ab.d = 20 → 40`, `ab.e = 10 → 20`, `ab.f = 20 → 40`; damage flash
`ad.a * 170 / 40` → `ad.a * 170 / 80`. To be filled in.

## Task 7 — per-frame rates & durations audit (pending)

Audit the gameplay classes for remaining per-frame rates (bullet speeds, enemy
movement, spawn rates, animation speeds) and any other frame-counted durations.
To be filled in.