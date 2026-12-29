# Autocode ADAS Calibration Analysis Part 2: `BLK_18` .. `BLK_34`

**Scope & Sources**:
- Calibration binary (base `0x00290000`): `JX7T-14F398-AL_b0_00290000.bin`
- Application binary (base `0x00010000`): `N1BT-14F397-AA_b0_00010000.bin`
- Decompiled Autocode functions: `autocode_blocks_decomp.c`
- Block & LUT metadata: `autocode_blocks_summary.json`, `autocode_luts.json`, `autocode_part2_map.json`
- Retention RAM copy loader: `FUN_0009c0de` copies `SWP2` (`0x002B7760..0x002BF470` for `BLK_18..34`) into `0xFEF046D8..0xFEF07228` (`rh850_swp2_swp4_decomp.c`, `fun_9c0de_jumptables.asm`).

> **Note on Scheduler & CAN TX Boundary**: All `BLK_18..BLK_34` step functions run from the periodic Simulink scheduler around `0x0002677C..0x00026CCC` (followed by `FUN_0009d758` timing instrumentation) at **40 Hz (`0.025 s`)** or **20 Hz (`0.05 s`)**. AUTOSAR RTE staging buffers (`0xFEBE4944..0xFEBE4B00`) bridge module outputs to CAN TX packers (`BLK_100` `0x000472CE..0x00048374` and `BLK_101` `0x0005F9A8..0x0006262A`).

---

## 1. Block Overview Matrix (`BLK_18` .. `BLK_34`)

| Block | Flash Range | Retention RAM Range | Size | TLV Header (`tag / ver / size`) | LUTs | Code Range | ADAS Subsystem |
|---|---|---|---:|---|---:|---|---|
| **BLK_18** | `0x002B7760..0x002B7BC0` | `0xFEF046D8..0xFEF04B38` | 1,120 B | `0x12 / 0x00020002 / 0x460` | 14 | `0x000FC506..0x000FF976` | **AEB / FCW** Dual-Channel Target Kinematics & Distance/TTC Margins |
| **BLK_19** | `0x002B7BC0..0x002B8018` | `0xFEF04B38..0xFEF04F90` | 1,112 B | `0x13 / 0x00030002 / 0x458` | 7 | `0x000FFA1C..0x0010270E` | **AEB / FCW** Braking Demand Stages (Pre-Fill / Partial / Full AEB) & Yaw Inhibit |
| **BLK_20** | `0x002B8018..0x002B80CC` | `0xFEF04F90..0xFEF05044` | 180 B | `0x14 / 0x00010001 / 0xB4` | 3 | `0x00102824..0x001031B0` | **AEB / Pre-Collision** Object Classification & Confidence Weighting |
| **BLK_21** | `0x002B80CC..0x002B8134` | `0xFEF05044..0xFEF050AC` | 104 B | `0x15 / 0x00050003 / 0x68` | 0 | `0x0011BB80..0x0011F9EC` | **TSR** Sign Code Filtering, Conditional Rules & Cancel Timer |
| **BLK_22** | `0x002B8134..0x002B8160` | `0xFEF050AC..0xFEF050D8` | 44 B | `0x16 / 0x00020002 / 0x2C` | 0 | `0x0011FF40..0x00121400` | **TSR** Persistence Timers, No-Overtaking Hold & HMI Output Marshaling |
| **BLK_23** | `0x002B8160..0x002B842C` | `0xFEF050D8..0xFEF053A4` | 716 B | `0x12 / 0x00020002 / 0x2CC` *(tag 0x12)* | 48 | `0x00125508..0x00128754` | **LKA / LCA** Lateral Control Gates, Speed/Curvature Limits & Override Debounce |
| **BLK_24** | `0x002B842C..0x002B8804` | `0xFEF053A4..0xFEF0577C` | 984 B | `0x18 / 0x00020005 / 0x3D8` | 55 | `0x00124F9C..0x00130386` | **LKA / LCA** TLC Corridor Envelope, Lateral Accel/Torque Limits & Debounce |
| **BLK_25** | `0x002B8804..0x002B896C` | `0xFEF0577C..0xFEF058E4` | 360 B | `0x19 / 0x00020008 / 0x168` | 3 | `0x0012993A..0x0012ECAC` | **LKA / LCA** Mode Arbitration & Curve-Distance Integral Gate |
| **BLK_26** | `0x002B896C..0x002B89F8` | `0xFEF058E4..0xFEF05970` | 140 B | `0x10 / 0x00010001 / 0x8C` *(tag 0x10)* | 0 | `0x00139706..0x00139DAC` | **LKA / LCA** Predicted Corridor, Turn-Radius & Steering-Torque Inhibition Gate |
| **BLK_27** | `0x002B8A04..0x002BE764` *(8 × `0xBAC`)* | `0xFEF05970..0xFEF0651C` | 2,988 B | Container `0x1B / 0x10009 / 0xBB8` @ `0x002B89F8`; records start `[0x07, Var 1..8, 1000/200]` | 31 | `0x001403C6..0x0015FCDE` | **AHB / Glare-Free High Beam** 8-Variant Regional Matrix |
| **BLK_28** | `0x002BE764..0x002BE948` | `0xFEF0651C..0xFEF06700` | 484 B | `0x1C / 0x00010008 / 0x1E4` | 3 | `0x001039C0..0x00105DA8` | **IACC / ISA / Speed Limiter** Speed Gates, Unit Conversion & Sign Fusion |
| **BLK_29** | `0x002BE948..0x002BF078` | `0xFEF06700..0xFEF06E30` | 1,840 B | `0x1D / 0x00030006 / 0x730` | 20 | `0x001305DA..0x00138A00` | **LCA / TJA** Lateral Path 4-State Kalman Filter (20 Hz) & Speed-Scheduled Gains |
| **BLK_30** | `0x002BF078..0x002BF180` | `0xFEF06E30..0xFEF06F38` | 264 B | `0x1E / 0x00020008 / 0x108` | 0 | `0x0016049C..0x00167664` | **Glare-Free High Beam** 6-Slot Light-Source & Zone Arbitrator *(companion to BLK_27)* |
| **BLK_31** | `0x002BF180..0x002BF1E4` | `0xFEF06F38..0xFEF06F9C` | 100 B | `0x1F / 0x00020001 / 0x64` | 0 | `0x00121430..0x001235CA` | **DAS / Speed-Gated Assist** 4-State Hysteresis Monitor *(companion to BLK_32)* |
| **BLK_32** | `0x002BF1E4..0x002BF23C` | `0xFEF06F9C..0xFEF06FF4` | 88 B | `0x20 / 0x00030002 / 0x58` | 0 | `0x0012361E..0x00124556` | **LDW / DAS** Lane Boundary Evaluation & Speed/Heading Suppression |
| **BLK_33** | `0x002BF23C..0x002BF460` | `0xFEF06FF4..0xFEF07218` | 548 B | `0x21 / 0x00010003 / 0x224` | 4 | `0x0013A228..0x0013E478` | **3-Track Kinematic Trajectory Predictor** *(consumes BLK_34 muxed bank)* |
| **BLK_34** | `0x002BF460..0x002BF470` | `0xFEF07218..0xFEF07228` | 16 B | `0x22 / 0x00010001 / 0x10` | 0 | `0x000FA3E8..0x000FACD6` | **3-Track Sensor Source Bank Switch Mux** *(feeds BLK_33)* |

