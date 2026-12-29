# Camera angle, height, image faults and event memory

Host addresses (`N1BT-14F397-AA`) unless marked EyeQ. Static reading plus stock code in the emulator; not confirmed on a real camera unless stated.

## Height

- Without an override the host takes the vehicle row of the calibration (`VehicleType` 7: offset `0xA0` of the row).
- If both values in `DE04` are non-zero, the host uses their average plus a constant at `0x2A045C` instead. Stock constant: 631.
- `DE04` = `626C4C...` decodes to 787/787 mm, so stock gives 787 + 631 = **1418 mm**, even if the vehicle row says 1285.
- The value measured by the factory Mk3.5 camera in the same car is **1285 mm** (its DID `FD05`). `tools/build_cal.py` therefore changes 631 to 498.
- This is right only for a camera with `DE04` = 787/787.
- Too great a height scales lane width: a 3.50 m lane looks 3.86 m wide, a 3.75 m lane 4.14 m, beyond the planner's limit for the lane centre.

**Do not write `DE04`.** A changed value sets the alignment state to 0. Self-calibration does not bring it back to 3; only a calibration routine does
(`0x204F` while driving, up to 30 minutes, or `0x2062` with a target).

## Stored angle

NVM record 9:

| Offset | Content |
|---|---|
| +8 | alignment state: 0 never, 3 done, 4 failed |
| +0xC, +0xE | current pitch and yaw in pixels, 24.615 px per degree |
| +0x10 to +0x13 | target calibration: yaw, pitch, roll, count (1/16 deg) |
| +0x14 to +0x17 | driving calibration: yaw, pitch, 0, count |
| +0x19 bit 0 | calibrated |

- `22 FD09` returns +0x10 to +0x17. `22 4293` returns the current yaw, pitch and roll in 1/16 deg.
- State other than 3 gives `C1001-54` or `C1001-78`.
- With "calibrated" set, the camera starts from the stored angle, **even in another car**. Our donor camera starts at +1.25 deg of pitch. The nominal value of the vehicle row is
  -0.55 deg, and the estimate for this car is -0.5 to +0.2 deg.
- V3A and later: if the stored angle is more than 30 px (1.22 deg) from nominal, the shim clears the flag in the local copy only. The camera then starts from nominal. NVM is not written.

## Self-calibration while driving

- Samples need: at least 30 km/h, both lines with confidence 2 or more, R above 2000 m, yaw rate below 0.46 deg/s.
- Error below 0.20 deg: left alone. 0.20 to 0.41 deg: 900 good frames. Above: 300.
- Range +-6.5 deg in the EyeQ. The host clips to nominal +-3.5 deg pitch and +-4.5 deg yaw.
- **The new angle takes effect at the next ignition cycle.**
- An error above about 1.25 deg makes the two lines seem to converge by more than 0.06 rad, so the two-line lane centre is lost. A path from one line is not affected.

## Image faults

The host counts only above 3 m/s, every 100 ms. Level 1 never counts. Times are for level 3 / level 2.

| Fault | Time | Result |
|---|---|---|
| full blockage | 30 / 60 s | `C1001-97` |
| bad focus | 60 / 120 s | `C1001-97` |
| translucent blockage | 180 / 360 s | `C1001-97` |
| blur | 300 / 720 s | `C1001-97` |
| camera moved, seen from traffic signs | 120 s | `C1001-78` |
| splashes | 60 / 120 s | event memory only |
| low sun, sun rays, foggy lights, smeared halo, smeared spots, self-glare | 30 / 60 s | event memory only |
| frozen windshield | | not counted |

None of these switches the lane off. Image quality acts only through the image itself.

The traffic sign check needs 8 or more signs and a median error above 20 px. Those are pixels of the 320 px level, so the limit is about **2.5 to 3.5 deg**.
It cannot detect an error of 1 to 2 deg; use `22 4293` for that.

## Event memory

One bit per event: event n = byte n/8, bit n%8. Saved at shutdown, so switch the ignition off and on before reading.

| DID | Content |
|---|---|
| `FD02` | this cycle, cleared at start |
| `FD16` | since the last DTC clear |
| `FD17` | survives a DTC clear |

Events `E9` to `F9` are the bits of the 18-bit EyeQ fault word, `E8` = image unreliable without a reason, `4F` to `5A`, `62` and `63` = image faults, `60` = stored angle out of range.
`tools/event_memory.py` decodes the answers.

## Check before and after a drive

Read `22 4293`, `FD09`, `FD17`, `FD16`, `DE04` before clearing any DTC. Drive at least 20 minutes between clear lines with long straights, cycle the ignition, read `22 4293` again.
Still near +1.25 deg: the camera never saw both lines for long enough. Between -0.5 and +0.2 deg: it saw them and learned.
