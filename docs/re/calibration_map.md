# Ford Focus Mk4 (C519) Complete Calibration Map — IPMA (`JX7T-14F398-AL`, `N1BT-14F398-BA`) & CCM (`JX7T-14D049-AD`)

**Track 4 Deliverable — Complete ADAS Calibration Reverse Engineering**  
**Modules Covered:**
1. **FF4 IPMA RH850 Calibration:** `JX7T-14F398-AL` (`0x00290000..0x002F8000`, 425,984 B; 111,688 B active payload across `SWP1`, `SWP4`, `SWP2`), cross-referenced against RH850 Application `N1BT-14F397-AA` (`0x00010000..0x00290000`).
2. **FF4 IPMA EyeQ3 Calibration:** `N1BT-14F398-BA` (`SWP3` `0xB1FD0000` 55,572 B 18-file ROMFS + `SWP5` `0xB1FE0000` 2,792 B float32 tables).
3. **FF4 CCM 77 GHz MRR Calibration:** `JX7T-14D049-AD` (`0x01000000..0x0137FFEA`, 3-core NXP MPC5775K PowerPC VLE).

**Companion Machine-Readable Artifacts & Tooling (in `RE_TRACK4_CALIBRATIONS\`):**
- Master IPMA JSON map: [`ipma_cal_map.json`](../data/ipma_cal_map.json) (`892 KB`, unified `SWP1`/`SWP4`/`SWP2`/`SWP3`/`SWP5`)
- CCM JSON map: `ccm_cal_map.json` (`42 KB`)
- Calibration inspector & CRC32 rebuilder: [`cal_tool.py`](../../tools/cal_tool.py)
- All 18 unpacked EyeQ3 ROMFS files: `eyeq3_romfs/etc/`
- Deep subsystem reports: [`calibration_swp1_host.md`](calibration_swp1_host.md), [`calibration_swp2_adas_blocks.md`](calibration_swp2_adas_blocks.md), [`calibration_eyeq3.md`](calibration_eyeq3.md), `sub_ccm_cal_analysis.md`

---

## 1. Executive Summary & Coverage Achievement

| Target Partition | Binary / Address Range | Active Payload | Prior Coverage | **Final Coverage** | Integrity / Checksum Algorithm (100% Bit-Exact Verified) |
|---|---|---:|---:|---:|---|
| **IPMA `SWP1`** (Host Cals) | `JX7T-14F398-AL` `0x00290000..0x0029FFFF` | 1,560 B | ~20% | **100.0%** (144 entries + 53 DTCs) | IEEE 802.3 CRC32 over `[0x0000..0xFFFC)` = **`0x14B7C47B`** (`GISF@0x0029FFF8`) |
| **IPMA `SWP4`** (VFP Customer + AHBC) | `JX7T-14F398-AL` `0x002A0000..0x002A39C8` | 14,784 B | ~15% | **98.4%** (90 vehicles + 9 regions) | IEEE 802.3 CRC32 over `[0x0000..0x39C4)` = **`0xB030B511`** (`GISF@0x002A39C0`) |
| **IPMA `SWP2`** (Autocode ADAS) | `JX7T-14F398-AL` `0x002A8000..0x002F7FFF` | 95,344 B | ~15% | **91.5%** (34/34 blocks, 411 LUTs, 599 xrefs) | IEEE 802.3 CRC32 over `[0x0000..0x4FFFC)` = **`0x2DA5EB21`** (`GISF@0x002F7FF8`) |
| **IPMA `SWP3`** (EyeQ3 ROMFS) | `N1BT-14F398-BA` `0xB1FD0000..0xB1FDD914` | 55,572 B | ~25% | **100.0%** (18/18 files + 2,516 DB recs) | **CRC-32/MPEG-2 (`init=0`)** GISF=`0xFE5F4026`, DirCRC=`0x09A9E20B`, FullCRC=`0x8613F8D3`, 18/18 files |
| **IPMA `SWP5`** (EyeQ3 PCW/IPB) | `N1BT-14F398-BA` `0xB1FE0000..0xB1FE0AE8` | 2,792 B | ~10% | **100.0%** (664/664 words) | **CRC-32/MPEG-2 (`init=0`)** over `[0x0000..0xAE4)` = **`0x32BBB275`** (`GISF@0xB1FE0AE0`) |
| **Overall IPMA Calibrations** | `JX7T-14F398-AL` + `N1BT-14F398-BA` | **170,052 B** | **20–25%** | **~94.5%** | **All 5 partitions + 20 inner CRCs verified & rebuildable (zero crypto/RSA)** |
| **FF4 CCM Calibrations** | `JX7T-14D049-AD` Cores 0/1/2 + `0x0137FFE0` | ~57,428 B | **60%** | **95%+** | **32-bit BE zero-sum modular word sum** (`0x92E9A028 + 0x6D165FD8 ≡ 0 mod 2³²`) |

> [!IMPORTANT]
> **Critical Naming Discovery in `Host_Calibration.c` (`0x0009BF60`):**
> The address order inside `JX7T-14F398-AL` is `0x00290000` (`SWP1` Host Cals) → `0x002A0000` (**`SWP4`** VFP Customer + AHBC Cals, CnC `40300023`) → `0x002A8000` (**`SWP2`** Autocode ADAS Cals, `"JX7T-14F398-AL"`). `Host_Calibration.c` verifies `0x002A0000..0x002A39C0` against `"SWP4 CRC is NOT valid"` and `0x002A8000..0x002F7FF8` against `"SWP2 CRC is NOT valid"`. Earlier notes had `SWP2` and `SWP4` addresses inverted; both labels and exact addresses are cited throughout this report.

---

## 2. IPMA RH850 Calibration Architecture (`JX7T-14F398-AL`)

### 2.1 `DE00` As-Built Selector Wiring (Binary-Verified)
Decompilation of `DID_DE00_Write_or_Decode` (`0x0003CD5E`), `FUN_0009c0de` (`0x0009C0DE`), `FUN_0009cf22` (`0x0009CF22`), and `FUN_0009d720` (`0x0009D720`) proves the exact byte-to-KAM-to-calibration selector chain (KAM Record 1 = 128 bytes):

| `DID 0xDE00` Field | KAM Rec 1 Offset | Valid Range | Calibration Tables Indexed |
|---|---:|---|---|
| **Byte 0** (`uStack_58`) | `+0x2E` | `0..255` | Module/config header byte |
| **Byte 1 — `VehicleType`** (`uStack_56`) | **`+0x3F`** | **`0..89`** (`0x00..0x59`) | 1. **`SWP4` `0x002A0088 + vt × 0x88`** (90-vehicle camera/chassis geometry table, `FUN_0009d720`)<br>2. **`SWP2` `BLK_01`** (3 vehicle groups × 4 = 12 records of 744 B, `FUN_0009c0de`)<br>3. **`SWP2` `BLK_10`** (4 LKA/LCA profiles of 2,636 B, `FUN_0009c0de`) |
| **Byte 5 `[7:4]` — `Region`** (`bStack_4b`) | **`+0x4A`** | **`0..8`** | 1. **`SWP4` `0x002A30FC + reg × 0xF8`** (9-region VFP AHBC sensitivity table, `FUN_0009cf22`)<br>2. **`SWP2` `BLK_27`** (8 regional AHB/Glare-Free records of 2,988 B for `Region 1..8`, `FUN_0009c0de`) |
| **Byte 5 `[3:0]` \| Byte 6 `[7:4]`** (`bStack_4a`) | `+0x4B` | `0..14` (`0x0E`) | Secondary vehicle/chassis sub-variant checked in `DE00` validation |

Override columns: setting `*(u32*)0x002A0084 = 1` forces `SWP4` Customer Cals to use Column 0 (`VT=0`); setting `*(u32*)0x002A30F4 = 1` forces `SWP4` AHBC Cals to use Column 0 (`Region=0`).

---

### 2.2 `SWP1` — Host MCU Calibration (`0x00290000..0x00290617`, 100.0% Mapped)
Full 144-entry byte-by-byte map in [`calibration_swp1_host.md`](calibration_swp1_host.md) and `swp1_cal_map.json`.

| Flash Range | Size | Type / Layout | Verified Function & Key Default Values |
|---|---:|---|---|
| `0x00290000..0x0029007F` | 128 B | Header | `+0x00`: GISF ptr `0x0029FFF8`; `+0x52`: CnC/version byte `0x0F` (`FUN_00045a1e`) |
| `0x0029008C..0x002900AB` | 32 B | `u16[16]` | 16-bin quantization table `[0, 25, 50, ..., 1000]` (`FUN_00023fe6`) |
| `0x002900BF..0x00290125` | 103 B | `i8[34]` + `u16[34]` | **NTC Thermistor LUT:** `-40 °C .. +125 °C` (5 °C step) ↔ 12-bit ADC `4018 .. 509` (`FUN_0002d1e4` → `EcuTU`) |
| `0x00290128..0x002902A7` | 384 B | `24 × 16 B` | **RH850 `ADCA0` Register Refresh Table** (`0xFFF20000..0xFFF20450`: `VCR0..15`, `ADCR`, `THCR`, `SFTCR`, `SMPCR`, `SGCR1`; `FUN_0002d362`) |
| `0x002902E8..0x0029032F` | 72 B | `u16` / `u8` | **Thermal/Heater/SPI/IPC Fault Thresholds:** NTC ADC `[300, 4090]`; ECU/VFP over-temp **`105 °C / 125 °C / 120 °C`** (`10 °C` hyst); heater ADC `[11, 2455]` & counters `21840/43680/65530`; ADCA0 mux `[1201, 3556]`; DTC heal/cap `127/255`; SPI/IPC debounce steps (`0x00290312..0x0029032D`); speed threshold **`30 km/h`** (`0x00290325`); ign stability `200` (`0x0029032F`) |
| **`0x00290330..0x002903EF`** | **192 B** | **`6 × 32 B` (256-bit masks)** | **Complete 53-DTC Control Masks** (see table below — enables **zero-code DTC suppression**!) |
| `0x00290428..0x00290463` | 60 B | `f32[15]` | Legacy/auxiliary voltage rails (`25.0, 5.0/5.5, 15.5, 10.0, 19.2/19.0, 5.48/5.7, 16.5/16.3, 9.5/9.95 V`); **`0x00290454` = `16.5 V`** active heater max (`FUN_0004623c`) |
| **`0x002904C4`** | 4 B | `f32` | **Camera Alignment Limit = `3.5°`** (`FUN_00089ff6`) |
| `0x00290504..0x0029055F` | 92 B | Struct + ASCII | Regulator ADC windows (`5V/1V2/1V8/Ch9`, `FUN_00034900`), VFP fault bitmasks (`0x0029051F..2F`), Part ID **`"DSNK3T-19H406-AA"`** (`0x00290530`, `FUN_00040676`) |
| **`0x00290560..0x0029056F`** | 16 B | `f32[4]` | **Active Battery Voltage Operating Window (`U3003-16/17`):** **`OV set 16.5 V / clr 16.0 V`**, **`UV set 9.0 V / clr 10.0 V`** |
| `0x00290580..0x002905FB` | 124 B | `14×8 B` + `3×4 B` | **VFP Fault Leaky-Bucket Filter Table** (inc/dec/limit/threshold per EyeQ3 fault channel) |
| `0x002905FC..0x00290617` | 28 B | `u8/f32/u16` | Gain bounds `[0.95, 1.05]` (`0x5FC..FE`), aux voltage `[5.1, 5.8 V]` (`0x600..04`), yaw limit `25.0` (`0x610`), **critical-latch heal timer `2000 ms`** (`0x612`) |

#### Six 256-Bit DTC Control Masks (`SWP1` `0x00290330..0x002903EF`)
| Mask Address | Set Bits | Referencing Function(s) | Purpose |
|---|---:|---|---|
| `0x00290330` | 96 | `FUN_00088662` | Subsystem / ADAS feature inhibition mask |
| `0x00290350` | 41 | `FUN_00034802`, `FUN_0003512a`, `FUN_000201f4` | Permanent ignition-cycle latch mask |
| `0x00290370` | 101 | `FUN_0003857a` → `FUN_0003500c` | NVM / Freeze-Frame snapshot storage mask |
| `0x00290390` | 43 | `FUN_000201f4` | Critical latch Group A (heals after `2000 ms` via `0x00290612`) |
| `0x002903B0` | 0 | `FUN_000201f4` | Critical latch Group B (all disabled) |
| **`0x002903D0`** | **245** | `FUN_0003489e`, `FUN_0003500c`, `FUN_0003512a`, `FUN_0003ba5c`, `FUN_00036f06` | **Master Fault Enable Mask** — clearing a bit here cleanly disables that DTC without touching RH850 code! |

---

### 2.3 `SWP4` — VFP Customer (90 Vehicles) & AHBC (9 Regions) Matrices (`0x002A0000..0x002A39C8`)

#### A. VFP Customer Vehicle Geometry Matrix (`0x002A0088`, stride `0x88` = 136 B, `VT = 0..89`)
Unpacked by `FUN_0009cb58` & `FUN_0009d33e` and transmitted over MESP SPI to EyeQ3 at boot. Fixed-point angles/ratios use **Q16 (`raw / 65536.0`)**. Full 90-vehicle JSON in `vfp_vehicletype_90.json`.

| `VT` | Flash Addr | Likely Ford Model | Width (`+0x08`) | Wheelbase (`+0x10`) | Steer Ratio (`+0x14`) | Cam Height (`+0x18`) | Arch Off (`+0x1C`) | Lat Off (`+0x28`) | Nominal Pitch (`+0x34`) | Bumper→Cam (`+0x38`) | Front Track (`+0x48`) | Hood/d4 (`+0x4C`) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `0 / 1` | `0x002A0088` | Fiesta Mk8 (`B479`) | 1,684 mm | 2,494 mm | 14.50:1 | 1,275 mm | 619 mm | 0 mm | `+0.56°` | 1,274 mm | 1,214 mm | 486 mm |
| `3` | `0x002A0220` | Puma (`BX726`) | 1,764 mm | 2,588 mm | 15.20:1 | 1,348 mm | 626 mm | 0 mm | `+0.56°` | 1,096 mm | 1,321 mm | 406 mm |
| `6` | `0x002A03B8` | Mustang (`S550` LHD) | 1,895 mm | 2,719 mm | 15.88:1 | 1,241 mm | 505 mm | `+77 mm` | `0.00°` | 1,760 mm | 1,550 mm | 500 mm |
| **`7`** | **`0x002A0440`** | **Focus Mk4 Hatch/Sedan (`C519`)** | **1,791 mm** | **2,700 mm** | **14.50:1** | **1,328 mm** | **631 mm** | **0 mm** | **`-0.55°`** | **1,481 mm** | **1,220 mm** | **612 mm** |
| **`17`** | **`0x002A0990`** | **Focus Mk4 Variant 2 (`C519`)** | **1,788 mm** | **2,700 mm** | **14.50:1** | **1,313 mm** | **631 mm** | **0 mm** | **`-0.57°`** | **1,481 mm** | **1,220 mm** | **612 mm** |
| **`32`** | **`0x002A1188`** | **Focus Mk4 Wagon/ST (`C519`)** | **1,788 mm** | **2,700 mm** | **14.50:1** | **1,313 mm** | **631 mm** | **0 mm** | **`-0.48°`** | **1,481 mm** | **1,443 mm** | **593 mm** |
| `38 / 39` | `0x002A14B8` | Kuga Mk3 / Escape (`CX482`) | 1,799–1,805 mm | 2,710 mm | 15.52–16.25:1 | 1,462–1,508 mm | 651–708 mm | `-13..-23 mm` | `+0.59°..+1.71°` | 1,477–1,594 mm | 1,204–1,242 mm | 592–608 mm |
| `59 / 60` | `0x002A1FE0` | Bronco Sport (`CX430`) | 1,824 mm | 2,670 mm | 16.47:1 | 1,453–1,470 mm | 642 mm | `+78 mm` | `+0.91°..+1.06°` | 1,301 mm | 1,395 mm | 575 mm |
| `14 / 15` | `0x002A07F8` | Edge / Mondeo (`CD4`) | 1,890–1,891 mm | 2,848 mm | 15.10:1 | 1,474–1,529 mm | 655–700 mm | 0 mm | `+0.47°..+0.87°` | 1,283–1,610 mm | 1,337–1,408 mm | 513–606 mm |
| `5 / 8 / 9` | `0x002A0330` | Transit / F-Series | 1,960–2,043 mm | 3,076–3,683 mm | 18.50:1 | 1,709–1,716 mm | 790–809 mm | 0 mm | `+1.73°..+2.34°` | 1,702 mm | 1,369–1,608 mm | 672–774 mm |

> **Wheel-Arch Height Override (`FUN_0009cb58`):** If wheel-arch heights (`uStack_bc`, `uStack_ba` in KAM) are non-zero, IPMA computes `camHeight = 0.5*(front + rear) + hOff (+0x1C) + trim`; otherwise it falls back directly to `camHeight (+0x18)`. Left/Right edge offsets are computed as `width/2 ± cam_lat_off (+0x28)`.

#### B. VFP AHBC Sensitivity Matrix (`0x002A30FC`, stride `0xF8` = 248 B, `Region = 0..8`)
Unpacked by `FUN_0009cf22` (44 fields → `cads4_ahbc_sensitivity_parameters_t`) & `FUN_0009caa2` (10 fields):
- **Common Baseline (all regions):** Delay timers `+0x10..+0x1C` = **`0.30 s, 0.20 s, 8.00 s, 6.00 s`**; detection/intensity params `+0x20..+0x2C` = **`200, 250, 50, 80`**; hold timers `+0x30..+0x60` = **`700, 2000, 2000, 200, 500, 700, 1200, 2000, 2000, 1000, 500 ms`**; hysteresis gains `+0x68..+0x74` = **`1.60, 2.00, 1.60, 2.00`**; speed gate `+0xA4` = **`50.0`**, breakpoints `+0xB0..+0xB8` = **`4.5, 12.5, 30.0`**, activation speed `+0xD8/+0xDC` = **`10.80 m/s` (`38.9 km/h`)**.
- **Exact Regional Differences (only 4 functional fields vary across `Region 0..8`):**
  - `+0x04` (Q16): **`0.300`** for **Region 1** (North America); `0.000` for Regions `0, 2..8`.
  - `+0x94 / +0x98 / +0xAC`: **`130 / 150 / mode=1`** for **Region 2** (special/Asia-Pacific glare rules); **`5 / 120 / mode=2`** for Regions `0, 1, 3..8`.

---

### 2.4 `SWP2` — Autocode ADAS Calibration (`0x002A8000..0x002BF470` → RAM `0xFEF00000..0xFEF07228`)

At boot, **`FUN_0009c0de` (`Autocode Calibration Copy`)** copies 33 of the 34 TLV-headered sub-blocks from Flash `0x002A808C..0x002BF470` into RH850 Retention RAM **`0xFEF00000..0xFEF07228`** (29,224 B; `BLK_03` stays Flash-only). Every Simulink Autocode function (running at 40 Hz `0.025 s` or 20 Hz `0.05 s`) reads directly from `0xFEF0xxxx` and from **411 Simulink 1D/2D LUT descriptors** in `.rodata` (`0x0001E000..0x0001FA00`).

#### Complete 34-Block `SWP2` Subsystem Map
| Block | Flash Range | Retention RAM | Size | LUTs | Code Range | ADAS Subsystem & Headline Calibration Parameters |
|---|---|---|---:|---:|---|---|
| **BLK_01** | `0x002A808C..0x002AA36C` *(12×744 B)* | `0xFEF00130` | 744 B | 6 | `0x00026BCE..0x000CC876` | **Vehicle-Variant Corridor Width & 3-Target Fusion Selection:** Curve radius `[0..1000 m]` → narrow `[2.1..1.3 m]` / wide `[3.0..1.0 m]` corridors; 12 variants (`+0x004` ID `1..12`), filter timers `1000 ms` (`v3: 300..600 ms`). |
| **BLK_02** | `0x002AA36C..0x002AC990` | `0xFEF00418` | 9,764 B | **108** | `0x000CC980..0x000E06D4` | **ACC Longitudinal, Cut-In, Headway & Curve-Speed Controller:** Max accel `[2.5..0.6 m/s²]` vs `[0..55 m/s]`; decel floor `[-0.1, -5.0, -5.0, -3.5, -3.5 m/s²]`; hard brake clamp `-5.0 m/s²`; eleven 5×7 Gap×Speed maps. |
| **BLK_03** | `0x002AC990..0x002B3BD4` | *Flash-only* | 29,252 B | *5×3D* | `0x000DD2D8..0x000DFE8A` | **ACC 3D Accel/Decel Command Maps (`5 × f32[13][11][10]`, Gaps 1–5):** `dV [-25..+14 m/s]` × `time-gap [0..6 s]` × `v_ego [0..55 m/s]` → **`[-7.9, +3.05] m/s²`**; shared 5-bar gap axis `[1..5]` at `0x002B39DC`. |
| **BLK_04** | `0x002B3BD4..0x002B3C38` | `0xFEF02A3C` | 100 B | 1 | `0x000E0690..0x000E0B9E` | **ACC/AEB Decel Ramp & Discrete Gap Presets:** Min decel `-10.0 m/s²`, comfort `-1.0 m/s²`; nominal discrete headway `[2.77, 3.16, 3.39, 3.65]`. |
| **BLK_05** | `0x002B3C38..0x002B3CB8` | `0xFEF02AA0` | 128 B | 1 | `0x000E11CC..0x000E2498` | **ACC/AEB Master Output Arbitrator & CAN Mux:** 10 mode-override selectors (`0xFEF02AAC..B5` = `1`), `4.0/6.0 s` hold timers, speed curve `[0..60 m/s] → [20..150]`. |
| **BLK_06** | `0x002B3CB8..0x002B3E68` | `0xFEF02B20` | 432 B | 1 | `0x000E2F0E..0x000E5754` | **ACC/AEB Braking FSM & Stop&Go Hold:** Tiered decel limits **`-3.0, -3.5, -5.0, -7.0, -9.0, -12.0 m/s²`**; AEB speed-decel cap `[-12.0 m/s² ≤28 m/s → -4.0 m/s² ≥31 m/s]`. |
| **BLK_07** | `0x002B3E68..0x002B3F28` | `0xFEF02CD0` | 192 B | 2 | `0x000E59AC..0x000E66EC` | **Driver Override & Dynamic Inhibit:** Accel pedal override **`50% (≤35 km/h) → 70% (≥40 km/h)`** (secondary `25%`), steer angle **`138°`**, lateral accel **`2.95 m/s²`**. |
| **BLK_08** | `0x002B3F28..0x002B4094` | `0xFEF02D90` | 364 B | 0 | `0x000E68D6..0x000EBA30` | **ACC/AEB Availability & Fault-Inhibit Supervisor:** 16 byte-packed fault-inhibit mask selectors (`0xFEF02E88..97`, ABS/ESP/EPB/door/yaw/sensor faults). |
| **BLK_09** | `0x002B4094..0x002B4164` | `0xFEF02EFC` | 196 B | 9 | `0x000E2F5A..0x000FF718` | **Ego Driving Corridor Width:** Speed `[0..150 m/s]` → wide corridor **`[2.4..3.4..3.0 m]`**, narrow corridor **`[2.0..2.6..2.4 m]`**. |
| **BLK_10** | `0x002B4164..0x002B6A94` *(4×2,636 B)* | `0xFEF02FC0` | 2,636 B | **25** | `0x00106702..0x0011B6A6` | **LKA / LDW / LCA Lateral Envelope & Steering Assist (4 Profiles):** Lane width `[2.6..3.4 m]` → LKA offset `[0.10..0.28 m]`, outer `[-0.80 m]`, inner `[-0.10..+0.05 m]`, LCA `[0.25..0.55 m]`; speed curves `[0..180 km/h]`, suppression `[72..180 km/h]`. *(All 4 profiles identical except profile ID `1..4` at `+0x65C`.)* |
| **BLK_11** | `0x002B6A94..0x002B6B04` | `0xFEF03A0C` | 112 B | 1 | `0x000ECD1E..0x000ECE42` | **Target Quality & Persistence Filter:** Activation step gate `≥20 m/s` (`72 km/h`). |
| **BLK_12** | `0x002B6B04..0x002B6F88` | `0xFEF03A7C` | 1,156 B | 14 | `0x000ED94C..0x000F2936` | **100 ms Road Curvature & Range Attenuation:** Tight/mid/far curve radius `[50..1000 m]`, speed `[0..70 m/s]` → gain `[1.0..0.278]`, curvature `[0..0.015 1/m]` → `[1.0..0.65]`. |
| **BLK_13** | `0x002B6F88..0x002B72A0` | `0xFEF03F00` | 792 B | 1 | `0x000F8002..0x000F9F90` | **Ego-Motion Bicycle Dynamics & Steer/Yaw Kalman Estimator:** 3× Kalman covariance/gain matrices + sensor extrinsics rotation matrix. |
| **BLK_14** | `0x002B72A0..0x002B72DC` | `0xFEF04218` | 60 B | 0 | `0x000F489A..0x000F7DBE` | **Track Persistence & Collision Debounce:** 5-sample shift-register persistence counts & 2×2 transform scalars. |
| **BLK_15** | `0x002B72DC..0x002B7344` | `0xFEF04254` | 104 B | 0 | `0x000F2F64..0x000FB904` | **Sensor-to-Ego Relative Trajectory Transform:** Transform matrices & kinematic clamps `[-100..100]`, `[-200..200]`. |
| **BLK_16** | `0x002B7344..0x002B73C4` | `0xFEF042BC` | 128 B | 5 | `0x000F332C..0x000FB4F6` | **AEB/FCW Collision TTC & Predicted Lateral Miss:** Bias `[-5.0, -5.0, -2.5, 0..0]`, TTC & lateral miss (`y + TTC*vy`) gates `[25.0, 2.0, -17.7, 1.5, 1.5]`. |
| **BLK_17** | `0x002B73C4..0x002B7760` | `0xFEF0433C` | 924 B | 6 | `0x000FBC58..0x000FC432` | **FCW/AEB Warning Grids & Stopping Distance:** Low-speed/pedestrian 8×8 grid `[5..25 km/h]`, 13×3 Stage-1/2 TTC×Sensitivity `[1,2,3]` grids; stopping dist `[0..56 m/s → 0..139 m]`. |
| **BLK_18** | `0x002B7760..0x002B7BC0` | `0xFEF046D8` | 1,120 B | 14 | `0x000FC506..0x000FF976` | **AEB/FCW Dual-Channel Target Kinematics & TTC Margins:** Range clamp `[0..255 m]` (`20 m` offset), decel tiers `[-2.5 .. -0.2 m/s²]`, speed-indexed `[35..140 km/h]` distance/TTC LUTs. |
| **BLK_19** | `0x002B7BC0..0x002B8018` | `0xFEF04B38` | 1,112 B | 7 | `0x000FFA1C..0x0010270E` | **AEB/FCW Braking Demand Stages & Yaw Inhibit:** Partial AEB **`[-7.5, -7.0, -6.0, -6.0 m/s²]`**, Full AEB **`[-9.0, -8.5, -8.0, -7.5 m/s²]`**, decel gate `-3.6 m/s²`, 3 sensitivity speed cutoffs `~55/70/90 km/h`, low-speed steer inhibit `≤10 m/s` (`36 km/h`). |
| **BLK_20** | `0x002B8018..0x002B80CC` | `0xFEF04F90` | 180 B | 3 | `0x00102824..0x001031B0` | **AEB/PCA Object Classification & Weighting:** Target class enums `[2, 2, 1]`, class confidence LUTs `[20, 20, 40, 40, 60, 100, 0]`. |
| **BLK_21** | `0x002B80CC..0x002B8134` | `0xFEF05044` | 104 B | 0 | `0x0011BB80..0x0011F9EC` | **TSR Sign Code Filtering & Cancel Timer:** Filters 19 sign codes + 9 supplementary rules; **end-of-restriction cancel hold = `3.0 s`** (`0xFEF05050`, 120 ticks @ 40 Hz). |
| **BLK_22** | `0x002B8134..0x002B8160` | `0xFEF050AC` | 44 B | 0 | `0x0011FF40..0x00121400` | **TSR Persistence Timers & HMI Marshaling:** Primary drop = **`10.0 s`**, re-arm cooldown = **`10.0 s`**, secondary hold = **`10.0 s`**, end-of-restriction transition = **`4.0 s`**, min latch speed = **`3.5 m/s` (`12.6 km/h`)**. |
| **BLK_23** | `0x002B8160..0x002B842C` | `0xFEF050D8` | 716 B | **48** | `0x00125508..0x00128754` | **LKA/LCA Lateral Intervention Gates & Override Debounce:** Override max speed **`22.5 m/s` (`81 km/h`)**, yaw/steer override **`0.32 rad/s` (`18.3 °/s`)**, debounce **`0.8 s`**; 48 L/R/zone LUTs (stepped at `30 & 50 km/h`). |
| **BLK_24** | `0x002B842C..0x002B8804` | `0xFEF053A4` | 984 B | **55** | `0x00124F9C..0x00130386` | **LKA/LCA TLC Corridor Envelope & Lateral Torque/Accel Limits:** Corridor half-width margin **`1.05 m`**, clamp `±20.0`, latch debounce `1.0 s`, cooldown `0.3 s / 2.0 s`, hold `0.06 s`, 55 L/R envelope LUTs. |
| **BLK_25** | `0x002B8804..0x002B896C` | `0xFEF0577C` | 360 B | 3 | `0x0012993A..0x0012ECAC` | **LKA/LCA Mode Arbitration (`0..5`) & Curve-Distance Gate:** Integrates distance while `|yaw_rate| ∈ [2.0, 10.0] °/s` against **`15.0 m`** threshold. |
| **BLK_26** | `0x002B896C..0x002B89F8` | `0xFEF058E4` | 140 B | 0 | `0x00139706..0x00139DAC` | **LKA/LCA Corridor, Turn-Radius & Torque Inhibit:** Corridor `±5.0 m`, max torque/rate `1150.0`, `0.3 s` & `4.0 s` timers, 10-step shift registers. |
| **BLK_27** | `0x002B8A04..0x002BE764` *(8×2,988 B)* | `0xFEF05970` | 2,988 B | **31** | `0x001403C6..0x0015FCDE` | **AHB / Glare-Free High Beam 8-Region Matrix (`Region 1..8`):** 24 × `1D(36)` `u16` delay LUTs (`100..25,000 ms` across `5..180 km/h`), detection distance `[0..200 km/h → 50..400 m]`; V2/V3/V4/V8 customize 33 spans (426 B). |
| **BLK_28** | `0x002BE764..0x002BE948` | `0xFEF0651C` | 484 B | 3 | `0x001039C0..0x00105DA8` | **IACC / ISA / Speed Limiter Speed Gates:** Metric max **`55.555 m/s` (`200 km/h`)**, Imperial max **`53.645 m/s` (`120 mph`)**, Metric min **`8.333 m/s` (`30 km/h`)**, Imperial min **`8.94 m/s` (`20 mph`)**, highway **`130 / 150 km/h` (`100 mph`)**, match tol `0.1 m/s`. |
| **BLK_29** | `0x002BE948..0x002BF078` | `0xFEF06700` | 1,840 B | **20** | `0x001305DA..0x00138A00` | **LCA / TJA Lateral Path 4-State Kalman Filter (20 Hz):** 8 speed-scheduled Kalman gain LUTs across `[0, 18, 30, 60, 100, 160, 200]`, innovation clamps `[2.0, 0.25, 1.0, 0.5]`. |
| **BLK_30** | `0x002BF078..0x002BF180` | `0xFEF06E30` | 264 B | 0 | `0x0016049C..0x00167664` | **Glare-Free High Beam 6-Slot Light-Source Zone Arbitrator:** Classifies 6 tracked light sources into 3 zones around **`±7.0°`** (`0xFEF06E64/68`), wraparound `32000.0`. |
| **BLK_31** | `0x002BF180..0x002BF1E4` | `0xFEF06F38` | 100 B | 0 | `0x00121430..0x001235CA` | **DAS / Assist 4-State Hysteresis Monitor:** Threshold **`60.0`**, hysteresis **`10.0`**, debounce `16` cycles. |
| **BLK_32** | `0x002BF1E4..0x002BF23C` | `0xFEF06F9C` | 88 B | 0 | `0x0012361E..0x00124556` | **LDW / DAS Lane Departure Warning:** Min active speed **`22.352 m/s` (`80.4672 km/h` = `50.0 mph`)**, low-speed hyst **`2.778 m/s` (`10 km/h`)**, max heading **`0.2618 rad` (`15.0°`)**, persistence `[7, 15]` ticks. |
| **BLK_33** | `0x002BF23C..0x002BF460` | `0xFEF06FF4` | 548 B | 4 | `0x0013A228..0x0013E478` | **3-Track Kinematic Trajectory Predictor:** Cubic clothoid predictor (`1.8 m` half-lane width, speed LUTs `[10, 15, 20 km/h]` & `[0, 13, 30 m/s]`). |
| **BLK_34** | `0x002BF460..0x002BF470` | `0xFEF07218` | 16 B | 0 | `0x000FA3E8..0x000FACD6` | **3-Track Sensor Source Bank Switch Mux:** Bank selector `0xFEF07224 = 0`, flags `[1, 4, 8]`. |

---

### 2.5 Calibration CRC32 Verification & Rebuild Tool (`cal_tool.py`)
[`cal_tool.py`](../../tools/cal_tool.py) was tested on both stock binaries and mutated test images (roundtrip bit-flip → `[FAIL]` → `fix-crc` → `[PASS]`):

```powershell
# Verify all 3 RH850 sub-blocks (SWP1, SWP4@0x2A0000, SWP2@0x2A8000)
python ff4_ipma_cal_tool.py verify JX7T-14F398-AL_b0_00290000.bin

# Inspect Focus Mk4 (VT=7) geometry, Region 0 AHBC, and all 34 Autocode blocks
python ff4_ipma_cal_tool.py inspect JX7T-14F398-AL_b0_00290000.bin --vt 7 --region 0 --blocks

# Recompute all 3 IEEE CRC32s after editing any RH850 calibration parameter
python ff4_ipma_cal_tool.py fix-crc edited_cal.bin -o edited_cal_fixed.bin

# Verify EyeQ3 SWP3 (GISF + DirCRC + FullCRC + 18/18 ROMFS files) & SWP5
python ff4_ipma_cal_tool.py verify-eyeq3 N1BT-14F398-BA_b0_B1FD0000.bin N1BT-14F398-BA_b1_B1FE0000.bin
```

---

## 3. EyeQ3 Calibration (`N1BT-14F398-BA`: `SWP3` ROMFS + `SWP5` Tables)

All 18 files are extracted with verified per-file CRCs into `eyeq3_romfs/etc/`. Complete parameter breakdown in [`calibration_eyeq3.md`](calibration_eyeq3.md).

### 3.1 `SWP3` ROMFS (`0xFA77FA77`) & All 4 Verified CRC-32/MPEG-2 (`init=0`) Layers
1. **Per-file CRC** (`entry + 0xEC`): `CRC-32/MPEG-2(init=0)` of each file's raw bytes — **18/18 MATCH**.
2. **ROMFS Directory CRC** (`0xB1FD0088` = `0x09A9E20B`): `CRC-32/MPEG-2(init=0)` over `[0x008C : 0x12A0]` — **EXACT MATCH**.
3. **ROMFS Full Data CRC** (`0xB1FD0090` = `0x8613F8D3`): `CRC-32/MPEG-2(init=0)` over `[0x0094 : 0xD90C]` — **EXACT MATCH**.
4. **Outer `GISF` Footer CRC** (`0xB1FDD910` = `0xFE5F4026`): `CRC-32/MPEG-2(init=0)` over `[0x0000 : 0xD910]` — **EXACT MATCH** (same algorithm for `SWP5` `0xB1FE0AE4` = `0x32BBB275`).

### 3.2 Camera Sensor, Lens & Alignment Bounds
- **CMOS Imager (`meio.cfg` `[CMR1]`, `HRCCParams.txt`):** `APTINA_A1000`, `1280 × 960` active (`1280 × 969` window), `16-bit`, `60 fps` (`MEST.cfg`), `74.25 MHz` pixel clock, `10 MHz` SPI `MESTP`, `2 Mbps` UART `MEUTP`, 7 EDR blackboxes (`0xB1D60000..0xB1FB0000`).
- **Active Lens (`camera.conf`, `lens.conf`, `SFM.cfg`):** **`lens = 4067`** (`f = 365` L0 / `730` SFM, `warpCenter = (640, 480)`, `K1 = 4.7789e-4`, `K2 = 4.6942e-4`, `K3 = 7.5401e-4`, `f/1.6`, **`~82.5°` HFOV**). *(10 other lenses including `DSL202` `f=260` are stored as inactive profiles.)*
- **Alignment Acceptance Envelope (`camera.conf`, `TAC2.conf`):**
  - `minHorizon = -40 px`, `maxHorizon = +110 px` (`-6.3°..+17.3°` at L0 or `-3.1°..+8.6°` at 1280p)
  - `minYaw = -70 px`, `maxYaw = +70 px` (`±10.9°` L0 / `±5.5°` 1280p)
  - `maxRoll = 0.1 rad` (**`5.73°`**), `tac2_max_foe_angle = 6°`, `tac2_pattern_matching_threshold = 0.65`.

### 3.3 EyeQ3 ADAS Configs, `paramVerification.db` & `SWP5` Float32 Map
- **`paramVerification.db` (24 B hdr + gzip → 73,660 B, 14 sections, 2,516 records):** Exact-value ASIL baseline locking `camera.conf` (`lens=4067`), `lens.conf` (`f=365`), `meio.cfg`, `MEST.cfg` (`deviceEyeQ_errorPolicy=3`), `IPB.conf` (`setA/B/C/E/F/G` — reveals stricter `setE/F/G` locks: `AEB_maxSteeringAngle=7°`, `AEB_maxYawRate=6`, `FCW_overlapThreshold=0.3`, `Brake1/2/3_Max_Deceleration=-16`), and `PCW.conf` (`L1/L2` only: `PCW_brake_request_deceleration=4 m/s²`, `MaxTTCThreshAtNight=1.2/5 s`).
- **Feature Thresholds:**
  - **AHB/HLB & Light Conditions (`LCParams.cfg`, `hlb.conf`):** `brightnessThreshold=0.3675`, `hysteresis=0.192`, `minEgoSpeed=3 m/s`, 7 ROIs (`Y ∈ [-90, +60]` at L2); dusk delay & taillight clustering in `hlb.conf`.
  - **TSR / SLI (`TSRApp.conf`, `sliHMI.conf`):** Traffic-light & STOP-sign TTC/decel warning thresholds + SLI min/max display hold times & max distance persistence.
  - **`SWP5` (`0xB1FE0080..0xB1FE0AE0`, 664/664 words mapped):**
    - `w0..w4`: Header (`1`, `0x64010101`, `5000`, `0`, `0`).
    - `w5..w300` (**`4 × 74` words**): Compiled **`PCW L1..L4`** (Pedestrian/Cyclist Collision Warning) structs (`TTC_kneePoints`, `speed_kneePoints = [2.78, 5.56, 8.33, 16.67 m/s]` = `10/20/30/60 km/h`, `11.11/22.22 m/s` = `40/80 km/h`, `currSide`/`predSide`/`crossingExpand`/`Ay`/`bicycle*`).
    - `w301..w663` (**`3 × 91 + 90` words**): Compiled **`IPB setD..setG`** (Vehicle FCW/AEB) structs (5×5 `vEgo/vRel` additive grids, `setD` `maxSpeed=100`, `setE` `maxSpeed=24 m/s` / `maxDist=30 m`, `setF/G` `maxSpeed=36 m/s`, `deceleration_reduction=[1.2, 0.6, 0.2]`, `MEDIUM/NEAR/FAR_TTC_TABLE`).

### 3.4 Focus Mk3.5 (`C346`) Windshield & Geometry Retrofit Tuning Guide
Comparing Focus Mk4 (`C519`, `VT=7` in `SWP4` `0x002A0440`) against Focus Mk3.5 (`C346`):

| Parameter | Focus Mk4 (`VT=7` Default) | Focus Mk3.5 (`C346`) | Action Needed for Mk3.5 Retrofit |
|---|---:|---:|---|
| Vehicle Width | `1,791 mm` | `~1,823 mm` (`+32 mm`) | Optional: tweak `+0x08` (`0x002A0448`) or leave `VT=7` (16 mm/side is negligible for TSR/AHB/LDW). |
| Wheelbase | `2,700 mm` | `2,648 mm` (`-52 mm`) | Optional: update `0x002A0450` to `2648` for sharper yaw/path prediction (recompute `SWP4` CRC32). |
| Camera Mounting Height | `1,328 mm` (`VT=17`: `1,313 mm`) | `~1,280–1,320 mm` | **Within 10–40 mm** (already matches `VT=17` `1,313 mm`!). Or update `0x002A0458` + fix CRC32. |
| Bumper-to-Camera Dist | `1,481 mm` | `~1,420–1,480 mm` | Matches closely; radar (`useRadarDistanceForCIPV: true`) dominates longitudinal range when CCM is paired. |
| Windshield Pitch / Bracket Angle | `-0.55°` nominal | Depends on custom Mk3.5 bracket | **Automatic via `SPC`/`TAC`!** As long as physical bracket pitch is within `-3.1°..+8.6°` (`-40..+110 px`), yaw within `±5.5°`, roll within `±5.7°` (`0.1 rad`), and `RH850` limit `±3.5°` (`0x002904C4`), dynamic calibration (`SPC`) compensates automatically. |
| Hood / Wiper Clearance | `HRCCParams` AEC `Y_max=+32` (960p), `LCParams` `Y_max=+60` (L2) | Must stay clear of ROIs | Mount bracket high enough that Mk3.5 hood & wiper rest sit below the lower AEC/LC ROI boundary; wire camera heater (`≤5 A`) or mask heater DTC bits in `SWP1` `0x002903D0` to prevent shroud fogging & `C1001-97`. |
| **EyeQ3 `SWP3`/`SWP5`** | `N1BT-14F398-BA` | — | **Leave `SWP3`/`SWP5` unmodified** (`paramVerification.db` verifies exact EyeQ3 defaults). All vehicle-specific tuning belongs in `DE00` (`VT=7/17`) + optional `SWP4`/`SWP1` edits via `ff4_ipma_cal_tool.py fix-crc`. |

---

## 4. FF4 CCM 77 GHz MRR Calibration Map (`JX7T-14D049-AD`, 95%+ Mapped)

Full tables & script in `sub_ccm_cal_analysis.md`, `ccm_cal_map.json`, and `analyze_ccm_cals.py`.

### 4.1 Flash→SRAM Calibration Layout & Zero-Sum Checksum (`U3000-41`)
- **Boot Copy (`FUN_01000000`):** Core 0 `.data`/Cal (`0x010282EA..0x01028BB9` → `0x40000008`, 2,256 B); Core 1 DSP/Chirp Cal (`0x0113B800..0x01142EDF` → `0x40108000`, 30,432 B) + Flash DSP LUTs (`0x01102400..0x01103FFF`, 7,168 B) & SPT Descriptors (`0x01104C00..0x01106D0F`, 8,464 B); Core 2 Tracker/Alignment/MMIC Cal (`0x01251800..0x01253B8F` → `0x40150000`, 9,104 B).
- **Application Checksum (`U3000-41`, `FUN_010061F6`/`FUN_0100738C`):** 32-bit Big-Endian modular word sum over `0x01000000..0x0137FFDF` (`0x92E9A028`) + stored complementary word at **`0x0137FFE0` (`0x6D165FD8`)** = **`0x00000000 mod 2³²`** (100% verified). Updating any CCM flash byte requires setting `*(be_u32*)0x0137FFE0 = (-sum_u32) & 0xFFFFFFFF`. (`0x0137FFE8` = `0xDC73` is whitelisted for UDS `0x23`.)

### 4.2 Radar Mounting Geometry, `0xDE00[0]` 48-Variant Table & FoV/Track Scaling
- **`DID 0xDE00[0]` (`0x00..0x2F`, `FUN_010142FC` / `FUN_01007868`):** Indexes four 256-byte flash tables (overridable live by CAN `0x008` in `FUN_0100D394`):
  - **Mounting Orientation / Flip (`0x0102848E`):** `0` (flipped; reverses `DID 0xFD09` LUT `0x1E - idx`) for variants `0x05, 0x0B, 0x0C, 0x12..0x16`; `1` (normal) for all others (`0x00..0x04, 0x06..0x0A, 0x0D..0x11, 0x17..0x2F`).
  - **Vertical Alignment Bounds (`0x0102858E` min / `0x0102868E` max, `s8` `Q4 deg = 0.0625°/LSB`, triggers `B1432-78`):** `[-1.5°, +1.5°]` (most variants), `[-2.0°, +1.0°]` (`0x01, 0x02, 0x19`), or `[-1.0°, +1.0°]` (`0x05, 0x08, 0x09, 0x12..0x18`); nominal offset (`0x0102878E`) = `0.0°`.
  - **Mounting Offset DIDs:** `DID 0xFD06` (5 B: `2×s8 [-100,100]`, `2×u8 [0,160]`, `u8`) & `DID 0xFD08` (2 B `s16 [-100,100]`) → Core 2 IPC `0x6F4..0x700`.
- **64-Track CAN `0x120..0x15F` Exact Scaling (`FUN_0100DEB4`):**
  - **Range (14-bit):** `0.015625 m/LSB` (`1/64 m`), `[0.0, 255.984] m`
  - **Range-Rate (14-bit):** `0.015625 m/s/LSB`, offset `-128.0 m/s` (`0x2000 = 0`), `[-128.0, +127.984] m/s`
  - **Azimuth (14-bit):** `π / 8192 rad/LSB` (`0.02197266 °/LSB`), zero = `8193 (0x2001)`
  - **Aux/RCS (7-bit):** `1.0/LSB`, offset `-64` (`[-64, +63]`)
- **FoV & Elevation Limits (Core 2):** Tracker azimuth gate **`±45.0°`** (`FUN_0121E89A`); alignment beam **`[-40.0°, +60.0°]`** (`FUN_0121A290`); HIL/service FoV **`±55.0°`** (`FUN_012160E0`); elevation peak reject **`±12.03°`** (`±0.21 rad`, `FUN_0121F1E8`) & consistency **`±10.0°`** (`±0.1745 rad`, `FUN_0121F310`); 64-entry spatial FFT `arcsin(k/32)` LUT at `0x01251F3C..0x01252038`.

### 4.3 Alignment Tolerances, Blockage, Overtemp, Voltage & 77 GHz RF Thresholds
| Subsystem / DTC | Flash Address (or Function) | Exact Verified Thresholds |
|---|---|---|
| **Horizontal Alignment (`B142E-78`)** | `0x0102846A` (`RAM 0x40000188`) | **`±3.000°`** (`0x0C00 >> 6 = 48 Q4 deg`); NVM update deadband **`0.0996°`** (`0x66/1024`, `FUN_0100B490`); DID `0xA003/0xA220` scale `0.1 °/LSB`. |
| **Auto-Align & Service `0x0304`** | Core 2 `FUN_0121A290` (51-param struct) | Normal auto-align: **`v ≥ 17.5 m/s` (`63.0 km/h`)** & **`|v·yaw| < 1.0 m/s²`**; Mode 3: **`13.5 m/s` (`48.6 km/h`)**; Service `0x0304`: **`v ≥ 4.75 m/s` (`17.1 km/h`)** & **`|yaw| < 0.01745 rad/s` (`1.0 °/s`)**. |
| **Blockage (`C1A67-97`)** | `0x01251C88..A3` & `FUN_0121CE48` | Dual detector: (1) RF gain (`0x28`, latch `10,000` cycles); (2) clutter attenuation (`0x2A`: init `1536`, trigger `< 896`, active when `v > 5.0 m/s`, `20..130 m`, `±40°`, `> 60` scans, `> 10` dets, latch `20,000` cycles). |
| **Over-Temperature (`C1A67-98`)** | `0x010283CC`, `0x010283F0..F6` | Rail fault **`+116.0 °C`**; Sensor 1 set **`+116.0 °C`** / clr **`+85.0 °C`**; Sensor 2 set **`+131.0 °C`** / clr **`+100.0 °C`** (1,000-cycle debounce). |
| **Battery Voltage (`U3003-16/17`)** | `0x010288AA..E5` (`FUN_01004B28`) | Ch1 (`U3003-16/17`): **UV `9.00 / 10.00 V`**, **OV `16.50 / 16.00 V`**; Ch0 ECU op: **UV `5.80 / 6.80 V`**, **OV `16.50 / 16.00 V`**; Ch2 CAN-inhibit: **UV `5.50 / 5.70 V`**, **OV `20.00 / 19.80 V`**. |
| **77 GHz MMIC / VCO / Chirps** | `0x010283C8..E6`, `0x01140C64..88` | VCO `76.435..76.840 GHz`, `Vtune [0.50, 4.50 V]`, sensitivity `[0.75, 5.1]`, IIR `0.05`; **10 Core 1 FMCW chirp frequencies** spanning **`76.005..76.995 GHz`**; 4 FEE DFlash NVM blocks (`0x01028B22..85`). |
