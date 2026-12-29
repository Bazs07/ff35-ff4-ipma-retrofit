# What blocks lane centering and ACC in a Mk3.5

Found with stock camera and radar code in emulators, bench measurements and three car drives. "Car" marks what was seen in the car.

## Lane centering

The host asks for steering on `0x3D3` only if all of this holds:

| Input | Needed | Note |
|---|---|---|
| `0x417` b2[4:2], steering module state | 1 available, 2 active or 3 ending | 0 or 4 blocks. A single 50 ms sample of 0 or 4 while active stops it, restart takes 4.15 s |
| radar | calibrated, no index or VIN mismatch | see below |
| ACC state | active | not with calibration byte `0x2BEA99` = 0, which makes lane centering independent of ACC |
| turn signals | off | |
| hands | on, `0x3CC` b7 = 0 | |
| lane | see [lane_vision.md](lane_vision.md) | |

- The shim up to V2X sent `0x417` = 0, so **the camera could never ask for lane centering**. Fixed from V2Y.
- With state 1 to 2 answered correctly: request after 0.15 s, active after 0.2 to 0.3 s, at 30 and at 50 km/h.
- The state machine (`0x132B12`, inputs `0x1338CC`) has no 40 to 65 km/h limit. The Mk3.5 steering module does: it reports available from about 40 km/h with its stock calibration.
- Mk3.5 steering module, measured: availability never drops during `0x0A5` mode 6. A change from 6, 2 or 4 to 7 drops it from 3 to 1 for about 1.2 s. **Open-loop log replay therefore shows false drop-outs;
  tests need a steering module model.**

In the full-image emulator the ADAS tasks do not run, so every lane centering value stays 0. Use `sim/test_v3b_lca.py`, which steps the stock state machine directly.

## Who owns ACC

The Mk3.5 engine module stays the ACC master: state `0x1A0`, set speed `0x200`, buttons `0x030`. The camera only supplies acceleration and brake requests, and the shim passes them on only while
the engine module is in state 5. The shim sends idle frames all the time, as the old radar did.

## ACC drops out after 70 to 90 ms (car)

1. The radar compares its own vehicle index (`DE00` byte 0) with the camera's (`DE00` byte 1, sent on private `0x008` b1). If both are non-zero and differ, it sets fault `0x20`, DTC `B1433-54`.
2. The radar status frame on `0x101` then has b1.0 = 1.
3. The camera masks the radar (`0xFEBEB82A` = 1) and cancels ACC. The same flag also blocks lane centering.

In our car the radar had `0D` and the camera `07`. With `07` in the radar both blocks clear in the emulator (24/24 cases with real radar code). Rows 7 and 13 of the radar's vehicle tables are identical.
**Not yet written in the car.** `B1433` is not proof of a missing alignment: check `A22A` (3 = normal) and `A22B` (1 = result valid) in the radar first.

| Radar status bit | Meaning |
|---|---|
| b0.0 | not calibrated |
| b1.0 | vehicle index mismatch |
| b0.6 | VIN mismatch, `U3002-62` (seen in the emulator; `re/` pages that say bit 4 are older) |

- Radar alignment while driving: DID `414E` = 3, needs at least 48.6 km/h, a straight road and fixed objects on both sides. It returns to 0 when finished. Writing it discards a good result.
- **While `414E` = 3 the radar already reports itself as calibrated.** ACC can then engage with an unaligned radar. Do not use ACC until `B1433` has gone.

## Stuck in normal cruise control

For 3 s after ignition the adaptive/normal flag comes from `DE01` byte 4 (`0x60` in our camera = normal). After that only an **edge** of `0x430` b4.3 changes it. A constant value leaves it on normal: no target, no following.
From V2W the shim sends the opposite level for 5 s after ignition, then follows `0x150` b2.6 (1 = adaptive, 0 = normal).

## Fault codes the shim can cause

Both latch until the next ignition cycle. Bench, reproduced 3/3 and 5/5.

| DTC | Condition | Time |
|---|---|---|
| `U0401-86` | `CcStat` on `0x165` is 4 or 5 while the camera itself requests nothing | 2.00 s |
| `U0418-86` | ABS reports ACC braking (`0x2D0` b6.7) while the camera does not ask for braking | about 1.6 s |
| `U0151-00` | `0x208` from the restraint module missing | heals about 9 s after it is back |

In 34 factory logs `0x2D0` b6.7 follows the brake request after 43 to 62 ms and is never set by the pedal.

## Lights and drowsiness frames

- `0x298` class and angle come only from the night light zones (`0x3D4`, `0x3C1`, `0x3C2`). An "empty" frame by day is normal.
- `0x298` b6[3:0]: 2 = oncoming, 6 = preceding, 9 = dark and empty, 8 = daylight or lit area. b7 is not a usable distance.
- `0x298` b5 is the driver alert state; the factory camera switches it on at 61 km/h and off at 55 to 56.
- `0x3D7` is an AEB candidate, not the ACC target. Confidence is capped at 2 in this configuration. We left that cap in place on purpose: it also limits AEB.
