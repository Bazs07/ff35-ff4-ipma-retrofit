# SWP1 Host Calibration Analysis (`JX7T-14F398-AL`)

## 1. Summary & Memory Layout

- **Partition:** SWP1 (Host Calibration)
- **Calibration Binary:** `JX7T-14F398-AL_b0_00290000.bin` (base `0x00290000`, sector end `0x0029FFFF`, 64 KiB)
- **Application Binary:** `N1BT-14F397-AA_b0_00010000.bin` (`0x00010000..0x0028FFFF`)
- **Active Calibration Region:** `0x00290000..0x00290617` (**1560 bytes**, `0x618`)
- **Sector Padding:** `0x00290618..0x0029FFF7` (`0x0040` u16 fill)
- **GISF Footer & CRC32:** Magic `"GISF"` at `0x0029FFF8`, stored CRC32 at `0x0029FFFC` = `0x14B7C47B` (verified `zlib.crc32(0x00290000..0x0029FFFC)` = `0x14B7C47B`)

### Byte Coverage Breakdown (1,560-Byte Active Region)

| Category | Bytes | Share |
|---|---:|---:|
| Directly referenced in `N1BT-14F397-AA` (`active`) | 1010 | 64.74% |
| Header / alignment / tail padding (`padding`) | 152 | 9.74% |
| Unreferenced / legacy slots in `N1BT-14F397-AA` (`unreferenced_in_n1bt`) | 398 | 25.51% |
| **Total Documented** | **1560** | **100.00%** |

> **Note on `raw_rh850_cal_scan.json`:** `ptrs` entries in `0x00290741..0x0029FF63` fall inside the `0x0040`-padded region (`0x00290618..0x0029FFF7`) and are non-pointer 32-bit constants (e.g., IEEE floats/tables) in `N1BT`. No code references valid SWP1 calibration data above `0x00290612` (other than `0x0029FFF8..0x0029FFFF`).

---

## 2. Complete SWP1 Parameter Map (`0x00290000..0x00290617`)

