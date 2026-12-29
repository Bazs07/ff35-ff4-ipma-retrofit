# The factory camera of the Mk3.5

The full research (M32R host, TI DM6437 vision DSP, calibration, emulator) is in its own repo: [ff35-ipma-re](https://github.com/Bazs07/ff35-ipma-re).
This page lists only what matters for replacing it.

| | Mk3.5 | Mk4 |
|---|---|---|
| Supplier | Continental CSF2F0 | Delphi/Aptiv CADS4 |
| Host | Renesas M32192 | Renesas RH850/F1M |
| Vision | TI DM6437 DSP | Mobileye EyeQ3 |
| Radar | separate, on HS-CAN | private CAN, fused in the camera |
| ACC and AEB | in the radar | in the camera |
| Host software | `F1FT-14F397-xx` | `N1BT-14F397-AA` |

## Behaviour the shim has to copy

- `0x0A5` every 20 ms, `0x1B5` and `0x298` every 40 ms.
- `0x0A5` b3[6:4]: 6 = lane centering, 2 and 4 = LKA intervention, 7 = none. b1[6:4] = lane display and LDW state.
- Lane display on above about 35 km/h, off below about 30.
- Start-up frame of `0x1B5` and the switch protocol: [switch_protocol.md](switch_protocol.md).
- The body module copies `0x0A5` b3[6:4] unchanged to the cluster (MS-CAN `0x2A7`), within 0.11 s.

## Lane centering of the factory camera

- The active calibration record is chosen by the configuration, not by a fixed number. In our car it is record 5 (`0x2090` in the calibration).
- Law: angle = K_lat * offset / L_eff - K_head * heading + K_curv * wheelbase * curvature. The curvature is used unfiltered in the host.
- Conditions: 80 to 180 km/h in the stock calibration, lane width 2.8 to 5.0 m, lateral acceleration below 3.0.
- The sensitivity menu changes only the timing of the departure warning, not the LKA intervention.
- In use with lane centering unlocked: active in 76 % of the driving above 60 km/h. Nearly all interruptions were the driver steering over it (about 2 Nm).

## High beam

Stock calibration: off below 30.5 km/h, on from 40 km/h after 6 s. There are three copies of the record; change all three.
