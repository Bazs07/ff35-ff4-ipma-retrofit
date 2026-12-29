# FF4 CAN signals, E2E and RSCAN0 hooks (Track 2)

**ECUs:** IPMA camera `N1BT-14F397-AA` (cal `JX7T-14F398-AL`, Renesas RH850, little-endian) and CCM radar `JX7T-14D049-AD` (NXP PowerPC VLE, big-endian, core0).
**Status:** static analysis only. Nothing was flashed or tested on a car or bench.
**ID/DLC baseline:** `RE_TRACK1_CAN_IDS/FF4_CAN_ID_MASTER.json`. Its handle-indexed RX DLCs are used everywhere here, and validation reconciles every ID and DLC against it.

## 0. Deliverables

| file | content |
|---|---|
| `FF4_IPMA_CH0_CGEA13.dbc` | IPMA RSCAN0 ch0 = vehicle HS2-CAN (CGEA 1.3): 17 TX and the RX frames |
| `FF4_ADAS_PRIVATE_CAN.dbc` | IPMA RSCAN0 ch1 <-> CCM FlexCAN_0. Covers IPMA->CCM, CCM->IPMA, the CCM's 64 track frames, and third-node frames the CCM receives |
| `ff4_can_signals.json` | strict machine-readable database: every signal with bits (LSB first), DBC start bit, scale, confidence, layout and semantic evidence, receiver views and gateway routes |
| `validate_dbc.py` | automated validation, including the IPMA<->CCM machine-code cross-check. Output goes to `validation_report.json` |
| `can_signal_tables.md` | full per-message signal tables for both buses |
| `scripts/` | reproducible pipeline (see section 8) |

| bus | messages | signals |
|---|---|---|
| IPMA_CH0_HS2_CGEA13 | 75 | 373 |
| ADAS_PRIVATE_CAN | 107 | 836 |

Semantic confidence (excluding the 63 track copies): low 503, medium 58, high 18

## 1. Validation result (`python validate_dbc.py`)