| Address | Off | Size | Name | Type | Value | Unit | Status | Referencing Functions |
|---|---|---:|---|---|---|---|---|---|
| `0x00290000` | `0x000` | 4 | `SWP1_GISF_Pointer` | `u32` | `0x0029FFF8` | address | `active` | `FUN_00045a1e@0x00045A1E`, `FUN_0009bef6@0x0009BEF6` |
| `0x00290004` | `0x004` | 78 | `SWP1_Header_Reserved_0004` | `u8[78]` | `0x00 * 78` | reserved | `padding` | — |
| `0x00290052` | `0x052` | 1 | `SWP1_CnC_Version_Byte` | `u8` | `15` | enum/version | `active` | `FUN_00045a1e@0x00045A1E` |
| `0x00290053` | `0x053` | 45 | `SWP1_Header_Reserved_0053` | `u8[45]` | `0x00 * 45` | reserved | `padding` | — |
| `0x00290080` | `0x080` | 4 | `Unref_00290080_U32` | `u32` | `0x101c` | raw | `unreferenced_in_n1bt` | — |
| `0x00290084` | `0x084` | 4 | `Unref_00290084_F32_Pos` | `f32` | `0.06` | unknown | `unreferenced_in_n1bt` | — |
| `0x00290088` | `0x088` | 4 | `Unref_00290088_F32_Neg` | `f32` | `-0.06` | unknown | `unreferenced_in_n1bt` | — |
| `0x0029008C` | `0x08C` | 32 | `Binning_Threshold_LUT_16` | `u16[16]` | `[16 items]` | counts | `active` | `FUN_00023fe6@0x00023FE6`, `FUN_000215c4 callers @0x00021C42..0x00021CAE` |
| `0x002900AC` | `0x0AC` | 4 | `Pad_002900AC` | `u8[4]` | `0x00 * 4` | padding | `padding` | — |
| `0x002900B0` | `0x0B0` | 14 | `Unref_ADC_Window_Table_7` | `u16[7]` | `[7 items]` | ADC_counts | `unreferenced_in_n1bt` | — |
| `0x002900BE` | `0x0BE` | 1 | `Unref_002900BE_U8` | `u8` | `48` | raw | `unreferenced_in_n1bt` | — |
| `0x002900BF` | `0x0BF` | 34 | `NTC_Temp_Axis_LUT` | `i8[34]` | `[34 items]` | degC | `active` | `FUN_0002d1e4@0x0002D1E4` |
| `0x002900E1` | `0x0E1` | 1 | `Pad_002900E1` | `u8` | `0` | padding | `padding` | — |
| `0x002900E2` | `0x0E2` | 68 | `NTC_ADC_Counts_LUT` | `u16[34]` | `[34 items]` | ADC_counts_12bit | `active` | `FUN_0002d1e4@0x0002D1E4` |
| `0x00290126` | `0x126` | 2 | `Pad_00290126` | `u8[2]` | `0x00 * 2` | padding | `padding` | — |
| `0x00290128` | `0x128` | 384 | `ADCA0_Register_Refresh_Table` | `struct[24] (16B each)` | `[24 items]` | register_config | `active` | `FUN_0002d362@0x0002D362`, `FUN_00027aa0@0x00027AA0` |
| `0x002902A8` | `0x2A8` | 64 | `Unref_Block_002902A8` | `u8[64]` | `134100000516640050005000320010000...` | raw | `unreferenced_in_n1bt` | — |
| `0x002902E8` | `0x2E8` | 2 | `NTC_ADC_Min_Threshold` | `u16` | `300` | ADC_counts | `active` | `FUN_000355b6@0x000355B6` |
| `0x002902EA` | `0x2EA` | 2 | `NTC_ADC_Max_Threshold` | `u16` | `4090` | ADC_counts | `active` | `FUN_000355b6@0x000355B6` |
| `0x002902EC` | `0x2EC` | 2 | `VFP_Temp_OverTemp_Thresh_A` | `i16` | `125` | degC | `active` | `FUN_000355b6@0x000355B6` |
| `0x002902EE` | `0x2EE` | 2 | `VFP_Temp_OverTemp_Thresh_B` | `i16` | `120` | degC | `active` | `FUN_000355b6@0x000355B6` |
| `0x002902F0` | `0x2F0` | 2 | `Heater_Sense_ADC_Max` | `u16` | `2455` | ADC_counts | `active` | `FUN_00035a4e@0x00035A4E`, `FUN_00035d92@0x00035D92` |
| `0x002902F2` | `0x2F2` | 2 | `Unref_002902F2_U16` | `u16` | `2328` | ADC_counts | `unreferenced_in_n1bt` | — |
| `0x002902F4` | `0x2F4` | 2 | `Heater_Sense_ADC_Min` | `u16` | `11` | ADC_counts | `active` | `FUN_00035a4e@0x00035A4E`, `FUN_00035d92@0x00035D92` |
| `0x002902F6` | `0x2F6` | 2 | `VehSpd_Filter_Cycle_Count` | `u16` | `1200` | cycles | `active` | `FUN_00088e4e@0x00088E4E` |
| `0x002902F8` | `0x2F8` | 2 | `Unref_002902F8_U16` | `u16` | `255` | raw | `unreferenced_in_n1bt` | — |
| `0x002902FA` | `0x2FA` | 2 | `Heater_OnTime_Thresh_1` | `u16` | `21840` | ticks | `active` | `FUN_00035a4e@0x00035A4E`, `FUN_00036dc6@0x00036DC6` |
| `0x002902FC` | `0x2FC` | 2 | `Heater_OnTime_Thresh_2` | `u16` | `43680` | ticks | `active` | `FUN_00035a4e@0x00035A4E`, `FUN_00035cf6@0x00035CF6`, `FUN_00036dc6@0x00036DC6` |
| `0x002902FE` | `0x2FE` | 2 | `Heater_OnTime_Counter_Max` | `u16` | `65530` | ticks | `active` | `FUN_00035a4e@0x00035A4E`, `FUN_00035d92@0x00035D92`, `FUN_00036dc6@0x00036DC6`, `FUN_000414be@0x000414BE` |
| `0x00290300` | `0x300` | 2 | `ADCA0_Diag_Mux_ADC_Max` | `u16` | `3556` | ADC_counts | `active` | `FUN_0003775c@0x0003775C` |
| `0x00290302` | `0x302` | 2 | `ADCA0_Diag_Mux_ADC_Min` | `u16` | `1201` | ADC_counts | `active` | `FUN_0003775c@0x0003775C` |
| `0x00290304` | `0x304` | 1 | `DTC_Heal_Reset_Threshold` | `u8` | `127` | cycles | `active` | `FUN_00037c26@0x00037C26` |
| `0x00290305` | `0x305` | 10 | `Unref_00290305_Bytes` | `u8[10]` | `08206401046401030303` | raw | `unreferenced_in_n1bt` | — |
| `0x0029030F` | `0x30F` | 1 | `DTC_Status_Counter_Max` | `u8` | `255` | cycles | `active` | `FUN_00037dbc@0x00037DBC` |
| `0x00290310` | `0x310` | 1 | `ECU_OverTemp_Threshold` | `i8` | `105` | degC | `active` | `FUN_000355b6@0x000355B6` |
| `0x00290311` | `0x311` | 1 | `Thermal_Fault_Hysteresis` | `u8` | `10` | degC | `active` | `FUN_000355b6@0x000355B6` |
| `0x00290312` | `0x312` | 1 | `Thermal_Fault_Inc_Step` | `u8` | `22` | step | `active` | `FUN_000355b6@0x000355B6` |
| `0x00290313` | `0x313` | 1 | `Thermal_Fault_Dec_Step` | `u8` | `22` | step | `active` | `FUN_000355b6@0x000355B6` |
| `0x00290314` | `0x314` | 1 | `NTC_Fault_Inc_Step` | `u8` | `34` | step | `active` | `FUN_000355b6@0x000355B6` |
| `0x00290315` | `0x315` | 1 | `NTC_Fault_Dec_Step` | `u8` | `34` | step | `active` | `FUN_000355b6@0x000355B6` |
| `0x00290316` | `0x316` | 1 | `SPI_Comm_Fault_Inc_A` | `u8` | `1` | step | `active` | `FUN_000504e4@0x000504E4`, `FUN_0005121a@0x0005121A` |
| `0x00290317` | `0x317` | 1 | `SPI_Comm_Fault_Dec_A` | `u8` | `2` | step | `active` | `FUN_000504e4@0x000504E4`, `FUN_0005121a@0x0005121A` |
| `0x00290318` | `0x318` | 1 | `SPI_Comm_Fault_Inc_B` | `u8` | `64` | step | `active` | `FUN_000504e4@0x000504E4`, `FUN_0005121a@0x0005121A` |
| `0x00290319` | `0x319` | 1 | `SPI_Comm_Fault_Dec_B` | `u8` | `2` | step | `active` | `FUN_000504e4@0x000504E4`, `FUN_0005121a@0x0005121A` |
| `0x0029031A` | `0x31A` | 1 | `SPI_Frame_Fault_Dec` | `u8` | `26` | step | `active` | `FUN_0005134e@0x0005134E`, `FUN_00051534@0x00051534` |
| `0x0029031B` | `0x31B` | 1 | `SPI_Frame_Fault_Inc` | `u8` | `64` | step | `active` | `FUN_0005134e@0x0005134E`, `FUN_00051534@0x00051534` |
| `0x0029031C` | `0x31C` | 1 | `SPI_Counter_Fault_Dec` | `u8` | `2` | step | `active` | `FUN_00051534@0x00051534` |
| `0x0029031D` | `0x31D` | 1 | `SPI_Counter_Fault_Inc` | `u8` | `64` | step | `active` | `FUN_00051534@0x00051534` |
| `0x0029031E` | `0x31E` | 1 | `SPI_Timestamp_Delta_Min` | `u8` | `1` | ticks | `active` | `FUN_00051534@0x00051534` |
| `0x0029031F` | `0x31F` | 1 | `VFP_Status_Fault_Inc` | `u8` | `26` | step | `active` | `FUN_0005173e@0x0005173E`, `FUN_00051ae2@0x00051AE2` |
| `0x00290320` | `0x320` | 1 | `VFP_Status_Fault_Dec` | `u8` | `26` | step | `active` | `FUN_0005173e@0x0005173E`, `FUN_00051ae2@0x00051AE2` |
| `0x00290321` | `0x321` | 1 | `Heater_Fault_Inc_Step` | `u8` | `25` | step | `active` | `FUN_00035a4e@0x00035A4E`, `FUN_00035d92@0x00035D92` |
| `0x00290322` | `0x322` | 1 | `Heater_Fault_Dec_Step` | `u8` | `2` | step | `active` | `FUN_00035a4e@0x00035A4E`, `FUN_00035d92@0x00035D92` |
| `0x00290323` | `0x323` | 1 | `VFP_Mode_Fault_Inc` | `u8` | `12` | step | `active` | `FUN_00035f08@0x00035F08` |
| `0x00290324` | `0x324` | 1 | `VFP_Mode_Fault_Dec` | `u8` | `3` | step | `active` | `FUN_00035f08@0x00035F08` |
| `0x00290325` | `0x325` | 1 | `VehSpd_Min_Kmh` | `u8` | `30` | km/h | `active` | `FUN_00088e4e@0x00088E4E` |
| `0x00290326` | `0x326` | 1 | `CAN_Signal_Fault_Inc_A` | `u8` | `63` | step | `active` | `FUN_0003610e@0x0003610E` |
| `0x00290327` | `0x327` | 1 | `CAN_Signal_Fault_Inc_B` | `u8` | `127` | step | `active` | `FUN_0003610e@0x0003610E` |
| `0x00290328` | `0x328` | 1 | `CAN_Signal_Fault_Dec` | `u8` | `12` | step | `active` | `FUN_0003610e@0x0003610E` |
| `0x00290329` | `0x329` | 1 | `Cal_Diag_Disable_Flag` | `u8/char` | `0x00` | flag | `active` | `FUN_00034fc0@0x00034FC0` |
| `0x0029032A` | `0x32A` | 1 | `NVM_Config_Fault_Inc` | `u8` | `127` | step | `active` | `FUN_000457d4@0x000457D4` |
| `0x0029032B` | `0x32B` | 1 | `NVM_Config_Fault_Dec` | `u8` | `127` | step | `active` | `FUN_000457d4@0x000457D4` |
| `0x0029032C` | `0x32C` | 1 | `ADCA0_Diag_Ch2_Count` | `u8` | `40` | cycles | `active` | `FUN_0003775c@0x0003775C` |
| `0x0029032D` | `0x32D` | 1 | `ADCA0_Diag_Ch13_Count` | `u8` | `40` | cycles | `active` | `FUN_0003775c@0x0003775C` |
| `0x0029032E` | `0x32E` | 1 | `VFP_Boot_Delay_x16` | `u8` | `0` | ticks/16 | `active` | `FUN_000344ce@0x000344CE` |
| `0x0029032F` | `0x32F` | 1 | `Ign_Stable_Debounce_Cycles` | `u8` | `200` | cycles | `active` | `FUN_0004a206@0x0004A206` |
| `0x00290330` | `0x330` | 32 | `DTC_Mask_0_Subsystem_Inhibit` | `u8[32] (256-bit bitmask)` | `[96 items]` | bitmask_fault_ids | `active` | `FUN_00088662@0x00088662` |
| `0x00290350` | `0x350` | 32 | `DTC_Mask_1_Permanent_Ign_Latch` | `u8[32] (256-bit bitmask)` | `[41 items]` | bitmask_fault_ids | `active` | `FUN_000201f4@0x000201F4`, `FUN_00034802@0x00034802`, `FUN_0003512a@0x0003512A` |
| `0x00290370` | `0x370` | 32 | `DTC_Mask_2_Snapshot_Storage` | `u8[32] (256-bit bitmask)` | `[101 items]` | bitmask_fault_ids | `active` | `FUN_0003857a@0x0003857A` |
| `0x00290390` | `0x390` | 32 | `DTC_Mask_3_Critical_Latch_GroupA` | `u8[32] (256-bit bitmask)` | `[43 items]` | bitmask_fault_ids | `active` | `FUN_000201f4@0x000201F4` |
| `0x002903B0` | `0x3B0` | 32 | `DTC_Mask_4_Critical_Latch_GroupB` | `u8[32] (256-bit bitmask)` | `[0 items]` | bitmask_fault_ids | `active` | `FUN_000201f4@0x000201F4` |
| `0x002903D0` | `0x3D0` | 32 | `DTC_Mask_5_Master_Fault_Enable` | `u8[32] (256-bit bitmask)` | `[245 items]` | bitmask_fault_ids | `active` | `FUN_0003489e@0x0003489E`, `FUN_0003500c@0x0003500C`, `FUN_0003512a@0x0003512A`, `FUN_0003ba5c@0x0003BA5C`, `FUN_00036f06@0x00036F06` |
| `0x002903F0` | `0x3F0` | 52 | `Unref_Block_002903F0_Timers` | `u8[52]` | `050058020500580205005802050058020...` | raw | `unreferenced_in_n1bt` | — |
| `0x00290424` | `0x424` | 48 | `Unref_Voltage_Thresholds_0424` | `f32[12]` | `[12 items]` | Volts | `unreferenced_in_n1bt` | — |
| `0x00290454` | `0x454` | 4 | `Heater_VBatt_Max_Volt` | `f32` | `16.5` | Volts | `active` | `FUN_0004623c@0x0004623C` |
| `0x00290458` | `0x458` | 12 | `Unref_Voltage_Thresholds_0458` | `f32[3]` | `[3 items]` | Volts | `unreferenced_in_n1bt` | — |
| `0x00290464` | `0x464` | 96 | `Unref_Heater_Timing_Floats_0464` | `u8[96]` | `0f000f00a0001900c800c8000f000f00f...` | mixed_u16_f32 | `unreferenced_in_n1bt` | — |
| `0x002904C4` | `0x4C4` | 4 | `Cam_Pitch_Roll_Limit_Deg` | `f32` | `3.5` | degrees | `active` | `FUN_00089ff6@0x00089FF6` |
| `0x002904C8` | `0x4C8` | 56 | `Unref_Misc_Floats_04C8` | `u8[56]` | `000000009a99193fb00450460807e8030...` | mixed_u16_f32 | `unreferenced_in_n1bt` | — |
| `0x00290500` | `0x500` | 16 | `Unref_Struct_Hdr_0500` | `u32[4]` | `[4 items]` | raw | `unreferenced_in_n1bt` | — |
| `0x00290510` | `0x510` | 1 | `Rail_Ch9_Fault_Count` | `u8` | `40` | cycles | `active` | `FUN_00034900@0x00034900`, `FUN_00039a3a@0x00039A3A` |
| `0x00290511` | `0x511` | 1 | `Pad_00290511` | `u8` | `0` | padding | `padding` | — |
| `0x00290512` | `0x512` | 2 | `Rail_Ch9_ADC_Max` | `u16` | `3821` | ADC_counts | `active` | `FUN_00034900@0x00034900`, `FUN_000351a2@0x000351A2` |
| `0x00290514` | `0x514` | 2 | `Rail_Ch9_ADC_Min` | `u16` | `3161` | ADC_counts | `active` | `FUN_00034900@0x00034900`, `FUN_000351a2@0x000351A2` |
| `0x00290516` | `0x516` | 1 | `Reg1V2_Fault_Count` | `u8` | `40` | cycles | `active` | `FUN_00034900@0x00034900`, `FUN_00039a3a@0x00039A3A` |
| `0x00290517` | `0x517` | 1 | `Pad_00290517` | `u8` | `0` | padding | `padding` | — |
| `0x00290518` | `0x518` | 2 | `Reg1V2_ADC_Max` | `u16` | `1551` | ADC_counts | `active` | `FUN_00034900@0x00034900` |
| `0x0029051A` | `0x51A` | 2 | `Reg1V2_ADC_Min` | `u16` | `1442` | ADC_counts | `active` | `FUN_00034900@0x00034900` |
| `0x0029051C` | `0x51C` | 1 | `Pad_0029051C` | `u8` | `0` | padding | `padding` | — |
| `0x0029051D` | `0x51D` | 1 | `VFP_Diag_Debounce_A` | `u8` | `200` | cycles | `active` | `FUN_000367c2@0x000367C2`, `FUN_0004d0da@0x0004D0DA` |
| `0x0029051E` | `0x51E` | 1 | `Unref_0029051E` | `u8` | `48` | raw | `unreferenced_in_n1bt` | — |
| `0x0029051F` | `0x51F` | 6 | `VFP_Fault_Enable_Mask_Bytes_1` | `u8[6]` | `[6 items]` | bitmask | `active` | `FUN_0004bc66@0x0004BC66` |
| `0x00290525` | `0x525` | 1 | `VFP_Diag_Debounce_B` | `u8` | `40` | cycles | `active` | `FUN_0004d0da@0x0004D0DA` |
| `0x00290526` | `0x526` | 1 | `VFP_Diag_Heal_Cycles` | `u8` | `50` | cycles | `active` | `FUN_0004d0a6@0x0004D0A6` |
| `0x00290527` | `0x527` | 1 | `Unref_00290527` | `u8` | `255` | raw | `unreferenced_in_n1bt` | — |
| `0x00290528` | `0x528` | 1 | `EDR_Trigger_Delay_Cycles` | `u8` | `20` | cycles | `active` | `FUN_00094736@0x00094736` |
| `0x00290529` | `0x529` | 2 | `Unref_00290529_U16` | `u16` | `6376` | raw | `unreferenced_in_n1bt` | — |
| `0x0029052B` | `0x52B` | 5 | `VFP_Fault_Enable_Mask_Bytes_2` | `u8[5]` | `[5 items]` | bitmask | `active` | `FUN_0004d0da@0x0004D0DA` |
| `0x00290530` | `0x530` | 24 | `UDS_DID_Calibration_Part_Number` | `char[24]` | `DSNK3T-19H406-AA` | ASCII | `active` | `FUN_00040676@0x00040676` |
| `0x00290548` | `0x548` | 1 | `Pad_00290548` | `u8` | `0` | padding | `padding` | — |
| `0x00290549` | `0x549` | 1 | `Reg1V8_Fault_Count` | `u8` | `40` | cycles | `active` | `FUN_00034900@0x00034900`, `FUN_00039a3a@0x00039A3A` |
| `0x0029054A` | `0x54A` | 2 | `Pad_0029054A` | `u16` | `0` | padding | `padding` | — |
| `0x0029054C` | `0x54C` | 2 | `Reg1V8_ADC_Max` | `u16` | `2328` | ADC_counts | `active` | `FUN_00034900@0x00034900` |
| `0x0029054E` | `0x54E` | 2 | `Reg1V8_ADC_Min` | `u16` | `2163` | ADC_counts | `active` | `FUN_00034900@0x00034900` |
| `0x00290550` | `0x550` | 1 | `Reg5V_Fault_Count` | `u8` | `40` | cycles | `active` | `FUN_00034900@0x00034900`, `FUN_00039a3a@0x00039A3A` |
| `0x00290551` | `0x551` | 1 | `Pad_00290551` | `u8` | `0` | padding | `padding` | — |
| `0x00290552` | `0x552` | 2 | `Reg5V_ADC_Max` | `u16` | `3377` | ADC_counts | `active` | `FUN_00034900@0x00034900` |
| `0x00290554` | `0x554` | 2 | `Reg5V_ADC_Min` | `u16` | `2856` | ADC_counts | `active` | `FUN_00034900@0x00034900` |
| `0x00290556` | `0x556` | 1 | `IPC_Diag_Debounce_A` | `u8` | `40` | cycles | `active` | `FUN_00020d88@0x00020D88`, `FUN_0004bc66@0x0004BC66` |
| `0x00290557` | `0x557` | 1 | `IPC_Diag_Debounce_B` | `u8` | `200` | cycles | `active` | `FUN_00046cea@0x00046CEA`, `FUN_0004bc66@0x0004BC66`, `FUN_0004ef72@0x0004EF72` |
| `0x00290558` | `0x558` | 1 | `VFP_Status_Heal_Cycles` | `u8` | `200` | cycles | `active` | `FUN_0004e156@0x0004E156` |
| `0x00290559` | `0x559` | 7 | `Pad_00290559` | `u8[7]` | `32020000000000` | raw/padding | `padding` | — |
| `0x00290560` | `0x560` | 4 | `VBatt_OverVolt_Trip_V` | `f32` | `16.5` | Volts | `active` | `FUN_00034c24@0x00034C24` |
| `0x00290564` | `0x564` | 4 | `VBatt_OverVolt_Clear_V` | `f32` | `16.0` | Volts | `active` | `FUN_00034c24@0x00034C24` |
| `0x00290568` | `0x568` | 4 | `VBatt_UnderVolt_Trip_V` | `f32` | `9.0` | Volts | `active` | `FUN_00034c24@0x00034C24` |
| `0x0029056C` | `0x56C` | 4 | `VBatt_UnderVolt_Clear_V` | `f32` | `10.0` | Volts | `active` | `FUN_00034c24@0x00034C24` |
| `0x00290570` | `0x570` | 6 | `Unref_00290570` | `u8[6]` | `000200000000` | raw | `unreferenced_in_n1bt` | — |
| `0x00290576` | `0x576` | 1 | `VBatt_Fault_Inc_Step` | `u8` | `12` | step | `active` | `FUN_00034c24@0x00034C24` |
| `0x00290577` | `0x577` | 1 | `VBatt_Fault_Dec_Step` | `u8` | `12` | step | `active` | `FUN_00034c24@0x00034C24` |
| `0x00290578` | `0x578` | 3 | `Unref_00290578` | `u8[3]` | `0c0c7f` | raw | `unreferenced_in_n1bt` | — |
| `0x0029057B` | `0x57B` | 1 | `CAN_Bus_Fault_Dec_B` | `u8` | `255` | step | `active` | `FUN_00045682@0x00045682` |
| `0x0029057C` | `0x57C` | 1 | `CAN_Bus_Fault_Inc_A` | `u8` | `63` | step | `active` | `FUN_00045682@0x00045682` |
| `0x0029057D` | `0x57D` | 1 | `CAN_Bus_Fault_Dec_A` | `u8` | `12` | step | `active` | `FUN_00045682@0x00045682` |
| `0x0029057E` | `0x57E` | 1 | `CAN_Bus_Fault_Inc_B` | `u8` | `12` | step | `active` | `FUN_00045682@0x00045682` |
| `0x0029057F` | `0x57F` | 1 | `Pad_0029057F` | `u8` | `0` | padding | `padding` | — |
| `0x00290580` | `0x580` | 112 | `VFP_LeakyBucket_Fault_Table_14` | `struct[14] (8B each: u16 thresh, u16 hyst, i8[4] deltas)` | `[14 items]` | counts/deltas | `active` | `FUN_0008759e@0x0008759E`, `FUN_0008786e@0x0008786E`, `FUN_000878ee@0x000878EE` |
| `0x002905F0` | `0x5F0` | 12 | `VFP_LeakyBucket_Secondary_3` | `struct[3] (4B each: u16 thresh, u16 hyst)` | `[3 items]` | counts | `active` | `FUN_000878ee@0x000878EE`, `FUN_000879c8@0x000879C8` |
| `0x002905FC` | `0x5FC` | 1 | `Cal_Gain_Upper_Pct` | `u8` | `105` | 0.01_scale (1.05) | `active` | `FUN_00030a58@0x00030A58`, `FUN_00046806@0x00046806` |
| `0x002905FD` | `0x5FD` | 1 | `Cal_Gain_Lower_Pct` | `u8` | `95` | 0.01_scale (0.95) | `active` | `FUN_00030a58@0x00030A58`, `FUN_00046806@0x00046806` |
| `0x002905FE` | `0x5FE` | 1 | `Cal_Gain_Change_Delta_Pct` | `u8` | `1` | 0.01_scale (0.01) | `active` | `FUN_00046806@0x00046806` |
| `0x002905FF` | `0x5FF` | 1 | `Pad_002905FF` | `u8` | `0` | padding | `padding` | — |
| `0x00290600` | `0x600` | 4 | `Aux_Volt_Lower_Limit_V` | `f32` | `5.1` | Volts | `active` | `FUN_00089e46@0x00089E46`, `FUN_00089dae@0x00089DAE` |
| `0x00290604` | `0x604` | 4 | `Aux_Volt_Upper_Limit_V` | `f32` | `5.8` | Volts | `active` | `FUN_00089dae@0x00089DAE` |
| `0x00290608` | `0x608` | 1 | `Aux_Volt_Debounce_Cycles` | `u8` | `8` | cycles | `active` | `FUN_00089dae@0x00089DAE` |
| `0x00290609` | `0x609` | 1 | `VFP_Diag_Debounce_C` | `u8` | `120` | cycles | `active` | `FUN_0004bc66@0x0004BC66`, `FUN_0004d0da@0x0004D0DA` |
| `0x0029060A` | `0x60A` | 1 | `Reset_Reason_Max_Retries` | `u8` | `3` | count | `active` | `FUN_0002dc46@0x0002DC46` |
| `0x0029060B` | `0x60B` | 1 | `Fault_0x0F_Debounce_Count` | `u8` | `5` | cycles | `active` | `FUN_000369a0@0x000369A0` |
| `0x0029060C` | `0x60C` | 1 | `Rail_Ch9_Min_Fault_Count` | `u8` | `40` | cycles | `active` | `FUN_00034900@0x00034900`, `FUN_00039a3a@0x00039A3A` |
| `0x0029060D` | `0x60D` | 1 | `Pad_0029060D` | `u8` | `0` | padding | `padding` | — |
| `0x0029060E` | `0x60E` | 2 | `Rail_Ch9_Min_ADC_060E` | `u16` | `3793` | ADC_counts | `active` | `FUN_00034900@0x00034900` |
| `0x00290610` | `0x610` | 1 | `Yaw_Rate_Limit_DegS` | `u8` | `25` | deg/s_or_float | `active` | `FUN_000327c0@0x000327C0` |
| `0x00290611` | `0x611` | 1 | `Pad_00290611` | `u8` | `0` | padding | `padding` | — |
| `0x00290612` | `0x612` | 2 | `Critical_Latch_Heal_Time_ms` | `u16` | `2000` | ms | `active` | `FUN_000201f4@0x000201F4` |
| `0x00290614` | `0x614` | 4 | `Tail_00290614` | `u16[2]` | `[2 items]` | raw | `padding` | — |