---

## 2. Detailed Per-Block Analysis (`BLK_18` .. `BLK_34`)

### `BLK_18` — AEB / FCW Dual-Channel Target Kinematics & Distance/TTC Margins
- **Addresses**: Flash `0x002B7760..0x002B7BC0` | RAM `0xFEF046D8..0xFEF04B38` | `1,120 B` (`0x460`) | TLV `0x12 / 0x00020002`
- **Code Evidence**: `FUN_000fc506` and `FUN_000ff696` execute two parallel channels (`fRamfebd9130`/`cRamfebd9166`/`cRamfebd915e` vs `fRamfebd9134`/`cRamfebd9167`/`cRamfebd915f`), invoked consecutively in the scheduler (`0x00026916`, `0x0002691A`). Both subtract `fRamfef04b04` (`20.0`) when `cRamfef02f08 != 0`, clamp longitudinal target range to `[0.0, 255.0]` m, and share 29 globals with `BLK_25` and 16 with `BLK_19` (`0xFEBD9110..0xFEBD9166`).
- **Key Calibration Parameters**:
  - `0xFEF04A28` (`0x002B7AB0`, `u8`): `9` (channel-1 count/param passed to `func_0x000fc882`)
  - `0xFEF048E4` (`0x002B796C`, `u8`): `9` (channel-2 count/param passed to `func_0x000ff976`)
  - `0xFEF04A2C` (`0x002B7AB4`, `f32`): `0.5` (`func_0x000fe6ba`)
  - `0xFEF04A30` (`0x002B7AB8`, `f32`): `0.025 s` (40 Hz `Ts`, `func_0x000fe6a0`)
  - `0xFEF04B00` (`0x002B7B88`, `f32`): `1.0` (passed to `func_0x000fc6b6`)
  - `0xFEF04B04` (`0x002B7B8C`, `f32`): `20.0 m` (range offset subtracted when `cRamfef02f08 != 0`)
  - `0xFEF04B24` (`0x002B7BAC`, `f32`): `2.5` (`0x000FE33C`)
  - Deceleration scalar tiers (`f32`, `m/s^2` inferred): `-2.5` (`0xFEF04720` / `0x002B77A8`), `-2.22` (`0xFEF04768` / `0x002B77F0`), `-1.34` (`0xFEF0476C` / `0x002B77F4`), `-1.94` (`0xFEF047B8` / `0x002B7840`), `-1.11` (`0xFEF047BC` / `0x002B7844`), `-1.39` (`0xFEF04860` / `0x002B78E8`), `-0.56` (`0xFEF04864` / `0x002B78EC`), `-0.2` (`0xFEF049D0` / `0x002B7A58`), `-1.9` (`0xFEF04B14` / `0x002B7B9C`); speed/range thresholds `120.0` (`0xFEF04B18`), `60.0` (`0xFEF04B20`), `2.5` (`0xFEF04B1C`), `8.77` (`0xFEF04B30`), `1.33` (`0xFEF04B34`).
- **Lookup Tables (14 × 1D)**:
  - `0x0001EAC8` `1D(8)` (`0xFEF04728` -> `0xFEF04748`): X = `[9.72, 11.11, 13.89, 19.44, 25.0, 30.56, 33.33, 38.89]` m/s (`35..140 km/h`) -> Y = `[0.0, 1.0, 3.0, 5.0, 7.0, 8.0, 10.0, 11.0]`
  - `0x0001EAD4` `1D(8)` (`0xFEF04778` -> `0xFEF04798`): same speed X -> Y = `[0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 11.0, 13.0]`
  - `0x0001EAE0` `1D(9)` (`0xFEF047C8` -> `0xFEF047EC`): X = `[0.0, 4.5, 9.2, 13.89, 19.44, 25.0, 30.56, 33.33, 38.89]` m/s -> Y = `[0.0, 2.2, 5.0, 7.5, 9.5, 12.0, 15.0, 17.0, 20.0]`
  - `0x0001EAEC` `1D(8)` (`0xFEF04820` -> `0xFEF04840`): same speed X -> Y = `[0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 11.0, 13.0]`
  - `0x0001EAF8` `1D(6)` (`0xFEF04870` -> `0xFEF04888`): X = `[0.0, 8.3, 8.4, 14.0, 14.1, 70.0]` m/s -> Y = `[1.0, 1.0, 1.5, 1.5, 2.0, 2.0]` (stepped at `30 km/h` and `50 km/h`)
  - `0x0001EB64` `1D(11)` (`0xFEF048EC` -> `0xFEF04918`): X = `[0, 8, 15, 23, 30, 35, 40, 50, 60, 70, 90]` -> Y = `[0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 0.9, 1.1, 1.4, 1.7, 1.9]`
  - `0x0001EB70` `1D(6)` (`0xFEF048A0` -> `0xFEF048B8`): X = `[0.0, 15.0, 15.1, 36.0, 36.1, 50.0]` -> Y = `[7.0, 7.0, 7.0, 7.0, 7.0, 7.0]`
  - `0x0001EB7C / 1EB88 / 1EB94 / 1EBA0` (four `1D(4)`): X = `[0.0, 15.0, 30.0, 50.0]` -> Y = `[4.0..5.0]`, `[4.2..5.0]`, `[4.2, 6.0, 6.0, 6.0]`, `[4.2..5.0]`
  - `0x0001EBAC` `1D(6)` (`0xFEF046E8` -> `0xFEF04700`): X = `[0, 8, 12, 25, 30, 30.1]` -> Y = `[0.0, 0.15, 0.3, 0.5, 20.0, 20.0]`
  - `0x0001EBB8` `1D(6)` (`0xFEF049E0` -> `0xFEF049F8`): X = `[0, 8, 12, 20, 25, 25.1]` -> Y = `[0.0, 0.1, 0.2, 0.4, 20.0, 20.0]`
  - `0x0001EBC4` `1D(15)` (`0xFEF04AC4` -> `0xFEF04A88`): X = `[5, 10, ..., 75]` -> Y = `[1,1,1,1,1, 2,2,2,2,2, 3,3,3,3,3]`

---

