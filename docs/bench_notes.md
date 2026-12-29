# Bench and car notes

## Stock camera on the bench

Transmits exactly 15 ids: `0x186`, `0x187` every 20 ms; `0x3CA`, `0x3D4` 30 ms; `0x3D3`, `0x3D7`, `0x3F2` 50 ms; `0x3D0` 100 ms; `0x18A` 200 ms; `0x3C1`, `0x3C2`, `0x3CD`, `0x3D8`, `0x3D9`, `0x3E5` 1000 ms.
Diagnosis on `0x706` / `0x70E`, 500 kbit/s. With no vehicle traffic only `U0140-00` is active.

## Traps

- **No acknowledge = storm.** If the only other node is in listen-only mode while the camera transmits, it repeats one frame about 7000 times per second. Put it to sleep first (ignition off on `0x0C8`).
- `19 02 FF` shows every DTC as `50` (not tested). Use `19 0A` for the full list, and do not read "no DTC" as "passed".
- The stock receive layer keeps only the last frame: two frames with the same id within 3 ms count as one. Two senders of one id falsify any frame count.
- One foreign `0x250`, `0x1A8` or `0x040` makes the shim go silent on ACC until the next ignition cycle. Unplug or silence the old radar.
- Lane centering cannot be reached on a desk, because the camera sees no lane.
- Long simulated driving with a static picture sets `C1001-97` (camera) and `C1A67-97` (radar).
- `C1001-97`, `B1433-54` and some configuration DTCs stay active on the bench. That is not proof of anything in the car.
- Reboot check: `0x296` page 2 b7 is the uptime in seconds.
- The first debug page after wake-up still shows the previous drive.
- With ignition on and `0x160` missing for more than 1 s, `0x298` and `0x6CB` have a 70 to 90 ms gap every 600 ms. Known, harmless.

## Checksums of Mk3.5 frames used by the bench simulator

- `0x160` b5 = `0xF3` - b2 - b3 - 16 * counter, counter = b6[6:3]
- `0x1A0` b3 = `0xFE` - state - 2 * counter, counter = b4[6:4]

## Car, first drives with the Mk4 camera (shim up to V2U, before the fixes)

- Traffic signs reached the cluster.
- ACC engaged and dropped after 70 to 90 ms; normal cruise control stayed on.
- No lane path, no steering request. See [lane_vision.md](lane_vision.md) and [lca_and_acc_gates.md](lca_and_acc_gates.md).
- The highest speed was 55.6 km/h, so nothing is known about higher speeds.

## Version history of the shim

| Version | Part suffix | Main change |
|---|---|---|
| V2B, V2C, V2D | | first unified shim, lane centering law |
| V2E to V2G | `AC` to `AE` | lane centering limits, timing |
| V2H, V2I | `AF`, `AG` | LKA button protocol |
| V2J to V2U | `AH` to `AS` | ACC translation, DTC causes |
| V2V | `AT` | with a calibration that allows lane centering without ACC |
| V2W | `AU` | adaptive/normal edge |
| V2X | `AV` | `0x298` from the camera's own data |
| V2Y | `AW` | `0x417` steering module state |
| V2Z | `AX` | raw lane data and camera state on `0x6CB` |
| V3A | `AY` | start from the nominal angle |
| V3B | `AZ` | lane display per side, LCA switch, factory start-up sequence, hands-on request |

The last version that ran in the car is V2U. V2W and later have been tested in the emulator only.