---

## 3. Section Details

### 3.1 Header (`0x00290000..0x0029007F`, 128 bytes)
- `0x00290000` (`u32`): `0x0029FFF8` — GISF footer pointer passed to `func_0x00027436` in `FUN_0009bef6@0x0009BEF6` (CRC32 check) and `FUN_00045a1e@0x00045A1E` (magic `0x46534947` = `"GISF"` check).
- `0x00290052` (`u8`): `0x0F` (15) — Compatibility / CnC byte checked by `FUN_00045a1e` via `func_0x00045eda(&0x00290052, uRam0001d0c4)`. Returns `0xFF` on match.
- Remaining 123 bytes (`0x00290004..0x00290051`, `0x00290053..0x0029007F`): zero-filled header reserved space.

### 3.2 Binning LUT & ECU NTC Thermistor Table (`0x00290080..0x00290127`, 168 bytes)
- `0x00290080..0x0029008B`: Unreferenced in `N1BT` (`0x0000101C`, `0.06f`, `-0.06f`).
- `0x0029008C..0x002900AB` (`u16[16]`): `[0, 25, 50, 75, 100, 125, 150, 175, 200, 300, 400, 500, 600, 700, 800, 1000]`. Used by `FUN_00023fe6@0x00023FE6` (called 10 times at `0x00021C42..0x00021CAE`) to quantize a `u16` signal into bin index `0..15`.
- `0x002900B0..0x002900BD` (`u16[7]`): `[1277, 1453, 2643, 2819, 1960, 2136, 2500]` (three 176-count ADC windows + 2500). Unreferenced in `N1BT` (Host HW ID in `FUN_0002d39a` uses `0x000119C4` in app flash).
- `0x002900BF..0x002900E0` (`i8[34]`) & `0x002900E2..0x00290125` (`u16[34]`): 34-point ECU NTC thermistor LUT (`EcuTU`, A2D Ch 1) used by `FUN_0002d1e4@0x0002D1E4` (called by `FUN_0002ca22`) with piecewise-linear interpolation and rounding into `cRamfebd04fe` (`Ecu On Board Temp = %d C`):