### `BLK_19` — AEB / FCW Braking Demand Stages & Ego-Motion Inhibit
- **Addresses**: Flash `0x002B7BC0..0x002B8018` | RAM `0xFEF04B38..0xFEF04F90` | `1,112 B` (`0x458`) | TLV `0x13 / 0x00030002`
- **Code Evidence**: `FUN_000ffa1c` selects `_DAT_febebc44` between `_DAT_fef04dd0` (`0.0`) and `_DAT_fef04d60` (`-1.0`) using decel threshold `_DAT_fef04dd4` (`-3.6 m/s^2`). `FUN_001026de` computes `uRamfebebc6c` suppression when ego speed `fRamfebd99f0 <= bRamfef04b48` (`10`) and `|fRamfebe10a8| >= bRamfef04b49` (`100`) or `|fRamfebe10ac| >= uRamfef04b4a` (`110`) sustained for `bRamfef04b4c` (`5`).
- **Key Calibration Parameters**:
  - `0xFEF04B48` (`0x002B7BD0`, `u8`): `10` (`m/s` = 36 km/h, `FUN_001026de` max speed gate)
  - `0xFEF04B49` (`0x002B7BD1`, `u8`): `100` (lateral/yaw threshold 1)
  - `0xFEF04B4A` (`0x002B7BD2`, `u16`): `110` (lateral/steering threshold 2)
  - `0xFEF04B4C` (`0x002B7BD4`, `u8`): `5` (debounce duration)
  - `0xFEF04D60` (`0x002B7DE8`, `f32`): `-1.0` (`FUN_000ffa1c` output high)
  - `0xFEF04DD0` (`0x002B7E58`, `f32`): `0.0` (`FUN_000ffa1c` output low)
  - `0xFEF04DD4` (`0x002B7E5C`, `f32`): `-3.6 m/s^2` (`FUN_000ffa1c` decel threshold)
  - `0xFEF04DB8` (`0x002B7E40`, `f32`): `25.0` (`0x0010012E`), `0xFEF04DC1` (`0x002B7E49`, `u8`): `3` (`0x000FFA7E`)
  - Stage deceleration banks (`f32[4]`): partial AEB `[-7.5, -7.0, -6.0, -6.0]` (`0xFEF04B70..7C`), full AEB `[-9.0, -8.5, -8.0, -7.5]` (`0xFEF04B84..90`), curvature/gain `0.00727` (`0xFEF04B60`), jerk/yaw limits `[0.55, 0.46, 0.37, 0.26]` (`0xFEF04B50..5C`).
- **Lookup Tables (7 × 1D)**:
  - `0x0001EBF4`, `0x0001EC0C`, `0x0001EC00` (`1D(8)`): 3 sensitivity speed-cutoff curves (`X=[0, 5.5, 5.6, 8.3, 8.4, {15.2|19.3|24.9}, {15.3|19.4|25.0}, 70.0]` m/s -> `Y=[-0.38, -0.38, -0.28, -0.28, -0.28, -0.28, 0.0, 0.0]`, cutoffs at ~55 / 70 / 90 km/h)
  - `0x0001EC18`, `0x0001EC24`, `0x0001EC30`, `0x0001EC3C` (`1D(10)`): `X=[0, 3, 6, 9, 12, 15, 18, 21, 30, 50]` -> `Y=[0.7..2.6..1.8]`, `[0.6..2.2..1.5]`, `[0.5..1.7..1.2]`, `[0.3..1.2..0.8]`

---

### `BLK_20` — AEB / Pre-Collision Object Classification & Weighting
- **Addresses**: Flash `0x002B8018..0x002B80CC` | RAM `0xFEF04F90..0xFEF05044` | `180 B` (`0xB4`) | TLV `0x14 / 0x00010001`
- **Code Evidence**: `FUN_00102824` checks input `param_1` against `cRamfef05025..27` when gated by `param_2..4`. Shares `0xFEBD80C3` with `BLK_19` and `0xFEBD9D58` with `BLK_18`.
- **Key Parameters**:
  - `0xFEF05025..27` (`0x002B80AD..AF`, `u8[3]`): `[2, 2, 1]` (`FUN_00102824` target class enums)
  - `0xFEF04F9C..AC` (`0x002B8024..34`): `f32` `[3.0, 5.0, 5.0, 1.5]`, `0.9` (`0xFEF04FB4`), `1.0` (`0xFEF04FC8`), `4.0` (`0xFEF04FCC`), `0.5` (`0xFEF0503C`).
- **Lookup Tables (3 × 1D(7))**:
  - `0x0001EC48 / 1EC54 / 1EC60`: Share `u8` index array at `0xFEF05030` (`[0, 1, 2, 3, 4, 5, 6]`); Y tables at `0xFEF05008` (`[0..0]`), `0xFEF04FEC` (`[20, 20, 40, 40, 60, 100, 0]`), and `0xFEF04FD0` (`[20, 20, 40, 40, 60, 100, 0]`).

---

### `BLK_21` — TSR Sign Type Filtering, Conditional Rules & Cancel Timer
- **Addresses**: Flash `0x002B80CC..0x002B8134` | RAM `0xFEF05044..0xFEF050AC` | `104 B` (`0x68`) | TLV `0x15 / 0x00050003` | `0` LUTs
- **Code Evidence**: `FUN_0011bb80` filters primary (`uRamfebdf07e`/`uRamfebdf07c`) and secondary (`uRamfebdf084`/`uRamfebdf086`) signs against 19 sign IDs in `.rodata` (`0x0001FBC4`: `0x0808, 0x0840, 0x0804, 0x0802, 0x080F, 0x0807, 0x080D, 0x080E, 0x0811, 0x0830, 0x0809, 0x0806, 0x080B, 0x080C, 0x0850, 0x0860, 0x0861, 0x081F, 0x0870`) plus 9 supplementary-sign rules (`0x0001FBA4..0x0001FBC0`), outputs cancel state `cRamfebebf84` via 40 Hz (`0.025 s`) timer vs `fRamfef05050`.
- **Key Parameters**:
  - `0xFEF05050` (`0x002B80D8`, `f32`): `3.0 s` (end-of-restriction cancel hold time: `(float)uRamfebdb088 <= 3.0 / 0.025 = 120` cycles)
  - `0xFEF0506B` (`0x002B80F3`, `u8`): `1` (referenced at `0x0011EDDA`)
  - `0xFEF05094` (`0x002B811C`, `f32`): `60.0` (km/h or timeout); `0xFEF05098..9C` (`f32`): `1.0, 1.0`.

---

