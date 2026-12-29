# Track 4 — EyeQ3 Calibration Analysis (`SWP3` ROMFS + `SWP5` Parameter Tables)

**Scope & Primary Sources Analyzed:**
- `IPMA\extracted\N1BT-14F398-BA_b0_B1FD0000.bin` (`SWP3`, 55,572 bytes, flash base `0xB1FD0000`)
- `IPMA\extracted\N1BT-14F398-BA_b1_B1FE0000.bin` (`SWP5`, 2,792 bytes, flash base `0xB1FE0000`)
- `RE_TRACK4_CALIBRATIONS\eyeq3_romfs\_manifest.json` and all 18 unpacked files in `eyeq3_romfs\etc\`
- `RE_TRACK4_CALIBRATIONS\swp5_dump.txt` (664 words, `0xB1FE0080..0xB1FE0AE0`)
- Cross-referenced against RH850 host strings in `N1BT-14F397-AA_b0_00010000.bin` (`VFP_Cals.c`, `mesp_manager.c`, `vision_alignment.c`, `power_mode_manager.c`) and `N1BT-14F397-BA_b0_B0000000.bin` (`0xB001DE08` partition descriptor).

---

## 1. `SWP3` ROMFS Header & CRC-32/MPEG-2 Verification (`N1BT-14F398-BA_b0_B1FD0000.bin`)

### 1.1 Header Layout & Verified Checksums
The `SWP3` binary (`0xD914` = 55,572 bytes) has a 128-byte VBF/GISF wrapper header (`0x00..0x7F`), followed by the Mobileye ROMFS header at `0x80` (`0xB1FD0080`):

| File Offset | Flash Addr | Value | Field Meaning (Verified) |
|---|---|---|---|
| `0x0000` | `0xB1FD0000` | `0xB1FDD90C` | End flash address (right before 8-byte `GISF` trailer) |
| `0x0004..0x0015` | `0xB1FD0004` | `"N1BT-14F398-BA"` | Part number string |
| `0x004C..0x0053` | `0xB1FD004C` | `"63730072"` | Build / calibration stamp |
| `0x0080` | `0xB1FD0080` | `0xFA77FA77` | ROMFS magic |
| `0x0084` | `0xB1FD0084` | `0x00001220` | `data_offset` relative to `0x80` (`0x80 + 0x1220 = 0x12A0`, i.e., `0xB1FD12A0`) |
| **`0x0088`** | `0xB1FD0088` | **`0x09A9E20B`** | **`hdr_field2` = `CRC-32/MPEG-2(init=0)` over `[0x008C : 0x12A0]`** (`0x1214` bytes: header fields `0x8C..0x9F` + all 18 × 256-byte directory entries) |
| `0x008C` | `0xB1FD008C` | `0x0000D88C` | `total_size` relative to `0x80` (`0x80 + 0xD88C = 0xD90C`, matching `0x0000`) |
| **`0x0090`** | `0xB1FD0090` | **`0x8613F8D3`** | **`hdr_field4` = `CRC-32/MPEG-2(init=0)` over `[0x0094 : 0xD90C]`** (`0xD878` bytes: metadata `0x94..0x9F` + 18 directory entries + all file data up to `GISF`) |
| `0x0094` | `0xB1FD0094` | `0x00000012` | `num_files` = 18 |
| `0x0098` | `0xB1FD0098` | `0x00000000` | Reserved |
| `0x009C` | `0xB1FD009C` | `0x0000FFFF` | Sentinel / flags |
| `0xD90C..0xD913` | `0xB1FDD90C` | `"GISF"` + `0xFE5F4026` | GISF footer + `CRC-32/MPEG-2(init=0)` over `[0x0000 : 0xD910]` |

> [!NOTE]
> Every file's `meta_field3` in the 256-byte directory entries (`0xA0..0x129F`) is also `CRC-32/MPEG-2(init=0)` of that file's raw bytes (verified across all 18 files in `_manifest.json`). Therefore, modifying any file inside `SWP3` requires updating: (1) the file's `meta_field3` CRC, (2) `hdr_field2` (`0x88`) over `[0x8C:0x12A0]`, (3) `hdr_field4` (`0x90`) over `[0x94:0xD90C]`, and (4) the outer `GISF` CRC at `0xD910` (plus VBF RSA/signature if reflashing stock locked bootloader).

### 1.2 Complete Inventory of the 18 `etc/` Files
| # | Path | Flash Addr | Size (B) | Role |
|---:|---|---|---:|---|
| 0 | `etc/ColorExpSettings.txt` | `0xB1FD12A0` | 153 | Initial color exposure register preset (Aptina A1000) |
| 1 | `etc/HRCCParams.txt` | `0xB1FD133C` | 1,053 | Sensor timing, AEC ROIs, tone mapping, wiper detector, day/night/dusk (DND) |
| 2 | `etc/IPB.conf` | `0xB1FD175C` | 10,009 | Vehicle FCW/AEB/DBS calibration sets (`A`..`G`) |
| 3 | `etc/LCParams.cfg` | `0xB1FD3E78` | 481 | Light Conditions / dusk/night brightness & 7 image ROIs |
| 4 | `etc/MEST.cfg` | `0xB1FD405C` | 1,175 | EyeQ3 system framework: 60 fps, blackbox, DrawRpc, failsafe blocklist, OBD/verifier policy |
| 5 | `etc/PCW.conf` | `0xB1FD44F4` | 5,380 | Pedestrian & Cyclist Collision Warning / AEB (`L1`..`L4`) |
| 6 | `etc/SFM.cfg` | `0xB1FD59F8` | 1,862 | Structure-from-Motion / monocular projection & warp matrices (6 lens profiles) |
| 7 | `etc/TAC2.conf` | `0xB1FD6140` | 92 | Target Auto-Calibration v2 limits (`max_foe_angle`, matching threshold) |
| 8 | `etc/TSRApp.conf` | `0xB1FD619C` | 1,436 | Traffic Light & STOP-sign deceleration / TTC warning rules |
| 9 | `etc/TextureExpSettings.txt` | `0xB1FD6738` | 154 | Initial texture (HDR/monochrome edge) exposure register preset |
| 10 | `etc/camera.conf` | `0xB1FD67D4` | 137 | Active lens (`4067`), calibration source (`TAC`), horizon/yaw/roll acceptance bounds |
| 11 | `etc/crc.cfg` | `0xB1FD6860` | 192 | 16 signed 32-bit `RODataCRC` integrity digests |
| 12 | `etc/default.calib` | `0xB1FD6920` | 837 | Global ADAS feature flags & 25-channel `failsafeMinSpeed` array |
| 13 | `etc/hlb.conf` | `0xB1FD6C68` | 131 | High/Low Beam (AHB/HLB) clustering, dusk delay, taillight rules |
| 14 | `etc/lens.conf` | `0xB1FD6CEC` | 1,481 | Intrinsic focal length, optical center & radial distortion (`K1,K2,K3`) for 11 lenses |
| 15 | `etc/meio.cfg` | `0xB1FD72B8` | 8,905 | Video pipeline (`VID1`/`CMR1`), CAN, 2 Mbps UART (`MEUTP`), 10 MHz SPI (`MESTP`), 7 EDR blackboxes |
| 16 | `etc/paramVerification.db` | `0xB1FD9584` | 14,149 | Binary + gzip-compressed (73,660 B raw) ASIL golden parameter verification DB |
| 17 | `etc/sliHMI.conf` | `0xB1FDCCCC` | 3,136 | Speed Limit Info (SLI) display timers (min/max time, max distance, mode) |

---

## 2. Camera, Sensor, Lens & Vehicle Geometry

### 2.1 Sensor & Video Pipeline (`meio.cfg` `[CMR1]`, `[VID1]`, `[TextureExp1]`, `[ColorExp1]`, `HRCCParams.txt`)
- **Imager:** `APTINA_A1000` (OnSemi/Aptina AR0132 / A1000 automotive CMOS, I²C `0x20` on channel `0`, `cameraOrientation = bottom-left`).
- **Active Resolution:** `1280 × 960` (`bitsPerPixel = 16`, `shotsPerFrame = 1`, dual alternating/scheduled shots `ColorExp` and `TextureExp` at `fps = 60` in `MEST.cfg`).
- **Sensor Window & Embedded Metadata:** `cameraWindowWidth = 1280`, `cameraWindowHeight = 969` (active lines `0..959`, embedded header at line offset `961` × 8 lines, dark lines at offset `965`, `cameraVerticalBlanking = 281`).
- **Sensor Timing (`HRCCParams.txt`):** `lineLength = 1650`, `pixelClock = 74,250,000 Hz` (`vertLength = 990` in `*ExpSettings.txt`).
- **Hardware Safety & Verification (`[VID1]` / `[CMRV1]`):**
  - `addOnHandlers = { "ASILCCFTHandler", "TestPatternHandler", "ASILHeaderVerification" }`
  - `useCamCumCounter = true`, `abortOnInvalidHeader = true`, `allowedInvalidShotsPercentage = 1%`.
- **Histogram:** Enabled (`1280 × 960`, `16 × 16` grid bins) for auto-exposure.

### 2.2 Active Lens & Distortion Model (`camera.conf`, `lens.conf`, `SFM.cfg`)
- **Active Lens in `camera.conf`:** **`lens = 4067`** (`calibSrc = TAC`, `horizonFull = 0`, `yawFull = 0`).
- **Intrinsic Parameters (`lens.conf` `[4067]`):**
  - `focalLength = 365` (Level 0 pyramid — 640×480 coordinate space; **2× = `730`** at sensor/SFM scale)
  - `distortParams`: `warpCenter = (640, 480)` (sensor center of 1280×960), `K1 = 0.0004778907818`, `K2 = 0.0004694193054`, `K3 = 0.0007540135176`, `gammaY = 1`
  - `fNumber = 1.6`
  - Horizontal FOV check: `2 × atan(320 / 365) ≈ 82.5°` (equivalently `2 × atan(640 / 730) ≈ 82.5°`).
- **All 11 Lenses in `lens.conf`:**

| Lens ID | Sensor Family | `focalLength` (L0) | `warpCenter (X, Y)` | `K1` | `K2` | `K3` | `fNumber` |
|---|---|---:|---|---|---|---|---:|
| `4053` | Aptina | 403 | `640, 480` | `0.000380787` | `0.000405369` | `0.000606069` | 1.6 |
| **`4067` (Active)** | **Aptina** | **365** | **`640, 480`** | **`0.000477891`** | **`0.000469419`** | **`0.000754014`** | **1.6** |
| **`DSL202`** | **Aptina** | **260** | **`640, 480`** | **`0.000661554`** | **`0.000459706`** | **`0.000889146`** | **2.8** |
| `4040` | Aptina | 131 | `640, 480` | `-3.0942e-07` | `7.767e-05` | `-4.0011e-04` | 2.0 |
| `4078` | Aptina | 139 | `640, 480` | `0.001807046` | `-0.002075711` | `0.001957429` | 2.0 |
| `4077` | Aptina | 537 | `640, 480` | `0.000294557` | `0.000347808` | `0.000568664` | 1.6 |
| `LW82` | Aptina | 358 | `640, 480` | `0.000444114` | `0.000518917` | `0` | 1.6 |
| `4117` | Omnivision | 277 | `640, 540` | `0.000771397` | `-0.000822155` | `0.001155702` | 1.8 |
| `4108` | Omnivision | 656 | `640, 540` | `0.000214265` | `0.00031083` | `0.000319015` | 1.6 |
| `4109` | Omnivision | 144 | `640, 540` | `0.002003900` | `-0.002265963` | `0.002041320` | 2.0 |
| `4083` | Omnivision | 366 | `640, 540` | `0.000470384` | `0.000433138` | `0.000737227` | 1.6 |

- **`SFM.cfg` (Structure-from-Motion Projection Profiles):**
  Defines 6 projection sections (`warpMode: 10`, `warpMethod: 3`, `doImageWarp: true`) with `2×` focal lengths (`806` for `4053`, `732` for `4060`, **`730` for `4067`**, `950` for `4028`, `716` for `LW82`, **`520` for `DSL202`**) and per-sample calibrated principal points `(cx, cy)` near `(320, 240)`:
  - `[SFM_CAMERA_PROJ_730]` (`lensName: 4067`): `f = 730`, `cx = 333.16583`, `cy = 244.98882`, distortion `K1 = 0.000847983`, `K2 = 0.001300303`.
  - `[SFM_CAMERA_PROJ_DSL202]` (`lensName: DSL202`): `f = 520`, `cx = 302.86`, `cy = 256.63`, distortion `0.001271, 0.001363, 0.001643, 1`.

### 2.3 Camera Alignment Bounds & `TAC2.conf`
- **`camera.conf` Acceptance Envelope:**
  - `horizonFull = 0`, `yawFull = 0` (baseline offsets locked to `0` in `paramVerification.db`)
  - `minHorizon = -40` px, `maxHorizon = 110` px (at L0 `f = 365 px`, `1 px ≈ 0.157°` → pitch acceptance approx. **`-6.3°` to `+17.3°`**; or at 1280×960 `f = 730 px`, `-3.1°` to `+8.6°`)
  - `minYaw = -70` px, `maxYaw = +70` px (`±10.9°` at L0 or `±5.5°` at 1280)
  - `maxRoll = 0.1` rad (`≈ 5.73°`; note `default.calib` sets `rollAngle_largeRects: true`)
  - `calibSrc = TAC`
- **`TAC2.conf` (`[TAC2_CONF]`):**
  - `tac2_max_foe_angle: 6` (max Focus-of-Expansion angle `6°` between optical axis and vehicle heading)
  - `tac2_pattern_matching_threshold: 0.65` (normalized cross-correlation threshold for TAC checkerboard/target lock)
  - `tac2_calib_angle: 0`

### 2.4 Where Physical Vehicle Dimensions Live (RH850 Host → EyeQ3 SPI)
**Critical finding:** `eyeq3_romfs/etc/` (`SWP3`) does **not** hardcode vehicle-specific physical dimensions (camera mounting height, vehicle width, front bumper-to-camera distance, front axle distance, hood/bonnet mask). Those parameters live in the **RH850 Host (`JX7T-14F398-AL` `SWP4` / NVM / `DE00` As-Built)** and are pushed to EyeQ3 at boot and during alignment via SPI MESP (`N1BT-14F397-AA` strings in `VFP_Cals.c`, `mesp_manager.c`, `vision_alignment.c`):
- `SWP4 Customer calibrations are using KAM_LROS_ModuleCfgVehicleType_V` (`VFP_Cals.c`)
- `Put_TAC_Parameters` / `Put_SPC_Parameters` (`mesp_manager.c`)
- `TAC VFP SPI parameters distanceVehToTargets, latDistanceVehCenter, heightTarget, widthBetweenTargets, squareWidth, targetType, target3_longPos, target3_latPos, target3_height, target3_sqWidth, referencepointX_cm` (`vision_alignment.c`)

---

## 3. `paramVerification.db` Decoded Format & ASIL Baseline Findings

### 3.1 Binary Container & Schema
`etc/paramVerification.db` (14,149 bytes) consists of a **24-byte header** (`[0x00..0x17]`: `u16 version=2, 2`, `u16 num_sections=14`, `u16=1`, `u32=1`, `u32 decompressed_size=73660 (0x11FBC)`, `u32 compressed_size=14125`, `u32=0`) followed by a **gzip stream** (`0x1F 0x8B 0x08`) decompressing to 73,660 bytes:
- `0x0000..0x0003`: `u32 string_count = 928` (`+1` implicit offset 0 = 929 strings)
- `0x0004..0x0743`: `u16` string offset table (relative to `0x0A04`)
- `0x0A04..0x6435`: UTF-8 NUL-terminated string pool (`0x6436..0x8203` zero-padded)
- `0x8204..0x8207`: `u32` DB header/hash (`0x7174AFCC`)
- `0x8208..0x11FB7`: **14 sections** containing **2,516 total 16-byte parameter records** (`u16 key_id`, `i16 arr_idx` [`-1`=scalar, `-3`=array header with length], `u64 value` [or `f64`, or 32-bit string hash], `u32 type_tag`: `1/2`=float64, `3`=int8, `4`=int32, `5`=uint16, `7`=uint32, `9`=bool, `10`=string_hash, `11`=array_hdr)
- `0x11FB8..0x11FBB`: 4-byte footer (`0xB4D3B8E3`).

### 3.2 What `paramVerification.db` Enforces (Sections 0–13)
`paramVerification.db` is an **exact-value ASIL safety baseline** (activated by `MEST.cfg` `paramVerifiersActivation = auto`), **not** a min/max range table. Note that `MEST.cfg` currently sets `abortOnParamVerifiersError = false` and `deviceCfg_errorPolicy = DEP_WARN`.

- **Sections 0–11 (Core Sensor/File Locks):**
  - `camera.conf [main]`: `horizonFull = 0`, `yawFull = 0`, `lens = hash(0x58C650C1)` (`"4067"`)
  - `lens.conf [4067]`: `focalLength = 365`
  - `default.calib`: `allowedAlertsOnOncoming = true`, `enableForceFailsafes = false`
  - `MEST.cfg [OBD]`: `deviceEyeQ_errorPolicy = 3` (`DEP_TERMINAL`)
  - `meio.cfg`: All `[VIDVERSION]`, `[VID1]` (including `ASILCCFTHandler`, `TestPatternHandler`, `ASILHeaderVerification`), `[TextureExp]`, `[ColorExp]`, `[TextureExp1]`, `[ColorExp1]`, `[CMR1]` (`1280×960`, `APTINA_A1000`, `i2cAddress=32`, dark/header offsets), `[CMRV1]` (`abortOnInvalidHeader=true`, `allowedInvalidShotsPercentage=1`).
- **Section 12 (`IPB.conf`, 638 parameters across base/`setB`/`setC`/`setE`/`setF`/`setG`):**
  Reveals **implicit ASIL defaults** omitted from `IPB.conf` text, plus stricter AEB overrides than `setA/B/C`:
  - `AEB_maxSteeringAngle`: `360°` (sets `A/B/C`), **`7°` (sets `E/F/G`!)**
  - `AEB_maxYawRate`: `3000` (sets `A/B/C`), **`6` (sets `E/F/G`!)**
  - `EuroNCAP2020`: `1` (sets `A/B/C`), **`0` (sets `E/F/G`)**
  - `FCW_overlapThreshold`: `0` (sets `A/B/C`), **`0.3` (sets `E/F/G`)**
  - `FCW_isAEBConfig_setD = 0` (and `setH..setO = 0`) — `setD` (FCW warning) is **not** ASIL-verified, only `A/B/C/E/F/G`.
  - Hidden ASIL/fusion limits: `AEB_MinCameraHeightForFSimmunity = 0`, `DNN_VALIDATOR_MAX_DISTANCE = 25`, `PITCH_VALIDATION_THRESH = 10`, `Brake1/2/3_Max_Deceleration = [-16,-16,-16,-16]`, `BrakeCascadeSet = 15`, `FCW_ASIL_TTC_DIFF_THRESH = 1` (`40%`), `FCW_ASIL_POSITION_DIFF_THRESH = 1` (`40%`), `FCW_ASIL_OVERLAP_DIFF_THRESH = 2.5` (`25%`), `FCW_ASIL_FS_DIFF_THRESH = 6.5` (`60%`), `AEB_PROB_THRV = 0.5` (`HIGH=0.8`, `HARSHEST=0.65`), `AEB_nightFR = 0.5`, `AEB_dayFR = 0`.
- **Section 13 (`PCW.conf`, `L1` & `L2` only; `PCW_VerifiedLevels = [1, 2, 0]`):**
  - Confirms `PCW_L3_isAEBConfig = false`, `PCW_L4_isAEBConfig = false` (`L3`/`L4` not ASIL-verified).
  - Reveals hidden PCW AEB parameters: `PCW_brake_request_deceleration = 4` m/s², `PCW_L1/L2_FullBrakeDuration = 10` s, `PCW_L1_MaxTTCThreshAtNight = 1.2` s vs `PCW_L2_MaxTTCThreshAtNight = 5` s (`Day = 9` s), `PCW_L1/L2_ASIL_DIST_DIFF_THRESH = 5` (`30%`), `PCW_L1/L2_ASIL_TTC_DIFF_THRESH = 0.75`, `PCW_L1/L2_ASIL_CO_DIFF_THRESH = 3`, `PCW_L1/L2_SPC_Contraction_kneePoints = [0.5, 0.33, 0.1, 0]`.

---

## 4. ADAS Feature Calibration Summary

### 4.1 Light Conditions, Auto-Exposure, Rain/Wiper & Day/Night (`LCParams.cfg`, `HRCCParams.txt`, `*ExpSettings.txt`, `hlb.conf`)
- **`LCParams.cfg` (`[LCParams]`):** Controls road-illumination / dusk-night classification at Pyramid Level 2 (`320×240`, center-origin):
  - `brightnessThreshold = 0.3675`, `hysteresisOnTheThreshold = 0.192`, `lastFrameWeight = 0.23`, `numEffectiveFrames = 40`, `minEgoSpeed = 3` m/s (`10.8 km/h`), `timeDelayToActivation = 10`, `timeDelayToDeactivation = 10`.
  - 7 weighted ROIs (`ROI_0..ROI_6`): span `X ∈ [-160, +160]`, `Y ∈ [-90, +60]` (e.g., `ROI_6 = -35 35 -20 10 1` near horizon center).
  - `percLow = 30` (`0.18`), `percHigh = 70` (`1.8`).
- **`HRCCParams.txt`:**
  - `TextureExp`: `ExposureParams = 1 672 1 58 16 16 0.7` (initial `gain=8, highConversionGain=1, digain=104` in `TextureExpSettings.txt`); `ExposureControlParams = 30 16 83 80 540`; `ToneMappingParams = 0.35 0.5 180 0.05`.
  - `ColorExp`: `ExposureParams = 1 540 1 1 16 16 0.7` (initial `gain=1, highConversionGain=0, digain=32` in `ColorExpSettings.txt`).
  - `ExposureControlRects` (15 rects in sensor space `1280×960` relative to `(640,480)`): `X ∈ [-624, +624]`, `Y ∈ [-224, +32]` (weight `1` for sky/horizon bands `Y ∈ [-224, +16]`, weight `2` for lower road center `X ∈ [-304, +304], Y ∈ [-48, +32]`).
  - `WiperDetectorParams`: `50 0.9 3 1`.
  - `LightingConditions::DND`: `2000 5000 125 500` (day/night/dusk lux/luma transition thresholds).
- **`hlb.conf` (High/Low Beam / Glare-Free):**
  - `MODELIF_OBJECTS_CLUSTERING_METHOD: 4`
  - `BS_DUSK_DELAY: 600000` (600 s = 10 min dusk holdoff timer)
  - `SINGLE_BAR_TAILIGHT_ACTIVE: true`
  - `RISKY_DETECTION_NOT_ON_HW_ACTIVE: true`

### 4.2 LKA / LCA / LDW & Global Vision (`default.calib`, `MEST.cfg`, `SFM.cfg`)
- Lane/road vision parameters (lane width thresholds, lateral offset, departure sensitivity, steering torque limits) are **not** stored in plain text inside `SWP3`; they live in `SWP1`/`SWP4` on the RH850 (`JX7T-14F398-AL`) and compiled EyeQ3 `N1BT-14F397-BA` tables.
- **`default.calib` global flags relevant to lateral/fusion/failsafe behavior:**
  - `visionOnly: true`, `useRadarDistanceForCIPV: true` (CIPV = Closest In-Path Vehicle uses radar range when available), `matching: 1`, `enhancedPassing: true`, `detectLTAP: false`, `detectContinuousCAEnabled: false`.
  - `rmArrowsActive: true`, `rmStopLineActive: false`, `runHPP: true` (High-Precision Path / Highway Path Prediction), `longTermSnowShutoff: true`, `highWayLowSpeedThresh: 60` (km/h).
  - `failsafeMinSpeed` (25 failsafe channels, m/s): `0.0 1.1 0.0 1.1 0.0 1.1 1.1 0.0 0.0 0.0 0.0 1.0 1.1 15.0 1.1 2.7 2.7 1.1 3.0 1.1 0.5 3 1.1 1.1 0.0`.
- **`MEST.cfg`:** `fps = 60`, `fpl = 1000`, `FS blockList = ePedsCol,eVclCol,cads4Sw`, `DrawRpc showRoad_neighborLanes = true`, `showVcl_distances = 1`.

### 4.3 TSR / SLI & Traffic Lights (`TSRApp.conf`, `sliHMI.conf`, `default.calib`)
- **`default.calib`:** `enableCityEntranceGermany: true`, `enableTriangular: true`, `enableNoEntrance: true`, `activateWarningSigns: true`, `enableTrafficLights: true`, `trafficLightsMode: 2`, `highwayExitDelayDistance: 0`.
- **`TSRApp.conf`:**
  - **TFL Warning:** `TFL_WARN_ENABLE_TTC_THRESH_MODE = true` (`TFL_WARN_TTC_THRESH = 3.0 s`), min-decel (`6.0 m/s²`) and combined (`7.0 m/s², 2.0 s`) disabled; `TFL_WARN_DRIVER_BRAKE_SUPP_DIST = 70.0 m`; `TFL_WARN_MEASURE_FACTOR = 0.85`.
  - **STOP Sign Warning:** `STOP_WARN_ENABLE_MIN_DECL_MODE = true` (`6.0 m/s²`, reaction `0.2 s`) + `STOP_WARN_ENABLE_COMBINED_MODE = true` (`3.5 m/s²`, `TTC < 1.5 s`).
- **`sliHMI.conf` (SLI Sign Hold Timers — `[min_s, max_s, max_dist_m, mode]`, `0=time, 1=distance, 2=off`):**
  - `90–130 km/h` (≥60 mph): HW `[0, 600, 20000, dist]`, non-HW `[0, 300, 10000, dist]`
  - `60–80 km/h` (40–50 mph): HW `[0, 200, 6000, dist]`, non-HW `[0, 150, 3000, dist]`
  - `10–50 km/h` (10–30 mph): HW `[0, 50, 1500, dist]`, non-HW `[0, 100, 1500, dist]`
  - `EndOf`: HW `[1, 500, 5000, time]`, non-HW `[1, 200, 2000, time]`
  - `Motorway/Expressway Begin`: HW `[0, 300, 10000, dist]`, non-HW `[0, 200, 10000, dist]`
  - `Motorway/Expressway End`: `[0, 100, 2000, dist]` (HW & non-HW)
  - `No Passing` / `Time-Dist-Arrow Supp` / `Rain-Snow-Trailer Supp`: `[1, 16, 1000, time]`
  - `SHOW_TRAILER_SUPPS = true`, `TSM_enableSpecificTimerBySupp = false`.

### 4.4 AEB / FCW / PCW (`IPB.conf`, `PCW.conf`)
- **`IPB.conf` (Vehicle Longitudinal Collision Avoidance, Sets `A`–`G`):**
  - `Set A/B/C` = PCAi warning / precharge / brake (ego TAP, `AEB_maxSpeed = 9 m/s`, `maxDist = 50 m`, `MEDIUM_TTC = 1.6 s`, `EuroNCAP2020 = 1`, `isASIL = 0`).
  - `Set D` = FCW vision-only (`vEgo` `[8.33..20] m/s`, `vRel` `[5.55..16.67] m/s`, `threshAdditives` `0.8..2.5 s`, `AEB_maxSpeed = 24 m/s`, `minSpeed = 2 m/s`, `maxDist = 80 m`, `K_MinFCAEnableSpeed = 7 km/h`, `K_FDI_DistanceTooLow = 5 m`, `K_FDI_DistanceTooHigh = 120 m`, `MEDIUM_TTC = 0.3 s`, `FAR_TTC = 0.6 s`).
  - `Set E` = AEB Full Braking (`vEgo/vRel` `[2.77..20] m/s`, `threshAdditives` `1.25–1.5 s`, `isASIL = 1`, `overlap_reduction = [1.5, 0.5, 0.0]` at `[0.4, 0.6, 0.65] m`).
  - `Set F` = AEB Partial Braking (`threshAdditives` `1.9 / 1.5 s`, `overlap_reduction = [1.9, 1.0, 0.0]`, `isASIL = 1`).
  - `Set G` = Partial Braking No FCV / DBS (`AEB_minSpeed = 10 m/s`, `isASIL = 1`).
- **`PCW.conf` (Pedestrian & Cyclist, Levels `L1`–`L4`):**
  - `PCW_defaultSet = 2`, `PCW_FCV_AlertLevel = 2`, `MinSpeedForWarn = 1 m/s` (`3.6 km/h`), `MaxSpeedForWarn = 23 m/s` (`82.8 km/h`).
  - `L1` (AEB Full, ASIL): `speed_kneePoints = [2.78, 5.56, 8.33, 16.67] m/s` (`10/20/30/60 km/h`), `TTC = [1.0, 1.2, 1.3, 1.3] s`, `currSide = 0.2 m`, `predSide = 0.1 m`, `crossingExpand = 2.2 m` (ped) / `5.5 m` (bicycle), `maxYaw = 0.08 rad/s`, `Ay = 0.5`.
  - `L2` (Partial Braking, ASIL): `speed = [2.5, 4.17, 5.56, 16.67] m/s` (`9/15/20/60 km/h`), `TTC = 1.4 s`, `currSide = 0.5 m`, `crossingBicycleExpand = 3.5 m`, `maxYaw = 0.2 rad/s`, `Ay = 1.0`.
  - `L3` (Warning Only): `speed = [2.5, 4.17, 5.56, 13.89] m/s` (`9/15/20/50 km/h`), `TTC_warn = [1.4, 1.4, 1.4, 2.15] s`, `brakingTTCReduction = 0.8 s`, `Ay = 0`.
  - `L4` (AEB No FCV): `TTC = 1.4 s`, `isTriggerBrake = false`, `noFCV = 1`.

### 4.5 EyeQ3 I/O, SPI/CAN & EDR (`meio.cfg`, `MEST.cfg`, `crc.cfg`)
- **Shared Memory (`[Shmem]`):** `CADS4Shmem` (`egoTap = true`), `CADS4radarShmem`.
- **CAN1 & CAN2:** Both enabled at `500 kbps` (internal/EyeQ3-side handlers empty `{ }`, released to `IOM3` via `releaseChannels = { "can", "spi" }`).
- **SPI (`[SPI]` / `[MESTP]`):** `10,000 kHz` (10 MHz) RX/TX with `MESTP` datalink (`frameBufferSize = 32768`, `retransInterval = 10 ms`, `retransLimit = 1`) — primary RH850 ↔ EyeQ3 calibration/object/state bus.
- **UART1 (`[UART1]` / `[MEUTP]`):** `2,000,000 bps` (2 Mbps), `MEUTP` master, `stdout/stderr` logging.
- **EDR Blackboxes (`[MESP_EDR_S]`):** 7 flash blackboxes (`eyeQEDRRegistry` at `0xB1D60000`, `Clip1..Clip7` at `0xB1D70000..0xB1FB0000`, `65,536 B` each) + 2 cyclic image loggers (`TextureExp0_ltm_pyr_L2`).
- **`crc.cfg`:** 16 signed `int32` digests (`RODataCRC`) covering EyeQ3 read-only data integrity.

---

## 5. `SWP5` Binary Table Reverse Engineering (`0xB1FE0080..0xB1FE0AE0`, 664 Words)

`N1BT-14F398-BA_b1_B1FE0000.bin` (`SWP5`, referenced by `N1BT-14F397-BA` at `0xB001DE08` with `0x1000` sector size and checked by `VFP SWP5 CnC Diag Test`) is a **compiled binary override structure** for **PCW (`L1`–`L4`)** and **IPB (`setD`–`setG`)** speed-indexed float32 tables:

### 5.1 Exact Memory Map (664 × 32-bit words)

| Word Range | Flash Offset | Size (Words) | Subsystem & Struct Layout |
|---|---|---|---|
| `w0..w4` | `0x080..0x090` | 5 | **Header:** `w0=1` (enable/ver), `w1=0x64010101` (`[1, 1, 1, 100]` bytes), `w2=5000` (`0x1388`), `w3=0`, `w4=0` |
| `w5..w78` | `0x094..0x1B8` | 74 | **PCW `L1` (AEB Full)** |
| `w79..w152` | `0x1BC..0x2E0` | 74 | **PCW `L2` (Partial Braking)** |
| `w153..w226` | `0x2E4..0x408` | 74 | **PCW `L3` (Warning Only)** |
| `w227..w300` | `0x40C..0x530` | 74 | **PCW `L4` (AEB No FCV)** |
| `w301..w391` | `0x534..0x69C` | 91 | **IPB `setD` (FCW Vision-Only)** |
| `w392..w482` | `0x6A0..0x808` | 91 | **IPB `setE` (AEB Full Braking)** |
| `w483..w573` | `0x80C..0x974` | 91 | **IPB `setF` (AEB Partial Braking)** |
| `w574..w663` | `0x978..0xADC` | 90 | **IPB `setG` (Partial Braking No FCV / DBS)** *(trailing `0` omitted at EOF)* |

### 5.2 PCW `L1..L4` 74-Word Struct Layout (stride = `0x128` bytes)
Verified word-by-word against `PCW.conf` (`L3` asymmetric values prove exact field ordering):
- `+0` (`4×f32`): `TTC_kneePoints_warn_far` (e.g. `L3`: `[1.6, 1.6, 1.6, 2.15]`)
- `+4` (`4×f32`): `speed_kneePoints[0:4]` (`L1`: `[2.77778, 5.55556, 8.33333, 16.6666]`; `L2/L4`: `[2.5, 4.16666, 5.55556, 16.6666]`; `L3`: `[2.5, 4.16666, 5.55556, 13.89]`)
- `+8` (`4×f32`): `TTC_kneePoints_warn` (`L3`: `[1.4, 1.4, 1.4, 2.15]`)
- `+12` (`4×f32`): `TTC_kneePoints_warn_near` (`L3`: `[1.4, 1.4, 1.4, 1.6]`)
- `+16` (`4×f32`): `speedParams` (`[0, 30, 11.11111, 22.22222]` m/s = `0, 108, 40, 80 km/h`)
- `+20` (`4×f32`): `currSide` (`L1`: `0.2`, `L2..L4`: `0.5` m)
- `+24` (`4×f32`): `crossingExpand` (`2.2` m)
- `+28` (`4×f32`): `predSide` (`0.1` m)
- `+32..+35` (`4×f32`): `MinSpeedForWarn` (`1`), `MaxSpeedForWarn` (`23`), `brakingTTCReduction` (`L1/L2/L4=0.5`, `L3=0.8`), `maxYawRadPerSec_warn` (`L1=0.08`, `L2..L4=0.2`)
- `+36` (`4×f32`): `vEgoForAy` (`[0, 5, 10, 15]` m/s)
- `+40` (`4×f32`): `Ay` (`L1=0.5`, `L2/L4=1.0`, `L3=0.0`)
- `+44` (`f32`): `MinPauseAfterWarn` (`0`)
- `+45` (`4×f32`): `TTC_kneePoints_bicycle`
- `+49` (`4×f32`): `speed_kneePoints_bicycle[0:4]`
- `+53` (`4×f32`): `crossingBicycleExpand` (`L1=5.5`, `L2..L4=3.5`)
- `+57` (`4×f32`): `TTC_kneePoints_bicycle_near` (`L3`: `[1.4, 1.4, 1.4, 1.95]`)
- `+61` (`4×f32`): `TTC_kneePoints_bicycle_far` (`L3`: `[1.6, 1.6, 1.6, 2.15]`)
- `+65` (`4×f32`): `TTC_kneePoints_bicycle_night` (`L3`: `[1.4, 1.4, 1.4, 2.15]`)
- `+69` (`4×f32`): `bicycleSide` (`[0.1, 0.1, 0, 0]` for all `L1..L4`)
- `+73` (`f32`): `0` (padding/reserved)

### 5.3 IPB `setD..setG` 91-Word Struct Layout (stride = `0x16C` bytes)
Verified word-by-word against `IPB.conf`, revealing **Ford production runtime overrides** in `SWP5` relative to Mobileye's `SWP3` `IPB.conf`:
- `+0` (`5×f32`): `vEgo_vs_vRel_vEgoKneePts` (`setD`: `[8.33, 11.11, 13.88, 16.67, 20]`; `setE/F/G`: `[2.77, 5.55, 11.11, 13.88, 20]`)
- `+5` (`5×f32`): `vEgo_vs_vRel_vRelKneePts` (`setD`: `[5.55..16.67]`; `setE/F/G`: `[2.77..20]`)
- `+10` (`25×f32`): `vEgo_vs_vRel_threshAdditives` (`5×5` grid)
- `+35..+37` (`3×f32`): `AEB_maxSpeed`, `AEB_maxDistance`, `AEB_minSpeed`
- `+38..+40` (`3×f32`): `AEB_overlap` (`[0.4, 0.6, 0.65]`)
- `+41..+43` (`3×f32`): `AEB_overlap_reduction`
- `+44..+46` (`3×f32`): `AEB_deceleration` (`[-2.5, -1.0, 0.0]`)
- `+47..+49` (`3×f32`): `AEB_deceleration_reduction`
- `+50..+57` (`8×f32`): `FCW_baseSpeeds` (`[6.2, 12.41, 24.85, 31.05, 40, 44.74, 50, 60]` mph)
- `+58..+65` (`8×f32`): `MEDIUM_TTC_TABLE`
- `+66..+73` (`8×f32`): `NEAR_TTC_TABLE`
- `+74..+81` (`8×f32`): `FAR_TTC_TABLE`
- `+82..+85` (`4×f32`): `AEB_ayAvoidEgoSpeed` (`[0, 5, 10, 15]` m/s)
- `+86..+89` (`4×f32`): `AEB_ayAvoidLatAcc`
- `+90` (`f32`): `0` (separator/padding, omitted on `setG`)

**Key `SWP5` vs `IPB.conf` (`SWP3`) Production Overrides:**

| Parameter | `IPB.conf` (`SWP3`) | `SWP5` (`0xB1FE0080`) | Operational Impact |
|---|---|---|---|
| `setD` `AEB_maxSpeed / maxDist` | `24 m/s`, `80 m` | **`100 m/s`**, `80 m` | Uncaps FCW warning speed to full vehicle speed |
| `setD` `threshAdditives` col 5 | `2.5, 2.4, 2.2, 2.0, 1.8` | **`2.45`** across col 5 | Uniform high-`vRel` FCW additive |
| `setD` `FAR_TTC_TABLE` [50,60 mph] | `0.6, 0.6` | **`0.3, 0.2`** | Reduces high-speed highway false FCW |
| `setE` (AEB Full) `maxSpeed / maxDist` | `100 m/s`, `80 m` | **`24 m/s` (86.4 km/h)**, **`30 m`** | Caps vision-only full-AEB engagement envelope |
| `setE` `threshAdditives` | `1.25` / `1.5` | **`1.4, 1.3, 1.2, 1.05, 1.05`** | Tighter high-speed full-braking trigger |
| `setF` / `setG` `maxSpeed / maxDist` | `100 m/s`, `80 m` | **`36 m/s` (129.6 km/h)**, **`30 / 36 m`** | Caps partial AEB / DBS at 130 km/h |
| `setE` / `setF` `deceleration_reduction` | `0, 0, 0` | **`1.2, 0.6, 0.2`** | Delays AEB when driver is already braking |
| `setE` / `setF` / `setG` `ayAvoidLatAcc` | `0, 0, 0, 0` | **`1, 1, 1, 1`** m/s² | Enables lateral steering-avoidance suppression |

---

## 6. Focus Mk3.5 (C1MCA / C346) Windshield & Geometry Retrofit Tuning Guide

### 6.1 Physical Geometry Comparison: Focus Mk4 (C519) vs Focus Mk3.5 (C346)
| Geometry Parameter | Focus Mk4 (C519, `JX7T` Donor) | Focus Mk3.5 (C346 / C1MCA Target) | Impact on EyeQ3 Vision & Fusion |
|---|---|---|---|
| **Camera Mounting Height (`H_cam`)** | ~1260–1300 mm (C519 hatch/wagon roof line; exact value in RH850 `SWP4`/`DE00`) | **~1280–1320 mm** (within ~20–40 mm of Mk4) | Small `ΔH` scales monocular ground-plane range `Z = H_cam · f / (y - y_horizon)` linearly by `~1.5–3%`. Radar (`CCM` on Private CAN) overrides `CIPV` range (`useRadarDistanceForCIPV: true`), but **pedestrians / lane width / TSR / un-matched objects** use `H_cam`. |
| **Vehicle Width (excl. mirrors)** | ~1825 mm (C519 body) | **~1823 mm** (C346 body — **virtually identical, Δ ≈ 2 mm!**) | In-path lane/overlap geometry (`AEB_overlap = 0.4/0.6/0.65 m`, `currSide = 0.2/0.5 m`) requires **zero change**. |
| **Windshield Rake & Mount Pitch** | C519 OEM bracket angle | C346 windshield rake differs by ~1–3° depending on custom/grafted bracket | Changes static horizon pixel `horizonFull` and `TAC` pitch offset. |
| **Front Bumper-to-Camera (`L_b2c`) & Front Axle** | C519 front overhang + cowl-to-mirror offset (stored in RH850 `SWP4`/`DE00`) | C346 hood/front overhang is slightly shorter (~30–60 mm class difference; verify exact bracket-to-bumper tape measurement on car) | Shifts monocular TTC distance `Z_bumper = Z_cam - L_b2c` by `ΔL_b2c` (at 10 m/s, 50 mm = 5 ms TTC — negligible). Verify wiper/hood bottom-edge visibility does not intrude into `LCParams` `ROI_0..ROI_6` or `HRCCParams` `ExposureControlRects`. |

### 6.2 What `SPC` / `TAC` / `TAC2` Handle Automatically vs. What Requires Manual Tuning

#### Handled Automatically (No Firmware Patch Needed)
1. **Pitch (Horizon) & Yaw Offset via `camera.conf` + `SPC` / `TAC`:**
   - `camera.conf` allows **`minHorizon = -40` to `maxHorizon = +110` px** (`≈ -6.3°` to `+17.3°` at L0 `f = 365 px`, or `-3.1°` to `+8.6°` at 1280px) and **`minYaw = -70` to `maxYaw = +70` px** (`±10.9°` at L0), plus **`maxRoll = 0.1 rad` (`5.73°`)**, and `TAC2.conf` allows up to **`tac2_max_foe_angle = 6°`**.
   - As long as the Mk3.5 windshield bracket holds the FF4 IPMA within **±3° pitch, ±3° yaw, and ±2° roll** of nominal horizontal forward aim, **UDS Service Routine `SPC` (dynamic road calibration on straight marked roads >50 km/h) or `TAC` (static target calibration)** converges automatically and stores the live horizon/yaw/roll in RH850 NVM, then pushes them to EyeQ3 via `Put_SPC_Parameters` / `Put_TAC_Parameters` (`mesp_manager.c`).
2. **Radar-Vision Range Fusion (`useRadarDistanceForCIPV: true` in `default.calib`):**
   - For vehicle ACC/FCW/AEB, `CIPV` range comes from the FF4 CCM radar, eliminating sensitivity to minor `H_cam` mismatch.
3. **Vehicle Width & Lateral Corridors:**
   - Mk3.5 (`~1823 mm`) vs Mk4 (`~1825 mm`) width is within `2 mm`, so `PCW`/`IPB` lateral margins (`currSide`, `predSide`, `AEB_overlap`) do **not** require modification.

#### Requires Verification / Manual Adjustment on Mk3.5
1. **Bracket Mechanical Aim & Frit Cutout (CRITICAL):**
   - Keep bracket roll **`< 2°`** (hard EyeQ3 limit `0.1 rad = 5.73°`), pitch within **`-3°..+8°`** (`-40..+110` px), and ensure the Mk3.5 windshield frit / mirror stem / rain-sensor housing does **not** shadow the `82.5°` horizontal FOV (`lens = 4067`, `f_L0 = 365`).
   - Verify the Mk3.5 hood edge and resting wipers sit **below** `HRCCParams.txt` `ExposureControlRects` (`Y_max = +32` px at sensor center `Y=480`, i.e., top `512` rows of `960`) and `LCParams.cfg` ROIs (`Y_max = +60` at L2 `320×240`, i.e., `120+60 = 180` of `240`). If wipers park high, `WiperDetectorParams` and AEC can be biased.
2. **RH850 `DE00` As-Built / `SWP4` Vehicle Geometry (on Host MCU, NOT EyeQ3 `SWP3`):**
   - Because `H_cam`, `L_b2c`, and wheelbase are configured via RH850 `DE00` As-Built / `SWP4` (`KAM_LROS_ModuleCfgVehicleType_V`) and `TAC` target inputs (`referencepointX_cm`, `distanceVehToTargets`, `latDistanceVehCenter`), select the Focus Mk4 / C519 `DE00` profile closest to Mk3.5 (`~1280–1320 mm` height, `~1823 mm` width, `2648 mm` vs `2700 mm` wheelbase) and measure **actual** mounted `H_cam` and bumper-to-camera distance before running `TAC` or `SPC`.
   - Note: `camera.conf` `horizonFull = 0` and `yawFull = 0` are **locked in `paramVerification.db`** — do **not** edit `camera.conf` inside `SWP3` to compensate for bracket tilt; use UDS `SPC`/`TAC` dynamic calibration (and keep `SWP3`/`SWP5` stock & RSA-valid!).
3. **Camera Heater (`C9224` Pins 1 & 8) & `LCParams`/`hlb.conf`:**
   - Either wire Mk3.5 `C1531A/B` camera heater to `C9224` Pins 8/1 (≤5A) or disable heater diagnostics in RH850 `DE00` As-Built; fogging inside the Mk3.5 bracket shroud will immediately degrade `LCParams.cfg` brightness/dusk detection and trigger `longTermSnowShutoff` / failsafes.
