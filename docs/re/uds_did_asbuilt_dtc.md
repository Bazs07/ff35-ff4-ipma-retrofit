# FF4 IPMA + CCM - UDS services, DIDs, As-Built (DE00-DE04) and DTC tables (Track 3)

*Static reverse engineering only (Ghidra decompile of a COPY of the project + Python on the extracted images). Nothing was flashed or tested on a car. Date 2026-12-08.*
Machine-readable twin: `ff4_dids_dtcs.json`. Working tool: `ff4_asbuilt_tool.py` (`selftest` = 24 checks, `verify_against_decompile.py` cross-checks the bit maps against the decompiled arithmetic). Regenerate with `build_catalog.py` + `gen_report.py`.

**Confidence tags**: [H] proven from decompile/bytes, [M] inferred from code shape, [L] guess. "positional name" = the firmware validates the field but its purpose is unrecovered.

## 0. Corrections to earlier docs
| Earlier claim | Finding |
|---|---|
| `can_and_dids.txt` DID list (IPMA) | mis-phased. Table is 16-byte records `<HHIII` = did,len,state,flags,handler from **0x18CB8**; 96 records = 33 service/write rows + 63 DIDs [H] |
| `dtcs_out.txt` DTC list | mis-aligned. Rows are **24 B** from 0x13D74, DTC dword FIRST [H] (corrected 2026-12-26) |
| CCM "RID 0x0304 = alignment, 0x202F = verification" | **reversed**: map tables give 0x202F = real radar service alignment; 0x0304 and 0x0301 are stubs (reply 0xFF) [H] |

## 1. IPMA (N1BT-14F397-AA, RH850/F1M little-endian, Vector CANdesc, file off = addr - 0x10000)
### 1.1 State masks (decoded from FUN_0005dd9e) [M names, H bits]
`bits[5:3]` session one-hot: 3=default(0x01), 4=programming(0x02), 5=extended(0x03). `bits[2:0]` security state: 0=locked, 1=unlocked via level-0x02 (programming), 2=unlocked via level-0x04 (extended). Session mismatch -> NRC 0x7E; security mismatch -> NRC 0x33. Typical: read 0x2F/0x3F (any session), write 0x24 (extended + unlocked).