| Index | Temp (°C) | 12-bit ADC | Est. Voltage (3.3V×ADC/4095) |
|---:|---:|---:|---:|
| 0 | -40 | 4018 | 3.2379 V |
| 1 | -35 | 3994 | 3.2186 V |
| 2 | -30 | 3964 | 3.1944 V |
| 3 | -25 | 3927 | 3.1646 V |
| 4 | -20 | 3882 | 3.1284 V |
| 5 | -15 | 3828 | 3.0848 V |
| 6 | -10 | 3764 | 3.0333 V |
| 7 | -5 | 3688 | 2.9720 V |
| 8 | 0 | 3600 | 2.9011 V |
| 9 | 5 | 3500 | 2.8205 V |
| 10 | 10 | 3388 | 2.7303 V |
| 11 | 15 | 3263 | 2.6295 V |
| 12 | 20 | 3127 | 2.5199 V |
| 13 | 25 | 2980 | 2.4015 V |
| 14 | 30 | 2824 | 2.2758 V |
| 15 | 35 | 2662 | 2.1452 V |
| 16 | 40 | 2495 | 2.0106 V |
| 17 | 45 | 2326 | 1.8744 V |
| 18 | 50 | 2157 | 1.7382 V |
| 19 | 55 | 1990 | 1.6037 V |
| 20 | 60 | 1828 | 1.4731 V |
| 21 | 65 | 1674 | 1.3490 V |
| 22 | 70 | 1529 | 1.2322 V |
| 23 | 75 | 1391 | 1.1210 V |
| 24 | 80 | 1263 | 1.0178 V |
| 25 | 85 | 1145 | 0.9227 V |
| 26 | 90 | 1037 | 0.8357 V |
| 27 | 95 | 937 | 0.7551 V |
| 28 | 100 | 846 | 0.6818 V |
| 29 | 105 | 764 | 0.6157 V |
| 30 | 110 | 690 | 0.5560 V |
| 31 | 115 | 623 | 0.5021 V |
| 32 | 120 | 563 | 0.4537 V |
| 33 | 125 | 509 | 0.4102 V |

