# Best for now — 120 Hz build configuration (snapshot 2026-12-09)

Known-good configuration. Return here if later experiments regress. Companion to
`rescale-report.md` (per-value detail) — this is the high-level "what's in the
build right now".

## Build commands
- **Pure 120 Hz (shipping candidate):**
  `python build.py --hz 120 --abi x86_64 --stats`
- Debug/testing variants (add any):
  - `--god`      invincible player (for measuring boss HP / surviving)
  - `--rng-fixed` frozen RNG (deterministic galaxies + bullets; for A/B)
  - `--fixed60`  deterministic 60 Hz baseline (driver at v.e=60, no rescale)
- 60 Hz reference: `python build.py --hz 60 --abi x86_64 --stats --god --rng-fixed --fixed60`
- Bisect helpers: `--no-smali-rescale`, `--skip-smali-classes a,b/c,...`

## Patch pipeline
1. `scripts/dexpatch.py` — fixed-timestep driver at `v.e=120` + float-halving
   (`0x0080` on the high half-word) + `rem`/`div` divisor doubling + frame-duration
   doubling (byte patches).
2. `scripts/smali_stage.py` — 176 size-changing literal edits + the parity gates
   below (smali reassembly, then re-sign).

## Rescale strategy (as applied)
- Per-tick rates/deltas halved; divisors doubled; frame durations doubled;
  oscillators √-scaled; angles, colours and absolute coords left untouched.
- **Parity gates** (execute every other tick ⇒ 60-rate at 120 Hz), each via a new
  static toggle field:
  - `ad.k` / `ad.par` — global animation clock: HUD timer, background quads,
    stage-entry animation, `j` effects.
  - `bb.e` / `bb.bep` — enemy emitter: drift, phase, 0.98 damping, spawn cadence.
- **`b/a.b(I)` — NOT edited.** It is the stage-script sequencer (base of `b/aa`
  stage + `firstaniv` intro) and already receives a proper per-frame delta, so its
  rate is ≈correct at 120 Hz. Editing it broke things: `p1>>1` froze the script
  (boss immortal); parity halved it (boss HP "doubled"). Leave untouched.

## Known-good behaviour
- Boss takes damage and dies normally (immortality bug resolved).
- Boss HP drains ~+20 % fast vs 60 Hz — attributed to the still-2× moon movement
  inflating distance-based DPS (closer boss = more damage). Accepted for now.

## Still open (fix next)
1. **120 Hz moon circular/entry movement still ~2×** — the current prime target;
   fixing it should also correct the +20 % DPS.
2. **Galaxy scroll speed** — being measured with a frozen build; may still be 2×.
   The galaxy is a shared moving-sprite / particle field (not a single class), so
   there is no single-point lever; approach is to measure the speed, then find the
   per-tick driver.