| check | result | detail |
|---|---|---|
| S1_load_strict_IPMA_CH0_HS2_CGEA13 | PASS | 75 messages, 373 signals |
| S1_load_strict_ADAS_PRIVATE_CAN | PASS | 107 messages, 836 signals |
| S2_ids_complete_vs_track1 | PASS | {'missing': [], 'extra': []} |
| S2_dlc_equals_track1_sender_dlc | PASS |  |
| S2_receiver_dlc_le_sender_dlc | PASS | [['0x2a1', 'IPMA_TX', 8, 'CCM_RX', 1], ['0x200', 'IPMA_TX', 8, 'CCM_RX', 1], ['0x20', 'IPMA_TX', 8, 'CCM_RX', 5], ['0x8', 'IPMA_TX', 8, 'CCM_RX', 6], ['0x7', 'I |
| S3_no_bit_overlaps | PASS |  |
| S3_signals_inside_dlc | PASS |  |
| S4_dbc_bits_equal_json_bits | PASS |  |
| S5_roundtrip_encode_decode | PASS |  |
| S5_single_signal_bit_isolation | PASS |  |
| M1_ipma_machine_code_rederivation | PASS | checked 170, ok 170 |
| M2_ccm_decompile_reexecution | PASS | checked 723, ok 723 |
| X1_IPMA_ch1_TX_vs_CCM_RX | PASS | status counts {'MATCH': 42, 'RAW_TEMP_READ_INCLUDES_UNUSED_BITS': 1} |
| X2_CCM_TX_vs_IPMA_ch1_RX | PASS | status counts {'MATCH': 13} |
| X1_all_11_ipma_ch1_tx_paired_with_ccm_rx | PASS |  |
| X2_ccm_tx_to_ipma_pairs_present | PASS |  |
| X3_gateway_route_widths | PASS |  |
| E1_crc_scan_consistent_with_json | PASS | {'crc_hits': [], 'json_checksums': []} |
| S5 round-trip frames | 3240 | random raw values incl. min/max per signal, raw and scaled |

What the checks mean:
- **M1** re-runs the RH850 machine code for every IPMA signal backed by an IL setter or getter and gets the same bits.
- **M2** re-executes every CCM IL accessor from `core0_full_vle.c`.
- **X1 and X2** compare each receiver-side field with the sender's signals, bit for bit. Bits are compared as an ordered LSB-first list, so start bit, length, byte order and endianness all have to agree.

Receiver DLCs are shorter than the sender's DLC on several frames. Every receiver reads only a prefix of the frame:
- 0x2a1: IPMA_TX sends DLC 8, CCM_RX accepts DLC 1
- 0x200: IPMA_TX sends DLC 8, CCM_RX accepts DLC 1
- 0x20: IPMA_TX sends DLC 8, CCM_RX accepts DLC 5
- 0x8: IPMA_TX sends DLC 8, CCM_RX accepts DLC 6
- 0x7: IPMA_TX sends DLC 8, CCM_RX accepts DLC 1
- 0x4: IPMA_TX sends DLC 8, CCM_RX accepts DLC 3
- 0x2: IPMA_TX sends DLC 8, CCM_RX accepts DLC 5
- 0x171: CCM_TX sends DLC 8, IPMA_RX accepts DLC 6
- 0x101: CCM_TX sends DLC 8, IPMA_RX accepts DLC 2
- 0x100: CCM_TX sends DLC 8, IPMA_RX accepts DLC 2

## 2. Method: how the bit layouts were obtained

1. **Ghidra fix: the IRQ lock is not a no-return function.** The first headless import marked the IRQ-lock helper `FUN_00057954` as non-returning. That truncated 1,263 call sites, including most IL accessors. The re-import in `ghidra_tmp/T2_IPMA` disables "Non-Returning Functions - Discovered". The clean export `ghidra_tmp/ipma_all.c` has no "does not return" warnings, and the old export is kept as `ipma_all_v1_noreturnbug.c`.
2. **Second Ghidra bug: RH850 `BINS` stores.** Ghidra's RH850 SLEIGH mis-renders the `BINS` (bit insert) instruction. In the IPMA IL setters the decompiler shows only one of the two stores, with a wrong shift. For example, `FUN_00060e6a` appears as `byte0 = p>>3`, but the code really also writes p bits 0..2 into byte1 bits 5..7.
   - **Consequence:** IPMA TX layouts are never taken from Ghidra C.
   - `scripts/rh850emu.py` is a concrete RH850 G3K subset emulator. It covers formats I-XI, `prepare`/`dispose`, `BINS`, `set1`/`clr1`/`not1`/`tst1`, `cmov`/`setf` and `mulhi`.
   - It executes the raw ROM: setters get single-bit stimuli on r6..r9, getters get single-bit stimuli on RX-buffer bytes, and every `jarl LOCK ... jarl UNLOCK` critical section that stores into a TX buffer is run on its own (`scripts/ipma_emu_extract.py`, `scripts/ipma_sections.py`).
   - Sections are seeded with the function's constant base registers. The ROM-wide `jarl` scan also yields getter->setter gateway routes.
3. **Reads are reliable in both decompilers.** IPMA and CCM inline RX reads, and CCM inline TX writes, come from executing the decompiled statement with single-bit stimuli (`scripts/c_rx_inline.py`, `scripts/ccm_tx_inline.py`, `scripts/c_eval.py`, which wraps `<<` to 32 bits). CCM IL accessors come from `scripts/il_extract_ccm.py`.
4. **Merge** (`scripts/build_signal_db.py` -> `layout_db.json`):
   - priority is emulator-backed setters and getters, then sections, then CCM inline writes, then masked inline reads, then bare reads;
   - overlaps are resolved greedily, and rejected candidates are kept as `alternatives`.
5. **Semantics.** Names, scale, unit and enums come from four Sonnet passes over per-message bundles (`bundles/ipma`, `bundles/ccm2`). The layouts were frozen before these passes. Confidence counts are in section 0. Most names are descriptive, for example `Acc186_Flag_4A41`, where `4A41` is the source RAM variable `0xFEBE4A41`. Ford-style names are used only where scaling and usage support them, such as 0x3D3 `LatCtlCurv_No_Actl`, which is 2e-5 1/m with offset -0.02.
6. **DBC and Markdown generation.** A Haiku pass wrote `scripts/gen_dbc.py`, which emits the two DBCs and `can_signal_tables.md` from the JSON. `validate_dbc.py` then checks the output against the JSON bit by bit (S4).

## 3. IPMA ch0 - HS2-CAN (CGEA 1.3)

| dir | ID | name | DLC | RAM buffer | signals | bits mapped | layout sources |
|---|---|---|---|---|---|---|---|
| TX | 0x186 | ACCDATA | 8 | 0xFEBDF278 | 16 | 55/64 | emu_const:1, emu_setter:4, emu_section:11 |
| TX | 0x187 | ACCDATA_2 | 8 | 0xFEBDF280 | 11 | 43/64 | emu_section:10, emu_setter:1 |
| TX | 0x18A | ACCDATA_3 | 8 | 0xFEBDF4A8 | 29 | 51/64 | emu_setter:29 |
| TX | 0x3C1 | AutoDriveBeam_Data1 | 8 | 0xFEBDF288 | 10 | 60/64 | emu_setter:8, emu_section:2 |
| TX | 0x3C2 | AutoDriveBeam_Data2 | 8 | 0xFEBDF290 | 10 | 60/64 | emu_setter:8, emu_section:2 |
| TX | 0x3CA | Lane_Assist_Data1 | 8 | 0xFEBDF298 | 7 | 35/64 | emu_section:5, emu_setter:2 |
| TX | 0x3CD | Traffic_RecognitnData | 8 | 0xFEBDF488 | 16 | 51/64 | emu_setter:16 |
| TX | 0x3D0 | IPMA_Target_Data3D0 | 8 | 0xFEBDF2C0 | 8 | 49/64 | emu_setter:4, emu_section:4 |
| TX | 0x3D3 | LateralMotionControl | 8 | 0xFEBDF2A0 | 9 | 59/64 | emu_setter:4, emu_section:5 |
| TX | 0x3D4 | AutoDriveBeam_Data3 | 8 | 0xFEBDF2A8 | 10 | 60/64 | emu_setter:4, emu_section:6 |
| TX | 0x3D7 | IPMA_Target_Data3D7 | 8 | 0xFEBDF2B8 | 8 | 53/64 | emu_setter:4, emu_section:4 |
| TX | 0x3D8 | IPMA_Data | 8 | 0xFEBDF4B8 | 15 | 60/64 | emu_setter:15 |
| TX | 0x3D9 | IPMA_Data2 | 8 | 0xFEBDF4C8 | 17 | 38/64 | emu_setter:17 |
| TX | 0x3E5 | IPMA_CamStatus3E5 | 8 | 0xFEBDF4C0 | 3 | 35/64 | emu_setter:3 |
| TX | 0x3F2 | IPMA_PathData3F2 | 8 | 0xFEBDF2B0 | 6 | 53/64 | emu_setter:4, emu_section:2 |
| TX | 0x70E | UDS_Response_70E | 8 | 0xFEBDF480 | 0 | 0/64 |  |
| TX | 0x76C | UDS_Response_76C | 8 | 0xFEBDF4B0 | 0 | 0/64 |  |
| RX | 0x04C | Status_04C | 4 | 0xFEBDF33C | 3 | 6/32 | c_inline_read:3 |
| RX | 0x05A | Status_05A | 6 | 0xFEBDF3C4 | 1 | 3/48 | c_inline_read:1 |
| RX | 0x076 | Sig_076_Scaled15 | 3 | 0xFEBDF2E4 | 2 | 17/24 | emu_getter:1, c_inline_read:1 |
| RX | 0x077 | VehSpeed_077 | 4 | 0xFEBDFBAC | 2 | 28/32 | emu_getter:2 |
| RX | 0x07D | Sig_07D_Raw13 | 2 | 0xFEBDFBA8 | 1 | 13/16 | emu_getter:1 |
| RX | 0x07E | Sig_07E_Scaled16 | 6 | 0xFEBDF3B8 | 3 | 33/48 | emu_getter:2, c_inline_read:1 |
| RX | 0x082 | Msg_082 | 1 | 0xFEBDF3C0 | 0 | 0/8 |  |
| RX | 0x083 | Status_083_Switches | 6 | 0xFEBDE3C8 | 19 | 31/48 | c_inline_read:19 |
| RX | 0x085 | Sig_085_Scaled16 | 2 | 0xFEBDFBB4 | 1 | 16/16 | emu_getter:1 |
| RX | 0x091 | Yaw_Data_091 | 7 | 0xFEBDF340 | 2 | 18/56 | emu_getter:1, c_inline_read:1 |
| RX | 0x092 | Accel_Data_092 | 4 | 0xFEBDFBB0 | 2 | 26/32 | emu_getter:2 |
| RX | 0x165 | EngBrakeData_165 | 6 | 0xFEBDF320 | 7 | 22/48 | c_inline_read:7 |
| RX | 0x167 | Status_167 | 1 | 0xFEBDF328 | 2 | 6/8 | c_inline_read:2 |
| RX | 0x178 | Sig_178_Scaled10 | 8 | 0xFEBDF318 | 2 | 12/64 | c_inline_read:1, emu_getter:1 |
| RX | 0x188 | Status_188 | 1 | 0xFEBDF304 | 3 | 3/8 | c_inline_read:3 |
| RX | 0x200 | Status_200 | 7 | 0xFEBDF360 | 1 | 4/56 | c_inline_read:1 |
| RX | 0x202 | Status_202 | 8 | 0xFEBDF330 | 4 | 30/64 | c_inline_read:2, emu_getter:2 |
| RX | 0x204 | EngVehicleSpThrottle_204 | 3 | 0xFEBDF32C | 2 | 12/24 | c_inline_read:1, emu_getter:1 |
| RX | 0x213 | Status_213 | 8 | 0xFEBDF2D0 | 20 | 32/64 | c_inline_read:19, emu_getter:1 |
| RX | 0x216 | Status_216 | 5 | 0xFEBDF2E8 | 2 | 4/40 | c_inline_read:2 |
| RX | 0x217 | WheelSpeed_217 | 8 | 0xFEBDF4A0 | 4 | 60/64 | emu_getter:4 |
| RX | 0x230 | GearData_230 | 2 | 0xFEBDF338 | 1 | 5/16 | c_inline_read:1 |
| RX | 0x23A | Sig_23A_Scaled9x4 | 8 | 0xFEBDF2C8 | 5 | 44/64 | emu_getter:4, c_inline_read:1 |
| RX | 0x242 | Status_242 | 5 | 0xFEBDF368 | 2 | 24/40 | emu_getter:1, c_inline_read:1 |
| RX | 0x263 | Msg_263 | 1 | 0xFEBDFBB8 | 0 | 0/8 |  |
| RX | 0x334 | IPMA_RX_334_Status | 7 | 0xFEBDF38C | 2 | 3/56 | c_inline_read:2 |
| RX | 0x3A6 | IPMA_RX_3A6_SideObjDet_A | 7 | 0xFEBDF39C | 5 | 17/56 | c_inline_read:5 |
| RX | 0x3A7 | IPMA_RX_3A7_SideObjDet_B | 7 | 0xFEBDF358 | 5 | 17/56 | c_inline_read:5 |
| RX | 0x3B3 | IPMA_RX_3B3_DrvAssistStatus | 8 | 0xFEBDF2F8 | 9 | 28/64 | c_inline_read:9 |
| RX | 0x3C3 | IPMA_RX_3C3_Status | 2 | 0xFEBDF370 | 2 | 3/16 | c_inline_read:2 |
| RX | 0x3CC | IPMA_RX_3CC_Status | 1 | 0xFEBDF3B0 | 4 | 5/8 | c_inline_read:4 |
| RX | 0x3E0 | IPMA_RX_3E0_Data | 5 | 0xFEBDF310 | 4 | 40/40 | emu_getter:2, c_inline_read:2 |
| RX | 0x3E2 | IPMA_RX_3E2_Data | 6 | 0xFEBDF394 | 4 | 38/48 | emu_getter:2, c_inline_read:2 |
| RX | 0x3EB | IPMA_RX_3EB_Data | 2 | 0xFEBDF300 | 2 | 11/16 | c_inline_read:2 |
| RX | 0x40A | IPMA_RX_40A_Config8 | 8 | 0xFEBDF498 | 8 | 64/64 | c_inline_read:8 |
| RX | 0x416 | IPMA_RX_416_Status | 6 | 0xFEBDF2D8 | 2 | 6/48 | c_inline_read:2 |
| RX | 0x417 | IPMA_RX_417_Status | 3 | 0xFEBDF3B4 | 2 | 5/24 | c_inline_read:2 |
| RX | 0x41E | IPMA_RX_41E_Status | 1 | 0xFEBDF2E0 | 1 | 3/8 | c_inline_read:1 |
| RX | 0x420 | IPMA_RX_420_Status | 7 | 0xFEBDF3CC | 1 | 6/56 | c_inline_read:1 |
| RX | 0x422 | IPMA_RX_422_Unused | 6 | 0xFEBDF490 | 0 | 0/48 |  |
| RX | 0x423 | IPMA_RX_423_Data | 7 | 0xFEBDF3A8 | 2 | 10/56 | emu_getter:1, c_inline_read:1 |
| RX | 0x430 | IPMA_RX_430_Data | 6 | 0xFEBDF308 | 7 | 30/48 | c_inline_read:6, emu_getter:1 |
| RX | 0x431 | IPMA_RX_431_Scaled | 2 | 0xFEBDF374 | 4 | 9/16 | c_inline_read:4 |
| RX | 0x438 | IPMA_RX_438_Status | 7 | 0xFEBDF378 | 4 | 10/56 | c_inline_read:4 |
| RX | 0x43A | IPMA_RX_43A_Status | 7 | 0xFEBDF384 | 2 | 2/56 | c_inline_read:2 |
| RX | 0x443 | IPMA_RX_443_Flag | 1 | 0xFEBDF380 | 1 | 1/8 | c_inline_read:1 |
| RX | 0x44C | IPMA_RX_44C_Data | 2 | 0xFEBDF3A4 | 1 | 1/16 | c_inline_read:1 |
| RX | 0x45A | IPMA_RX_45A_Unused | 8 | 0xFEBDF4D0 | 0 | 0/64 |  |
| RX | 0x45C | IPMA_RX_45C_Unused | 1 | 0xFEBDFBBC | 0 | 0/8 |  |
| RX | 0x462 | IPMA_RX_462_Data | 8 | 0xFEBDE3B8 | 8 | 55/64 | c_inline_read:5, emu_getter:3 |
| RX | 0x464 | IPMA_RX_464_Data | 5 | 0xFEBDF4D8 | 1 | 16/40 | emu_getter:1 |
| RX | 0x466 | IPMA_RX_466_GpsUtcTime | 7 | 0xFEBDE3C0 | 7 | 32/56 | c_inline_read:7 |
| RX | 0x4B0 | IPMA_RX_4B0_VehMotion | 7 | 0xFEBDF2F0 | 3 | 25/56 | emu_getter:2, c_inline_read:1 |
| RX | 0x4BE | IPMA_RX_4BE_Payload8 | 8 | 0xFEBDF350 | 8 | 64/64 | c_inline_read:8 |
| RX | 0x4BF | IPMA_RX_4BF_Payload8 | 8 | 0xFEBDF348 | 8 | 64/64 | c_inline_read:8 |
| RX | 0x706 | IPMA_RX_706_DiagReq | 8 | - | 0 | 0/64 |  |
| RX | 0x764 | IPMA_RX_764_DiagReq | 8 | - | 0 | 0/64 |  |
| RX | 0x7DF | IPMA_RX_7DF_FuncDiagReq | 8 | - | 0 | 0/64 |  |

Notes:
- **0x187 is listed as both TX and RX on ch0** (Track 1), and the RX handle points at the same RAM buffer `0xFEBDF280` as the TX frame. It is defined once in the DBC, as IPMA TX.
- **Unread RX frames.** 0x082, 0x263, 0x422, 0x45A and 0x45C are received but no reader of their buffers was found, so they are in the DBC without signals. 0x7DF, 0x706 and 0x764 are diagnostic frames, also without signals.
- **Byte copies.** 0x40A and 0x4BE/0x4BF are copied as whole 8-byte blocks, 0x4BE/0x4BF byte-reversed.

### 3.1 Key ch0 messages


**0x3D3 `LateralMotionControl`** (IPMA -> Vector__XXX, DLC 8, RAM 0xFEBDF2A0)  
LCA/path-following request IPMA->PSCM (0x3D3, ch0), FUN_00048374/00048526. Scalings match Ford LatCtl* signals (curvature, curv rate, path angle, path offset). F08 = value/2 6-bit (clamped 0x7e). No counter/CRC in FIELDS

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| LatCtlCurv_No_Actl | 7\|11@0+ | 2e-05 | -0.02 | 1/m | -0.02..0.02094 | high | ipma_emu_setter FUN_000617a0 |
| LatCtlCurv_NoRate_Actl | 12\|13@0+ | 2.5e-07 | -0.001024 | 1/m^2 | -0.001024..0.00102375 | medium | ipma_emu_setter FUN_000617ec |
| LatCtlPath_An_Actl | 31\|11@0+ | 0.0005 | -0.5 | rad | -0.5..0.5235 | medium | ipma_emu_setter FUN_0006183c |
| LatCtl_D_Rq | 34\|3@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048374 |
| LatCtlRampType_D_Rq | 32\|2@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048374 |
| LatCtlPathOffst_L_Actl | 47\|10@0+ | 0.01 | -5.12 | m | -5.12..5.11 | medium | ipma_emu_setter FUN_00061888 |
| LatCtlPrecision_D_Rq | 52\|2@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048374 |
| HandsOffCnfm_B_Rq | 51\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048374 |
| LatCtlRng_L_Max | 58\|6@1+ | 2 | 0 | m? | 0..126 | low | ipma_emu_section FUN_00048374 |

**0x3C1 `AutoDriveBeam_Data1`** (IPMA -> Vector__XXX, DLC 8, RAM 0xFEBDF288)  
Glare-free / auto-drive-beam object frame to HCM (0x3C1, ch0): two (H 11b, V 9b) position pairs in 0.02 steps (+/-20 / -8..2.2, likely camera angles), two 4-bit coarse values (/100, 0..15), state nibbles. Built in FUN_00

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| AdbAngH_1_deg | 7\|11@0+ | 0.02 | -20 | deg? | -20..20.94 | low | ipma_emu_setter FUN_00061cac |
| AdbState_1_2b | 11\|2@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00061d9a |
| AdbState_2_2b | 9\|2@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00061d42 |
| AdbAngV_1_deg | 8\|9@0+ | 0.02 | -8 | deg? | -8..2.22 | low | ipma_emu_setter FUN_00061cf8 |
| AdbAngH_2_deg | 31\|11@0+ | 0.02 | -20 | deg? | -20..20.94 | low | ipma_emu_setter FUN_00061df2 |
| AdbAngV_2_deg | 36\|9@0+ | 0.02 | -8 | deg? | -8..2.22 | low | ipma_emu_setter FUN_00061e3e |
| AdbDist_1_100m | 40\|4@1+ | 1 | 0 | x100 (clamp 1500/100) | 0..15 | low | ipma_emu_section FUN_000478f0 |
| AdbDist_2_100m | 52\|4@1+ | 1 | 0 | x100 (clamp 1500/100) | 0..15 | low | ipma_emu_section FUN_000478f0 |
| AdbState_3_4b | 60\|4@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00061eec |
| AdbState_4_4b | 56\|4@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00061e96 |

**0x3CA `Lane_Assist_Data1`** (IPMA -> Vector__XXX, DLC 8, RAM 0xFEBDF298)  
LKA/LDW request to PSCM (0x3CA, ch0), built in FUN_00048050. F03 curvature (5e-6, -0.01024) and F04 reference angle (0.05, -102.4 deg) match Ford Lane_Assist_Data1 LaCurvature_No_Calc / LaRefAng_No_Req. No counter/CRC.

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| LaStatus3b_Hi_4A06 | 5\|3@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048050 |
| LaStatus3b_Mid_4A05 | 2\|3@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048050 |
| LaStatus2b_Lo_4A04 | 0\|2@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048050 |
| LaCurvature_No_Calc | 15\|12@0+ | 5e-06 | -0.01024 | 1/m | -0.01024..0.01023 | medium | ipma_emu_setter FUN_00062d14 |
| LaRefAng_No_Req | 19\|12@0+ | 0.05 | -102.4 | deg | -102.4..102.35 | medium | ipma_emu_setter FUN_00062d60 |
| La_Flag_4A63 | 39\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048050 |
| La_Val2_4A07 | 37\|2@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00048050 |

**0x18A `ACCDATA_3`** (IPMA -> Vector__XXX, DLC 8, RAM 0xFEBDF4A8)  
ACC data 3 (0x18A, ch0): bank of 1/2/3-bit state fields set from RAM bytes 0xFEBE49EC..4A5E in FUN_0004777c (flags are '== 1' tests). Meaning unresolved; names carry source RAM tag.

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Acc18A_Val3_49FF | 5\|3@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00062eac |
| Acc18A_Flag_4A5B | 4\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00062e5a |
| Acc18A_Val3_4A00 | 1\|3@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00062e02 |
| Acc18A_Flag_4A47 | 0\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00062db0 |
| Acc18A_Flag_4A56 | 15\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_0006313e |
| Acc18A_Flag_4A46 | 14\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_000630ec |
| Acc18A_Flag_4A59 | 13\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_0006309a |
| Acc18A_Flag_4A4D | 11\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00062ff6 |
| Acc18A_Flag_4A58 | 10\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00062fa4 |
| Acc18A_Flag_4A57 | 8\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00062f00 |
| Acc18A_Flag_4A50 | 22\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063330 |
| Acc18A_Flag_4A5E | 21\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_000632de |
| Acc18A_Val2_49FE | 19\|2@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063286 |
| Acc18A_Flag_4A43 | 17\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_000631e2 |
| Acc18A_Val4_49EC | 28\|4@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_0006342a |
| Acc18A_Val4_49EE | 24\|4@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_000633d4 |
| Acc18A_Val2_49EF | 38\|2@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_000635ca |
| Acc18A_Flag_4A5C | 37\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063578 |
| Acc18A_Flag_4A44 | 36\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063526 |
| Acc18A_Flag_4A4A | 35\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_000634d4 |
| Acc18A_Val3_49ED | 32\|3@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_0006347e |
| Acc18A_Flag_4A5A | 47\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063724 |
| Acc18A_Val2_4A1C | 45\|2@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_000636cc |
| Acc18A_Val3_4A1D | 42\|3@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063674 |
| Acc18A_Val2_x24 | 40\|2@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_0006361e |
| Acc18A_Flag_4A4F | 55\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063876 |
| Acc18A_Flag_4A48 | 54\|1@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063824 |
| Acc18A_Val3_4A1F | 51\|3@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_000637cc |
| Acc18A_Val3_4A1E | 48\|3@1+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063776 |

**0x187 `ACCDATA_2`** (IPMA -> Vector__XXX, DLC 8, RAM 0xFEBDF280)  
ACC data 2 (0x187, ch0): built in FUN_00047574 from RAM struct 0xFEBE49xx/4Axx. F03 = signed accel-like value -20..11.94 (0.0039), F04 = percent 0..100 step 0.5.

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Acc187_Val8_49F6 | 0\|8@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |
| Acc187_Flag_4A52 | 15\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |
| Acc187_Val2_49F4 | 13\|2@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |
| Acc187_A_Val | 12\|13@0+ | 0.0039 | -20 | m/s^2 | -20..11.9449 | medium | ipma_emu_setter FUN_000638c8 |
| Acc187_Percent | 24\|8@1+ | 0.5 | 0 | % | 0..100 | medium | ipma_emu_section FUN_00047574 |
| Acc187_Flag_4A61 | 37\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |
| Acc187_Val4_49F5 | 44\|4@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |
| Acc187_Val2_49F7 | 54\|2@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |
| Acc187_Val2_4A01 | 52\|2@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |
| Acc187_Flag_4A60 | 51\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |
| Acc187_Flag_4A5F | 50\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_00047574 |

**0x186 `ACCDATA`** (IPMA -> Vector__XXX, DLC 8, RAM 0xFEBDF278)  
ACC/AEB style longitudinal request frame (0x186, ch0). F01/F02/F15 scaling quoted from FUN_000472ce; flags are 0/1 copies of RAM bytes at 0xFEBE4A3E..55 (==1 test). Send-on-change (event 0x?).

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Acc186_Const_Bits6_7 | 6\|2@1+ | 1 | 0 |  |  | medium | ipma_emu_const FUN_000472ce |
| AccBrkTot_A_Rq | 4\|13@0+ | 0.0039 | -20 | m/s^2 | -20..11.9449 | medium | ipma_emu_setter FUN_00063918 |
| AccPrpl_A_Rq | 17\|10@0+ | 0.01 | -5 | m/s^2 | -5..5.23 | low | ipma_emu_setter FUN_00063968 |
| Acc186_Flag_4A41 | 39\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A40 | 38\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A53 | 37\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A49 | 34\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A45 | 33\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| AccVeh_V_Trg | 32\|9@0+ | 0.5 | 0 | km/h? | 0..255.5 | low | ipma_emu_setter FUN_000639b8 |
| Acc186_Flag_4A3E | 55\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A3F | 54\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A42 | 53\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A54 | 52\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A55 | 51\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| Acc186_Flag_4A51 | 50\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_000472ce |
| AccPrpl_A_Pred | 49\|10@0+ | 0.01 | -5 | m/s^2 | -5..5.23 | low | ipma_emu_setter FUN_00063a02 |

## 4. Private ADAS CAN (IPMA RSCAN0 ch1 <-> CCM FlexCAN_0)

| ID | name | TX -> RX | DLC | signals | receiver view checked |
|---|---|---|---|---|---|
| 0x001 | IPMA_Ch1_001 | IPMA -> CCM | 8 | 3 | CCM(3 fields) |
| 0x002 | IPMA_Ch1_002 | IPMA -> CCM | 8 | 7 | CCM(7 fields) |
| 0x004 | IPMA_Ch1_004 | IPMA -> CCM | 8 | 1 | CCM(1 fields) |
| 0x005 | IPMA_Ch1_005 | IPMA -> CCM | 8 | 8 | CCM(8 fields) |
| 0x006 | IPMA_Ch1_006 | IPMA -> CCM | 8 | 8 | CCM(8 fields) |
| 0x007 | IPMA_Ch1_007 | IPMA -> CCM | 8 | 1 | CCM(1 fields) |
| 0x008 | IPMA_Ch1_008 | IPMA -> CCM | 8 | 6 | CCM(4 fields) |
| 0x010 | IPMA_RadarCmd_010 | EXT_NODE -> CCM | 4 | 1 | - |
| 0x011 | CamAlign_011 | EXT_NODE -> CCM | 6 | 3 | - |
| 0x012 | RX_012_Unused | EXT_NODE -> CCM | 6 | 0 | - |
| 0x013 | RX_013_Unused | EXT_NODE -> CCM | 8 | 0 | - |
| 0x014 | RX_014_Unused | EXT_NODE -> CCM | 5 | 0 | - |
| 0x015 | VehMode_015 | EXT_NODE -> CCM | 3 | 3 | - |
| 0x020 | IPMA_Ch1_020 | IPMA -> CCM | 8 | 8 | CCM(6 fields) |
| 0x021 | Rdr_FaultBitmap_021 | CCM -> Vector__XXX | 8 | 45 | - |
| 0x022 | Rdr_FaultBitmap_022 | CCM -> Vector__XXX | 8 | 5 | - |
| 0x100 | Rdr_Hdr_100 | CCM -> IPMA | 8 | 3 | IPMA(2 fields) |
| 0x101 | Rdr_Status_101 | CCM -> IPMA | 8 | 11 | IPMA(9 fields) |
| 0x105 | Rdr_Id_105 | CCM -> Vector__XXX | 8 | 4 | - |
| 0x108 | Rdr_SwVersion_108 | CCM -> Vector__XXX | 8 | 6 | - |
| 0x109 | Rdr_HwMonitor_109 | CCM -> Vector__XXX | 8 | 8 | - |
| 0x10C | Obj_10C | EXT_NODE -> CCM | 8 | 4 | - |
| 0x10D | Obj_10D | EXT_NODE -> CCM | 8 | 4 | - |
| 0x10E | RX_10E_Unused | EXT_NODE -> CCM | 1 | 0 | - |
| 0x120 | CCM_Track_00 | CCM -> Vector__XXX | 8 | 10 | - |
| 0x170 | Rdr_ScanTrailer_170 | CCM -> Vector__XXX | 8 | 5 | - |
| 0x171 | Rdr_ScanTime_171 | CCM -> IPMA | 8 | 2 | IPMA(2 fields) |
| 0x173 | Rdr_AlignStatus_173 | CCM -> Vector__XXX | 8 | 5 | - |
| 0x174 | Rdr_Core1Hdr_174 | CCM -> Vector__XXX | 8 | 3 | - |
| 0x175 | Rdr_Reserved_175 | CCM -> Vector__XXX | 8 | 4 | - |
| 0x1F0 | XCP_CmdIn_1F0 | EXT_NODE -> CCM | 8 | 0 | - |
| 0x1F1 | Eng_Bytes_1F1 | CCM -> Vector__XXX | 8 | 8 | - |
| 0x1F2 | RX_1F2_Unused | EXT_NODE -> CCM | 8 | 0 | - |
| 0x1F3 | Eng_Bytes_1F3 | CCM -> Vector__XXX | 8 | 8 | - |
| 0x1F4 | Eng_Bytes_1F4 | CCM -> Vector__XXX | 8 | 8 | - |
| 0x200 | IPMA_Ch1_200 | IPMA -> CCM | 8 | 1 | CCM(0 fields) |
| 0x201 | RX_201_Unused | EXT_NODE -> CCM, IPMA | 1 | 0 | IPMA(2 fields) |
| 0x202 | IPMA_Ch1_202 | IPMA -> CCM | 8 | 5 | CCM(4 fields) |
| 0x2A1 | IPMA_Ch1_2A1 | IPMA -> CCM | 8 | 1 | CCM(1 fields) |
| 0x4F9 | RX_4F9_Params | EXT_NODE -> CCM | 8 | 2 | - |
| 0x4FA | RX_4FA_Params | EXT_NODE -> CCM | 8 | 5 | - |
| 0x764 | UDS_PhysReq_764 | EXT_NODE -> CCM | 8 | 0 | - |
| 0x76C | UDS_Resp_76C | CCM -> IPMA | 8 | 0 | IPMA(0 fields) |
| 0x7DF | UDS_FuncReq_7DF | EXT_NODE -> CCM | 8 | 0 | - |
| 0x121..0x15F | CCM_Track_01..63 | CCM -> - | 8 | 10 each | layout identical to 0x120 (checked by build) |

### 4.1 Cross-ECU validation: IPMA ch1 TX (RH850 machine code) -> CCM RX (`core0_full_vle.c`)

| ID | receiver field (func) | receiver layout | sender signal | sender layout | sender evidence | status |
|---|---|---|---|---|---|---|
| 0x001 | F00 (FUN_010193fc) | 7\|32@Motorola | Ch1_001_Val32_DID_C000 | 7\|32@Motorola | ipma_emu_setter FUN_00063d8a | **MATCH** |
| 0x001 | F01 (FUN_01019444) | 39\|16@Motorola | Ch1_001_Gw_RX077_b0b1 | 39\|16@Motorola | ipma_emu_setter FUN_00063de0 | **MATCH** |
| 0x001 | F02 (FUN_0101947c) | 55\|16@Motorola | Ch1_001_Gw_RX091_b2b3 | 55\|16@Motorola | ipma_emu_setter FUN_00063e24 | **MATCH** |
| 0x002 | F00 (FUN_0100d5d8) | 0\|8@Intel | Ch1_002_Gw_RX242_b4 | 0\|8@Intel | ipma_emu_section FUN_0005f70a | **MATCH** |
| 0x002 | F01 (FUN_0100d5d8) | 12\|4@Intel | Ch1_002_Gw_RX230_b1_bits1to4 | 12\|4@Intel | ipma_emu_section FUN_0005f70a | **MATCH** |
| 0x002 | F02 (FUN_010193c4) | 23\|10@Motorola | Ch1_002_Gw_RX178_b6b7_10b | 23\|10@Motorola | ipma_emu_setter FUN_00063d3e | **MATCH** |
| 0x002 | F03 (FUN_0100d5d8) | 26\|4@Intel | Ch1_002_Mode_Remap | 26\|4@Intel | ipma_emu_section FUN_0004ea56 | **MATCH** |
| 0x002 | F04 (FUN_0100d5d8) | 37\|3@Intel | Ch1_002_Gw_RX165_b1 | 37\|3@Intel | ipma_emu_section FUN_0005f70a | **MATCH** |
| 0x002 | F05 (FUN_0100d5d8) | 35\|2@Intel | Ch1_002_Gw_RX167_b0_bits4to5 | 35\|2@Intel | ipma_emu_section FUN_0005f70a | **MATCH** |
| 0x002 | F06 (FUN_0100d5d8) | 32\|3@Intel | Ch1_002_Gw_RX167_b0_bits1to3 | 32\|3@Intel | ipma_emu_section FUN_0005f70a | **MATCH** |
| 0x004 | F00 (FUN_01019384) | 7\|24@Motorola | Ch1_004_Gw_RX430_b1to3 | 7\|24@Motorola | ipma_emu_setter FUN_00063cf2 | **MATCH** |
| 0x005 | F00 (FUN_01019508) | 0\|8@Intel | Ch1_005_Byte0 | 0\|8@Intel | ipma_emu_section FUN_00063c82 | **MATCH** |
| 0x005 | F01 (FUN_01019508) | 8\|8@Intel | Ch1_005_Byte1 | 8\|8@Intel | ipma_emu_section FUN_00063c82 | **MATCH** |
| 0x005 | F02 (FUN_01019508) | 16\|8@Intel | Ch1_005_Byte2 | 16\|8@Intel | ipma_emu_section FUN_00063c82 | **MATCH** |
| 0x005 | F03 (FUN_01019508) | 24\|8@Intel | Ch1_005_Byte3 | 24\|8@Intel | ipma_emu_section FUN_00063c82 | **MATCH** |
| 0x005 | F04 (FUN_01019508) | 32\|8@Intel | Ch1_005_Byte4 | 32\|8@Intel | ipma_emu_section FUN_00063c82 | **MATCH** |
| 0x005 | F05 (FUN_01019508) | 40\|8@Intel | Ch1_005_Byte5 | 40\|8@Intel | ipma_emu_section FUN_00063c82 | **MATCH** |
| 0x005 | F06 (FUN_01019508) | 48\|8@Intel | Ch1_005_Byte6 | 48\|8@Intel | ipma_emu_section FUN_00063c82 | **MATCH** |
| 0x005 | F07 (FUN_01019508) | 56\|8@Intel | Ch1_005_Byte7 | 56\|8@Intel | ipma_emu_section FUN_00063c82 | **MATCH** |
| 0x006 | F00 (FUN_010194b4) | 0\|8@Intel | Ch1_006_Byte0 | 0\|8@Intel | ipma_emu_section FUN_00063c12 | **MATCH** |
| 0x006 | F01 (FUN_010194b4) | 8\|8@Intel | Ch1_006_Byte1 | 8\|8@Intel | ipma_emu_section FUN_00063c12 | **MATCH** |
| 0x006 | F02 (FUN_010194b4) | 16\|8@Intel | Ch1_006_Byte2 | 16\|8@Intel | ipma_emu_section FUN_00063c12 | **MATCH** |
| 0x006 | F03 (FUN_010194b4) | 24\|8@Intel | Ch1_006_Byte3 | 24\|8@Intel | ipma_emu_section FUN_00063c12 | **MATCH** |
| 0x006 | F04 (FUN_010194b4) | 32\|8@Intel | Ch1_006_Byte4 | 32\|8@Intel | ipma_emu_section FUN_00063c12 | **MATCH** |
| 0x006 | F05 (FUN_010194b4) | 40\|8@Intel | Ch1_006_Byte5 | 40\|8@Intel | ipma_emu_section FUN_00063c12 | **MATCH** |
| 0x006 | F06 (FUN_010194b4) | 48\|8@Intel | Ch1_006_Byte6 | 48\|8@Intel | ipma_emu_section FUN_00063c12 | **MATCH** |
| 0x006 | F07 (FUN_010194b4) | 56\|8@Intel | Ch1_006_Byte7 | 56\|8@Intel | ipma_emu_section FUN_00063c12 | **MATCH** |
| 0x007 | F00 (FUN_0100d800) | 0\|8@Intel | Ch1_007_Byte0 | 0\|8@Intel | ipma_emu_section FUN_0004e74c | **MATCH** |
| 0x008 | F00 (FUN_0100d394) | 0\|8@Intel | Ch1_008_Byte0_Rec | 0\|8@Intel | ipma_emu_section FUN_0004e794 | **MATCH** |
| 0x008 | F01 (FUN_0100d394) | 8\|8@Intel | Ch1_008_Byte1_Rec | 8\|8@Intel | ipma_emu_section FUN_0004e794 | **MATCH** |
| 0x008 | F02 (FUN_0100d394) | 16\|8@Intel | Ch1_008_Row_Off0xFC | 16\|8@Intel | ipma_emu_section FUN_0004e794 | **MATCH** |
| 0x008 | F03 (FUN_0100d394) | 32\|8@Intel | Ch1_008_Row_Off0x104 | 32\|8@Intel | ipma_emu_section FUN_0004e794 | **MATCH** |
| 0x020 | F00 (FUN_01019264) | 7\|11@Motorola | Ch1_020_Val11 | 7\|11@Motorola | ipma_emu_setter FUN_00063b7a | **MATCH** |
| 0x020 | F01 (FUN_0100d334) | 12\|1@Intel | Ch1_020_Flag_0A1B | 12\|1@Intel | ipma_emu_section FUN_0004e876 | **MATCH** |
| 0x020 | F02 (FUN_0100d334) | 11\|1@Intel | Ch1_020_Flag_x02 | 11\|1@Intel | ipma_emu_section FUN_0004e876 | **MATCH** |
| 0x020 | F03 (FUN_0101929c) | 23\|12@Motorola | Ch1_020_Val12 | 23\|12@Motorola | ipma_emu_setter FUN_00063bc6 | **MATCH** |
| 0x020 | F04 (FUN_0100d334) | 27\|1@Intel | Ch1_020_Flag_x05 | 27\|1@Intel | ipma_emu_section FUN_0004e876 | **MATCH** |
| 0x020 | F05 (FUN_0100bd34) | 32\|8@Intel | - | - | - | **RAW_TEMP_READ_INCLUDES_UNUSED_BITS** |
| 0x202 | F00 (FUN_01018fb4) | 7\|13@Motorola | Ch1_202_AngleA_deg | 7\|13@Motorola | ipma_emu_setter FUN_00063a52 | **MATCH** |
| 0x202 | F01 (FUN_01018fec) | 23\|10@Motorola | Ch1_202_AngleB_deg | 23\|10@Motorola | ipma_emu_setter FUN_00063a9e | **MATCH** |
| 0x202 | F02 (FUN_01019024) | 39\|16@Motorola | Ch1_202_Scale_0p9 | 39\|16@Motorola | ipma_emu_setter FUN_00063aea | **MATCH** |
| 0x202 | F03 (FUN_0101905c) | 55\|14@Motorola | Ch1_202_Val_0p01 | 55\|14@Motorola | ipma_emu_setter FUN_00063b2e | **MATCH** |
| 0x2A1 | F00 (FUN_0100d904) | 7\|1@Intel | Ch1_2A1_Flag_0A1A | 7\|1@Intel | ipma_emu_section FUN_0004ec7c | **MATCH** |

`RAW_TEMP_READ_INCLUDES_UNUSED_BITS`: on 0x020 the CCM loads all of byte4 into a temporary (`bVar8 = (byte)(uRam4000338e >> 8)` in `FUN_0100bd34`). It then uses only `bVar8 >> 7` and `bVar8 >> 6 & 1`, which are exactly the IPMA bits 39 and 38. Those two bits are also listed as MATCH rows. Bits 0..5 of byte4 are never written by the IPMA and never consumed by the CCM.

### 4.2 Cross-ECU validation: CCM TX -> IPMA ch1 RX

| ID | receiver field (func) | receiver layout | sender signal | sender layout | sender evidence | status |
|---|---|---|---|---|---|---|
| 0x100 | F00 (FUN_0004edf2) | 0\|8@Intel | Rdr_Hdr_Const2 | 0\|8@Intel | ccm_il_setter FUN_0102334c | **MATCH** |
| 0x100 | F01 (FUN_0004edf2) | 8\|8@Intel | Rdr_Hdr_Const7 | 8\|8@Intel | ccm_il_setter FUN_01023380 | **MATCH** |
| 0x101 | F00 (FUN_0004edf2) | 7\|1@Intel | Rdr_NewScanFrame | 7\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x101 | F01 (FUN_0004edf2) | 6\|1@Intel | Rdr_AnyFault_Sum | 6\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x101 | F02 (FUN_0004edf2) | 5\|1@Intel | Rdr_Fault_Idx40 | 5\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x101 | F03 (FUN_0004edf2) | 4\|1@Intel | Rdr_Fault_Idx42 | 4\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x101 | F04 (FUN_0004edf2) | 3\|1@Intel | Rdr_Fault_Idx38 | 3\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x101 | F05 (FUN_0004edf2) | 2\|1@Intel | Rdr_FaultGrp_33_34 | 2\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x101 | F06 (FUN_0004edf2) | 1\|1@Intel | Rdr_FaultGrp_B | 1\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x101 | F07 (FUN_0004edf2) | 0\|1@Intel | Rdr_NoAlignActive | 0\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x101 | F08 (FUN_0004edf2) | 8\|1@Intel | Rdr_FaultFlag_B4b7_B0b5 | 8\|1@Intel | ccm_c_inline_write FUN_0100fb6c | **MATCH** |
| 0x171 | F00 (FUN_00060c8c) | 7\|32@Motorola | Rdr_CycleCnt32 | 7\|32@Motorola | ccm_il_setter FUN_01019d10 | **MATCH** |
| 0x171 | F01 (FUN_00060cd6) | 39\|11@Motorola | Rdr_FrameAge | 39\|11@Motorola | ccm_il_setter FUN_01019d68 | **MATCH** |

Only 0x100, 0x101 and 0x171 (plus diagnostic 0x76C) of the CCM's 80 TX frames are received by the IPMA RH850 (Track 1). 0x201 on ch1 comes from a third node, not from the CCM. The 64 track frames 0x120..0x15F are not accepted by the IPMA RH850 software path.

### 4.3 Gateway routes inside the IPMA (HS2 RX -> ch1 TX)

All routes are in `FUN_0005f70a`, the event-flag-driven IL gateway task:
| HS2 RX source | -> Ch1 TX | how | code |
|---|---|---|---|
| RX_077_ch0 (getter 0x00060BD0) | TX_001_ch1 | getter->setter call pair | FUN_0005f70a @0x0005F796 -> setter 0x00063DE0 |
| RX_091_ch0 (getter 0x00060A9C) | TX_001_ch1 | getter->setter call pair | FUN_0005f70a @0x0005F7B0 -> setter 0x00063E24 |
| RX_178_ch0 (getter 0x000609DC) | TX_002_ch1 | getter->setter call pair | FUN_0005f70a @0x0005F82A -> setter 0x00063D3E |
| RX_430_ch0 (getter 0x0006047E) | TX_004_ch1 | getter->setter call pair | FUN_0005f70a @0x0005F8D8 -> setter 0x00063CF2 |
| RX_242_ch0.b4 bits 0..7 | TX_002_ch1 start 0 len 8 | locked copy | FUN_0005f70a lock@0x0005F7CA |
| RX_230_ch0.b1 bits 1..4 | TX_002_ch1 start 12 len 4 | locked copy | FUN_0005f70a lock@0x0005F7F0 |
| RX_167_ch0.b0 bits 1..3 | TX_002_ch1 start 32 len 3 | locked copy | FUN_0005f70a lock@0x0005F844 |
| RX_167_ch0.b0 bits 4..5 | TX_002_ch1 start 35 len 2 | locked copy | FUN_0005f70a lock@0x0005F86C |
| RX_165_ch0.b1 bits 0..2 | TX_002_ch1 start 37 len 3 | locked copy | FUN_0005f70a lock@0x0005F8A6 |
| RX_213_ch0.b4 bits 7..7 | TX_020_ch1 start 10 len 1 | locked copy | FUN_0005f70a lock@0x0005F8F2 |

### 4.4 Key private-bus messages


**0x001 `IPMA_Ch1_001`** (IPMA -> CCM, DLC 8, RAM 0xFEBDF4F8)  
IPMA->CCM private-CAN frame 0x001: F00 32-bit value from DAT_febd0938 (set by diagnostic handler for DID 0xC000), F01/F02 gateway copies of HS RX bytes.

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Ch1_001_Val32_DID_C000 | 7\|32@0+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063d8a |
| Ch1_001_Gw_RX077_b0b1 | 39\|16@0+ | 1 | 0 |  |  | high | ipma_emu_setter FUN_00063de0 |
| Ch1_001_Gw_RX091_b2b3 | 55\|16@0+ | 1 | 0 |  |  | high | ipma_emu_setter FUN_00063e24 |

**0x002 `IPMA_Ch1_002`** (IPMA -> CCM, DLC 8, RAM 0xFEBDF3EC)  
IPMA->CCM frame 0x002: mostly gateway copies of HS RX signals (RX_242 b4, RX_230 b1, RX_178 b6/b7, RX_165 b1, RX_167 b0) plus one remapped enum (F03).

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Ch1_002_Gw_RX242_b4 | 0\|8@1+ | 1 | 0 |  |  | high | ipma_emu_section FUN_0005f70a |
| Ch1_002_Gw_RX230_b1_bits1to4 | 12\|4@1+ | 1 | 0 |  |  | high | ipma_emu_section FUN_0005f70a |
| Ch1_002_Gw_RX178_b6b7_10b | 23\|10@0+ | 1 | 0 |  |  | high | ipma_emu_setter FUN_00063d3e |
| Ch1_002_Mode_Remap | 26\|4@1+ | 1 | 0 |  |  | medium | ipma_emu_section FUN_0004ea56 |
| Ch1_002_Gw_RX165_b1 | 37\|3@1+ | 1 | 0 |  |  | medium | ipma_emu_section FUN_0005f70a |
| Ch1_002_Gw_RX167_b0_bits4to5 | 35\|2@1+ | 1 | 0 |  |  | high | ipma_emu_section FUN_0005f70a |
| Ch1_002_Gw_RX167_b0_bits1to3 | 32\|3@1+ | 1 | 0 |  |  | high | ipma_emu_section FUN_0005f70a |

**0x004 `IPMA_Ch1_004`** (IPMA -> CCM, DLC 8, RAM 0xFEBDF4F0)  
IPMA->CCM frame 0x004: 24-bit gateway copy of HS RX 0x430 bytes 1..3.

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Ch1_004_Gw_RX430_b1to3 | 7\|24@0+ | 1 | 0 |  |  | high | ipma_emu_setter FUN_00063cf2 |

**0x020 `IPMA_Ch1_020`** (IPMA -> CCM, DLC 8, RAM 0xFEBDF3E4)  
IPMA->CCM frame 0x020: two wide values (11b, 12b; setters take value>>3 / >>4 into top byte), several flags (FUN_0004e876 decompile broken, sources r29/RAM 0xFEBD0A1B), one flag = gateway copy of RX_213 b4.

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Ch1_020_Val11 | 7\|11@0+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063b7a |
| Ch1_020_Flag_0A1B | 12\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_0004e876 |
| Ch1_020_Flag_x02 | 11\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_0004e876 |
| Ch1_020_Gw_RX213_b4 | 10\|1@1+ | 1 | 0 |  |  | medium | ipma_emu_section FUN_0005f70a |
| Ch1_020_Val12 | 23\|12@0+ | 1 | 0 |  |  | low | ipma_emu_setter FUN_00063bc6 |
| Ch1_020_Flag_x05 | 27\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_0004e876 |
| Ch1_020_Flag_x06 | 39\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_0004e876 |
| Ch1_020_Flag_x07 | 38\|1@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_0004e876 |

**0x100 `Rdr_Hdr_100`** (CCM -> IPMA, DLC 8, RAM 0x400032EA)  
CCM TX 0x100 (DLC8; IPMA reads 2 bytes). Byte0/byte1 are constants written every cycle (2 and 7, version/protocol marker?). Bytes2-3 setter FUN_010233b8 has no caller (stays 0). No counter/checksum.

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Rdr_Hdr_Const2 | 0\|8@1+ | 1 | 0 |  | 0..255 | medium | ccm_il_setter FUN_0102334c |
| Rdr_Hdr_Const7 | 8\|8@1+ | 1 | 0 |  | 0..255 | medium | ccm_il_setter FUN_01023380 |
| Rdr_Hdr_Word2_Unused | 23\|16@0+ | 1 | 0 |  | 0..65535 | medium | ccm_il_setter FUN_010233b8 |

**0x101 `Rdr_Status_101`** (CCM -> IPMA, DLC 8, RAM 0x400032F2)  
CCM TX 0x101 (DLC8, cycle 6 ticks; IPMA receives 2 bytes = 9 flags + 4-bit value). Radar status summary from fault bytes 0x40000AD2[0..8], Core2 alignment block (puVar10) and scan frame counter change. No counter/checksu

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Rdr_NewScanFrame | 7\|1@1+ | 1 | 0 |  | 0..1 | medium | ccm_c_inline_write FUN_0100fb6c |
| Rdr_AnyFault_Sum | 6\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_Fault_Idx40 | 5\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_Fault_Idx42 | 4\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_Fault_Idx38 | 3\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_FaultGrp_33_34 | 2\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_FaultGrp_B | 1\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_NoAlignActive | 0\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_Core2Val_Clamp4b | 12\|4@1+ | 1 | 0 |  | 0..15 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_AlignBlk_Bit9 | 9\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |
| Rdr_FaultFlag_B4b7_B0b5 | 8\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_c_inline_write FUN_0100fb6c |

**0x120 `CCM_Track_00`** (CCM -> Vector__XXX, DLC 8, RAM 0x40003302)  
Template of the 64 radar track frames 0x120..0x15F (frame 0x120+i = track i; 8-B struct at FUN_0100dea8()+8*i, repacked by FUN_0100deb4 from Core2 16-B records, then bit-packed by FUN_0100dfec). 2-bit scan counter in F03

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Trk_Level_dB | 1\|7@1+ | 1 | -64 | dB | -64..63 | high | ccm_il_setter FUN_01023138 |
| Trk_Valid | 0\|1@1+ | 1 | 0 |  | 0..1 | high | ccm_il_setter FUN_01023104 |
| Trk_RangeRate | 15\|14@0+ | 0.015625 | -128 | m/s | -128..127.984 | high | ccm_il_setter FUN_01023170 |
| Trk_FrameCnt2 | 16\|2@1+ | 1 | 0 |  | 0..3 | high | ccm_il_setter FUN_010231b8 |
| Trk_Range | 31\|14@0+ | 0.015625 | 0 | m | 0..255.984 | high | ccm_il_setter FUN_010231ec |
| Trk_Class2 | 32\|2@1+ | 1 | 0 |  | 0..3 | medium | ccm_il_setter FUN_01023234 |
| Trk_Azimuth | 47\|14@0+ | 0.000383495 | -3.14197 | rad | -3.14197..3.14083 | high | ccm_il_setter FUN_01023268 |
| Trk_Flag_Rec0D_b2 | 49\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_il_setter FUN_010232e4 |
| Trk_Flag_Rec0D_b0 | 48\|1@1+ | 1 | 0 |  | 0..1 | low | ccm_il_setter FUN_010232b0 |
| Trk_MultiTarget | 56\|1@1+ | 1 | 0 |  | 0..1 | medium | ccm_il_setter FUN_01023318 |

**0x171 `Rdr_ScanTime_171`** (CCM -> IPMA, DLC 8, RAM 0x40003378)  
CCM TX 0x171 (DLC8; IPMA reads 6 bytes). F00 = 32-bit free-running cycle counter uRam4000195c (++ in FUN_01008ed8). F01 = radar frame age: timer difference scaled (x0xA153>>28) + 70, read by IPMA as raw*0.1. No checksum.

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Rdr_CycleCnt32 | 7\|32@0+ | 1 | 0 |  | 0..4.29497e+09 | medium | ccm_il_setter FUN_01019d10 |
| Rdr_FrameAge | 39\|11@0+ | 0.1 | 0 | ms? | 0..204.7 | low | ccm_il_setter FUN_01019d68 |

**0x202 `IPMA_Ch1_202`** (IPMA -> CCM, DLC 8, RAM 0xFEBDF3FC)  
IPMA->CCM frame 0x202 built in FUN_0004eb5e: F04 = FUN_00046dbc()*100 clamp 10000 (0.01 steps); F03 = (value-0.9)*327680 (0.9..1.1); F00/F02 = two angles from FUN_0008ca2c record converted rad->deg (57.29578), offset 100

| signal | start\|len@order sign | factor | offset | unit | range | sem. conf. | layout evidence |
|---|---|---|---|---|---|---|---|
| Ch1_202_AngleA_deg | 7\|13@0+ | -0.03125 | 100 | deg | -100..100 | low | ipma_emu_setter FUN_00063a52 |
| Ch1_202_State_2b | 8\|2@1+ | 1 | 0 |  |  | low | ipma_emu_section FUN_0004eb5e |
| Ch1_202_AngleB_deg | 23\|10@0+ | 1 | -16 | deg | -16..1007 | low | ipma_emu_setter FUN_00063a9e |
| Ch1_202_Scale_0p9 | 39\|16@0+ | 3.05176e-06 | 0.9 |  | 0.9..1.1 | medium | ipma_emu_setter FUN_00063aea |
| Ch1_202_Val_0p01 | 55\|14@0+ | 0.01 | 0 | ? | 0..100 | medium | ipma_emu_setter FUN_00063b2e |

## 5. E2E protection, CRCs and alive counters

**Result: no E2E protection, no CRC and no alive counter on IPMA ch0 (CGEA 1.3) or on the private bus between the IPMA and the CCM.**

- **No CRC tables.** Neither ROM contains a CRC lookup table: CRC8 polys 0x1D (SAE J1850), 0x2F (AUTOSAR), 0x07, 0x31, 0x9B and 0xD5, CRC16 0x1021 and 0x8005, all checked. The CRC strings in the IPMA (`CRC_Validation.c`, `Code Flash CRC`, `KAM ... CRC Check`) are for flash and KAM integrity only. `validate_dbc.py` check E1 repeats the scan.
- **IPMA TX.** IL setters compare the new value, store it, and request transmission on change via `IlTxRequest` = `FUN_0005C1B6(n)`, which has 1,277 call sites. No counter or checksum byte is computed into any TX buffer.
- **IPMA RX.** No receiver-side counter or CRC check was found for any received frame.
- **CCM.** There is no CRC either. The counters it does send are:
| bus | ID | signal | start\|len | evidence |
|---|---|---|---|---|
| ADAS_PRIVATE_CAN | 0x120 | Trk_FrameCnt2 | 16\|2 | FUN_0100dfec: *(byte*)(puVar7+i*8+7) = ... & 0xc3 / (byte)((uVar4 & 3) << 3), uVar4 = *(ushort*)(list+0x400); FUN_010231b8(byte7>>3 & 3) |
| ADAS_PRIVATE_CAN | 0x170 | Rdr_ScanFrameId | 7\|16 | FUN_01019da8(*puVar12); puVar12 = (ushort*)(iVar8+0x400) = Core1 frame id (c2_pipeline: +0x5CA2 alive counter) |
| ADAS_PRIVATE_CAN | 0x170 | Rdr_ScanFrameId_Dup | 31\|16 | FUN_01019e1c(*puVar12): same value as F00 |
| ADAS_PRIVATE_CAN | 0x171 | Rdr_CycleCnt32 | 7\|32 | FUN_01008ed8: uRam4000195c = uRam4000195c + 1; FUN_01019d10(uRam4000195c); wraps at 2^32; IPMA scales *0.1 |

These are frame IDs or sequence counters for the radar output, not E2E profiles. The track counter is the core1 scan frame number masked to 2 bits; its semantic mapping onto bits 16..17 is medium confidence.

- **UDS.** The only other counter is the ISO-TP consecutive-frame SN in `FUN_0005B3E6`: `SN = (SN & 0xF) + 1 & 0xF`.

**Consequence for a shim:** no checksum or counter has to be recomputed when frames are rewritten. A C1MCA (Mk3.5) source that does carry a counter or checksum can simply have those bits dropped.

## 6. RSCAN0 ch0 hook points (for an optional in-firmware C1MCA <-> CGEA 1.3 shim)

All addresses are IPMA `N1BT-14F397-AA` (ROM base 0x10000). RSCAN0 registers are at `0xFFD00000`. Calls were located by a ROM-wide scan for `jarl` instructions. Nothing below has been flashed or tested.

### 6.1 RX path

| step | address | role |
|---|---|---|
| RX FIFO poll/ISR | `FUN_00057A8A` -> call @`0x00057AF0` -> `FUN_000592B0(ch, fifo)` | reads RFID/RFPTR/RFDF0/RFDF1 into the per-channel RX object; range filter (struct @`0x1BCA8`, stride 0x58, diag 0x700-0x7FF); FullCAN hash `key=(ch<<11)\|id`, `slot=key%23`, keys @`0x1A924`, handles @`0x1B914` |
| dedicated RX-buffer poll | `FUN_00059140` -> call @`0x000591F6` -> `FUN_00059484(ch, rxbuf)` | clears RMND, reads RMID/RMPTR/RMDF into the RX object, handle via `0x1A86C`/`0x1A894` + `0x1B914` |
| **common RX copy** | `FUN_000596CE(ch)`, called @`0x0005943E` (FIFO path) and @`0x00059694` (buffer path) | `DLC = RMPTR>>28` must be at least `CanRxMinDlc[h]` (`0x1BD8C`); then the precopy hook; then, under IRQ lock, copies `CanRxDataLen[h]` (`0x1B9B0`) bytes to `CanRxDataPtr[h]` (`0x1B9F4`). A non-null `0x1BAF8[h]` defers the frame (handle saved to `0xFEBE131A+ch*2`) |
| **precopy hook call** | `jarl 0x5C0F4` @ **`0x00059730`** | `FUN_0005C0F4(rxObj)`: accept if handle (obj+0xC) < 0x3D and channel enabled (`0xFEBE16A1[ch] & 0xC`) |
| RX indication | `FUN_000597F4(h)`, called @`0x00059448` / `0x0005969E` | `0xFEBDF430[0x1BBFC[h]] \|= 0x1BC40[h]` (IL RX indication flags) |

The RX object for channel `ch` is the struct at `0xFEBE9278 + ch*0x10`, which is the `r6` argument of `FUN_0005C0F4`:
- `+0x0` is the channel number;
- `+0x4` points to `{RMID, RMPTR}` at `0xFEBE92A8 + ch*0x10`;
- `+0x8` points to the 8 data bytes at `0xFEBE92B0 + ch*0x10` (RMDF0/RMDF1 as little-endian words, frame byte0 at the lowest address);
- `+0xC` holds the u16 handle (also at `0xFEBE9284 + ch*0x10`).

The data pointer is also mirrored to `0xFEBDF458 + ch*4`. Per-message RX RAM buffers (the `CanRxDataPtr` targets) are listed in section 3 and in `ff4_can_signals.json` (`ram_buffer`).

**RX shim pattern:**
1. Redirect the 4-byte `jarl 0x5C0F4` at `0x00059730` to a code cave.
2. In the cave, use `r6` = rxObj. If `ch == 0` and the handle is a remapped CGEA 1.3 message, rewrite the 8 bytes at `*(rxObj+8)` in place from the C1MCA layout to the CGEA 1.3 layout.
3. Tail-jump with `jr 0x5C0F4`; `lp` still points at `0x00059734`.

Constraints:
- **DLC check runs first.** It happens before the hook, so a C1MCA frame shorter than `CanRxMinDlc[h]` is dropped before the shim sees it. Patch `0x1BD8C[h]` if needed.
- **Unknown IDs never reach the hook.** A C1MCA ID that differs from the CGEA ID is filtered out first. Remapping IDs needs edits to the GAFL rule tables (`CanRxId0` `0x1B83C`, handle map `0x1B942`, rule ranges `0x1A86C`/`0x1A894`/`0x1A8B4`, FullCAN keys `0x1A924`, programmed by `FUN_000583C8`). An alternative is to rewrite the RMID word at `*(rxObj+4)` and the handle at `rxObj+0xC` inside the cave.
- **Mk3.5 HS ID collisions.** These ch0 IDs collide with live Mk3.5 HS traffic: 0x200, 0x213, 0x3E2, 0x40A, 0x420 (Track 1, section 7).

### 6.2 TX path

| step | address | role |
|---|---|---|
| IL request | `FUN_0005C1B6(n)`, 1,277 call sites | sets the IL TX request flag (send on change) |
| CanTransmit | `FUN_00058D92(txHandle)`, called @`0x5AE56`, `0x5AEA8`, `0x5AFC6`, `0x5B0A6`, `0x5B802`, `0x80CC2`, `0x80CCA`, `0x80CD2`, `0x87250` | channel from `0x1BDD0[h]`, hardware TX buffer from `0x1BEC0[h]`; queues if the buffer is busy |
| **TX copy and request** | `FUN_00058F62(ch, hwbuf, txHandle)`, called @**`0x00058F26`** (immediate) and @**`0x00059B26`** (from confirmation/queue) | writes TMID = `CanTxId0[h]` (`0x1A954`) and TMPTR=0. Under IRQ lock it copies 8 bytes from `CanTxDataPtr[h]` (`0x1ADFC`) into TMDF0/1, then sets TMC \|= 1 (TMTR) at `0xFFD00250+…` |
| data-pointer fetch | **`0x00058FE8`** `mov 0x1ADFC,r2` · `0x58FEE` `add r2,ep` · `0x58FF0` `sld.w 0[ep],r28` | `r28` = pointer to the IL TX RAM buffer. Bytes are copied at `0x59002`..`0x5904C` (`ld.bu n[r28]`) |

IPMA ch0 TX RAM buffers (IL frame images):
- **0x76C** `0xFEBDF4B0`, **0x70E** `0xFEBDF480`, **0x3F2** `0xFEBDF2B0`, **0x3D9** `0xFEBDF4C8`, **0x3D7** `0xFEBDF2B8`, **0x3D4** `0xFEBDF2A8`
- **0x3D3** `0xFEBDF2A0`, **0x3D0** `0xFEBDF2C0`, **0x3C2** `0xFEBDF290`, **0x3C1** `0xFEBDF288`, **0x3E5** `0xFEBDF4C0`, **0x3D8** `0xFEBDF4B8`
- **0x3CD** `0xFEBDF488`, **0x3CA** `0xFEBDF298`, **0x18A** `0xFEBDF4A8`, **0x187** `0xFEBDF280`, **0x186** `0xFEBDF278`

TX handles 0..16 are ch0, 17..27 are ch1.

**TX shim pattern:**
1. Replace the 10 bytes at `0x00058FE8..0x00058FF1` with `jarl TxShimCave, lp` plus `nop` padding. `lp` is saved in the prologue (`st.w lp,0x28[sp]` @`0x58F66`) and restored in the epilogue, so this `jarl` is safe.
2. The cave must return `r28` = pointer to an 8-byte payload. Normally that is `CanTxDataPtr[txHandle]`. For remapped ch0 frames it should translate into a RAM shadow (CGEA 1.3 -> C1MCA) and return the shadow.

Before patching, check whether `r2` and `ep`/`r30` are still live after `0x58FF0`; that has not been verified. This is a static design only.

An ID change on TX can be done in the same cave by rewriting TMID after the call. Alternatively patch `CanTxId0` (`0x1A954`).

### 6.3 Related IL accessors

IL setters (`ipma_emu_setter` evidence) and getters (`ipma_emu_getter`) are listed for every signal in `ff4_can_signals.json` (`evidence.layout[].func/addr`). They are the natural per-signal hook points when only a few signals need translating, because hooking them avoids frame-level rewriting.

## 7. Limitations and open items

- **Semantics are mostly low confidence.** Only names with matching Ford scaling (0x3D3, 0x3CA, 0x186/0x187 parts, track frames) are medium or high. Treat every name as a label for a bit range whose layout is verified; the names themselves are not verified.
- **Unwritten bits on ch0.** About half of the ch0 bits (DLC × 8) are not written or read by any code that was found. They are reserved or unused, or written through pointer paths the extractor did not resolve. `ipma_sections.json` lists 21 driver-internal critical sections the emulator could not run (FPU ops, indirect jumps). None of them are signal packers.
- **0x3C1/0x3C2/0x3D4.** The three glare-free/ADB frames share one layout. The angle units are a guess. For HCM-side meaning see `FF3.5/HCM/mk4_HCM/IPMA_glare_free_lehetosegek.md`; the HCM, BCM and APIM binaries were intentionally not decompiled.
- **Unknown scaling.** 0x005, 0x006, 0x007 and 0x008 on ch1 are raw byte copies from an internal 128-byte record. Some CCM scale factors (0x173, 0x109 voltages) are hidden behind soft-float calls.
- **CCM RX from other nodes.** 0x010-0x015, 0x10C-0x10E, 0x1F0/0x1F2, 0x200/0x201 and 0x4F9/0x4FA have partial or no layouts because their senders are not in scope.
- **Cycle times are not set.** `GenMsgCycleTime` is 0 for every message: IPMA transmission is IL send-on-change plus app-scheduled, and CCM IL tick counts are in Track 1 (`il_cycle_ticks`).

## 8. Reproduce

The extraction scripts work on decompiler output and are not published.