### `BLK_22` — TSR Persistence Timers & HMI Output Marshaling
- **Addresses**: Flash `0x002B8134..0x002B8160` | RAM `0xFEF050AC..0xFEF050D8` | `44 B` (`0x2C`) | TLV `0x16 / 0x00020002` | `0` LUTs
- **Code Evidence**: `FUN_0011ff40` tracks 6 detected sign slots (`param_1..6`, valid IDs `1..15`), advances 40 Hz (`+0.025 s`) persistence timers, and packs TSR HMI struct `param_7`.
- **Key Parameters**:
  - `0xFEF050B8..BB` (`0x002B8140..43`, `u8[4]`): `[1, 1, 0, 0]` (`cRamfef050b8..bb` bypass flags; `0` selects filtered FSM outputs, `1` bypasses with raw `.rodata` `0x0001EE18..1B` `[7,7,1,1]` or raw inputs)
  - `0xFEF050BC` (`0x002B8144`, `f32`): `10.0 s` (primary sign drop persistence timer)
  - `0xFEF050C0` (`0x002B8148`, `f32`): `10.0 s` (sign re-arm cooldown timer)
  - `0xFEF050C4` (`0x002B814C`, `f32`): `3.5 m/s` (`12.6 km/h`, min `_DAT_febde6fc` speed for restriction latch)
  - `0xFEF050C8` (`0x002B8150`, `f32`): `10.0 s` (secondary sign hold timer)
  - `0xFEF050CC` (`0x002B8154`, `f32`): `0.3`
  - `0xFEF050D0` (`0x002B8158`, `f32`): `4.0 s` (end-of-restriction transition hold timer)
  - `0xFEF050D4` (`0x002B815C`, `f32`): `2.0 s`

---

### `BLK_23` — LKA / LCA Lateral Control Intervention Gates & Override Debounce
- **Addresses**: Flash `0x002B8160..0x002B842C` | RAM `0xFEF050D8..0xFEF053A4` | `716 B` (`0x2CC`) | TLV `0x12 / 0x00020002` *(tag `0x12`)*
- **Code Evidence**: `FUN_00125508` and `FUN_00128648`. `FUN_00128648` suppresses LKA/LCA (`uRamfebec23c`) when `fRamfebd99f0 <= fRamfef05390` (`22.5 m/s`) and `|_DAT_febde708| > fRamfef05398` (`0.32 rad/s`) for `uRamfef0539c` (`0.8 s` at `0.025 s` step).
- **Key Parameters**:
  - `0xFEF05380` (`0x002B8408`, `f32`): `1.05 m`, `0xFEF05384` (`0x002B840C`, `f32`): `0.105`, `0xFEF0538C` (`0x002B8414`, `f32`): `0.157 rad` (~9 deg)
  - `0xFEF05390` (`0x002B8418`, `f32`): `22.5 m/s` (`81 km/h`, max speed for override check)
  - `0xFEF05394` (`0x002B841C`, `f32`): `-1.5`
  - `0xFEF05398` (`0x002B8420`, `f32`): `0.32 rad/s` (`18.3 deg/s`, steering/yaw override threshold)
  - `0xFEF0539C` (`0x002B8424`, `f32`): `0.8 s` (override debounce timer)
- **Lookup Tables (48 × 1D, repeated across L/R/zone channels)**:
  - 4× `0x0001F014..38` `1D(6)`: `X=[0, 8.3, 8.4, 14.0, 14.1, 70.0] m/s -> Y=[1.0, 1.0, 1.5, 1.5, 2.0, 2.0]`
  - 4× `1D(7)` sets (`0xFEF051B0, 51E8, 5220, 5258`): `X=[0, 3, 3.5, 5, 15, 20, 50]` -> `Y=[-0.05..0.0]`, `[-0.05..0.5]`, `[-0.05..1.0]`, `[0..1.0]`
  - 4× `1D(7)` (`0xFEF052D0`): `X=[0, 2.5, 3, 6, 10, 15, 25] -> Y=[1.3..1.5]`; 4× `1D(7)` (`0xFEF0530C`): `X=[0..1.1] -> Y=[1.6..1.1]`
  - 4× `1D(6)` (`0xFEF05128`): `X=[2..25] -> Y=[1.0, 1.2, 1.5..]`; 4× `1D(7)` (`0xFEF05158`): `X=[0..1.5] -> Y=[1.0, 0.95, 0.8, 0.9, 1.0..]`
  - 4× `1D(10)` (`0xFEF05438` X=`[-5..3]` -> `0xFEF05410` Y=`[0.03..0.28]`) & 4× `1D(9)` (`0xFEF055A0` X=`[0..22]` -> `0xFEF0557C` Y=`[2.0..7.0]`) *(pointing into `BLK_24`)*
  - 12× `1D(3)` (`0xFEF0534C` X=`[1, 3, 6]` -> Y=`[0, 0.5, 0]` and `[0, 1.5, 0]`)

---

### `BLK_24` — LKA / LCA TLC Corridor Envelope, Lateral Limits & Debounce
- **Addresses**: Flash `0x002B842C..0x002B8804` | RAM `0xFEF053A4..0xFEF0577C` | `984 B` (`0x3D8`) | TLV `0x18 / 0x00020005`
- **Code Evidence**: `FUN_00124f9c` computes L/R lateral torque/curvature envelope `(fRamfef053b0 + param_3 +/- param_1) / param_6^2 + 2*param_2/param_6`, clamped to `[-20.0, +20.0]`. `FUN_00125508` uses its speed hysteresis & 40 Hz timers (`0x3CCCCCCCD = 0.025 s`).
- **Key Parameters**:
  - `0xFEF053B0` (`0x002B8438`, `f32`): `1.05 m` (`FUN_00124f9c` corridor half-width margin)
  - `0xFEF053B8` (`0x002B8440`, `f32`): `1.0` & `0xFEF053CC` (`0x002B8454`, `f32`): `0.5` (speed/metric hysteresis latch)
  - `0xFEF05468` (`0x002B84F0`, `f32`): `1.0 s` (`FUN_00125508` latch debounce timer)
  - `0xFEF05544` (`0x002B85CC`, `f32`): `12.0` (lateral gain), `0xFEF05548` (`-1.0`), `0xFEF0554C` (`-1.5`), `0xFEF05554` (`1.0`)
  - `0xFEF05564` (`0x002B85EC`, `f32`): `6.0` (selects `0xFEF05568 = 0.3 s` vs `0xFEF0556C = 2.0 s` cooldown)
  - `0xFEF05624` (`0x002B86AC`, `f32`): `5.0`, `0xFEF05628` (`3.0`), `0xFEF05630` (`10.0`), `0xFEF05634` (`0.1 s`), `0xFEF05640` (`0.0`)
  - `0xFEF0574C` (`0x002B87D4`, `f32`): `0.06 s` (intervention hold debounce), `0xFEF05750` (`0x002B87D8`, `f32`): `10.0`
  - `0xFEF05768..74` (`0x002B87F0..FC`, `f32[4]`): `[0.4, 0.2, 4.0, 3.0]` (`0x0012808A..0x00128138`)
