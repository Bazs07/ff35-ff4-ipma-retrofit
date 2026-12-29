# Messages from the vision processor to the host

Receive dispatcher: host `0x5539C` (in the full-image emulator the active one is `0x5BD1A`). Static reading, not checked on hardware.

| Id | Content | Snapshot | Bytes |
|---|---|---|---|
| A1 | application diagnosis | `0xFEBE6628` | 0x40 |
| A5 | planner result ("Vis Spp Data") | `0xFEBE6708` | 0x24 |
| E0 | road data | `0xFEBE82DC` | 0x1FC |
| E1 | light sources | `0xFEBE7FF4` | 0x2E8 |
| E2 | traffic signs | `0xFEBE854C` | 0x180 |
| E3 | vision function state | `0xFEBE6680` | 0x38 |
| E4 | objects | `0xFEBE86CC` | 0x350 |
| E5 | selected targets | `0xFEBE8A1C` | 0x4A4 |
| E6 | pedestrians | `0xFEBE8EC0` | 0x1C8 |
| E7 | not identified | `0xFEBE66B8` | 0x18 |
| E8 | road preview (SRP) | `0xFEBE9088` | 0xBC |
| E9 | barriers | `0xFEBE9144` | 0x58 |

## E0, road data

Left line at +0xBC, right line at +0x160. Inside a line: +0 lateral position c0, +4 to +0xC c1 to c3, +0x10 range, +0x14 state (2 normal, 6 occluded line extended),
+0x19 quality (`F0`, `69`, `96`), +0x1C probability (also live for a rejected line), +0x20 type.

**Sign:** raw c0 is positive to the RIGHT. The host negates it.

| Offset | Content |
|---|---|
| +0x1B0 | unknown |
| +0x1B1, +0x1B2 | left, right ambiguous |
| +0x1B3 | construction area |
| +0x1B4, +0x1B6 | kind of prediction left, right (bits as on debug page 8) |

Host byte `0xFEBD2DB4`: bit 6 blanks only the two LKA lines, not the lane lines or the planner result. Bit 7 = vision usable.

## A1, diagnosis

+0x12 = 1 self-calibration valid, +0x18 and +0x1A pitch and yaw (signed, 24.615 px/deg). Levels 0 to 3:

| Offset | Fault | Offset | Fault |
|---|---|---|---|
| +0x2E | full blockage | +0x35 | smeared spots |
| +0x2F | blur | +0x36 | self-glare |
| +0x30 | splashes | +0x3A | bad focus |
| +0x31 | low sun | +0x3B | camera moved, from signs (2 = yes, 1 = AEB only) |
| +0x32 | sun rays | +0x3E | translucent blockage |
| +0x33 | foggy lights | +0x3F | frozen windshield |
| +0x34 | smeared halo | +0x37, +0x38 | unknown |

## E3, state

+0x30 = 18-bit fault word (bit 9 = bad focus, the others are unnamed). +0x34 = unreliable: drops target objects, does not drop the lane.

## Vehicle data to the vision processor

Speed, yaw rate and steering angle go out from `0xFEBE7EB8`. Once a valid speed has arrived, the EyeQ keeps "speed available" set even if messages stop.
Vision data is also zeroed by the host in reverse gear.

## Instrumentation CAN

The host can send almost all vision data on its third CAN controller (210 transmit ids, receive `0x2F0`). Whether that controller is wired to the connector is unknown.
