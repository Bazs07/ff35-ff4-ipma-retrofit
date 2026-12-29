# Configuration (`DE00` to `DE04`)

Bit layout of all blocks: [re/uds_did_asbuilt_dtc.md](re/uds_did_asbuilt_dtc.md). This page adds what the values mean.

| Field in `DE00` | Values |
|---|---|
| WindshieldHeater (Cfg_49) | 0 undefined, 1 direct, 2 network |
| LKSSwitch (Cfg_4F) | 0 undefined, 1 direct, 2 network, 3 no switch |
| HighBeam | 0 undefined, 1 **off**, 2 automatic high beam, 3 glare-free |
| SBLM | 0 undefined, 1 off |
| HeadLampType (Cfg_46) | 0 undefined, 1 halogen, 2 xenon, 3 LED |
| GearShiftByWire (Cfg_45) | 0 undefined, 1 no, 2 yes |
| VehicleType | byte 1; 7 = Focus Mk4 row. Must match byte 0 of the radar's `DE00` |

- **0 is never "off".** Any field at 0 sets `U2101-64`. Older notes that say "Cfg_49 = 0", "Cfg_4F = 0" or "HighBeam = 1 is plain high beam" are wrong.
- HeadLampType: the host only checks that it is not 0. No branch for halogen, xenon or LED exists.
- GearShiftByWire = yes adds monitoring of the shift module on `0x05A` (`U0103-00`, `U0404-86`), but only if the network configuration byte (block 1 +0x30) is 4. For a manual car use "no".
- `DE01` byte 4 sets adaptive or normal cruise for the first 3 s after ignition.
- `DE04` belongs to the camera height. Do not write it, see [camera_alignment_and_image.md](camera_alignment_and_image.md).
- Four bytes of block 1 (+0x2F to +0x32) come from the vehicle network frame `0x40A`, not from `DE00`. If the frame is missing, the old value stays.

Change one field at a time and read the DTCs after each write.