- **Lookup Tables (55 × 1D across 4 channel groups)**:
  - `1D(8)` (`0xFEF053D0`): `X=[0, 2, 5, 10, 15, 20, 25, 50] -> Y=[0..0]`
  - `1D(12)` (`0xFEF0546C / 54E4 / 5644`): `X=[0, 1, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20]` -> `Y=[0.25..0.7]`, `[0.4..0.4]`, `[0.25..0.4]`
  - `1D(5)` (`0xFEF055DC`): `X=[0, 1.4, 2.5, 5.0, 10.0] -> Y=[0.1, 0.1, 0.4, 0.4, 0.4]`
  - `1D(8)` (`0xFEF056B0`): `X=[0, 1, 2, 3, 4, 10, 15, 20] -> Y=[2.2..2.2, 5.0..5.0]`
  - `1D(9)` (`0xFEF05704`): `X=[0, 2, 4, 6, 8, 10, 15, 20, 60] -> Y=[1.4, 1.5, 1.6, 1.9, 2.1, 2.3, 3.5, 4.5, 12.5]`
  - Shared `1D(10)` (`0xFEF05438`) & `1D(9)` (`0xFEF055A0`).

---

### `BLK_25` — LKA / LCA Mode Arbitration & Curve-Distance Integral Gate
- **Addresses**: Flash `0x002B8804..0x002B896C` | RAM `0xFEF0577C..0xFEF058E4` | `360 B` (`0x168`) | TLV `0x19 / 0x00020008`
- **Code Evidence**: `FUN_0012993a` integrates `fRamfebd99f0 * 0.025 s` while `|_DAT_febde708 * 57.29578|` (`deg/s`) is within `[2.0, 10.0]` (`0xFEF05854..58`), comparing against `0xFEF0585C = 15.0 m`. `FUN_0012cc82` arbitrates LKA/LCA mode (`0..5`).
- **Key Parameters**:
  - `0xFEF05788` (`u8`=`0`), `0xFEF05789` (`u8`=`5`), `0xFEF057A5` (`u8`=`0`, force state 5 override), `0xFEF057D9` (`u8`=`1`), `0xFEF057DA` (`u8`=`1`)
  - `0xFEF057A8` (`0x002B8830`, `f32`): `1.2`, `0xFEF057B4` (`f32`): `-0.55`, `0xFEF057B8` (`u8`): `3`
  - `0xFEF0584C` (`0x002B88D4`, `f32`): `0.05 s`
  - `0xFEF05854` (`0x002B88DC`, `f32`): `2.0 deg/s` (min yaw rate for curve integration)
  - `0xFEF05858` (`0x002B88E0`, `f32`): `10.0 deg/s` (max yaw rate for curve integration)
  - `0xFEF0585C` (`0x002B88E4`, `f32`): `15.0 m` (integrated curve distance threshold -> `uRamfebdbf2b`)
- **Lookup Tables (3 × 1D)**:
  - `0x0001F290` `1D(12)` (`0xFEF0546C` -> `0xFEF058A0`): `X=[0..20] -> Y=[0.7 × 12]`
  - `0x0001F38C / 1F398` (two `1D(5)`): `X=[0, 10, 20, 30, 40]` m/s -> `Y` (`0xFEF057A0`, mixed `u8/f32` flags/gains `[1.0, 1.2, 1.0, 100.0]`)

---

### `BLK_26` — LKA / LCA Predicted Corridor, Turn-Radius & Steering-Torque Inhibition Gate
- **Addresses**: Flash `0x002B896C..0x002B89F8` | RAM `0xFEF058E4..0xFEF05970` | `140 B` (`0x8C`) | TLV `0x10 / 0x00010001` *(tag `0x10`)* | `0` LUTs
- **Code Evidence**: `FUN_00139706` computes `y + vy*t + 0.5*ay*t^2` against `+/- fRamfef05910` (`5.0 m`), checks `max(v, 3.0) / max(|yaw_rate|, 0.001) > fRamfef058f0` and `|fRamfebe10ac| < fRamfef058f4` (`1150.0`), and runs 10-step shift registers (`0xFEBDD458..93`) outputting `uRamfebec4ea` / `uRamfebec4eb`.
- **Key Parameters**:
  - `0xFEF058F0` (`0x002B8978`, `f32`): `0.0 m` (min turn radius check)
  - `0xFEF058F4` (`0x002B897C`, `f32`): `1150.0` (max `|fRamfebe10ac|` threshold)
  - `0xFEF058F8` (`0x002B8980`, `f32`): `0.3 s` (`12` cycles @ `0.025 s` in state `cRamfebec4ef == 3`)
  - `0xFEF058FC` (`0x002B8984`, `f32`): `150.0`
  - `0xFEF05901` (`u8`=`1`), `0xFEF05904` (`f32`=`4.0 s`), `0xFEF05908` (`u8`=`1`), `0xFEF0590C` (`f32`=`4.0 s`), `0xFEF05910` (`f32`=`5.0 m`), `0xFEF05914` (`f32`=`0.0`)
  - Trailing profile floats (`0xFEF05918..6C`): two curves `[1.5, 1.9, 1.9, 1.9, 1.9, 2.3, 2.4, 3.4, 3.3, 3.0, 3.0]` and `[1.0, 1.4, 1.8, 1.8, 1.8, 2.2, 2.2, 2.6, 2.6, 2.5, 2.4]`.

---

### `BLK_27` — AHB / Glare-Free High Beam Regional & Variant Matrix (8 × `0xBAC` = 2,988 B)
- **Addresses**: Flash `0x002B8A04 + i × 0xBAC` (`i = 0..7`, container TLV `0x1B / 0x10009 / 0xBB8` @ `0x002B89F8`) -> copied into RAM `0xFEF05970..0xFEF0651C` by `FUN_0009c0de` based on `Region/Variant 1..8`.
- **Code Evidence**: `FUN_00157830` gates high-beam transitions vs `DAT_fef05d15` (`60`), `DAT_fef05d16` (`60`), `DAT_fef06460`, `DAT_fef06463`, `_DAT_fef06464` (`200`); `FUN_0015f966` maps states `3,4,5,6 -> 0x66, 0x65, 0x67, 100`. Also reads `cRamfebde087` (unit flag) at `0x0015FBFE..0x0015FC24`.
- **LUT Structure (31 × 1D)**:
  - **24 × `1D(36)` `u16` timer curves** (`0x0001F638..0x0001F74C`, ms values `100..25000 ms` across `[5, 10, 15, ..., 180] km/h`)
  - **3 × `1D(13)` & 3 × `1D(14)`** speed/hysteresis curves (`0x0001F5E4..0x0001F62C`, RAM `0xFEF05C9D..0xFEF05CD6`)
  - **1 × `1D(6)` `u32` detection distance curve** (`0x0001F5FC`, `0xFEF06474` -> `0xFEF0648C`): `X=[0, 30, 50, 100, 130, 200] km/h -> Y=[50, 100, 200, 250, 300, 400] m`.

