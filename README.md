# Focus Mk4 camera in a Focus Mk3.5

A C shim that runs inside the firmware of the Ford Focus Mk4 front camera (IPMA, `N1BT-14F397`, Renesas RH850) and
translates between the camera and the CAN bus of a facelift Focus Mk3 ("Mk3.5"), so the steering, body module and
instrument cluster see the frames of the original camera.

Current version: **V3B = `N1BT-14F397-AZ`** (image CRC32 `0x0019775F` when built with the real VIN).

> **Status: tested in an emulator only.** V3B has not run on the bench or in a car. It commands steering. Try it on
> the bench first, then only with a driver ready to take over at any moment.

## What it does

| Function | Car side | Notes |
|---|---|---|
| Lane centering (LCA) | `0x0A5` mode 6 | needs a steering module with lane centering unlocked |
| Lane display per side | `0x0A5` state codes, `0x1B5` line bits | on above 35 km/h, off below 30 km/h |
| LKA button, LCA switch in the cluster menu | `0x0C8` request, `0x1B5` echo | same start-up sequence as the factory camera |
| "Keep hands on steering wheel" request | `0x1B5` b2[7:6] | only while lane centering steers and 0.6 s after |
| Oncoming / preceding vehicle for the headlamps | `0x298`, `0x296`, `0x29A`, `0x29B` | |
| Mk4 ACC request (0x186/0x187/0x18A) translated for the Mk3.5 | 0x250, 0x1A8, 0x040 | Vehicle speed gate; idle request if the radar is offline |
| Vehicle VIN broadcast to the Mk4 radar | second CAN channel, 0x005-0x007 | From the local `private/vin.h` |
| Debug mirror | `0x6CB` | see [docs/debug_frame_6cb.md](docs/debug_frame_6cb.md) |

What it does **not** do:

- Lane keeping interventions and the lane departure vibration are not forwarded. Debug page 12 only shows when the camera asks for them.
- The no-overtaking sign is not sent to the cluster.
- `0x1B5` goes out every 30 ms (factory camera: 40 ms).
- The camera does not remember "LKA off": LKA is on after every ignition start at standstill.

The switch rules, with the measurements behind them, are in [docs/switch_protocol.md](docs/switch_protocol.md).

**Research:** how the camera decides, what blocks lane centering and ACC, CAN, DIDs, DTCs, calibration, wiring: [docs/README.md](docs/README.md).

## Layout

```
src/      shim source (V3A = previous version, V3B = current), ABI header, linker script
tools/    build, packaging, calibration builder, log and event memory readers
sim/      RH850 emulator of the camera and the V3B test suite
docs/     everything we know about the camera, start with docs/README.md
private/  your own stock files, logs and VIN (ignored by git), see private/README.md
build/    build output and test results (ignored)
dist/     finished package (ignored)
```

Ford firmware, car logs and the VIN are not in this repo.

## Build

Needs Python 3 and a `v850-elf` GCC 4.7.2 (default `C:\SysGCC\v850-elf\bin`, other place: set `V850_BIN`). The scripts are written for Windows.

1. Fill `private/` as listed in [private/README.md](private/README.md).
2. `python tools/build_cal.py` builds the calibration, `python tools/build_v3a.py`, then `python tools/build_v3b.py` build the images.

The build stops if any byte outside the code cave, the hooks and the listed tables differs from the stock image.

**Calibration:** the built file is right only for a camera whose DID `DE04` reads `626C4C`. With any other value the camera
height is wrong. Do not write `DE04`; that erases the camera's alignment.

## Test and package

```
python sim/test_v3b_unit.py            # parts a, c, d, e
python sim/test_v3b_lca.py             # F: closed loop with the camera's own lane centering code
python sim/test_v3b_debug.py           # G: debug frame and log reader
python sim/test_v3b_start.py           # H: start angle
python sim/test_v3b_lane.py            # I: lane display and switches against an independent model
python sim/test_v3b_stock_replay.py    # J: replay of factory camera logs
python sim/test_v3b_eventmem.py
python sim/test_v3b_boot.py            # full cold boot, about 6 minutes
python sim/test_v3b_boot.py cal1285    # the same with the built calibration
python tools/package_v3b.py            # refuses unless everything above passed on this image
```

Some tests compare with older images (V2V to V2Z) and with car logs that are not in this repo; without them those tests stop.

Compared with logs of the factory camera, V3B sends the same `0x0A5` state in 92.7 % of the frames when it gets the same
lines, and in 76.7 % when the lines are taken from the factory camera's own line bits. The factory camera uses conditions
that the logs do not show.

## Only a car log can answer

- How long the camera takes to start after ignition on, and what the cluster shows until then.
- What the body module sends to the cluster while the camera is silent.
- When the camera's hands-off detection asks for the warning with this steering module.
- How often the "line seen" signal flickers compared with the factory camera.

## Reading a drive

```
python tools/lane_report.py <log folder or .csv> report.txt
python tools/event_memory.py answers.txt
```

Neither tool connects to the car. `event_memory.py` decodes the answers to the reads `22 FD02`, `22 FD16`, `22 FD17`, `22 4293` and `22 FD09`.