### 1.2 Services / handler rows (33 rows @0x18CB8..0x18EC8)
| table | handler | what | state | notes |
|---|---|---|---|---|
| 0x18CB8 | 0x3C98E | 0x23 ReadMemoryByAddress | 0x24 | bounds: RAM 0xFEBD0000-0xFEBFFFFF (<=0xFFE B), 0x0000-0xFFFF, 0xFF200000-0xFF20FFFF (needs FUN_000301E6()==0 e |
| 0x18CC8 | 0x5EAC8 | 0x27 SecurityAccess requestSeed  (level mask 0x02, programming session) | 0x17 | FUN_0005ECD0(req,2): seed length 0x10; seed generator FUN_0003EF16 |
| 0x18CD8 | 0x5EAEA | 0x27 SecurityAccess sendKey      (level mask 0x02, programming session) | 0x17 | FUN_0005ED74(req,2): key-length table @0x189F0; verifier FUN_0003EFBA |
| 0x18CE8 | 0x5EB0C | 0x27 SecurityAccess requestSeed  (level mask 0x04, extended session) | 0x27 | FUN_0005ECD0(req,4) |
| 0x18CF8 | 0x5EB2E | 0x27 SecurityAccess sendKey      (level mask 0x04, extended session) | 0x27 | FUN_0005ED74(req,4) |
| 0x18D08 | 0x4218E | 0x2E WriteDataByIdentifier 0x42A8 | 0x24 |  |
| 0x18D18 | 0x3CB5C | 0x2E WriteDataByIdentifier 0xD700 | 0x24 |  |
| 0x18D28 | 0x3CC80 | 0x2E WriteDataByIdentifier 0xD701 | 0x24 |  |
| 0x18D38 | 0x3CD5E | 0x2E WriteDataByIdentifier 0xDE00 | 0x24 |  |
| 0x18D48 | 0x3D5F2 | 0x2E WriteDataByIdentifier 0xDE01 | 0x24 |  |
| 0x18D58 | 0x3E20A | 0x2E WriteDataByIdentifier 0xDE02 | 0x24 |  |
| 0x18D68 | 0x3E590 | 0x2E WriteDataByIdentifier 0xDE03 | 0x24 |  |
| 0x18D78 | 0x3E7FC | 0x2E WriteDataByIdentifier 0xDE04 | 0x24 |  |
| 0x18D88 | 0x3E91A | 0x2E WriteDataByIdentifier 0xF1F0 | 0x24 |  |
| 0x18D98 | 0x3E9C4 | 0x2E WriteDataByIdentifier 0xFD01 | 0x24 |  |
| 0x18DA8 | 0x3EA82 | 0x2E WriteDataByIdentifier 0xFD03 | 0x24 |  |
| 0x18DB8 | 0x3EB38 | 0x2E WriteDataByIdentifier 0xFD0A | 0x24 |  |
| 0x18DC8 | 0x421FA | 0x2E WriteDataByIdentifier 0xFD10 | 0x24 |  |
| 0x18DD8 | 0x42936 | 0x2E WriteDataByIdentifier 0xFD11 | 0x24 |  |
| 0x18DE8 | 0x43072 | 0x2E WriteDataByIdentifier 0xFD12 | 0x24 |  |
| 0x18DF8 | 0x4369E | 0x2E WriteDataByIdentifier 0xFD13 | 0x24 |  |
| 0x18E08 | 0x44E9A | 0x2E WriteDataByIdentifier 0xFD15 | 0x24 |  |
| 0x18E18 | 0x41C26 | 0x2F InputOutputControl DID 0x41FB  returnControlToECU (ctrl 00) | 0x24 | gated by DE00 Cfg_49==1, FUN_0004674A()==0, FUN_0004665A(0) |
| 0x18E28 | 0x41CAE | 0x2F InputOutputControl DID 0x41FB  shortTermAdjustment (ctrl 03, 1 data byte 0/1) | 0x24 | gated by DE00 Cfg_49==1; FUN_0004665A(1|2) |
| 0x18E38 | 0x5F1C6 | 0x31 RoutineControl dispatcher | 0x3F | RID table @0x18A74 -> group, sub-fn map @0x189EC/0x18ABF -> row table @0x19300 |
| 0x18E48 | 0x3EBC4 | ? ack-only placeholder (state mask 0x12) | 0x12 | body = FUN_0005E502 only |
| 0x18E58 | 0x3EBE2 | ? ack-only placeholder (state mask 0x12) | 0x12 | body = FUN_0005E502 only |
| 0x18E68 | 0x3EC00 | ? ack-only placeholder (state mask 0x17) | 0x17 | body = FUN_0005E502 only |
| 0x18E78 | 0x3EC1E | ? ack-only placeholder (state mask 0x17) | 0x17 | body = FUN_0005E502 only |
| 0x18E88 | 0x3EC3C | 0x3D WriteMemoryByAddress | 0x24 | addrAndLenFormat must be 0x24; RAM 0xFEBD0000.. (<=0x24E B) or 0xFEF00000-0xFEF0FFFF; state mask 0x24 |
| 0x18E98 | 0x5EBD6 | ? ack-only placeholder (state mask 0x3F) | 0x3F | body = FUN_0005E502 only |
| 0x18EA8 | 0x3EDCE | 0x85 ControlDTCSetting ON (likely) | 0x27 | clears flag 0xFEBD07F3, FUN_0003413E(0) |
| 0x18EB8 | 0x3EE1E | 0x85 ControlDTCSetting OFF (likely) | 0x27 | sets flag 0xFEBD07F3, FUN_0003413E(1) |

### 1.3 Security access (0x27) - structure only, no bypass
| level | session | seed len | handlers |
|---|---|---|---|
| 0x02 | programming | 16 | 0x5EAC8 (seed), 0x5EAEA (key) |
| 0x04 | extended | 16 | 0x5EB0C (seed), 0x5EB2E (key) |

Seed generator FUN_0003EF16, key verifier FUN_0003EFBA, key-length table @0x189F0. Algorithm intentionally not analysed. Wrong-key counter / lockout is in the same code.

### 1.4 DID table - 63 read rows (0x18EC8..0x192B8)
`W` = write handler present (17 DIDs, all write-state 0x24, the group-1 row id field = DID len+3 [H]). Meaning column from the per-handler digest; confidence in brackets.
| DID | len | read handler | read state | W | meaning / source | conf |
|---|---|---|---|---|---|---|
| 0x40BF | 1 | 0x3F02E | 0x2F |  | unknown - function 0x5592c (1 byte, taken from its output byte 8) | medium |
| 0x416D | 484 | 0x3F068 | 0x2F |  | unknown; 484-byte structure: 4-byte header plus 30 rows of 16 bytes - function 0x952b6 (fills 484-byte buffer) | medium |
| 0x41FA | 1 | 0x3F164 | 0x2F |  | unknown; one byte selected by NVM block 1 flags - NVM block 1 byte 120 bits 7-6 and byte 70 select function 0x89f1a, function 0x89f0e, or constant 0;  | medium |
| 0x41FB | 1 | 0x3F1F6 | 0x2F |  | unknown - function 0x46738 (1 byte) | medium |
| 0x4293 | 3 | 0x3F22E | 0x2F |  | unknown; three int8 values (x16 fixed point) from NVM block 9 shorts and a float angle - NVM block 9: float at offset 0 (radians converted to degrees) | medium |
| 0x42A8 | 1 | 0x42156 | 0x2F | 0x4218E | unknown; write accepts only 0x01 and runs function 0x95440 once - function 0x9548c (1 byte) | medium |
| 0xA222 | 2 | 0x3F338 | 0x2F |  | unknown; angle in 0.1 deg units (int16) from function 0x8ca2c - function 0x8ca2c: float radians x 57.29583 / 0.1, saturated to int16, 2 bytes | medium |
| 0xD01C | 8 | 0x3F3DC | 0x2F |  | unknown; fixed 8-byte constant 00 00 9D 40 B1 D7 00 00 - constant | high |
| 0xD100 | 1 | 0x5EEC8 | 0x3F |  | unknown - function 0x4138e (1 byte) | medium |
| 0xD111 | 1 | 0x3F440 | 0x2F |  | unknown; function value scaled x10 and truncated to 1 byte - function 0x2ce14 (float x 10, cast to int8) | medium |
| 0xD117 | 1 | 0x3F488 | 0x2F |  | unknown; function 0x2ce70 value stored with +40 offset, saturating - function 0x2ce70: value+40 as 1 byte; 0 if value <= -41, 0xFF if value >= 216 | medium |
| 0xD700 | 4 | 0x3F4E6 | 0x2F | 0x3CB5C | unknown; four bytes stored in NVM block 7 (offsets 2-5) - NVM block 7 bytes 2-5 | high |
| 0xD701 | 4 | 0x3F544 | 0x2F | 0x3CC80 | unknown; three bytes stored in NVM block 7 (offsets 6-8) - NVM block 7 bytes 6-8, plus constant 0x00 as 4th byte | high |
| 0xD703 | 2 | 0x3F59E | 0x2F |  | unknown - NVM block 4: byte 21 OR byte 53, then byte 22 OR byte 54 (2 bytes) | high |
| 0xD711 | 720 | 0x3F5F4 | 0x2F |  | unknown; 30 x 22-byte table from function 0x2556c, padded to 720 bytes - function 0x2556c (660 bytes) followed by 60 zero bytes | high |
| 0xD712 | 1 | 0x3F694 | 0x2F |  | unknown - function 0x2559c (1 byte) | high |
| 0xDD00 | 4 | 0x3F6CC | 0x2F |  | unknown; 32-bit value - function 0x4e6ce, returned as 4 bytes big-endian | high |
| 0xDD01 | 3 | 0x3F72C | 0x2F |  | unknown; three bytes from a live-data struct - function 0x4e2fa output (316-byte struct): bytes 122, 121, 120 in that order | high |
| 0xDD02 | 1 | 0x3F782 | 0x2F |  | unknown; float from a live-data struct times 4, as int8 - function 0x4e2fa output float at offset 72, x 4, cast to int8 | high |
| 0xDD05 | 1 | 0x3F7D4 | 0x2F |  | unknown; float from a live-data struct plus 40, as int8 - function 0x4e2fa output float at offset 48, plus 40, cast to int8; a bounds test substitutes | medium |
| 0xDD09 | 1 | 0x3F836 | 0x2F |  | unknown; float from a live-data struct, rounded, clamped to 255 - function 0x4e2fa output float at offset 12, rounded, 0xFF if >= 255 | high |
| 0xDE00 | 23 | 0x3F8A2 | 0x2F | 0x3CD5E | IPMA configuration bit-field record, checked against lane, light, sign, object and SRP feature words - NVM block 1 bit-fields around offsets 46-63, un | medium |
| 0xDE01 | 50 | 0x3FB82 | 0x2F | 0x3D5F2 | unknown; five float values and bit-fields stored in NVM block 3 - NVM block 3: five floats at offsets 44-63, converted by FUN_00045644 and bit-packed  | medium |
| 0xDE02 | 50 | 0x40256 | 0x2F | 0x3E20A | unknown; ten float values stored in NVM block 3 offsets 4-43 - NVM block 3 offsets 4-43: ten floats converted by FUN_00045644 to 32-bit big-endian int | medium |
| 0xDE03 | 10 | 0x404DA | 0x2F | 0x3E590 | unknown; two signed bytes and eight bit-fields in NVM block 3 - NVM block 3 offsets 64-65 raw, plus bit-fields from offsets 75-82 repacked; 10-byte re | medium |
| 0xDE04 | 8 | 0x405B6 | 0x2F | 0x3E7FC | unknown; two 11-bit values stored in NVM block 1 (offsets 8-11) - NVM block 1 offsets 8-11, repacked into 8 bytes | medium |
| 0xF109 | 3 | 0x40648 | 0x17 |  | unknown; first byte always 0xFF (declared length 3, other bytes not set) - constant | high |
| 0xF110 | 24 | 0x40676 | 0x2F |  | unknown - flash 0x290530, 24 bytes | high |
| 0xF111 | 24 | 0x406D8 | 0x3F |  | unknown - function 0x3790c output bytes 0-23 | high |
| 0xF113 | 24 | 0x40730 | 0x3F |  | unknown - function 0x3790c output bytes 24-47 | high |
| 0xF120 | 24 | 0x41D6C | 0x2F |  | unknown - function 0x9d59a: 20 bytes, zero-padded to 24 | high |
| 0xF124 | 24 | 0x4078A | 0x2F |  | unknown - flash 0x2a806c: 17 bytes, zero-padded to 24 | high |
| 0xF125 | 24 | 0x41DDE | 0x2F |  | unknown - function 0x9d5c8: 20 bytes, zero-padded to 24 | high |
| 0xF15F | 10 | 0x5EF00 | 0x2F |  | unknown - flash 0x19400 via function 0x578e4: 10 bytes | high |
| 0xF162 | 1 | 0x5EF3E | 0x17 |  | unknown; constant 0x06 - constant | high |
| 0xF163 | 1 | 0x5EF74 | 0x2F |  | unknown; constant 0x04 - constant | high |
| 0xF166 | 4 | 0x5EFAA | 0x2F |  | unknown; 4 bytes written by a helper - function 0x413a8 writes 4 bytes | high |
| 0xF17C | 11 | 0x407F4 | 0x17 |  | unknown; first byte always 0xFF (declared length 11, other bytes not set) - constant | high |
| 0xF188 | 24 | 0x40822 | 0x2F |  | unknown - flash 0x28ff1f: 17 bytes, zero-padded to 24 | high |
| 0xF18C | 16 | 0x4088C | 0x3F |  | unknown - function 0x3790c output bytes 48-63 | high |
| 0xF1F0 | 10 | 0x408E6 | 0x2F | 0x3E91A | unknown; 10 bytes stored in NVM block 1 (offsets 53-62) - NVM block 1 offsets 53-62 | high |
| 0xF1F1 | 1 | 0x40942 | 0x2F |  | unknown - function 0x3790c output byte 120 | high |
| 0xF1F4 | 10 | 0x4097C | 0x2F |  | unknown - function 0x3790c output bytes 82-91 | high |
| 0xF1F9 | 15 | 0x5EFE0 | 0x2F |  | unknown - function 0x413cc writes 15 bytes | high |
| 0xFD00 | 5 | 0x409FC | 0x2F |  | unknown; first byte of each of five 32-bit words that DE00 feature checks also use - function 0x37b64: 5 bytes (byte 0 of each word at offsets 0, 4, 8 | medium |
| 0xFD01 | 32 | 0x40A5E | 0x2F | 0x3E9C4 | unknown; 32-byte block stored in NVM block 1 (offsets 84-115) - NVM block 1 offsets 84-115 | high |
| 0xFD02 | 32 | 0x40AC0 | 0x2F |  | unknown; 32 bytes of NVM block 4 (offsets 0-31) - NVM block 4 offsets 0-31 | high |
| 0xFD03 | 1 | 0x40B20 | 0x2F | 0x3EA82 | unknown; two flag bits in NVM block 1 byte 116 (bits 5 and 4) - NVM block 1 byte 116: bits 5,4 returned as bits 7,6 of one byte | high |
| 0xFD04 | 14 | 0x40B88 | 0x2F |  | unknown; seven 16-bit values from function 0x3790c output - function 0x3790c output bytes 102-115 | high |
| 0xFD05 | 8 | 0x40C84 | 0x2F |  | unknown; four 16-bit offset-binary values (each minus 0x8000) - first word from function 0x2ce70; other three from function 0x5577c bytes 13, 14, 12,  | medium |
| 0xFD06 | 50 | 0x40D5C | 0x2F |  | unknown; 50 bytes from NVM block 10, byte pairs swapped - NVM block 10 offsets 160-209, each byte pair swapped | high |
| 0xFD07 | 65 | 0x40DE0 | 0x2F |  | unknown; 65-byte composite of a live value and NVM block 8 and block 1 data - NVM block 8 (five 16-bit values subtracted from function 0x4e6ce value;  | medium |
| 0xFD08 | 120 | 0x411CA | 0x2F |  | unknown; 120-byte response built from NVM block 10 rows - NVM block 10 passed through function 0x42050 in 10 calls | medium |
| 0xFD09 | 8 | 0x41292 | 0x2F |  | unknown; 8 bytes of NVM block 9 (offsets 16-23), gated by a counter - NVM block 9 offsets 16-23; NRC 0x22 if the 32-bit value at offset 8 is zero | high |
| 0xFD0A | 3 | 0x4132A | 0x2F | 0x3EB38 | unknown; three bytes stored in NVM block 7 (offsets 0-1 and 12) - NVM block 7: byte 1 then byte 0 (restoring input order), then byte 12 | high |
| 0xFD10 | 64 | 0x43D02 | 0x2F | 0x421FA | unknown; 64-byte block stored in NVM block 11 - NVM block 11, 64 bytes, first two bytes swapped | high |
| 0xFD11 | 64 | 0x440C8 | 0x2F | 0x42936 | unknown; 64-byte block stored in NVM block 12 - NVM block 12, 64 bytes, first two bytes swapped | high |
| 0xFD12 | 100 | 0x4448E | 0x2F | 0x43072 | unknown; 56-byte value kept in RAM only - RAM 0xfebe125c, 56 bytes, zero-padded to 100 | high |
| 0xFD13 | 100 | 0x447E0 | 0x2F | 0x4369E | unknown; 56-byte block stored in NVM block 14 - NVM block 14, 56 bytes, first two bytes swapped, zero-padded to 100 | high |
| 0xFD14 | 80 | 0x44B36 | 0x2F |  | unknown; first 4 bytes from function 0x3336c, remaining bytes uninitialised stack data - function 0x3336c (4 bytes, reversed); bytes 4-59 come from lo | low |
| 0xFD15 | 58 | 0x451C8 | 0x2F | 0x44E9A | unknown; 58-byte byte-reordered view of NVM block 6 - NVM block 6 with byte reordering in 3- and 4-byte groups (includes offsets 24-35); 58-byte respo | low |
| 0xFD16 | 32 | 0x45582 | 0x2F |  | unknown; 32 bytes of NVM block 4 (offsets 32-63) - NVM block 4 offsets 32-63 | high |
| 0xFD17 | 32 | 0x455E4 | 0x2F |  | unknown; 32 bytes of NVM block 13 (offsets 0-31) - NVM block 13 offsets 0-31 | high |

### 1.5 As-Built blocks (IPMA)
DE00 (0x17 B), DE01 (0x32 B), DE02, DE03, DE04 (8 B). DE00/DE04 live in NVM block 1 (0x80 B), DE01/02/03 in block 3 (0x58 B). Write requires extended session + level-0x04 unlock; the handler range-checks fields and answers NRC 0x31 on violations. Bit numbering below is **MSB-first absolute** (bit 0 = MSB of payload byte 0); `ff4_asbuilt_tool.py` implements exactly this.

#### IPMA DE00 (23 B)
needs state mask 0x24 (extended session + security bit2 unlocked). Handler 0x3CD5E. Out-of-range values are only LOGGED (FUN_00029e26), never NRC'd; NRC 0x22 only if NVM-write precondition func 0x31B8E==0. Stores to NVM block 1.

| field | start bit | width | kind | max | firmware name | enforcement | description |
|---|---|---|---|---|---|---|---|
| Cfg_B0 | 0 | 8 | u |  |  | NRC 0x31 | byte0, stored unvalidated (struct+0x2E) |
| Cfg_B1 | 8 | 8 | u |  |  | NRC 0x31 | byte1, stored unvalidated (struct+0x3F) |
| DistAlert | 16 | 2 | u | 2 | LROS_ModuleCfgDistAlert | log-only | LROS_ModuleCfgDistAlert (0..2); feature-gated by cal mask |
| Cfg_55 | 18 | 2 | u |  |  | NRC 0x31 | no range check (struct+0x40) |
| HighBeam | 20 | 2 | u | 3 | LROS_ModuleCfgHighBeam | log-only | LROS_ModuleCfgHighBeam (0..3) AHB/glare-free level |
| LKS | 22 | 3 | u | 4 | LROS_ModuleCfgLKS | log-only | LROS_ModuleCfgLKS (0..4) lane-keeping; also gated vs ObjectCfg |
| DAS | 25 | 2 | u | 2 | LROS_ModuleCfgDAS | log-only | LROS_ModuleCfgDAS (0..2) driver-alert |
| TSRMode | 27 | 2 | u | 3 | LROS_ModuleCfgTSRMode | log-only | LROS_ModuleCfgTSRMode (0..3) traffic-sign recognition |
| Cfg_50 | 29 | 3 | u | 3 |  | log-only | unnamed (0..3) |
| Cfg_4F | 32 | 2 | u | 3 |  | log-only | unnamed (0..3); 1 is illegal together with Cfg_3D==1 |
| PCAType | 34 | 2 | u | 3 | LROS_ModuleCfgPCAType | log-only | LROS_ModuleCfgPCAType (0..3) pre-collision/AEB |
| ACCType | 36 | 2 | u | 2 | LROS_ModuleCfgACCType | log-only | LROS_ModuleCfgACCType (0..2) |
| Cfg_4C | 38 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Region | 40 | 4 | u | 8 | KAM_LROS_ModuleCfgRegion_V | log-only | KAM_LROS_ModuleCfgRegion_V (0..8) selects SWP4 AHBC/TSR cal column |
| VehicleType | 44 | 8 | u | 14 | KAM_LROS_ModuleCfgVehicleType_V | log-only | KAM_LROS_ModuleCfgVehicleType_V (0..0x0E) selects SWP4 cal column |
| Cfg_34 | 52 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Cfg_2C | 54 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Cfg_30 | 56 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Cfg_49 | 58 | 2 | u | 2 |  | log-only | unnamed (0..2). ==1 gates IOC DID 0x41FB, RID 0x0202 start->func 0x46678 and RID 0x201B (likely camera-heater/defog equipment, medium confidence) |
| Cfg_48 | 60 | 3 | u | 3 |  | log-only | unnamed (0..3) |
| Cfg_47 | 63 | 2 | u | 3 |  | log-only | unnamed (0..3) |
| Cfg_46 | 65 | 3 | u | 3 |  | log-only | unnamed (0..3) |
| Cfg_45 | 68 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Cfg_44 | 70 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Cfg_43 | 72 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Cfg_38 | 74 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| SBLM | 76 | 2 | u | 2 | LROS_ModuleCfgSBLM | log-only | LROS_ModuleCfgSBLM (0..2) speed-limiter / sign-based limiter |
| Cfg_42 | 78 | 4 | u | 6 |  | log-only | unnamed (0..6) |
| Cfg_41 | 82 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| SRP | 84 | 2 | u | 2 | LROS_ModuleSuspRoadPrev | log-only | LROS_ModuleSuspRoadPrev (0..2) suspension road preview |
| Cfg_3E | 86 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Cfg_3D | 88 | 2 | u |  |  | log-only | firmware rejects 2; 1 illegal when Cfg_4F==1 |
| Cfg_28 | 90 | 1 | u | 1 |  | log-only | 1-bit flag |
| Cfg_3C | 91 | 2 | u | 2 |  | log-only | unnamed (0..2) |
| Cfg_24 | 93 | 3 | u | 7 |  | log-only | unnamed (0..7) |
| Cfg_20 | 96 | 1 | u | 1 |  | log-only | 1-bit flag |
| Cfg_1C | 97 | 1 | u | 1 |  | log-only | 1-bit flag |
| RSVD_b12_5_0 | 98 | 6 | rsvd |  |  |  | not read by write handler |
| RSVD_b13_22 | 104 | 80 | rsvd |  |  |  | read returns 0, write ignores |

#### IPMA DE01 (50 B)
state mask 0x24. Handler 0x3D5F2 (35 bytes used). Any violated range => NRC 0x31 and nothing stored. Stores to NVM block 3.

| field | start bit | width | kind | max | firmware name | enforcement | description |
|---|---|---|---|---|---|---|---|
| flg_b0_7_3 | 0 | 5 | flags |  |  | NRC 0x31 | independent on/off flags |
| enA | 5 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| enB | 7 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| enC | 9 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 (0 rejected) |
| RSVD_b1_4_3 | 11 | 2 | rsvd |  |  |  |  |
| enD | 13 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 (0 rejected) |
| flg_b1_0 | 15 | 1 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b2_7_4 | 16 | 4 | flags |  |  | NRC 0x31 | independent on/off flags |
| lvlE | 20 | 3 | u | 5 |  | NRC 0x31 | level 1..5 |
| lvlF | 23 | 3 | u | 5 |  | NRC 0x31 | level 1..5 (b2[0]:b3[7:6]) |
| lvlG | 26 | 3 | u | 5 |  | NRC 0x31 | level 1..5 |
| lvlH | 29 | 3 | u | 5 |  | NRC 0x31 | level 1..5 |
| lvlI | 32 | 3 | u | 5 |  | NRC 0x31 | level 1..5 |
| flg_b4_4_0 | 35 | 5 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b5_7_3 | 40 | 5 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b5_2_0 | 45 | 3 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b6_7_6 | 48 | 2 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b6_5_1 | 50 | 5 | flags |  |  | NRC 0x31 | independent on/off flags |
| enJ | 55 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| enK | 57 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| RSVD_b7_4_3 | 59 | 2 | rsvd |  |  |  |  |
| enL | 61 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| enM | 63 | 2 | u | 3 |  | NRC 0x31 | 0 rejected (checked via stored bits [3:2]) |
| enN | 65 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 (0 rejected) |
| RSVD_b8_4_3 | 67 | 2 | rsvd |  |  |  |  |
| enO | 69 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 (0 rejected) |
| enP | 71 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 (0 rejected) |
| enQ | 73 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 (0 rejected) |
| flg_b9_4_0 | 75 | 5 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b10_7_3 | 80 | 5 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b10_2_0 | 85 | 3 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b11_7_6 | 88 | 2 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b11_5_1 | 90 | 5 | flags |  |  | NRC 0x31 | independent on/off flags |
| flg_b11_0_b12_7_4 | 95 | 5 | flags |  |  | NRC 0x31 | independent on/off flags |
| FIX0 | 100 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point: raw/2^24-128, must be <=127.0 (else NRC 0x31) |
| FIX1 | 132 | 32 | fix |  |  | NRC 0x31 | same |
| FIX2 | 164 | 32 | fix |  |  | NRC 0x31 | same |
| FIX3 | 196 | 32 | fix |  |  | NRC 0x31 | same |
| FIX4 | 228 | 32 | fix |  |  | NRC 0x31 | same |
| flg_b32_3_b33_2 | 260 | 10 | flags |  |  | NRC 0x31 | independent on/off flags |
| enR | 270 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| enS | 272 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| enT | 274 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| RSVD_b34_3_2 | 276 | 2 | rsvd |  |  |  |  |
| enU | 278 | 2 | u | 3 |  | NRC 0x31 | enum 0..3 |
| RSVD_pad | 280 | 120 | rsvd |  |  |  | read returns 0, write ignores |

#### IPMA DE02 (50 B)
state mask 0x24. Handler 0x3E20A. Any fixed-point value > +127.0 => NRC 0x31. Stores to NVM block 3.

| field | start bit | width | kind | max | firmware name | enforcement | description |
|---|---|---|---|---|---|---|---|
| FIX0 | 0 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX1 | 32 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX2 | 64 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX3 | 96 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX4 | 128 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX5 | 160 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX6 | 192 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX7 | 224 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX8 | 256 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| FIX9 | 288 | 32 | fix |  |  | NRC 0x31 | 32-bit fixed point raw/2^24-128 in -128..+127 (else NRC 0x31). units unknown (camera/geometry-like block) |
| RSVD_pad | 320 | 80 | rsvd |  |  |  |  |

#### IPMA DE03 (10 B)
state mask 0x24. Handler 0x3E590. Range violation => NRC 0x31. Stores to NVM block 3, sets dirty flag 0xFEBD07F4.

| field | start bit | width | kind | max | firmware name | enforcement | description |
|---|---|---|---|---|---|---|---|
| B0 | 0 | 8 | u |  |  | NRC 0x31 | stored at block3 cStack_28; 0xFD/0xFE rejected |
| B1 | 8 | 8 | u |  |  | NRC 0x31 | stored at block3 cStack_27; 0xFD/0xFE rejected |
| L2 | 16 | 3 | u | 6 |  | NRC 0x31 | 0..6 |
| L3 | 19 | 3 | u | 6 |  | NRC 0x31 | 0..6 |
| L4 | 22 | 2 | u | 3 |  | NRC 0x31 | 2 bits, no range check |
| L5 | 24 | 2 | u | 3 |  | NRC 0x31 | 2 bits, no range check |
| L6 | 26 | 4 | u | 10 |  | NRC 0x31 | 0..10 |
| L7 | 30 | 2 | u | 3 |  | NRC 0x31 | 2 bits, no range check |
| L8 | 32 | 2 | u | 2 |  | NRC 0x31 | 0..2 |
| L9 | 34 | 3 | u | 4 |  | NRC 0x31 | 0..4 |
| L10 | 37 | 1 | u | 1 |  | NRC 0x31 | 1-bit |
| RSVD_b4_1_0 | 38 | 2 | rsvd |  |  |  |  |
| RSVD_pad | 40 | 40 | rsvd |  |  |  | read returns 0, write ignores |

#### IPMA DE04 (8 B)
state mask 0x24. Handler 0x3E7FC. If either value changes, NVM block 9 cal-valid word is zeroed (camera must be re-calibrated).

| field | start bit | width | kind | max | firmware name | enforcement | description |
|---|---|---|---|---|---|---|---|
| ValA | 0 | 11 | u |  |  | NRC 0x31 | 11-bit (block1+0x08). Changing A or B resets block9 'cal valid' flag -> forces re-cal (RID 0x2062) |
| ValB | 11 | 11 | u |  |  | NRC 0x31 | 11-bit (block1+0x0A) |
| RSVD | 22 | 42 | rsvd |  |  |  |  |

### 1.6 RoutineControl (0x31)
| RID | name | group state | start / stop / results | notes |
|---|---|---|---|---|
| 0x0202 | On-demand self test (ODST) | 0x27 | sta 0x414BE / sto 0x41598 / req 0x4163C | start returns 0x22 running / stop 0x21 / results 0x20; sets bRamFEBE1481 state; start also calls FUN_00046678(1) when DE00 Cfg_49==1 and block7 counter < cal@0x2902FE |
| 0x0301 | clear / reset (stub) | 0x12 | sta 0x41774 | start only; returns 0xFF |
| 0x0304 | service alignment (stub) | 0x17 | sta 0x417B8 | start/stop/results rows return 0xFF, len 2 - NO real work in this handler |
| 0x201B | heater/defog-style counter query (inferred) | 0x2F | sta 0x417FC | returns 0x10 + u16 from NVM block 7 when DE00 Cfg_49==1 else NRC 0x22 |
| 0x204F | start (FUN_0008F102/FUN_0008EF36(1)) | 0x2F | sta 0x41880 | returns 0x10; starts a routine in the 0x8Exxx-0x8Fxxx calibration code |
| 0x2062 | EyeQ3 camera calibration (static/dynamic alignment) | 0x24 | sta 0x418C6 / sto 0x4196E / req 0x419C4 | start FUN_000418C6 (FUN_0008E682 params, FUN_0008F3D6/F160/F026 state), stop FUN_0004196E (needs NVM block9[8]==1), results FUN_000419C4 (0x20+4 B / 0x21 / NRC) |
| 0xF000 | clear learned data (NVM block 10 -> zero) | 0x2F | sta 0x41A84 | start only; FUN_00041A84 zeroes first 0x32 bytes of block 10, returns 0x10 0x00 |
| 0xFF00 | EraseMemory (stub) | 0x12 | sta 0x41B36 | start only; accepts req byte<0xFF, returns 0xFF |
| 0xFF01 | CheckProgrammingDependencies (stub) | 0x17 | sta 0x41B7A | start only; returns 0xFF |

### 1.7 DTC table (53 rows @0x13D74, 24 B each)
**Corrected 2026-12-26: until then this table paired every DTC with the functions and fault ids of the NEXT row.** Stock code indexes 0x13D74 + 0x18*i with the DTC first. Row = `[DTC dword: hi,lo,FTB,0][w1 fault-id or 0x100=aggregate][p1 status fn][p2 test fn][p3 clear fn][p4]`. `p2` returns a debounce-style value: 0xFFFFFF80 (-128)=pass, 0=pending, 0x7F=failed [M]. Status/aging bitmaps live in NVM block 4 (generic helpers FUN_00038310/00038250/0003BA5C). Per-fault debounce thresholds and aging counters were **not** recovered (not in the row). Suppression patch = repoint `p2` to the 8-byte cave (see 1.8).
| # | DTC | meaning | subject | row | p2 (test) @ patch addr | fault ids | gate regs |
|---|---|---|---|---|---|---|---|
| 0 | C0072-00 | name not known | camera | 0x13D74 | 0x386A6 @ 0x13D80 | 0xA7 |  |
| 1 | C1001-54 | Camera - missing calibration | camera | 0x13D8C | 0x3971E @ 0x13D98 | 0x5E | 0xFEBD076E&0x40,0xFEBD07CE&0x40 |
| 2 | C1001-78 | Camera - alignment/adjustment incorrect | camera | 0x13DA4 | 0x3A28A @ 0x13DB0 | 0x60,0x61,0x63 |  |
| 3 | C1001-97 | Camera - obstructed/blocked | camera | 0x13DBC | 0x3A1D8 @ 0x13DC8 | 0x4F,0x50,0x51,0x52,0x62 | 0xFEBD076C&0x80,0xFEBD07CC&0x80 |
| 4 | C1001-98 | Camera - over temperature | camera | 0x13DD4 | 0x396DE @ 0x13DE0 | 0x03 |  |
| 5 | C1A67-08 | Forward looking sensor - bus signal/message failure | camera | 0x13DEC | 0x3A30C @ 0x13DF8 | 0xBE,0xC1,0xC2 | 0xFEBD077A&0x40 |
| 6 | B120C-11 | Camera heater - circuit short to ground | camera | 0x13E04 | 0x39524 @ 0x13E10 | 0x40 |  |
| 7 | B120C-13 | Camera heater - circuit open | camera | 0x13E1C | 0x39566 @ 0x13E28 | 0x41 |  |
| 8 | B13A6-14 | circuit short to ground or open | camera | 0x13E34 | 0x391C0 @ 0x13E40 | 0xA5 | 0xFEBD0777&0x20,0xFEBD07D7&0x20 |
| 9 | U0100-00 | Lost comm with PCM | PCM | 0x13E4C | 0x386B2 @ 0x13E58 | 0x70,0x71,0x72,0x73,0x74,0x75,0x76,0x77,0x78 | 0xFEBD0771&0x10,0xFEBD0771&0x20,0xFEBD0771&0x40,0xFEBD0771&0x80,0xFEBD07D1&0x10,0xFEBD07D1&0x20,0xFEBD07D1&0x40,0xFEBD07D1&0x80 |
| 10 | U0101-00 | Lost comm with TCM | TCM | 0x13E64 | 0x387C4 @ 0x13E70 | 0x79 |  |
| 11 | U0103-00 | Lost comm with GSM | GSM | 0x13E7C | 0x38CE0 @ 0x13E88 | 0x91 |  |
| 12 | U0121-00 | Lost comm with ABS | ABS | 0x13E94 | 0x38806 @ 0x13EA0 | 0x7A,0x7B,0x7C,0x7D,0x7E,0x7F,0x80,0xCB | 0xFEBD0772&0x10,0xFEBD0772&0x20,0xFEBD0772&0x40,0xFEBD0772&0x80,0xFEBD07D2&0x10,0xFEBD07D2&0x20,0xFEBD07D2&0x40,0xFEBD07D2&0x80 |
| 13 | U0122-00 | Lost comm with VDM | VDM | 0x13EAC | 0x3BC5E @ 0x13EB8 | 0xE2,0xE3 |  |
| 14 | U0130-00 | Lost comm with SASM | SASM | 0x13EC4 | 0x38B10 @ 0x13ED0 | 0x8A |  |
| 15 | U0131-00 | Lost comm with PSCM | PSCM | 0x13EDC | 0x38B52 @ 0x13EE8 | 0x8B,0xCF,0xD0,0xDA | 0xFEBD077C&0x80,0xFEBD07DC&0x80 |
| 16 | U0140-00 | Lost comm with BCM | BCM | 0x13EF4 | 0x38982 @ 0x13F00 | 0x84,0x85,0x86,0xCC,0xCD,0xCE,0xD8 | 0xFEBD0773&0x10,0xFEBD0773&0x20,0xFEBD0773&0x40,0xFEBD077C&0x10,0xFEBD077C&0x20,0xFEBD077C&0x40,0xFEBD07D3&0x10,0xFEBD07D3&0x20,0xFEBD07D3&0x40,0xFEBD07DC&0x10,0xFEBD07DC&0x20,0xFEBD07DC&0x40 |
| 17 | U0151-00 | Lost comm with RCM | RCM | 0x13F0C | 0x38900 @ 0x13F18 | 0x81,0x82,0x83 |  |
| 18 | U0155-00 | Lost comm with IPC | IPC | 0x13F24 | 0x38A64 @ 0x13F30 | 0x87,0x88 | 0xFEBD0773&0x80,0xFEBD07D3&0x80 |
| 19 | U0158-00 | Lost comm with HUD | HUD | 0x13F3C | 0x38ACE @ 0x13F48 | 0x89 |  |
| 20 | U0212-00 | Lost comm with SCCM | SCCM | 0x13F54 | 0x38BEC @ 0x13F60 | 0x8C,0x8D,0x8E,0x8F,0x90 | 0xFEBD0774&0x10,0xFEBD0774&0x20,0xFEBD0774&0x40,0xFEBD0774&0x80,0xFEBD07D4&0x10,0xFEBD07D4&0x20,0xFEBD07D4&0x40,0xFEBD07D4&0x80 |
| 21 | U0232-00 | Lost comm with SODL | SODL | 0x13F6C | 0x3BBDA @ 0x13F78 | 0xE4 | 0xFEBD077F&0x10,0xFEBD07DF&0x10 |
| 22 | U0233-00 | Lost comm with SODR | SODR | 0x13F84 | 0x3BC1C @ 0x13F90 | 0xE5 | 0xFEBD077F&0x20,0xFEBD07DF&0x20 |
| 23 | U0252-00 | Lost comm with TRM | TRM | 0x13F9C | 0x3BB98 @ 0x13FA8 | 0xDE | 0xFEBD077E&0x40,0xFEBD07DE&0x40 |
| 24 | U0253-00 | Lost comm with APIM | APIM | 0x13FB4 | 0x38C9E @ 0x13FC0 | 0xD2 |  |
| 25 | U0401-86 | Invalid data from PCM | PCM | 0x13FCC | 0x38D22 @ 0x13FD8 | 0x92,0x93,0x94,0x95,0xA9,0xAB,0xAF,0xB1,0xC6 | 0xFEBD0775&0x10,0xFEBD0775&0x20,0xFEBD0778&0x80,0xFEBD077B&0x40 |
| 26 | U0402-86 | Invalid data from TCM | TCM | 0x13FE4 | 0x38E7A @ 0x13FF0 | 0x96 |  |
| 27 | U0404-86 | Invalid data from GSM | GSM | 0x13FFC | 0x39244 @ 0x14008 | 0xA4 | 0xFEBD0777&0x10,0xFEBD07D7&0x10 |
| 28 | U0405-64 | Invalid data from CCM (radar) - plausibility | CCM | 0x14014 | 0x3A3A4 @ 0x14020 | 0xC3,0xD1 |  |
| 29 | U0416-86 | Invalid data from VDM | VDM | 0x1402C | 0x3BAD2 @ 0x14038 | 0xFD | 0xFEBD0782&0x20,0xFEBD07E2&0x20 |
| 30 | U0418-86 | Invalid data from ABS | ABS | 0x14044 | 0x38E86 @ 0x14050 | 0x97,0x98,0x99,0x9A,0x9B,0xA8,0xAA,0xAE,0xB0,0xB2,0xC5 | 0xFEBD0775&0x80,0xFEBD0778&0x40,0xFEBD077B&0x20,0xFEBD07D5&0x80,0xFEBD07D8&0x40,0xFEBD07DB&0x20 |
| 31 | U0419-86 | Invalid data from SASM | SASM | 0x1405C | 0x3917E @ 0x14068 | 0xC4 | 0xFEBD077B&0x10,0xFEBD07DB&0x10 |
| 32 | U0420-86 | Invalid data from PSCM | PSCM | 0x14074 | 0x3A41C @ 0x14080 | 0xA3,0xB5,0xBC,0xD6 | 0xFEBD0779&0x20,0xFEBD077A&0x10,0xFEBD077D&0x40,0xFEBD07D9&0x20,0xFEBD07DA&0x10,0xFEBD07DD&0x40 |
| 33 | U0422-82 | Invalid data from BCM - counter | BCM | 0x1408C | 0x3BD4A @ 0x14098 | 0xD3 |  |
| 34 | U0423-82 | Invalid data from IPC - counter | IPC | 0x140A4 | 0x39114 @ 0x140B0 | 0xA2,0xFC | 0xFEBD0782&0x10,0xFEBD07E2&0x10 |
| 35 | U0423-86 | Invalid data from IPC | IPC | 0x140BC | 0x39380 @ 0x140C8 | 0xB3 |  |
| 36 | U0429-86 | Invalid data from SCCM | SCCM | 0x140D4 | 0x38FC8 @ 0x140E0 | 0x9C,0x9D,0x9E,0xC7 | 0xFEBD0776&0x10,0xFEBD0776&0x20,0xFEBD0776&0x40,0xFEBD077B&0x80,0xFEBD07D6&0x10,0xFEBD07D6&0x20,0xFEBD07D6&0x40,0xFEBD07DB&0x80 |
| 37 | U0452-86 | Invalid data from RCM | RCM | 0x140EC | 0x39062 @ 0x140F8 | 0x9F,0xA0,0xA1,0xC0,0xD7 | 0xFEBD0776&0x80,0xFEBD077D&0x80,0xFEBD07D6&0x80,0xFEBD07DD&0x80 |
| 38 | U0533-86 | Invalid data from SODL | SODL | 0x14104 | 0x3BB14 @ 0x14110 | 0xFE | 0xFEBD0782&0x40,0xFEBD07E2&0x40 |
| 39 | U0534-86 | Invalid data from SODR | SODR | 0x1411C | 0x3BB56 @ 0x14128 | 0xFF | 0xFEBD0782&0x80,0xFEBD07E2&0x80 |
| 40 | U1000-11 | Internal (short to ground) - config/power | internal | 0x14134 | 0x395A8 @ 0x14140 | 0x00 |  |
| 41 | U2018-51 | Not programmed | internal | 0x1414C | 0x395E8 @ 0x14158 | 0x01,0x02,0x0D,0x0E,0x26,0x3C | 0xFEBD0764&0x20,0xFEBD0764&0x40,0xFEBD0767&0x40,0xFEBD076A&0x10,0xFEBD07C4&0x20,0xFEBD07C4&0x40,0xFEBD07C7&0x40,0xFEBD07CA&0x10 |
| 42 | U2100-00 | Initial configuration not complete | config | 0x14164 | 0x39488 @ 0x14170 | 0xBB |  |
| 43 | U2101-64 | Configuration signal plausibility | config | 0x1417C | 0x394D6 @ 0x14188 | 0xD9 |  |
| 44 | U2300-55 | Central configuration not configured | config | 0x14194 | 0x393C2 @ 0x141A0 | 0xB8 |  |
| 45 | U2300-64 | Central configuration plausibility | config | 0x141AC | 0x39410 @ 0x141B8 | 0xB9,0xBA |  |
| 46 | U3000-41 | Control module - general checksum failure | internal | 0x141C4 | 0x39760 @ 0x141D0 | 0x09,0x0A,0x0B,0x0C,0x42,0x4C,0x5B | 0xFEBD0764&0x10,0xFEBD076C&0x10,0xFEBD07C4&0x10,0xFEBD07CC&0x10 |
| 47 | U3000-42 | Control module - general memory failure | internal | 0x141DC | 0x3983A @ 0x141E8 | 0x12,0x13,0x14,0x66,0x67,0x68,0x69,0x6A,0x6B,0x6C,0x6D,0x6E | 0xFEBD0765&0x10,0xFEBD076F&0x40,0xFEBD076F&0x80,0xFEBD0770&0x10,0xFEBD0770&0x20,0xFEBD0770&0x40,0xFEBD07C5&0x10,0xFEBD07CF&0x40,0xFEBD07CF&0x80,0xFEBD07D0&0x10,0xFEBD07D0&0x20,0xFEBD07D0&0x40 |
| 48 | U3000-44 | Control module - data memory failure | internal | 0x141F4 | 0x399A0 @ 0x14200 | 0x10,0x11,0x17,0x19 | 0xFEBD0765&0x80,0xFEBD07C5&0x80 |
| 49 | U3000-49 | Control module - internal electronic failure | internal | 0x1420C | 0x39A3A @ 0x14218 | 0x16,0x1B,0x1C,0x1D,0x1E,0x1F,0x20,0x21,0x22,0x23,0x24,0x25,0x27,0x28,0x29,0x2A,0x2B,0x2C,0x2D,0x2E,0x2F,0x35,0x36,0x37,0x38,0x39,0x3A,0x3B,0x3D,0x43,0x49,0x4A,0x4B,0x4D,0x4E,0x64,0x65,0x6F,0xD4,0xD5,0xFA | 0xFEBD0765&0x40,0xFEBD0766&0x10,0xFEBD0766&0x20,0xFEBD0766&0x40,0xFEBD0766&0x80,0xFEBD0767&0x10,0xFEBD0767&0x20,0xFEBD0767&0x80,0xFEBD0768&0x10,0xFEBD0768&0x20,0xFEBD0768&0x40,0xFEBD0768&0x80,0xFEBD0769&0x20,0xFEBD0769&0x40,0xFEBD0769&0x80,0xFEBD076A&0x20,0xFEBD076C&0x20,0xFEBD076C&0x40,0xFEBD076F&0x10,0xFEBD076F&0x20,0xFEBD0770&0x80,0xFEBD077D&0x10,0xFEBD077D&0x20,0xFEBD07C5&0x40,0xFEBD07C6&0x10,0xFEBD07C6&0x20,0xFEBD07C6&0x40,0xFEBD07C6&0x80,0xFEBD07C7&0x10,0xFEBD07C7&0x20,0xFEBD07C7&0x80,0xFEBD07C8&0x10,0xFEBD07C8&0x20,0xFEBD07C8&0x40,0xFEBD07C8&0x80,0xFEBD07C9&0x20,0xFEBD07C9&0x40,0xFEBD07C9&0x80,0xFEBD07CA&0x20,0xFEBD07CC&0x20,0xFEBD07CC&0x40,0xFEBD07CF&0x10,0xFEBD07CF&0x20,0xFEBD07D0&0x80,0xFEBD07DD&0x10,0xFEBD07DD&0x20 |
| 50 | U3000-64 | Control module - signal plausibility | internal | 0x14224 | 0x39286 @ 0x14230 | 0xA6,0xAC,0xB4,0xC8,0xC9,0xCA,0xE1,0xFB | 0xFEBD0777&0x40,0xFEBD0778&0x10,0xFEBD0779&0x10,0xFEBD07D7&0x40,0xFEBD07D8&0x10,0xFEBD07D9&0x10 |
| 51 | U3003-16 | Battery voltage below threshold | power | 0x1423C | 0x3A1C0 @ 0x14248 | 0x3F |  |
| 52 | U3003-17 | Battery voltage above threshold | power | 0x14254 | 0x3A1CC @ 0x14260 | 0x3E |  |

### 1.8 DTC suppression patches (Mk3.5 retrofit)
Needed for an Mk3.5 car without the Mk4 modules (SODL/SODR/TRM/HUD/SCCM etc.), where U01xx/U04xx/U05xx DTCs would latch.
1. Cave: 8 bytes at addr **0x00180000** (file 0x170000, currently erased 0xFF): `20 56 80 FF 7F 00 00 00` = `movea -0x80,r0,r10 ; jmp [lp]` - returns 0xFFFFFF80 = "pass". Opcode verified by a headless Ghidra disassembly [H].
2. For each DTC to hide, write LE `00 00 18 00` at the row's p2 slot (addr = row+12, file = row+12-0x10000; every address is in the table above and in the JSON `suppress_patch`).
3. Recompute IEEE CRC32 of file[0:0x27FFFC] and store at file 0x27FFFC (addr 0x28FFFC), then regenerate VBF block CRC16-CCITT + file checksum. `ff4_asbuilt_tool.py dtc-patch` does 2-3 on a copy and verifies.
Caveats [M]: 0xFF... cave region must be free in the target image; images are unsigned but CGEA/VBF integrity applies; untested on hardware.

## 2. CCM (JX7T-14D049-AD, MPC5775K PowerPC VLE big-endian, flat base 0x01000000)
### 2.1 DID table (40 rows @0x01016AB8, 16 B: did,len,mask1,mask2,handler)
Masks are 32-bit one-hot style (0xF4000000 read-any; 0x90000000 write); exact bit layout [L]. 14 DIDs writable (table @0x010168F0, len field = DID len+3).
| DID | len | read handler | read mask | write handler/mask | meaning / source | conf |
|---|---|---|---|---|---|---|
| 0x40FF | 5 | 0x01014880 | 0xF4000000 | 0x010139CC / 0x90000000 | unknown / b0=RAM 37DE, b1=RAM 37DF, b2=RAM 37E2, b3=RAM 37E4, b4=RAM 37EC (direct byte copies) | high |
| 0x414E | 1 | 0x010148D0 | 0xF4000000 | 0x01013AB0 / 0x90000000 | unknown; 4-state code (0-3) derived from flags 0x400019DA/DB and bit 3 of 0x40003679 / b0 = 1 if 19DA set; else 2 if 19DB set; else 3 or 0 depending on bit 3 of | high |
| 0x4168 | 1 | 0x01014914 | 0xF4000000 |  | unknown / b0 = (value >> 21) & 7 (3-bit field) | high |
| 0xA003 | 2 | 0x01014934 | 0xF4000000 | 0x01013BCC / 0x90000000 | unknown; 16-bit value from a RAM byte plus a helper-function byte / BE16: b0 = high byte, b1 = low byte of scaled result | medium |
| 0xA220 | 2 | 0x01014984 | 0xF4000000 | 0x01013C9C / 0x90000000 | unknown; 16-bit value from a single RAM byte / BE16: b0 = high byte, b1 = low byte of scaled result | medium |
| 0xA222 | 2 | 0x010149B4 | 0xF4000000 |  | unknown; 16-bit value from FUN_011376B8, branch chosen by sign of a float angle-like variable / BE16 of FUN_011376B8 return value | low |
| 0xA223 | 2 | 0x01014A28 | 0xF4000000 |  | unknown / BE16 of (byte * 10) | high |
| 0xA224 | 2 | 0x01014A50 | 0xF4000000 |  | unknown / BE16 of (signed short * 10) | high |
| 0xA225 | 1 | 0x01014A78 | 0xF4000000 |  | unknown / b0 = byte * 58 | high |
| 0xA226 | 2 | 0x01014A98 | 0xF4000000 | 0x01013D68 / 0x90000000 | unknown / BE16 direct copy of RAM word | high |
| 0xA229 | 1 | 0x01014ABC | 0xF4000000 | 0x01013E24 / 0x90000000 | unknown / b0 = byte >> 5 | high |
| 0xA22A | 1 | 0x01014ADC | 0xF4000000 | 0x01013EDC / 0x90000000 | unknown / b0 = byte >> 5 | high |
| 0xA22B | 1 | 0x01014AFC | 0xF4000000 | 0x01013F94 / 0x90000000 | unknown; one-bit flag from bits 3-4 of 0x40003678 / b0 = 1 if bits[4:3] of 40003678 equal 01, else 0 | high |
| 0xA22D | 4 | 0x01014B24 | 0xF4000000 | 0x01014054 / 0x90000000 | unknown; packed flag bits from 0x400039CC plus two other values / b0 = packed flags from 39CC bits 8,20,28,29,30,31 (masks 08,04,40,80,20,10); b1 not written by | medium |
| 0xA22E | 2 | 0x01014B94 | 0xF4000000 |  | unknown / BE16 of (signed short * 10) | high |
| 0xD100 | 1 | 0x01018250 | 0xFC000000 |  | unknown; single byte returned by helper FUN_0101590C / b0 = FUN_0101590C() return value | medium |
| 0xD111 | 1 | 0x01014BBC | 0xF4000000 |  | unknown; byte from helper FUN_01137748, branch chosen by sign of a float / b0 = FUN_01137748() result clamped to 255 | medium |
| 0xD117 | 1 | 0x01014C28 | 0xF4000000 |  | unknown; signed value from FUN_011376B8 offset by +40 / b0 = clamped (value + 40) | medium |
| 0xD700 | 4 | 0x01014CA0 | 0xF4000000 | 0x01014140 / 0x90000000 | unknown / b0..b3 = direct byte copies of RAM 38A8..38AB | high |
| 0xD701 | 4 | 0x01014CD0 | 0xF4000000 | 0x01014228 / 0x90000000 | unknown / b0..b2 = direct byte copies of RAM 38AC..38AE; b3 zero-filled (zero-fill call assumed) | high |
| 0xDD00 | 4 | 0x01014D14 | 0xF4000000 |  | unknown; 32-bit value from float / BE32 of scaled value | high |
| 0xDD01 | 3 | 0x01014D58 | 0xF4000000 |  | unknown / BE24 of RAM word, clamped to 0xFFFFFF | high |
| 0xDD02 | 1 | 0x01014D8C | 0xF4000000 |  | unknown; byte from helper FUN_01137748, branch chosen by sign of a float / b0 = FUN_01137748() result | low |
| 0xDD05 | 1 | 0x01014DEC | 0xF4000000 |  | unknown; signed value from FUN_011376B8 offset by +40 with floor at -40 / b0 = max(FUN_011376B8 result, -40) + 40 (8-bit) | medium |
| 0xDD09 | 1 | 0x01014E58 | 0xF4000000 |  | unknown; byte from helper FUN_01137748, branch chosen by sign of a float / b0 = FUN_01137748() result clamped to 255 | low |
| 0xDE00 | 23 | 0x01014EC8 | 0xF4000000 | 0x010142FC / 0x90000000 | unknown; 23-byte block from RAM with trailing zeros / b0 = RAM 39E0; b1..b17 = RAM 39CF..39DF; b18..b22 = 0 | high |
| 0xF109 | 3 | 0x01014F24 | 0xE8000000 |  | unknown; fixed 0xFF constant response / b0 = 0xFF; b1..b2 not written by handler | high |
| 0xF110 | 24 | 0x01014F38 | 0xF4000000 |  | unknown; dash-separated ID-like string built from RAM bytes; dump truncated at byte 19 / b0-1 = RAM DE..DF; b2 = '-' (0x2D); b3-6 = RAM D5..D8; b7 = '-'; b8-12  | medium |
| 0xF111 | 24 | 0x01015010 | 0xFC000000 |  | unknown; 24-byte constant copied from ROM table / b0..b23 = ROM bytes 0x4010BD2B..0x4010BD42 | high |
| 0xF113 | 24 | 0x01015060 | 0xFC000000 |  | unknown; 24-byte constant copied from ROM table / b0..b23 = ROM bytes 0x4010BD44..0x4010BD5B | high |
| 0xF15F | 10 | 0x01018278 | 0xF4000000 |  | unknown; 10-byte constant copied from flash/ROM table / b0..b9 = ROM bytes 0x01023480..0x01023489 | high |
| 0xF162 | 1 | 0x010182A4 | 0xE8000000 |  | unknown; fixed value 0x06 / b0 = 0x06 | high |
| 0xF163 | 1 | 0x010182B8 | 0xF4000000 |  | unknown; fixed value 0x04 / b0 = 0x04 | high |
| 0xF166 | 4 | 0x010182CC | 0xF4000000 |  | unknown; 4-byte block produced by helper func_0x01015928 / b0..b3 = output of func_0x01015928 written into response buffer | medium |
| 0xF17C | 11 | 0x010150B0 | 0xE8000000 |  | unknown; fixed 0xFF first byte in an 11-byte response / b0 = 0xFF; b1..b10 not written by handler | high |
| 0xF188 | 24 | 0x010150C4 | 0xF4000000 |  | unknown; dash-separated string (4-6-5 bytes) followed by 7 zero bytes / b0-3 = RAM A0..A3; b4 = '-'; b5-10 = RAM 9A..9F; b11 = '-'; b12-16 = RAM A4..A8; b17-23  | high |
| 0xF18C | 16 | 0x0101516C | 0xFC000000 |  | unknown; 16-byte constant copied from ROM table / b0..b15 = ROM bytes 0x4010BD5D..0x4010BD6C | high |
| 0xFD00 | 1 | 0x010151BC | 0xF4000000 | 0x01014420 / 0x90000000 | unknown; single RAM byte / b0 = RAM byte | high |
| 0xFD01 | 16 | 0x010151D8 | 0xF4000000 | 0x01014470 / 0x90000000 | unknown; 16 bytes each passed through helper FUN_01009BF8 with arg 2 / b0..b15 = FUN_01009BF8(RAM 39E2+i, 2) | medium |
| 0xFD02 | 16 | 0x01015224 | 0xF4000000 |  | unknown; 16 bytes each passed through helper FUN_01009BF8 with arg 2 / b0..b15 = FUN_01009BF8(RAM 3870+i, 2) | medium |

### 2.2 CCM DE00 As-Built

Handler 0x010142FC. NRC 0x22 if busy (sRam40002054!=0) or FUN_010092ec(1) not in {0,2,4}; NRC 0x31 if CfgByte>=0x30.

| field | start bit | width | kind | max | description |
|---|---|---|---|---|---|
| CfgByte | 0 | 8 | u | 47 | FUN_010142fc: must be <0x30 else NRC 0x31 (stored 0x400039E0). Value 0 keeps U2300-55 (not configured) |
| VIN | 8 | 136 | ascii |  | 17-byte VIN, compared live with CAN RX 0x005/0x006/0x007 (mismatch => U3002-62) |
| RSVD | 144 | 40 | rsvd |  | read returns 0 |

### 2.3 CCM DTC table (16 rows @0x0100950C, 20 B: DTC(3)+FTB... aux, p1 status, p2 test, p3 clear)
Test function returns signed debounce value: -128 (0x80)=pass, +127 (0x7F)=fail [H]. Context bytes `ctx[]` are the per-monitor timer/flag array returned by FUN_010060CC; "internal fault id" = the 0x00-0x44 monitor index the status function polls.
| # | DTC | meaning | row | status / test / clear | fault ids | trigger |
|---|---|---|---|---|---|---|
| 0 | C1001-08 | Vision/sensor bus signal failure | 0x0100950C | 0x0100A5E4 / 0x0100A7EC / 0x0100ACF8 | 0x43,0x44 | test 0x0100A7EC = max(ctx[0x27], ctx[0x28])  (ctx=FUN_010060CC()) |
| 1 | C1A67-96 | Forward looking sensor - component internal failure | 0x01009520 | 0x0100A420 / 0x0100A81C / 0x0100AC60 | 0x24 | test 0x0100A81C = ctx[0x2F] |
| 2 | C1A67-97 | Forward looking sensor - obstructed/blocked | 0x01009534 | 0x0100A60C / 0x0100A840 / 0x0100AD14 | 0x28,0x2A | test 0x0100A840: 0x7F(fail) if (ctx2[5] & 0xA0)!=0 else 0x80(pass); ctx2=FUN_0100609C() |
| 3 | C1A67-98 | Forward looking sensor - over temperature | 0x01009548 | 0x0100A634 / 0x0100A874 / 0x0100AD30 | 0x23,0x26,0x27 | test 0x0100A874 = max over 3 timers (ctx[0x1C],[0x1E],[0x06]) through FUN_0100A312(); 0 timers => -128 |
| 4 | B142E-78 | Horizontal alignment incorrect | 0x0100955C | 0x0100A420 / 0x0100A7A4 / 0x0100AC60 | 0x21 | test 0x0100A7A4 = ctx[0x2D] |
| 5 | B1432-78 | Vertical alignment incorrect | 0x01009570 | 0x0100A420 / 0x0100A7C8 / 0x0100AC60 | 0x22 | test 0x0100A7C8 = ctx[0x2E] |
| 6 | B1433-54 | Alignment missing calibration | 0x01009584 | 0x0100A664 / 0x0100A8F8 / 0x0100AD50 | 0x20 | p1 0x0100A664 = FUN_0100A4F8(0x20); test 0x0100A8F8 = ctx[0x2C] |
| 7 | U2100-00 | Initial configuration not complete | 0x01009598 | 0x0100A420 / 0x0100AC18 / 0x0100AC60 | 0x41 | test 0x0100AC18 = ctx[0x2A] |
| 8 | U2300-55 | Central configuration not configured | 0x010095AC | 0x0100A420 / 0x0100ABF4 / 0x0100AC60 | 0x40 | test 0x0100ABF4 = ctx[0x2B]  (DE00 CfgByte must be 1..0x2F) |
| 9 | U3000-41 | Control module - general checksum failure | 0x010095C0 | 0x0100A67C / 0x0100A91C / 0x0100AD5C | 0x00,0x02,0x07 | test 0x0100A91C: 0x7F if (ctx2[0] & 0xA1)!=0 else 0x80 |
| 10 | U3000-42 | Control module - general memory failure | 0x010095D4 | 0x0100A6AC / 0x0100A950 / 0x0100AD7C | 0x0D,0x0C | test 0x0100A950: 0x7F if (ctx2[1] & 0x0C)!=0 else 0x80 |
| 11 | U3000-44 | Control module - data memory failure | 0x010095E8 | 0x0100A6D4 / 0x0100A980 / 0x0100AD98 | 0x08 | test 0x0100A980: 0x7F if ctx2[1] bit7 set else 0x80 |
| 12 | U3000-49 | Control module - internal electronic failure | 0x010095FC | 0x0100A6EC / 0x0100A9AC / 0x0100ADA4 | 0x0A,0x0B,0x17,0x18,0x19,0x1A,0x1B,0x1D,0x2B,0x2C,0x2D,0x31,0x32,0x33,0x34,0x37,0x38,0x39,0x3A,0x3B | test 0x0100A9AC: 0x7F if any of ctx2 mask bytes non-zero, else max over 11 timers + 3 extra bytes |
| 13 | U3002-62 | VIN signal compare failure | 0x01009610 | 0x0100A420 / 0x0100AC3C / 0x0100AC60 | 0x42 | test 0x0100AC3C = ctx[0x29]  (CAN 0x005/6/7 VIN vs DE00 VIN) |
| 14 | U3003-16 | Battery voltage below threshold | 0x01009624 | 0x0100A420 / 0x0100ABAC / 0x0100AC60 | 0x1F | test 0x0100ABAC = ctx[0x26] |
| 15 | U3003-17 | Battery voltage above threshold | 0x01009638 | 0x0100A420 / 0x0100ABD0 / 0x0100AC60 | 0x1E | test 0x0100ABD0 = ctx[0x25] |

Suppression on CCM would need a VLE stub returning 0x80 (`li r3,0x80; blr`) placed in unused flash and the p2 pointer (BE u32 at row+12) repointed, plus the CCM CRC/VBF recompute - **not built or verified here**.

### 2.4 CCM RoutineControl (0x31)
| RID | name | mask | start / stop / results | notes |
|---|---|---|---|---|
| 0x0202 | On-demand self-test (ODST) | 0xF0000000 | sta 0x01015944 / sto 0x0101599C / req 0x010159FC | start 0x01015944 -> 0x22; stop 0x0101599C -> 0x21; results 0x010159FC -> 0x20 + 3-byte DTC codes of every DTC whose flag @0x400019F6[i] is set (needs timer 0x40001A20>=2000) |
| 0x0301 | stub | 0x48000000 | sta 0x01015AC8 | start only (0x01015AC8): NRC 0x31 if req byte==0xFF else reply 0xFF |
| 0x0304 | stub | 0xE8000000 | sta 0x01015AF8 | start only (0x01015AF8): replies 0xFF len 2 |
| 0x202F | Radar service alignment (state machine) | 0x90000000 | sta 0x01015B28 / sto 0x01015BC4 / req 0x01015C5C | start 0x01015B28 / stop 0x01015BC4 / results 0x01015C5C - see state machine in FF4_UDS_DID_ASBUILT_DTC_COMPLETE.md. NOTE: earlier docs attributed this to RID 0x0304; the table maps it to 0x202F |
| 0xFF00 | EraseMemory (stub) | 0x48000000 | sta 0x01015CD8 | start 0x01015CD8: NRC 0x31 if req byte==0xFF else reply 0xFF |
| 0xFF01 | CheckProgrammingDependencies (stub) | 0xE8000000 | sta 0x01015D08 | start 0x01015D08: reply 0xFF (len 3) |

#### 2.4.1 RID 0x202F radar service-alignment state machine [H structure, M semantics]
State byte `bRam40001a23` (call it `AL`), request length field `*(short*)(req+4)` must be 0 (else NRC 0x13), flags `DAT_400019da/db`, `DAT_40003679 bit3` = "alignment active/armed" qualifiers, `uRam40001a1e` = alignment-run flag, `uRam400019dc` = start trigger.
| sub-function | handler | behaviour |
|---|---|---|
| start (01) | 0x01015B28 | if AL bit4 set -> NRC 0x24 (sequence error). elif none of (019DA, 019DB, 3679.b3) set -> NRC 0x22 (conditions not correct). elif req len != 0 -> NRC 0x13. else: 1A1E=1, 19DC=1, AL &= 0xE1 (clear bits 1-4), 3679 &= 0x1F, 3678 = (3678&7)|0x80; reply byte 0x22 ("running"), len 1 |
| stop (02) | 0x01015BC4 | if AL bits[4:2]==0 or AL bits[3:2]!=0 -> NRC 0x24. elif len!=0 -> 0x13. else: 1A1E=0, 3678 &= 0x1F, if FUN_01024704(0) then FUN_01024A2C(0) (abort radar alignment task), AL = (AL&0xC3)|0x08 (bit3 = "stopped"), 19DA=19DB=0; reply 0x21, len 1 |
| results (03) | 0x01015C5C | AL bit4 -> NRC 0x21 (busy-ish); AL bits[3:2]==0 -> NRC 0x24; if no qualifiers -> NRC 0x22; AL bit3 -> reply 0x21 (stopped/failed); AL bit2 -> reply 0x20 (completed OK); else reply nothing (still running) |
Alignment itself runs in the radar task (not in these handlers); `B1433-54` (missing calibration), `B142E-78`/`B1432-78` (horizontal/vertical alignment incorrect) come from `ctx[0x2C]/[0x2D]/[0x2E]`. Status codes 0x20/0x21/0x22 follow the Ford routine-status convention (complete / failed-stopped / in-progress). The trailing `_DAT_40003036>>13` block in each handler is the shared response-send/stat epilogue, not alignment logic.
RID 0x0202 (ODST): start 0x01015944 reply 0x22, stop 0x0101599C reply 0x21, results 0x010159FC reply 0x20 + 3-byte codes of every DTC with flag `@0x400019F6[i]` (needs timer 0x40001A20 >= 2000).

## 3. Known unknowns
* Most As-Built fields carry only positional names (firmware validates ranges, consumer is via the RAM mirror struct @0xFEBD08C4 - not traced field by field). `FUN_000948b2` reads block 1 and was decompiled.
* IPMA per-DTC debounce/aging params, 0x28 (CommunicationControl) / 0x85 service identification of a few rows, CCM state-mask bit meaning.
* IPMA RID 0x201B/0x204F purposes are inferred. Camera cal RID 0x2062 requires block9[8]==1 for stop.
* No security algorithm work (by instruction). No bypass, keygen or flashing performed.