#### Complete 8-Variant Diff Matrix (`BLK_27`, all 33 differing spans = 426 bytes)
**Variants 1, 5, 6, 7** share identical timer LUTs (`+0x00C..+0x264`), whereas **V2, V3, V4, V8** modify turn-on/turn-off delay curves and regional feature flags:

| Offset | RAM (`0xFEF0...`) | Var1 Flash | Size | Var 1 | Var 2 | Var 3 | Var 4 | Var 5 | Var 6 | Var 7 | Var 8 |
|---|---|---|---:|---|---|---|---|---|---|---|---|
| `+0x001` | `0x5971` | `0x002B8A05` | 1 B | `1` | `2` | `3` | `4` | `5` | `6` | `7` | `8` |
| `+0x002..0x003` | `0x5972` | `0x002B8A06` | `u16` | `1000` | `1000` | `1000` | **`200`** | `1000` | `1000` | `1000` | `1000` |
| `+0x004..0x00B` | `0x5974` | `0x002B8A08` | 4×`u16` | `[250,250,500,500]` | `[250,250,500,500]` | **`[200,200,400,400]`** | **`[200,200,400,400]`** | `[250,250,500,500]` | `[250,250,500,500]` | `[250,250,500,500]` | **`[200,200,400,400]`** |
| `+0x00C..0x04D` | `0x597C` | `0x002B8A10` | 65 B | `750..8000,1000,200` | `750..8000,1000,200` | `500..10000,1000,200` | `500..10000,150,150` | Same as V1 | Same as V1 | Same as V1 | `500..17500,150,150` |
| `+0x04E..0x057` | `0x59BE` | `0x002B8A52` | 9 B | `200,250,250,500` | `200,250,250,500` | `200,400,400,500` | **`150,200,200,350`** | Same as V1 | Same as V1 | Same as V1 | **`150,200,200,300`** |
| `+0x058..0x094` | `0x59C8` | `0x002B8A5C` | 30×`u16` | `750..1250, 500` | `750..1250, 500` | `1200..10000, 500` | `500..5000, 100` | Same as V1 | Same as V1 | Same as V1 | `300..9000, 500` |
| `+0x09C..0x0DA` | `0x5A0C` | `0x002B8AA0` | 31×`u16` | `250..2600` | `250..2600` | `300..6000` | `600..7000` | Same as V1 | Same as V1 | Same as V1 | `250..17500` |
| `+0x122..0x12B` | `0x5A92` | `0x002B8B26` | 9 B | `1000,250,250,450` | `1000,250,250,450` | `1000,250,250,450` | **`300,300,300,500`** | Same as V1 | Same as V1 | Same as V1 | `1000,250,250,450` |
| `+0x12C..0x16A` | `0x5A9C` | `0x002B8B30` | 31×`u16` | `600..8500` | `600..8500` | `600..12000` | `1600..15000` | Same as V1 | Same as V1 | Same as V1 | `600..25000` |
| `+0x1D4..0x264` | `0x5B44` | `0x002B8BD8` | 144 B | `150..1200..4000` | **`200,1000..10500`** | Same as V1 | Same as V1 | Same as V1 | Same as V1 | Same as V1 | Same as V1 |
| `+0xA08..0xA0B` | `0x6378` | `0x002B940C` | `f32` | `5.0` | `5.0` | **`60.0`** | `5.0` | `5.0` | `5.0` | `5.0` | `5.0` |
| `+0xA39` | `0x63A9` | `0x002B943D` | `u8` | `1` | **`0`** | `1` | `1` | `1` | `1` | `1` | `1` |
| `+0xA91` | `0x6401` | `0x002B9495` | `u8` | `45` | **`40`** | `45` | `45` | `45` | `45` | `45` | `45` |
| `+0xA99..0xA9A` | `0x6409` | `0x002B949D` | `u8[2]` | `[3, 3]` | **`[1, 1]`** | `[3, 3]` | `[3, 3]` | `[3, 3]` | `[3, 3]` | `[3, 3]` | `[3, 3]` |
| `+0xAC4` | `0x6434` | `0x002B94C8` | `u8` | **`0`** | `1` | `1` | `1` | `1` | `1` | `1` | `1` |
| `+0xAC6..0xAC7` | `0x6436` | `0x002B94CA` | `u8[2]` | `[0, 1]` | **`[1, 1]`** | `[0, 1]` | `[0, 1]` | `[0, 1]` | `[0, 1]` | `[0, 1]` | **`[0, 0]`** |
| `+0xADC` | `0x644C` | `0x002B94E0` | `u8` | `1` | `1` | `1` | **`0`** | `1` | `1` | `1` | `1` |
| `+0xAEE..0xAEF` | `0x645E` | `0x002B94F2` | `u8[2]` | **`[0, 0]`** | **`[1, 0]`** | `[1, 1]` | `[1, 1]` | `[1, 1]` | `[1, 1]` | `[1, 1]` | `[1, 1]` |
| `+0xAF2` | `0x6462` | `0x002B94F6` | `u8` | `0` | `0` | **`1`** | `0` | `0` | `0` | `0` | `0` |
| `+0xB00` | `0x6470` | `0x002B9504` | `u8` | **`1`** | **`1`** | `0` | `0` | `0` | `0` | `0` | **`1`** |
| `+0xB48..0xB49` | `0x64B8` | `0x002B954C` | `u8[2]` | `[1, 1]` | **`[0, 0]`** | `[1, 1]` | `[1, 1]` | `[1, 1]` | `[1, 1]` | `[1, 1]` | **`[1, 2]`** |
| `+0xB4D` | `0x64BD` | `0x002B9551` | `u8` | **`1`** | `0` | `0` | `0` | `0` | `0` | `0` | `0` |
| `+0xB5C` | `0x64CC` | `0x002B9560` | `u8` | `0` | `0` | `0` | **`1`** | `0` | `0` | `0` | `0` |
| `+0xBA0..0xBA1` | `0x6510` | `0x002B95A4` | `u16` | **`356`** | `0` | `0` | `0` | `0` | `0` | `0` | `0` |

---