### 3.3 ADCA0 Peripheral Register Refresh Table (`0x00290128..0x002902E7`, 448 bytes)
- `0x00290128..0x002902A7`: 24 × 16-byte entries (`{reg_addr, write_val, expected_val, disabled_flag}`) iterated by `FUN_0002d362@0x0002D362` → `FUN_00027aa0@0x00027AA0`. Targets Renesas RH850 `ADCA0` (`0xFFF20000..0xFFF20450`).
- If `disabled_flag == 0`, `FUN_00027aa0` writes `write_val` to `*reg_addr` and checks `*reg_addr == expected_val` (with 1–2 retries); on persistent mismatch it sets `uRamfebf0018 = 0x5A5A5A5A`, `uRamfebf000c = reg_addr`, `uRamfebf0010 = *reg_addr`. Entry 23 (`0xFFF20440`) has `disabled_flag = 2`, so it is skipped.

| # | Cal Addr | Register | Write | Expected | Disabled | ADCA0 Register Role |
|---:|---|---|---|---|---:|---|
| 0 | `0x00290128` | `0xFFF20000` | `0x00000000` | `0x00000000` | 0 | ADCA0VCR0 (Virtual Ch 0) |
| 1 | `0x00290138` | `0xFFF20004` | `0x00000001` | `0x00000001` | 0 | ADCA0VCR1 (Virtual Ch 1) |
| 2 | `0x00290148` | `0xFFF20008` | `0x00000042` | `0x00000042` | 0 | ADCA0VCR2 (Virtual Ch 2) |
| 3 | `0x00290158` | `0xFFF2000C` | `0x00000003` | `0x00000003` | 0 | ADCA0VCR3 (Virtual Ch 3) |
| 4 | `0x00290168` | `0xFFF20010` | `0x00000004` | `0x00000004` | 0 | ADCA0VCR4 (Virtual Ch 4) |
| 5 | `0x00290178` | `0xFFF20014` | `0x00000005` | `0x00000005` | 0 | ADCA0VCR5 (Virtual Ch 5) |
| 6 | `0x00290188` | `0xFFF20018` | `0x00000006` | `0x00000006` | 0 | ADCA0VCR6 (Virtual Ch 6) |
| 7 | `0x00290198` | `0xFFF2001C` | `0x00000007` | `0x00000007` | 0 | ADCA0VCR7 (Virtual Ch 7) |
| 8 | `0x002901A8` | `0xFFF20020` | `0x00000008` | `0x00000008` | 0 | ADCA0VCR8 (Virtual Ch 8) |
| 9 | `0x002901B8` | `0xFFF20024` | `0x00000009` | `0x00000009` | 0 | ADCA0VCR9 (Virtual Ch 9) |
| 10 | `0x002901C8` | `0xFFF20028` | `0x0000000A` | `0x0000000A` | 0 | ADCA0VCR10 (Virtual Ch 10) |
| 11 | `0x002901D8` | `0xFFF2002C` | `0x0000000B` | `0x0000000B` | 0 | ADCA0VCR11 (Virtual Ch 11) |
| 12 | `0x002901E8` | `0xFFF20030` | `0x0000000C` | `0x0000000C` | 0 | ADCA0VCR12 (Virtual Ch 12) |
| 13 | `0x002901F8` | `0xFFF20034` | `0x0000004D` | `0x0000004D` | 0 | ADCA0VCR13 (Virtual Ch 13) |
| 14 | `0x00290208` | `0xFFF20038` | `0x0000000E` | `0x0000000E` | 0 | ADCA0VCR14 (Virtual Ch 14) |
| 15 | `0x00290218` | `0xFFF2003C` | `0x0000000F` | `0x0000000F` | 0 | ADCA0VCR15 (Virtual Ch 15) |
| 16 | `0x00290228` | `0xFFF20304` | `0x00000000` | `0x00000000` | 0 | ADCA0ADCR (A/D Control) |
| 17 | `0x00290238` | `0xFFF20380` | `0x00000018` | `0x00000018` | 0 | ADCA0THCR / THACR |
| 18 | `0x00290248` | `0xFFF20334` | `0x00000008` | `0x00000008` | 0 | ADCA0SFTCR (Safety Control) |
| 19 | `0x00290258` | `0xFFF20338` | `0x683055E0` | `0x683055E0` | 0 | ADCA0SMPCR (Sampling Time) |
| 20 | `0x00290268` | `0xFFF20448` | `0x00000020` | `0x00000020` | 0 | ADCA0SGVCSP1 (SG1 Start Ch) |
| 21 | `0x00290278` | `0xFFF2044C` | `0x00000000` | `0x00000000` | 0 | ADCA0SGVCEP1 (SG1 End Ch) |
| 22 | `0x00290288` | `0xFFF20450` | `0x0000000F` | `0x0000000F` | 0 | ADCA0SGMCYCR1 (SG1 Multicycle) |
| 23 | `0x00290298` | `0xFFF20440` | `0x00000001` | `0x00000001` | 2 | ADCA0SGCR1 (SG1 Control) |

