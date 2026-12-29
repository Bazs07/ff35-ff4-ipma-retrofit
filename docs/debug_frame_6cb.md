# Debug frame 0x6CB

8 bytes every 50 ms. b0[3:0] = page, b0[7:4] = counter.
Page order: `0,1,2,4,12,1,8,6` then `0,1,2,4,12,1,10,6`. `tools/lane_report.py` decodes pages 2 to 12.

In the raw bytes + is right and - is left; `lane_report.py` turns that round (+ = left).
Invalid values: `0x80` in signed fields, `0xFF` in unsigned ones. Numbers stop at the end of their range.

## Page 2: lane planner

| Byte | Content |
|---|---|
| b1 | [7:5] path state, [4:2] lane centre, [1:0] side |
| b2 | [7] too wide, [6] too narrow, [5:3] left, [2:0] right line quality |
| b3, b4 | lane width 0.05 m; lateral position 0.05 m, signed |
| b5 | range, 1 m |
| b6 | [7:4] message counter, [3:0] vision mode (2 = normal, 10 = 0x20, 11 = 0x22, 15 = other) |
| b7 | heading 0.002 rad, signed |

## Pages 4 and 6: left and right line before the planner

| Byte | Content |
|---|---|
| b1 | [7:4] type, [3:0] status |
| b2 | [7:6] quality (0 rejected, 1 medium, 2 good, 3 no data yet), [5:4] flag, [3:0] frame number |
| b3 | probability, 0.5 % |
| b4 | lateral position 0.05 m, signed |
| b5 | visible length, 1 m |
| b6 | heading 0.002 rad, signed |
| b7 | message counter |

## Page 8: why the camera is unsure

| Byte | Content |
|---|---|
| b1 | [7] left ambiguous, [6] right ambiguous, [5] construction area, [3:2] left, [1:0] right quality |
| b2, b3 | kind of prediction, left and right, one bit each: 0x01 fork, exit or guardrail shadow; 0x02 from the other side; 0x04 virtual line from the other side; 0x08 short estimate (15 m); 0x10 occluded line extended; 0x20 short line stretched by speed; 0x40 motorway exit on the right |
| b4 | raw byte, meaning unknown |
| b5 | [7:4] left, [3:0] right line status |
| b6, b7 | frame number; message counter |

The meanings come from the vision processor's code and are not yet confirmed on the road.

## Page 10: the camera's own state

| Byte | Content |
|---|---|
| b1 | image faults: 0x01 low sun, blur or halo; 0x04 splashes; 0x10 full or translucent blockage; 0x02, 0x20, 0x40 unknown; 0x08 and 0x80 are 1 at rest |
| b2, b3, b4[1:0] | 18-bit fault word (bit 9 = bad focus) |
| b4 | [2] image unreliable, [3] self-calibration valid, [4] new self-check, [5] new fault word, [6] LKA lines blanked, [7] vision usable |
| b5, b6 | self-calibration pitch and yaw, signed pixels (24.6 px = 1 deg, limit 127) |
| b7 | levels 0 to 3: [7:6] translucent blockage, [5:4] blur, [3:2] full blockage, [1:0] frozen windshield |

## Page 12: lane assist state

| Byte | Content |
|---|---|
| b1 | byte 0 of the camera's own `0x3CA` (its LKA and LDW request) |
| b2 | byte 6 of the camera's own `0x3D8` ([2:1] hands: 0 on, 1 and 2 warning, 3 suppressed) |
| b3, b4[7:4] | the camera's LKA angle request, 12 bit |
| b4 | [3] `0x3CA` b4.7, [2:1] `0x3CA` b4[6:5], [0] `0x3CA` present |
| b5 | upper 8 bits of the camera's curvature request |
| b6 | [7] right, [6] left line raw; [5] right, [4] left debounced; [3] speed gate; [2] `0x3D8` present; [1] LKA switch; [0] LCA switch |
| b7 | sent: [7:5] LdwActvStats, [4:2] LkaActvStats, [1:0] hands-on level |