### `BLK_28` — IACC / ISA / Speed Limiter Speed Gates & Sign Fusion
- **Addresses**: Flash `0x002BE764..0x002BE948` | RAM `0xFEF0651C..0xFEF06700` | `484 B` (`0x1E4`) | TLV `0x1C / 0x00010008`
- **Code Evidence**: `FUN_00105d5a` converts CAN speed signals using `.rodata` `0x0001ECA0` (`0.277778` km/h->m/s) and `0x0001ECA4` (`0.44704` mph->m/s) selected by `cRamfebde087` / `bRamfebda143`, converts a 20-entry speed-limit array, and applies offset scaling `fRamfef066a4`. `FUN_001039c0` evaluates speed-change trigger `bRamfebebda7` using `fRamfef06654` (`0.1`) and `fRamfef06658` (`1.0`).
- **Key Speed Gates & Parameters**:
  - `0xFEF06528` (`0x002BE770`, `f32`): **`55.555 m/s`** = **`200.0 km/h`** (metric upper speed gate)
  - `0xFEF06530` (`0x002BE778`, `f32`): **`53.645 m/s`** = **`120.0 mph`** (imperial upper speed gate)
  - `0xFEF06538` (`0x002BE780`, `f32`): **`8.94 m/s`** = **`20.0 mph`** (imperial min speed limit)
  - `0xFEF0653C` (`0x002BE784`, `f32`): **`8.333 m/s`** = **`30.0 km/h`** (metric min speed limit)
  - `0xFEF06540` (`0x002BE788`, `f32`): **`36.111 m/s`** = **`130.0 km/h`** (default highway speed limit)
  - `0xFEF06690` (`0x002BE8D8`, `f32`): **`41.667 m/s`** = **`150.0 km/h`** (metric high-speed gate)
  - `0xFEF06698` (`0x002BE8E0`, `f32`): **`44.704 m/s`** = **`100.0 mph`** (imperial high-speed gate)
  - `0xFEF066FC` (`0x002BE944`, `f32`): **`36.111 m/s`** = **`130.0 km/h`**
  - `0xFEF06654` (`0x002BE89C`, `f32`): `0.1 m/s` (driver set-speed match tolerance)
  - `0xFEF06658` (`0x002BE8A0`, `f32`): `1.0 m/s` (speed margin)
  - `0xFEF066A4` (`0x002BE8EC`, `f32`): `0.01` (`FUN_00105d5a` offset scaling factor)
  - `0xFEF066CE..CF` (`0x002BE916..17`, `u8[2]`): `[254, 0]` (`bRamfebdf0c3 < 254` sentinel clamp)
  - `0xFEF066D4` (`0x002BE91C`, `u8`): `3` (fusion mode `1/2/3`), `0xFEF066EC` (`0x002BE934`, `f32`): `0.05 m/s`
- **Lookup Tables (3 × 1D(11))**:
  - `0x0001EC70 / 1EC7C / 1EC88` (`0xFEF06578->654C`, `0xFEF065D0->65A4`, `0xFEF06628->65FC`): identical `X=[0.0, 0.1, ..., 1.0] -> Y=[-0.2, -0.4, -1.0, -1.0, -1.0, -1.0, -1.0, -0.4, -0.4, -0.4, -0.6]`.

---

### `BLK_29` — LCA / TJA Lateral Path 4-State Kalman Filter & Speed-Scheduled Gains
- **Addresses**: Flash `0x002BE948..0x002BF078` | RAM `0xFEF06700..0xFEF06E30` | `1,840 B` (`0x730`) | TLV `0x1D / 0x00030006`
- **Code Evidence**: `FUN_001389e8` runs a 4-state `0.05 s` (`20 Hz`, `DAT_0001fc44`) Kalman filter with inputs `[_DAT_febec48c * _DAT_febdc428, _DAT_febde708]`, 8-element Kalman gain `_DAT_febec4ac..c8`, innovation clamping via `0xFEF06D00..24`, and `.rodata` `57.3248` (`DAT_0001e900` rad->deg).
- **Key Parameters**:
  - `0xFEF06AF0` (`0x002BED38`, `f32`): `0.05 s` (`20 Hz` step), `0xFEF06E24` (`0x002BF06C`, `f32`): `0.05 s`
  - `0xFEF06C54..68` (`0x002BEE9C..B0`, `f32[6]`): `[0.6427, 0.1792, 0.9917, 0.0227, -0.6427, 0.8208]` (geometry / rotation matrix)
  - `0xFEF06D00` (`f32`=`2.0`), `0xFEF06D04` (`f32`=`0.25`), `0xFEF06D08` (`f32`=`1.0`), `0xFEF06D14` (`f32`=`0.25`), `0xFEF06D18` (`f32`=`0.5`), `0xFEF06D24` (`f32`=`1.0`) (Kalman innovation & state clamps)
- **Lookup Tables (20 × 1D)**:
  - **8 × `1D(7)` Kalman gain curves** (`0x0001F44C..0x0001F4A0`) sharing `X=[0, 18, 30, 60, 100, 160, 200]` (`0xFEF06E08`): e.g. `0xFEF06D28` (`[0.0365..0.1185]`), `0xFEF06D44` (`[0.1870..1.4622]`), `0xFEF06D7C` (`[0.2114..0.2107]`), `0xFEF06D98` (`[0.00270..0.00258]`), `0xFEF06DB4` (`[-0.00118..-0.01815]`), `0xFEF06DEC` (`[0.2365..0.2359]`)
  - **12 × `1D(4..6)` speed/distance curves** (`0x0001F3EC..0x0001F440`, `0x0001F4AC..0x0001F4D0`): e.g. `X=[0, 30, 60, 60.1, 240] -> Y=[44,44,44,10,10]` and `[15,15,15,4,4]`, `[30000..200000]`, `[100000..667000]`, `X=[50,65,120,200] -> Y=[0.2, 0.35, 0.35, 0.59]`, `X=[0,50,100,150,200] -> Y=[0.15, 0.15, 0.13, 0.1, 0.1]`.

---

### `BLK_30` — Glare-Free High Beam / Light-Source Zone Arbitrator
- **Addresses**: Flash `0x002BF078..0x002BF180` | RAM `0xFEF06E30..0xFEF06F38` | `264 B` (`0x108`) | TLV `0x1E / 0x00020008` | `0` LUTs
- **Code Evidence**: Scheduled directly after `BLK_27` (`0x00026C1A`). `FUN_0016049c` copies 6 object/light-source slots (`iVar3 = 0..5`) and classifies `fRamfebde27c` against `+7.0` / `-7.0` into `uRamfebde1fa = 1 / 2 / 3`. `FUN_00167656` performs modulo `32000.0` wraparound.
- **Key Parameters**:
  - `0xFEF06E64` (`0x002BF0AC`, `f32`): `7.0` (upper angle/metric boundary -> `uRamfebde1fa = 1`)
  - `0xFEF06E68` (`0x002BF0B0`, `f32`): `-7.0` (lower boundary -> `uRamfebde1fa = 3`, inside `[-7.0, 7.0]` -> `2`)
  - `0xFEF06E78` (`0x002BF0C0`, `f32`): `0.0001`, `0xFEF06E80` (`0x002BF0C8`, `f32`): `32000.0` (wraparound modulus), `0xFEF06E94` (`f32`): `0.1`, `0xFEF06E4C / EA0` (`f32`): `0.75`.