- `0x002902A8..0x002902E7` (64 bytes): Unreferenced in `N1BT` (contains u16 constants `80, 80, 50, 16, 8, 16, 40, 400, 40, 3, 3, 3, 400, 40`, etc.).

### 3.4 ADC, Heater, SPI/IPC, VFP & Diagnostic Debounce Thresholds (`0x002902E8..0x0029032F`, 72 bytes)
Every referenced parameter in this region controls either sensor plausibility bounds or `FUN_000346f0(active, fault_id, inc_step, dec_step, &counter)` / `FUN_00034598(active, fault_id, count_thresh, &fail_cnt, &pass_cnt)` debouncing:
- **NTC & Thermal (`FUN_000355b6`):** `EcuTU` ADC valid window `[300, 4090]` (`0x002902E8..0x002902EB`, fault `0x3D`, step ±34); ECU on-board over-temp `105 °C` (`0x00290310`, fault `0x04`); VFP sensor over-temp `125 °C` (`0x002902EC`, faults `0x05/0x06`) and `120 °C` (`0x002902EE`, fault `0x07`); recovery hysteresis `10 °C` (`0x00290311`); thermal debounce step `±22` (`0x00290312..0x00290313`).
- **Heater (`FUN_00035a4e`, `FUN_00035d92`, `FUN_00035cf6`, `FUN_00036dc6`, `FUN_000414be`):** Feedback ADC window `[11, 2455]` (`0x002902F4`, `0x002902F0`), cumulative on-time thresholds `21840` (`0x002902FA`), `43680` (`0x002902FC`), ceiling `65530` (`0x002902FE`), debounce `+25/-2` (`0x00290321..0x00290322`) for `B120C-11` (`0x40`) and `B120C-13` (`0x41`).
- **ADCA0 Mux Diag (`FUN_0003775c`):** Window `[1201, 3556]` (`0x00290302`, `0x00290300`), counts `40`/`40` (`0x0029032C..0x0029032D`) for fault `0x6D` (`U3000-42`).
- **DTC Counters (`FUN_00037c26`, `FUN_00037dbc`):** Heal/reset limit `127` (`0x00290304`) and status counter cap `255` (`0x0029030F`).
- **SPI / IPC / VFP Status (`FUN_000504e4`, `FUN_0005121a`, `FUN_0005134e`, `FUN_00051534`, `FUN_0005173e`, `FUN_00051ae2`):** Step pairs at `0x00290316..0x00290320` for faults `0x23, 0x24, 0x27, 0x28, 0x2A, 0x2B, 0x2D, 0x35..0x3A, 0x3C` (with `0x0029031F..0x00290320` = `+26/-26`), plus minimum SPI timestamp delta `1` at `0x0029031E`.
- **VFP Mode / CAN / Config / Startup (`FUN_00035f08`, `FUN_00088e4e`, `FUN_0003610e`, `FUN_00034fc0`, `FUN_000457d4`, `FUN_000344ce`, `FUN_0004a206`):** Mode debounce `+12/-3` (`0x00290323..0x00290324`), vehicle speed `30 km/h` (`0x00290325`) & filter `1200` (`0x002902F6`), CAN invalid `+63/+127/-12` (`0x00290326..0x00290328`), cal check disable flag `0x00 != 'U'` (`0x00290329`), config/cal `+127/-127` (`0x0029032A..0x0029032B`), boot delay `0×16 = 0` ticks (`0x0029032E`), ignition stability `200` cycles (`0x0029032F`).

### 3.5 Six 256-Bit DTC Configuration Bitmasks (`0x00290330..0x002903EF`, 192 bytes)
Each 32-byte array indexes internal fault ID `fid` (`0..255`) via byte `fid >> 3` (`0..31`) and bit `1 << (fid & 7)` (table at `0x000142D2` = `{0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80}`).

| Address | Name | Set Bits | Consumers | Purpose |
|---|---|---:|---|---|
| `0x00290330` | `DTC_Mask_0_Subsystem_Inhibit` | 96/256 | `FUN_00088662@0x00088662` | 256-bit (32-byte) subsystem/ADAS feature inhibition mask. Checked in FUN_00088662 against active faults DAT_febd0763[0..31] to set availability/inhibit flags bRamfebd2db4/bRamfebd2db5. |
| `0x00290350` | `DTC_Mask_1_Permanent_Ign_Latch` | 41/256 | `FUN_000201f4@0x000201F4`, `FUN_00034802@0x00034802`, `FUN_0003512a@0x0003512A` | 256-bit permanent ignition-cycle latch mask. If bit is 1, fault cannot be cleared during current ignition cycle (FUN_00034802/FUN_0003512a) and sets permanent inhibition flags in FUN_000201f4. |
| `0x00290370` | `DTC_Mask_2_Snapshot_Storage` | 101/256 | `FUN_0003857a@0x0003857A` | 256-bit NVM/freeze-frame storage mask. Checked by FUN_0003857a (returns 0xA5 vs 0x5A) for FUN_0003500c; if set, records fault in 0xFEBD0706[0..31] in addition to active RAM status. |
| `0x00290390` | `DTC_Mask_3_Critical_Latch_GroupA` | 43/256 | `FUN_000201f4@0x000201F4` | 256-bit critical fault latch Group A. Active fault sets 0xFEBD0000=0x5AA5A55A & 0xFEF0FFC8=0x5AA5A55A; heals after 0x00290612 (2000ms) unless permanently latched in Mask 1 (sets 0xFEBF0004/0xFEF0FFC0). |
| `0x002903B0` | `DTC_Mask_4_Critical_Latch_GroupB` | 0/256 | `FUN_000201f4@0x000201F4` | 256-bit critical fault latch Group B (secondary channel 0xFEBD0004 / 0xFEF0FFCC / 0xFEBF0008 / 0xFEF0FFC4). All zeros (0 bits set) in this calibration. |
| `0x002903D0` | `DTC_Mask_5_Master_Fault_Enable` | 245/256 | `FUN_0003489e@0x0003489E`, `FUN_0003500c@0x0003500C`, `FUN_0003512a@0x0003512A`, `FUN_0003ba5c@0x0003BA5C`, `FUN_00036f06@0x00036F06` | 256-bit master fault enable mask (245/256 bits enabled). Fault IDs with bit=0 (11 IDs: 0x08,0x15,0x1A,0x34,0x5F,0xAD,0xB6,0xB7,0xBD,0xBF,0xDF) are suppressed from storage, clearing, and DTC aggregation. |

#### 53-DTC Table (`0x00013D74..0x0001426B`) Cross-Reference
> Note: `dtcs_out.txt` had a 4-byte misalignment in its earlier scan; the actual 24-byte (`0x18`) table in `N1BT-14F397-AA_b0_00010000.bin` starts at `0x00013D74` and contains **53 DTCs** (`28` direct 1:1 fault IDs + `25` multi-fault aggregators with `raw_id = 0x100`).