---

### `BLK_31` — DAS / Speed-Gated 4-State Hysteresis Monitor
- **Addresses**: Flash `0x002BF180..0x002BF1E4` | RAM `0xFEF06F38..0xFEF06F9C` | `100 B` (`0x64`) | TLV `0x1F / 0x00020001` | `0` LUTs
- **Code Evidence**: `FUN_00121430` implements a 4-state FSM (`bRamfebdb37c` bits `3..6` -> states `0..3`), gating state transitions against `fRamfef06f58` (`60.0`), hysteresis band `fRamfef06f60` (`10.0`, clamped by `.rodata` `999.0`), and debounce `bRamfef06f70` (`16`). Shares `0xFEBDB37C` with `BLK_22` and `0xFEBE108C` with `BLK_32`.
- **Key Parameters**:
  - `0xFEF06F58` (`0x002BF1A0`, `f32`): `60.0` (`FUN_00121430` gate threshold)
  - `0xFEF06F5C` (`0x002BF1A4`, `f32`): `7.1`
  - `0xFEF06F60` (`0x002BF1A8`, `f32`): `10.0` (hysteresis band)
  - `0xFEF06F64` (`0x002BF1AC`, `f32`): `5.47`, `0xFEF06F68` (`f32`): `2.6677`, `0xFEF06F70` (`u8`): `16` (debounce cycles), `0xFEF06F78` (`8.0`), `0xFEF06F7C` (`5.0`), `0xFEF06F88/8C` (`15.0`).

---

### `BLK_32` — LDW / DAS (Lane Departure Warning / Driver Alert System)
- **Addresses**: Flash `0x002BF1E4..0x002BF23C` | RAM `0xFEF06F9C..0xFEF06FF4` | `88 B` (`0x58`) | TLV `0x20 / 0x00030002` | `0` LUTs
- **Code Evidence**: `FUN_0012361e` scales 10 L/R lane boundary points by `fRamfef06ff0` (`1.0`), evaluates left (`uRamfebdb444`) and right (`uRamfebdb44c`) warning triggers, suppresses when `fRamfebec0d4 < 0.5` (`DAT_0001fc0c`), and outputs `uRamfebdb754` (L), `uRamfebdb755` (R), `uRamfebdb756` (En) read by `0x000E123C..8C`.
- **Key Parameters**:
  - `0xFEF06FB4` (`0x002BF1FC`, `f32`): **`2.778 m/s`** (`10.0 km/h`, low-speed threshold/hysteresis)
  - `0xFEF06FB8` (`0x002BF200`, `f32`): **`22.352 m/s`** (`50.0 mph`, minimum LDW/DAS active speed in m/s)
  - `0xFEF06FC4` (`0x002BF20C`, `u8[2]`): `[7, 15]` (persistence counts @ `0x0012392C`)
  - `0xFEF06FC8` (`0x002BF210`, `f32`): **`80.4672 km/h`** (`50.0 mph`, minimum LDW/DAS active speed in km/h)
  - `0xFEF06FD4` (`0x002BF21C`, `f32`): **`0.2618 rad`** (`15.0 deg`, max heading/steering angle)
  - `0xFEF06FE4` (`0x002BF22C`, `u32`): `20` (sample/timer count @ `0x0012412C`)
  - `0xFEF06FF0` (`0x002BF238`, `f32`): `1.0` (lane coordinate scale factor)
  - Additional scalars: `0.05, 0.02, 0.05` (`0xFEF06FA8..B0`), `4.5, 1.0` (`0xFEF06FBC..C0`), `10.0, 2.0` (`0xFEF06FCC..D0`), `3.0, 40.0, 3.025` (`0xFEF06FD8..E0`), `7.0, 0.5` (`0xFEF06FE8..EC`).

---

### `BLK_33` — 3-Track Kinematic Trajectory & Clothoid/Object Predictor
- **Addresses**: Flash `0x002BF23C..0x002BF460` | RAM `0xFEF06FF4..0xFEF07218` | `548 B` (`0x224`) | TLV `0x21 / 0x00010003`
- **Code Evidence**: `FUN_0013a228` and `FUN_0013e438` consume the 3-object muxed buffer (`0xFEBD9B69..0xFEBD9C2C`) written by `BLK_34`, run `sin/cos` (`0x0016a9f8`, `0x0016a4b2`, `0x0016aafa`), evaluate cubic kinematic polynomials (`* 1/6`, `* 1/8`), and feed `0xFEBD99E0..F8`.
- **Key Parameters**:
  - `0xFEF07014..17` (`0x002BF25C..5F`, `u8[4]`): `[9, 40, 3, 40]` (debounce match & max counts)
  - `0xFEF07018` (`0x002BF260`, `f32`): `0.01`, `0xFEF0701C` (`0x002BF264`, `f32`): `0.0075` (hysteresis thresholds)
  - `0xFEF070F8` (`0x002BF340`, `f32`): `1.8 m` (lateral half-lane / vehicle width in `FUN_0013e438`)
- **Lookup Tables (4 × 1D(3))**:
  - `0x0001F500 / 1F50C`: `X=[2.778, 4.1667, 5.556]` m/s (`10, 15, 20 km/h`) -> `Y=[1.0, 0.7, 0.6]` and `[1.2, 0.9, 0.6]`
  - `0x0001F518 / 1F524`: `X=[0.0, 13.0, 30.0]` m/s -> `Y=[0.0, 2.0, 2.0]` and `[0.0, 0.3, 0.3]`.

---

### `BLK_34` — 3-Track Sensor Source Bank Switch Mux
- **Addresses**: Flash `0x002BF460..0x002BF470` | RAM `0xFEF07218..0xFEF07228` | `16 B` (`0x10`) | TLV `0x22 / 0x00010001` | `0` LUTs
- **Code Evidence**: `FUN_000fa3e8` switches between two 6-vector 3D state banks (`0xFEBD9A18..AE` when `cRamfef07224 == 0` vs `0xFEBD9AA8..E0` when `!= 0`) and copies into `0xFEBD9B69..0xFEBD9C2C` for `BLK_33`.
- **Key Parameters**:
  - `0xFEF07224` (`0x002BF46C`, `u8`): `0` (sensor bank mux selector)
  - `0xFEF07225..27` (`0x002BF46D..6F`, `u8[3]`): `[1, 4, 8]` (`0xFEF07225` used at `0x000FACD6`).