| # | DTC Code | Raw ID | Eval Fn | Internal Fault IDs (`M0 M1 M2 M3 M4 M5`) |
|---:|---|---|---|---|
| 0 | `C0072-00` | `0x0A7` | `0x000386A6` | `0xA7`(000001) |
| 1 | `C1001-54` | `0x05E` | `0x0003971E` | `0x5E`(101001) |
| 2 | `C1001-78` | `0x100` | `0x0003A28A` | `0x60`(101001), `0x61`(100001), `0x63`(101001) |
| 3 | `C1001-97` | `0x100` | `0x0003A1D8` | `0x4F`(101001), `0x50`(101001), `0x51`(101001), `0x52`(111001), `0x62`(101001) |
| 4 | `C1001-98` | `0x003` | `0x000396DE` | `0x03`(100001) |
| 5 | `C1A67-08` | `0x100` | `0x0003A30C` | `0xBE`(100001), `0xC1`(100001), `0xC2`(100001) |
| 6 | `B120C-11` | `0x040` | `0x00039524` | `0x40`(110001) |
| 7 | `B120C-13` | `0x041` | `0x00039566` | `0x41`(100001) |
| 8 | `B13A6-14` | `0x0A5` | `0x000391C0` | `0xA5`(000001) |
| 9 | `U0100-00` | `0x100` | `0x000386B2` | `0x70`(000001), `0x71`(000001), `0x72`(000001), `0x73`(000001), `0x74`(000001), `0x75`(000001), `0x76`(000001), `0x77`(000001), `0x78`(000001) |
| 10 | `U0101-00` | `0x079` | `0x000387C4` | `0x79`(000001) |
| 11 | `U0103-00` | `0x091` | `0x00038CE0` | `0x91`(000001) |
| 12 | `U0121-00` | `0x100` | `0x00038806` | `0x7A`(000001), `0x7B`(000001), `0x7C`(000001), `0x7D`(000001), `0x7E`(000001), `0x7F`(000001), `0x80`(000001), `0xCB`(000001) |
| 13 | `U0122-00` | `0x100` | `0x0003BC5E` | `0xE2`(000001), `0xE3`(000001) |
| 14 | `U0130-00` | `0x08A` | `0x00038B10` | `0x8A`(000001) |
| 15 | `U0131-00` | `0x100` | `0x00038B52` | `0x8B`(000001), `0xCF`(000001), `0xD0`(000001), `0xDA`(000001) |
| 16 | `U0140-00` | `0x100` | `0x00038982` | `0x84`(000001), `0x85`(000001), `0x86`(000001), `0xCC`(000001), `0xCD`(000001), `0xCE`(000001), `0xD8`(000001) |
| 17 | `U0151-00` | `0x100` | `0x00038900` | `0x81`(000001), `0x82`(000001), `0x83`(000001) |
| 18 | `U0155-00` | `0x100` | `0x00038A64` | `0x87`(000001), `0x88`(000001) |
| 19 | `U0158-00` | `0x089` | `0x00038ACE` | `0x89`(000001) |
| 20 | `U0212-00` | `0x100` | `0x00038BEC` | `0x8C`(000001), `0x8D`(000001), `0x8E`(000001), `0x8F`(000001), `0x90`(000001) |
| 21 | `U0232-00` | `0x0E4` | `0x0003BBDA` | `0xE4`(000001) |
| 22 | `U0233-00` | `0x0E5` | `0x0003BC1C` | `0xE5`(000001) |
| 23 | `U0252-00` | `0x0DE` | `0x0003BB98` | `0xDE`(000001) |
| 24 | `U0253-00` | `0x0D2` | `0x00038C9E` | `0xD2`(000001) |
| 25 | `U0401-86` | `0x100` | `0x00038D22` | `0x92`(000001), `0x93`(000001), `0x94`(000001), `0x95`(000001), `0xA9`(000001), `0xAB`(000001), `0xAF`(000001), `0xB1`(000001), `0xC6`(000001) |
| 26 | `U0402-86` | `0x096` | `0x00038E7A` | `0x96`(000001) |
| 27 | `U0404-86` | `0x0A4` | `0x00039244` | `0xA4`(000001) |
| 28 | `U0405-64` | `0x100` | `0x0003A3A4` | `0xC3`(100001), `0xD1`(100001) |
| 29 | `U0416-86` | `0x0FD` | `0x0003BAD2` | `0xFD`(000001) |
| 30 | `U0418-86` | `0x100` | `0x00038E86` | `0x97`(000001), `0x98`(000001), `0x99`(000001), `0x9A`(000001), `0x9B`(000001), `0xA8`(000001), `0xAA`(000001), `0xAE`(000001), `0xB0`(000001), `0xB2`(000001), `0xC5`(000001) |
| 31 | `U0419-86` | `0x0C4` | `0x0003917E` | `0xC4`(000001) |
| 32 | `U0420-86` | `0x100` | `0x0003A41C` | `0xA3`(000001), `0xB5`(000001), `0xBC`(000001), `0xD6`(000001) |
| 33 | `U0422-82` | `0x0D3` | `0x0003BD4A` | `0xD3`(000001) |
| 34 | `U0423-82` | `0x100` | `0x00039114` | `0xA2`(000001), `0xFC`(000001) |
| 35 | `U0423-86` | `0x0B3` | `0x00039380` | `0xB3`(000001) |
| 36 | `U0429-86` | `0x100` | `0x00038FC8` | `0x9C`(000001), `0x9D`(000001), `0x9E`(000001), `0xC7`(000001) |
| 37 | `U0452-86` | `0x100` | `0x00039062` | `0x9F`(000001), `0xA0`(000001), `0xA1`(000001), `0xC0`(100001), `0xD7`(000001) |
| 38 | `U0533-86` | `0x0FE` | `0x0003BB14` | `0xFE`(000001) |
| 39 | `U0534-86` | `0x0FF` | `0x0003BB56` | `0xFF`(000001) |
| 40 | `U1000-11` | `0x000` | `0x000395A8` | `0x00`(010001) |
| 41 | `U2018-51` | `0x100` | `0x000395E8` | `0x01`(111101), `0x02`(111101), `0x0D`(111101), `0x0E`(111101), `0x26`(111101), `0x3C`(101101) |
| 42 | `U2100-00` | `0x0BB` | `0x00039488` | `0xBB`(101001) |
| 43 | `U2101-64` | `0x0D9` | `0x000394D6` | `0xD9`(100001) |
| 44 | `U2300-55` | `0x0B8` | `0x000393C2` | `0xB8`(100001) |
| 45 | `U2300-64` | `0x100` | `0x00039410` | `0xB9`(100001), `0xBA`(100001) |
| 46 | `U3000-41` | `0x100` | `0x00039760` | `0x09`(111101), `0x0A`(111101), `0x0B`(111101), `0x0C`(111101), `0x42`(100101), `0x4C`(111001), `0x5B`(101001) |
| 47 | `U3000-42` | `0x100` | `0x0003983A` | `0x12`(111101), `0x13`(111101), `0x14`(111101), `0x66`(101001), `0x67`(101001), `0x68`(101001), `0x69`(101001), `0x6A`(101001), `0x6B`(101001), `0x6C`(101001), `0x6D`(101001), `0x6E`(101001) |
| 48 | `U3000-44` | `0x100` | `0x000399A0` | `0x10`(111101), `0x11`(111101), `0x17`(111101), `0x19`(111101) |
| 49 | `U3000-49` | `0x100` | `0x00039A3A` | `0x16`(111101), `0x1B`(111101), `0x1C`(101101), `0x1D`(111001), `0x1E`(101001), `0x1F`(101101), `0x20`(101101), `0x21`(101101), `0x22`(101101), `0x23`(101001), `0x24`(101001), `0x25`(101001), `0x27`(101001), `0x28`(101001), `0x29`(101001), `0x2A`(101001), `0x2B`(101001), `0x2C`(101001), `0x2D`(101001), `0x2E`(101001), `0x2F`(101001), `0x35`(101101), `0x36`(101101), `0x37`(101101), `0x38`(101101), `0x39`(101101), `0x3A`(101101), `0x3B`(001101), `0x3D`(101001), `0x43`(111101), `0x49`(111101), `0x4A`(101101), `0x4B`(101101), `0x4D`(101101), `0x4E`(100001), `0x64`(111001), `0x65`(101001), `0x6F`(101001), `0xD4`(101101), `0xD5`(111101), `0xFA`(010101) |
| 50 | `U3000-64` | `0x100` | `0x00039286` | `0xA6`(010001), `0xAC`(010001), `0xB4`(010001), `0xC8`(010001), `0xC9`(010001), `0xCA`(010001), `0xE1`(100001), `0xFB`(010101) |
| 51 | `U3003-16` | `0x03F` | `0x0003A1C0` | `0x3F`(101001) |
| 52 | `U3003-17` | `0x03E` | `0x0003A1CC` | `0x3E`(101001) |

*(Bit order: `M0=0x290330`, `M1=0x290350`, `M2=0x290370`, `M3=0x290390`, `M4=0x2903B0`, `M5=0x2903D0`. Additional internal fault IDs not in the 53-DTC table—e.g. `0x04..0x07`, `0x18`, `0x31`, `0x53..0x5A`, `0xE6..0xFB`—are evaluated in `FUN_000355b6`, `FUN_0008759e`, and `FUN_00036f06`.)*

### 3.6 Voltage, Heater & Alignment Calibration Block (`0x002903F0..0x002904FF`, 272 bytes)
- `0x00290454` (`f32`): **`16.5 V`** — Maximum battery voltage for lens heater enable in `FUN_0004623c@0x0004623C`.
- `0x002904C4` (`f32`): **`3.5 deg`** — Camera pitch/alignment angle limit in `FUN_00089ff6@0x00089FF6` (scaled by `24.615385`).
- Remaining 264 bytes in `0x002903F0..0x002904FF` are unreferenced by `N1BT` (including 12 floats `[25.0, 25.0, 5.0, 5.5, 15.5, 15.5, 10.0, 10.0, 19.2, 19.0, 5.48, 5.7]` V at `0x00290424..0x00290453` and `[16.295, 9.5, 9.947]` V at `0x00290458..0x00290463`; heater timing constants like `160` and `40` are hardcoded in `FUN_000464b4`).

### 3.7 Power-Rail Monitors, VFP/MESP Config, DID Part Number & Leaky-Bucket Table (`0x00290500..0x00290617`, 280 bytes)
- **Compiler Base Pointer `0x00290504`:** Accessed with struct offsets `+0x0C` (`0x00290510`), `+0x12` (`0x00290516`), `+0x45` (`0x00290549`), `+0x4C` (`0x00290550`), `+0x108` (`0x0029060C`), etc.
- **Power-Rail ADC Windows (`FUN_00034900`, `FUN_000351a2`, `FUN_00039a3a`):**
  - Ch 9 (`0x00290510..0x00290515`): `[3161, 3821]` counts (`2.547..3.079 V`), count `40`, fault `0x20`; secondary min `3793` (`3.057 V`) at `0x0029060C..0x0029060F`, fault `0xD4`.
  - `Reg1V2OutU` Ch 10 (`0x00290516..0x0029051B`): `[1442, 1551]` counts (`1.162..1.250 V`), count `40`, fault `0x22`.
  - `Reg1V8OutU` Ch 11 (`0x00290549..0x0029054F`): `[2163, 2328]` counts (`1.743..1.876 V`), count `40`, fault `0x21`.
  - `Reg5VOutU` (`0x00290550..0x00290555`): `[2856, 3377]` counts (`2.302..2.721 V`, `4.60..5.44 V` before 2:1 divider), count `40`, fault `0x1F`.
- **UDS Calibration Part Number (`0x00290530..0x00290547`):** `"DSNK3T-19H406-AA"` (24 bytes, null-padded), served by `FUN_00040676@0x00040676`.
- **VFP Bitmasks & IPC/EDR Timers (`0x0029051D..0x0029052F`, `0x00290556..0x00290558`):** Packed enable masks (`0x0029051F..0x00290524` = `FF FF FF FF FF FF`; `0x0029052B..0x0029052F` = `FF FF FF FF 03`) and debounce/heal counts (`200, 40, 50, 200, 40, 200`) used in `FUN_0004bc66`, `FUN_0004d0da`, `FUN_0004d0a6`, `FUN_0004e156`, `FUN_00020d88`, `FUN_00046cea`, `FUN_0004ef72`, plus EDR trigger delay `20` (`0x00290528`) in `FUN_00094736`.
- **Battery Voltage Monitors (`0x00290560..0x00290577`, `FUN_00034c24`):** Over-voltage trip `16.5 V` / clear `16.0 V` (fault `0x3E` / `U3003-17`); under-voltage trip `9.0 V` / clear `10.0 V` (fault `0x3F` / `U3003-16`); debounce step `±12` (`0x00290576..0x00290577`).
- **VFP Leaky-Bucket Fault Table (`0x00290580..0x002905FB`, `FUN_0008759e`, `FUN_000878ee`):**

| Addr | Fault ID | DTC | Input Offset | Trip Thresh | Clear Hyst | Step Deltas (`i8[4]`) |
|---|---|---|---|---:|---:|---|
| `0x00290580` | `0x50` | `C1001-97` | `param_1+0x2E` | 600 | 100 | `[-1, 0, 1, 2]` |
| `0x00290588` | `0x4F` | `C1001-97` | `param_1+0x3E` | 3600 | 100 | `[-1, 0, 1, 2]` |
| `0x00290590` | `0x51` | `C1001-97` | `param_1+0x2F` | 36000 | 200 | `[-1, 0, 5, 12]` |
| `0x00290598` | `0x53` | `Internal` | `param_1+0x30` | 1200 | 200 | `[-1, 0, 1, 2]` |
| `0x002905A0` | `0x54` | `Internal` | `param_1+0x31` | 600 | 100 | `[-1, 0, 1, 2]` |
| `0x002905A8` | `0x55` | `Internal` | `param_1+0x32` | 600 | 100 | `[-1, 0, 1, 2]` |
| `0x002905B0` | `0x56` | `Internal` | `param_1+0x33` | 600 | 100 | `[-1, 0, 1, 2]` |
| `0x002905B8` | `0x57` | `Internal` | `param_1+0x34` | 600 | 100 | `[-1, 0, 1, 2]` |
| `0x002905C0` | `0x58` | `Internal` | `param_1+0x35` | 600 | 100 | `[-1, 0, 1, 2]` |
| `0x002905C8` | `0x59` | `Internal` | `param_1+0x36` | 600 | 100 | `[-1, 0, 1, 2]` |
| `0x002905D0` | `0x5A` | `Internal` | `param_1+0x37` | 1200 | 200 | `[-1, 0, 1, 2]` |
| `0x002905D8` | `0x61` | `C1001-78` | `param_1+0x38` | 1200 | 200 | `[-1, 0, 0, 0]` |
| `0x002905E0` | `0x62` | `C1001-97` | `param_1+0x3A` | 1200 | 200 | `[-1, 0, 1, 2]` |
| `0x002905E8` | `0x63` | `C1001-78` | `param_1+0x3B` | 1200 | 200 | `[-1, 0, 1, 2]` |

- **Tail Parameters (`0x002905FC..0x00290617`):** Camera cal gain bounds `[0.95, 1.05]` (`95/100`, `105/100` at `0x002905FD..0x002905FC`) and write delta `0.01` (`1/100` at `0x002905FE`); aux voltage limits `5.1 V` (`0x00290600`) & `5.8 V` (`0x00290604`) with count `8` (`0x00290608`); VFP debounce `120` (`0x00290609`); reset retries `3` (`0x0029060A`); fault `0x0F` count `5` (`0x0029060B`); yaw-rate limit `25.0` (`0x00290610`); and critical-latch heal timer `2000 ms` (`0x00290612`).

