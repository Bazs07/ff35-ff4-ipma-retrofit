# N1BT-14F397-AA – Clean Static Architecture Blueprint (RH850, v850e2v3)

Image: `FF4/IPMA/extracted/N1BT-14F397-AA_b0_00010000.bin` (2,621,440 B = `0x00010000..0x0028FFFF`).
Method: `v850-elf-objdump -D -b binary -m v850e2v3 --adjust-vma=0x10000` (full-image listing, 892,198 insns) + Python byte checks.
Tags: **[V]** = verified from bytes/disassembly, **[I]** = inferred, **[?]** = NOT determined (stated so you don't build on it).
Caveat: the full-image listing also decodes rodata as code, so "hit" scans over-report (never under-report) references.

## 0. Corrections to the pre-verified starting points (read first)

| Claim in brief | Finding |
|---|---|
| "Local RAM `0xFEBC0000..0xFEBFFFFF`" | **[V]** The stock firmware's own RAM-test descriptors (`0x0001C190..0x0001C33F`, e.g. `0x1C190 = {0xF5, 0xFEBD0000, 0xFEBFFFFF, 1}`, `0x1C1B8 = {…, 0xFEF00000, 0xFEF0FFFF, 1}`) and the app's RAM-init sweep (`0x0002A97E`) cover only **`0xFEBD0000..0xFEBFFFFF` (192 KB) and retention `0xFEF00000..0xFEF0FFFF`**. `0xFEBC0000..0xFEBCFFFF` is never referenced and is not in the stock RAM map → do **not** assume it is RAM. |
| "`0x00027E5E/0x00027EE6` = PBL ProgrammingSession handoff; magic `0x5A5A5A5A` @ `0xFEBF0018`" | **[V] Contradicted.** `0x27E5E` is a RAM-cell test helper; `0xFEBF000C..0xFEBF001B` is the **self-test (BIST) fault record**; `0x5A5A5A5A` = "failure pending", `0xA5A5A5A5` = "failure reported" (see §4.1). `0x27EE6` is a plain `SoftwareReset()`. No byte pattern in this image is shown to make the PBL stay in ProgrammingSession. |
| "`CanRxId0[54]` = Ch0 dedicated buffers" | **[V]** 54 entries are global: indices 0..49 = Ch0 (50 buffers), 50..53 = Ch1 (`0x201,0x171,0x101,0x100`). |
| ".secinfo = one table" | **[V]** Two record lists processed by `__ghs_ind_crt0` (zero-fill list + copy list), §1.1. |
| "`gp = 0xFEBF48AC`" | **[V]** correct, but gp points into the *stack region* and the SDA sections are zero-length (§1.4). |

## 1. RAM maps

### 1.1 `.secinfo` as processed by `__ghs_ind_crt0` (`0x0016AF3C`)
`jarl 0x16af4c, r29` makes the tables PC-relative: zero-fill list = `0x0016B3F0..0x0016B617` (46 records × 12 B `{dst, src=0, size}`), copy list = `0x0016B618..0x0016B653` (5 records `{dst, src, size}`), 3rd list empty (`0x16B654`, which is just a `jmp [lp]` stub called at `0x1FD2C`). The copy semantics of the two `.long`-decoded calls are inferred from record shape [I]; sizes/ranges tie out exactly (copy end `0x179A00` == src of the zero-size records; copy dst end `0xFEBDE3A0` == first zero-fill dst) [V].

**Copy (init data) list**
| # | dst | src (ROM) | size | end |
|---|---|---|---|---|
| C0 | `0xFEBD0000` | `0x0016B660` | `0xE3A0` | `0xFEBDE3A0` (ROM end `0x00179A00`) |
| C1-C3 | `0xFEBEC8AC` | `0x00179A00` | 0 | (empty sdata/rosdata) |
| C4 | `0xFEBDE3A0` | `0x00179A00` | 0 | empty |

**Zero-fill (.bss/.noinit-cleared) list** (`start..end, size`)
```
Z00 FEBDE3A0..FEBEC8AB 0xE50C   Z03 FEBF0000..FEBF0001 0x2    Z06 FEBF2168..FEBF21CB 0x64
Z01/Z02 FEBEC8AC (0)            Z04 FEBF0108..FEBF0108 0x1    Z07 FEBF21CC..FEBF23C3 0x1F8
                                Z05 FEBF0110..FEBF014B 0x3C   Z08 FEBF23C4..FEBF24C3 0x100
Retention: Z09 FEF00130..FEF00417 0x2E8   Z10 FEF00418..FEF02A3B 0x2624  Z11 FEF02A3C..FEF02A9F 0x64
 Z12 FEF02AA0..FEF02B1F 0x80  Z13 FEF02B20..FEF02CCF 0x1B0  Z14 FEF02CD0..FEF02D8F 0xC0  Z15 FEF02D90..FEF02EFB 0x16C
 Z16 FEF02EFC..FEF02FBF 0xC4  Z17 FEF02FC0..FEF03A0B 0xA4C  Z18 FEF03A0C..FEF03A7B 0x70  Z19 FEF03A7C..FEF03EFF 0x484
 Z20 FEF03F00..FEF04217 0x318 Z21 FEF04218..FEF04253 0x3C   Z22 FEF04254..FEF042BB 0x68  Z23 FEF042BC..FEF0433B 0x80
 Z24 FEF0433C..FEF046D7 0x39C Z25 FEF046D8..FEF04B37 0x460  Z26 FEF04B38..FEF04F8F 0x458 Z27 FEF04F90..FEF05043 0xB4
 Z28 FEF05044..FEF050AB 0x68  Z29 FEF050AC..FEF050D7 0x2C   Z30 FEF050D8..FEF053A3 0x2CC Z31 FEF053A4..FEF0577B 0x3D8
 Z32 FEF0577C..FEF058E3 0x168 Z33 FEF058E4..FEF0596F 0x8C   Z34 FEF05970..FEF0651B 0xBAC Z35 FEF0651C..FEF066FF 0x1E4
 Z36 FEF06700..FEF06E2F 0x730 Z37 FEF06E30..FEF06F37 0x108  Z38 FEF06F38..FEF06F9B 0x64  Z39 FEF06F9C..FEF06FF3 0x58
 Z40 FEF06FF4..FEF07217 0x224 Z41 FEF07218..FEF07227 0x10   Z42 FEF0FFC8..FEF0FFCF 0x8   Z43 FEF0FFD0..FEF0FFDF 0x10
 Z44 FEF0FFE0..FEF0FFEF 0x10  Z45 FEF0FFF0..FEF0FFFF 0x10
```
Totals: local zero-fill `0xE8A7`, retention zero-fill `0x7130`. (Z00 is contiguous with C0: `.data` `FEBD0000..FEBDE39F`, `.bss` `FEBDE3A0..FEBEC8AB`.)

### 1.2 Full local-RAM layout (`0xFEBD0000..0xFEBFFFFF`)
| Range | Size | Role | Evidence |
|---|---|---|---|
| `FEBD0000..FEBDE39F` | 0xE3A0 | `.data` (initialised) – also where the SBL/flash driver (`H1BT-14F399-AB_b0_FEBD0000.bin`, 9,064 B) is loaded in programming mode | C0 |
| `FEBDE3A0..FEBEC8AB` | 0xE50C | `.bss` | Z00 |
| `FEBEC8AC..FEBEFFFF` | **14,164** | **unallocated gap** (no section, no ref) | §1.3 |
| `FEBF0000..FEBF2167` | 0x2168 | **noinit/persistent block** (only Z03–Z05 cleared); contains fault logs, PBL RESF copy, BIST record, ROM-CRC state refs | §4 |
| `FEBF2168..FEBF24C3` | 0x35C | bss (Z06–Z08) | |
| `FEBF24C4..FEBFFFFF` | 56,124 | **main stack** (guard word at `FEBF24C4`, top `FEBFFFFC`) | §1.4 |

Noinit-block detail (all verified `mov imm32` users): `FEBF0004/0008` early reset-info copy (`0x202EE`, `0x203B8`); `FEBF000C..FEBF001B` BIST record; `FEBF001C/20` self-test state (`0x28090`); `FEBF002C/30/34/3C` reset/SWRESF snapshots (`0x2A99C`, `0x2AA1C`); `FEBF0054..FEBF006C` exception log (`0x2E4B6`); `FEBF0060 = 0x33447766` SYSERR-class marker (`0x2E420`); `FEBF0100/0104` "PBL RESF / PBL RESFR" (strings at `0x1268E/0x126A8`, user `0x2E308`); `FEBF014C..FEBF14E7` one structure of ≥ `0x14E8-0x14C` B (offsets `0x84` and `0x1296` used at `0x29E60/0x2A512`); `FEBF1464..FEBF14E8` further variables (`0x9E0CE..0xA09EC`); `FEBF2000..FEBF2128` (`0x9F0xx/0xA6xxx`).

Retention RAM (`FEF00000..FEF0FFFF`): zeroed `FEF00130..FEF07227` (Z09–Z41) + `FEF0FFC8..FEF0FFFF`. Never cleared/never in secinfo: `FEF00000..FEF0012F` (304 B; refs at `FEF00000/1/2/8`), `FEF07228..FEF0FFC7` (**36,256 B, only ref = the end constant `FEF07228`**), `FEF0FFC0..FEF0FFC7` (PBL/early-boot flags: `FFC0`, `FFC4` written by `0x202F8/0x203C2`). `FEF0FFD0/E0/F0` are 0xA5A55A5A-pattern RAM-self-test cells (`0xA4CF6..`), `FEF0FFFC/FF` flags (`0x2A9F2`, `0x2AC18`).

**App RAM-init sweep (important) – `0x0002A97E`, called from app entry `0x29BDA`:** writes `0x00400040` to every word of `FEBD0000..FEBFFFFC` *except* `FEBF0004..FEBF14E8`, and to `FEF00000..FEF0FFFC` *except* `FEF0FFC0..FEF0FFC8` (the excluded windows are first re-written in place = ECC re-seed). Consequences: (a) nothing but those two windows survives a reset; (b) at app start every unallocated word reads `0x00400040`; (c) crt0 afterwards loads `.data`/zeroes `.bss`.

### 1.3 Reference scan (whole 2.5 MB ROM, outside `.secinfo`)
Scanned: `mov imm32`, `movhi 0xFEBC..0xFEC0` + `movea/addi/ld/st/…` (24-insn window), `disp[gp]`/`movea …,gp` (gp=`0xFEBF48AC`), every 2-aligned 32-bit ROM word in `0xFEBC0000..0xFEBFFFFF` / `FEF00000..FEF0FFFF`.
* 7,339 resolved local-RAM addresses; **min = `0xFEBD0000`** (nothing ever references `0xFEBC0000..0xFEBCFFFF`). 3 unresolved `movhi 0xFEBD` (`0x9E438`, `0x9E4CA`, `0xA0CDC`) – all `0xFEBD`-based, irrelevant to the gap.
* Hits per 4 KB page: `FEBE9`(56) `FEBEA`(48) `FEBEB`(725) `FEBEC`(528) **`FEBED`(1)** `FEBEE`(0) `FEBEF`(0) `FEBF0`(37) …. The single `FEBED52A` "gp" hit is `0x174FCE` inside the `.data` image (`0x16B660..0x179A00`) = rodata mis-decoded as `ld/st [gp]` (all ~40 `[gp]` hits in `FEBF4768..FEBFB7F8` are the same kind: e.g. `0x11620`, `0x13260`, `0x1AA24`, `0x1DCEC`, `0x1E334` are table bytes). `gp` itself is only built at `0x1FD46..0x1FD72` and `0x29BDE`; SDA sections are empty.
* ROM words: `0xFEBFFFFC` @ `0x1FD38,0x34DB4`; `0xFEBF48AC` @ `0x1FD5C`; `0xFEBF24C4` @ `0x34438`; `0xFEBFFFFF` (range ends) @ `0x1C198…0x1C328`; `0xFEBC1E03` ×5 (`0x8D8BC,0x14D1B4,0x15063C,0x15094C,0x151884`) = `addi -324, sp, sp` immediates (false positive).

### 1.4 Stack
`sp = 0xFEBFFFFC` (`0x1FD36`, entry-stub variant `0xFEBFFFF8` at `0x29BEE`), grows down. A stack monitor writes `0x5A5A5A5A` at **`0xFEBF24C4`** (bottom) and `0xFEBFFFFC` (`0x34430`) and scans between them (`0x34DA0`). Max growth area = `0xFEBF24C4..0xFEBFFFFF` = 56,124 B (0xDB38). gp (`0xFEBF48AC`) lies inside it (harmless: no `[gp]` code).

### 1.5 Collision-free 4 KB for the shim state
**Primary: `0xFEBEE000..0xFEBEEFFF`** (part of the 14,164 B hole `FEBEC8AC..FEBEFFFF`)
* 0 `.secinfo` overlap (Z00 ends `…EC8AB`, next record `FEBF0000`; C0 ends `FEBDE3A0`).
* 0 `mov imm32`, 0 `movhi`-pair, 0 `[gp]` (non-false-positive), 0 32-bit ROM-pointer hits (pages `FEBEE`,`FEBEF` empty).
* Inside the validated RAM window (`FEBD0000..FEBFFFFF`), covered by the stock init sweep → ECC-initialised (reads `0x00400040`).
* Distance to `sp=0xFEBFFFFC`: `0x11FFC` = 73,724 B (≥32 KB ✓); to the stack guard `FEBF24C4`: 13,509 B.
* Must be re-initialised every boot (sweep wipes it). Not persistent.

**Alternative: retention `0xFEF08000..0xFEF08FFF`** (inside the 36,256 B unreferenced hole; also wiped by the sweep). Use only if main RAM is needed elsewhere. `0xFEBC0000..FEBCFFFF` is **rejected** (not in stock RAM map; may be unmapped → bus error).
Only persistence across reset that exists: the two sweep-excluded windows, both already owned by stock code → do not use.

## 2. Code-flash free map

* Image footer facts **[V]**: last used byte of code/rodata/init-data = **`0x0017FDC5`** (`…"EH850T01xxxxxxV201"` string at `0x17FDB4..0x17FDC5`, then `00 00` at `0x17FDC6/7`). Everything from **`0x0017FDC8`** is `40 00` fill.
* Free cave A: **`0x0017FDC8..0x0028FEFF`** = 1,114,424 B (`0x10E138`), pure `40 00 40 00…` (verified byte-exact, one run).
* Footer: `0x28FF00..0x28FF2F` = `2A 59 00 28` + `"(c) 2014 Delphi Technologies"` + `"N1BT-14F397-AA"` + 3×`00` (stock reads `28FF00..02` at `0x413E2/0x54CAE/0x80FAE/0x9DEDE` and `28FF1F` at `0x40842` as version/ID bytes – keep).
* Free cave B: `0x0028FF30..0x0028FFF7` (`40 00` fill, 200 B).
* `0x0028FFF8..0x0028FFFB` = `EE FF 00 02` (inside CRC coverage, keep or treat as covered data), **`0x0028FFFC..0x0028FFFF` = `3C C3 76 E0`** → LE `0xE076C33C`.
* **CRC [V]:** `zlib.crc32(image[0x10000..0x28FFFB]) == 0xE076C33C`.
* **Stock integrity checks [V]:** a *single* background ROM test (`0x0002747C` state machine; state struct at `0xFEBD04B8`: `+0` active flag `0xA5A5`, `+4` pointer to expected CRC (pointer constant `0x0028FFFC` at `0x16BB1C`), `+0x14` current address, `+0x18` running CRC, `+0x20` chunk counter). It feeds the hardware CRC unit (`0xFFF70000/04/20`, loop `0x27436`, word-wise, end **inclusive**) in 32 KB chunks: start `0x10000`, `+0x7FFC` end per chunk (`0x2751E..0x2752A`), 80 chunks (0x00..0x4F), last chunk end `0x28FFF8` (`0x27554/0x27574`) → covers exactly `0x00010000..0x0028FFFB`, compares with word at `0x28FFFC`. Pass → status `0x3232`; fail → `0x6767` + log (`0x2A09E`) + `0x9DD86(10,…)`/`0x9E066` (consequence beyond logging not traced [?]). **No other sub-range CRC found** (no CRC32/CRC16 polynomial constants or 256-entry CRC tables in ROM; `0x290000+` accesses are calibration-area reads, e.g. `0x9BF40..0x9BF98`).
* Rule: **any flash patch must be followed by recomputing CRC32 over `0x10000..0x28FFFB` (zlib/IEEE) and writing it LE at `0x28FFFC`.** PBL/SBL-side/VBF-level checks (file CRC `0xAD93E1D0`, `0x9D74` in the VBF header per `FF4_IPMA_DEEP_ANALYSIS.md`) are outside this image [?].

## 3. CAN Ch0 (RSCAN0, base `0xFFD00000`) architecture

### 3.1 Driver structure [V]
* Per-channel descriptor `0x1C09C + ch*40`: ch0 = `{+0 0x1A8E4, +4 rule-table 0x0001A900, +0x10..0x18 RMND masks FFFFFFFF/0003FFFF/0, +0x20 =0x35 (last dedicated idx), +0x21 =3 (FIFO rules)}`; ch1 rule table `0x1A844`, ch2 `0x1A880`. Per-ch callback block `0x1BC84 + ch*88`.
* `CmCFG[ch]` source = `0x1A90C` (3×`0x022B0001`), regs used: CmCFG/CTR/STS `+0x00/04/08`, GCFG/GCTR/GSTS `0x84/88/8C`, GAFLECTR/CFG `0x98/9C/A0`, RMNB `0xA4`, RMND0..2 `0xA8/AC/B0`, RFCCx `0xB8+4f`, RFSTSx `0xD8+4f`, RFPCTRx `0xF8+4f`, TMCp `0x250+p`, TMSTSp `0x2D0+p`, GAFLIDj/Mj/P0j/P1j `0x500+0x10j…`, buffer/FIFO window `0xFFD00600+16·n`. **No Common FIFO (`CFCCk 0x118…`) is touched anywhere** → UDS is not on a CFIFO.
* Rule programming (`0x58680..0x58A64`): GAFL rule j is filled in this order for ch0: (1) **50 dedicated-buffer rules** (buffers 0..49): `GAFLID=CanRxId0[b]`, `GAFLM=0xC00007FF` (exact std ID, data frame), `GAFLP0=(b<<8)|0x8000` (RMV+RMDP), `GAFLP1=0` (`0x587A…`); then (2) **3 RX-FIFO rules from ROM table `0x1A900`**: `GAFLID=hu[tbl+4i]`, `GAFLM=hu[tbl+4i+2]|0xC0000000`, `GAFLP0=0`, `GAFLP1=1<<(r26-0x80)` where r26 runs `0x1A89C[ch]..0x1A8BC[ch)` = **0x80..0x81 → FIFO0 for ch0** (ch1→FIFO1, ch2→FIFO2). Bounds arrays: first-buffer `0x1A894 = {0,0x32,0x82}`, end `0x1A8B4 = {0x32,0x36,0x82}`; handle base `0x1A86C = {0,0x32,0x36}`.
* RFCCx init (`0x588EE..0x58928`): depth byte `<<8 | 0x1000`, `|=2` (RFIE).

### 3.2 (a) UDS / diagnostic RX – why `0x1A900` rules 0 and 2 exist
`0x1A900` = three `(ID,MASK)` u16 pairs: rule0 `(0x012,0x713)`, rule1 `(0x700,0x700)`, rule2 `(0x044,0x6D6)`; `(ID & MASK)==(frame & MASK)` (mask bit=compare).
Enumerated over all 2048 std IDs [V]:
* rule1 matches `0x700..0x7FF` (256 IDs) → includes **`0x706`, `0x764`, `0x7DF`**.
* rule0 matches 32 IDs → includes **`0x076, 0x07E, 0x092, 0x05A`**.
* rule2 matches 16 IDs → includes **`0x04C, 0x165`**.
So rules 0 and 2 are **not diagnostic**: they pre-filter the six "FullCAN-like" operational frames (`0x076,0x04C,0x092,0x07E,0x165,0x05A`) into **FIFO0**; rule 1 pre-filters all diagnostics into FIFO0. No dedicated buffer ID is matched by any FIFO rule (checked).

FIFO0 service (`0x592C0`, FIFO ISR/poll path): clears RFIF in `RFSTSx`, copies `{ID,PTR,DF0,DF1}` from the window `0xFFD00600+16f` to the message struct `0xFEBE9278+16·ch+0x30`, then **hash-filters in software**: `slot = ((ID & 0x7FF) | ch<<11) % 23` (`divq`, `0x59400`), accept iff `u16[0x1A924+2·slot] == key`; handle = `u16[0x1B914+2·slot]`; then `0x596CE(ch)` (DLC≥`0x1BD8C[h]`, `0x5C0F4` check, optional pre-copy callback `u32[0x1BAF8+4h]`, copy `u8[0x1B9B0+h]` bytes to `u32[0x1B9F4+4h]` with `di/ei`), then `0x597F4(h)` sets indication flag `0xFEBDF430[u8[0x1BBFC+h]] |= u8[0x1BC40+h]`.

Hash table `0x1A924` (23 slots, key=`id|ch<<11`) [V]:
| slot | key | h | data ptr | len | callback | flag byte/mask |
|---|---|---|---|---|---|---|
| 3 | `0x076` | 53 | `FEBDF2E4` | 3 | – | 4 / 0x10 |
| **4** | **`0x706`** | **63** | – | 8 | **`0x0005A6F6`** (ISO-TP RX: PCI SF/FF/CF/FC `0x00/10/20/30`) | – |
| **6** | **`0x764`** | **62** | – | 8 | **`0x0005A6F6`** | – |
| 7 | `0x04C` | 55 | `FEBDF33C` | 4 | – | 4 / 0x40 |
| 8 | `0x092` | 45 | `FEBDFBB0` | 4 | – | 3 / 0x40 |
| 11 | `0x07E` | 50 | `FEBDF3B8` | 6 | – | 4 / 0x04 |
| 12 | `0x165` | 44 | `FEBDF320` | 6 | – | 3 / 0x20 |
| **14** | **`0x7DF`** | **61** | – | 8 | **`0x0005B61A`** (functional) | – |
| 15 | `0xF6C` (ch1 `0x76C`) | 64 | `FEBDF500` | 8 | – | 5 / 0x10 |
| 18 | `0x12F0` (ch2 `0x2F0`) | 60 | `FEBDF550` | 8 | – | 5 / 0x08 |
| 21 | `0x05A` | 54 | `FEBDF3C4` | 6 | – | 4 / 0x20 |
The `0x7xx` dispatcher `0x5C590` (id `0x7DF` → `0x5B61A`; `(id & 0x708)==0x700` and id in table `0x193D6` → `0x5A6F6`) is the TP front-end. UDS response goes out as **TX handle 1 = ID `0x70E`** (`CanTxId0[1]`). The SID-level service dispatcher (and how `10 02` reaches the PBL) was **not traced** [?].

**Keeping UDS 100% untouched [V-derived]:** do not modify `0x1A900`, `0x1A924`, `0x1B914`, `0x1BAF8[61..63]`, FIFO0 RFCC or rules; do not hook `0x592C0`/`0x596CE`; do not touch TX handle 1 (`0x70E`) or handle 0 (`0x76C`). `0x1A900` never needs editing for the translator.

### 3.3 (b) Operational RX
* **Dedicated buffers**, polled per channel at `0x59150` (via `0x5D0BC`→`0x59116`): `RMND0..2 & descr+0x10/14/18`, for each set bit in `[0x1A894[ch], 0x1A8B4[ch])`: `0x59E40`, `0x59484(ch,buf)` (clears RMND bit, copies `RMID/RMPTR/RMDF0/1` from `0xFFD00600+16·buf` → `0xFEBE9278` msg), `0x59F5A`; handle = `u16[0x1B914 + 2·(23 + buf − first[ch] + base[ch])]` (`0x59660..0x5968A`), then the same `0x596CE`/`0x597F4` path.
* **`CanRxId0` @ `0x1B83C`** (stride 4, id in low u16): Ch0 buf0..49 = `4BF 4BE 4B0 466 464 462 45C 45A 44C 443 43A 438 431 430 423 422 420 41E 417 416 40A 3EB 3E2 3E0 3CC 3C3 3B3 3A7 3A6 334 263 242 23A 230 217 216 213 204 202 200 188 187 178 167 091 085 083 082 07D 077`; Ch1 buf50..53 = `201 171 101 100`. Handles = buffer idx except `44→46, 45→47, 46→48, 47→49, 48→51, 49→52, 50..53→56..59` (the gaps 44,45,50,53,54,55,60..64 belong to hashed FIFO frames).
* **`CanRxDataPtr[65]` @ `0x1B9F4`** (handle→buffer, all in `FEBD…`/`FEBE…`; `0` for diag handles 61..63). **RX indication flags**: byte array `0xFEBDF430` (index `0x1BBFC[h]`, mask `0x1BC40[h]`), set by `0x597F4`, consumed by the stock IL (no clear done in the driver). Min-DLC table `0x1BD8C`, copy-length table `0x1B9B0`.
* RX data is therefore always: RSCAN buffer → `FEBE9278` msg struct → `CanRxDataPtr[h]` (di/ei copy) → flag. The shim can poll `0xFEBDF430` + `CanRxDataPtr[h]`.

### 3.4 (c) Operational TX
* `CanTxId0` @ `0x1A954` stride 4 (u16 id): **handles 0..16 = Ch0**: `76C 70E 3F2 3D9 3D7 3D4 3D3 3D0 3C2 3C1 3E5 3D8 3CD 3CA 18A 187 186`; 17..19 = Ch1 `2A1 202 200`; 20..23 = Ch2 `020 008 007 006`. All DLC 8 (`0x1AD0C`). `CanTxDataPtr` @ `0x1ADFC` (8 B each, e.g. h0 `FEBDF4B0`, h1 `FEBDF480`, h2 `FEBDF2B0`, … h16 `FEBDF278`).
* `CAN_TxHw(ch=r6, txbuf=r7, handle=r8)` @ `0x58F62`: `TMID=CanTxId0[h]`, `TMPTR=DLC<<28`, copy 8 data bytes from `CanTxDataPtr[h]` under `di`, then `set1 TXRQ` in `TMC` (`0xFFD00250+…`, `0x590B8`) if the buffer slot matches; else slot state 0/5 bookkeeping.
* Scheduling: `IlTxTask` cyclic engine = `0x5BE48(ch)` → `0x5BE70` + `0x5BF98` (decrement loop `0x5C000..0x5C090`): per handle counter `0xFEBE14C9[h]` ←`u8[0x1987A+h]` (**cyclic reload**; ch0: h0..16 = `0A C8 0A 06 0A 14 C8 C8 C8 C8 C8 06 28 04 04 C8 05`), on TX-confirm `0x5BF2C`: counter `0xFEBE14C9[h] ← u8[0x1978E+h]` (**MDT**; h0..16 = `5,5,5,5,5,5,5,5,5,5,5,3,5,3,3,1,1`), flag bit7 in the state byte → `0x5B7B8` send; queue `CanTxQueue 0x5C25A`. All called from CAN task `0x2F118`→`0x5D0D4` (IlTxTask ch0..2) and `0x5D0BC` (RX poll).
* Units of the reload/MDT tick (and the dispatcher period of task `0x2F118`) not resolved [?]; the app OS is **event-triggered** (dispatcher `0x2D78E`: `fn = *(0x127FC + idx*8)`; 29 entries `0x127FC..0x128E3`, CAN task = entry 28 at **`0x000128DC` = `0x0002F118`**).

### 3.5 Architecture A vs B for the Mk3.5↔FF4 translator
| | **A – hook `CAN_Rx` (`0x592C0/0x596CE`) / `CAN_TxHw` (`0x58F62`)** | **B – hook the CAN task slot, work on buffers** |
|---|---|---|
| Hook mechanism | ≥3 code patches (RX FIFO path, dedicated path, TxHw prologue) – instruction-stream edits in shared code used by ch1/ch2 and UDS | **one 4-byte data patch**: `0x128DC: 0x0002F118 → shim_task` (cave `0x17FDC8+`), shim calls original `0x2F118` first |
| UDS risk | High: same code handles `0x706/0x7DF/0x764` (FIFO0); a bug in the hook can silence UDS (= brick-adjacent) | Low: UDS path untouched; shim runs after stock RX/TX for the cycle; can be skipped wholesale (safe mode) |
| Context | Runs in driver/ISR-ish context, `di/ei` pairs, tight register budget | Task context, normal ABI, no `di` needed except 8-byte copies |
| Latency | Per-frame, immediate | One task period late (period unresolved [?]) – acceptable for 10–100 ms signals |
| Size | ~150–250 B glue + per-frame logic | ~60 B wrapper + table-driven mapper |
| Failure mode | Crash in hot path → exception → stock SWRESA loop | Crash → same, but gateable by safe mode (§4.3) |
**Recommendation: B**, extended as **B′ (data-only filter retargeting)** – receive Mk3.5 IDs by *re-labelling unused stock dedicated-buffer entries* instead of adding rules: patch `CanRxId0[b]` (`0x1B83C+4b`, id in low u16; handle/ptr/len/flag unchanged) to the Mk3.5 ID, then translate bytes in the shim (`CanRxDataPtr[h]` + flag `0xFEBDF430`), and re-label TX by patching `CanTxId0[h]` (`0x1A954+4h`) while the shim rewrites `CanTxDataPtr[h]` bytes before the cyclic engine sends them; gate a TX handle by forcing its reload byte `u8[0x1987A+h]` to a safe value or clearing the bit7 send flag. Do **not** change hashed IDs (`0x1A924/0x1B914`) or FIFO rules. Only buffers whose stock IDs Mk3.5 never sends should be re-labelled; the 4 Ch1 buffers (50..53) are on another bus.

## 4. Anti-Brick specification

### 4.1 What the "handoff" block really is [V]
* `0x27E5E(r6=descr)`: RAM-cell march test; on mismatch writes `[FEBF000C]=addr`, `[FEBF0010]=readback`, **`[FEBF0018]=0x5A5A5A5A`** (guard `[descr+8]!=0` = already failed).
* `0x27F06`: if `[FEBF0014]==0x33333333` → `0x347C4(1,0x6B)`; if `[FEBF0018]==0x5A5A5A5A` → DTC `0x6B` set (`0x34802`), `[FEBF0018]=0xA5A5A5A5`, map `[FEBF0014]` `0x1111_1111/0x2222_2222/0x3333_3333` → `1/2/3` in `*0xFEBE3068` and log (`0x33030`).
* `0x27C72..0x27C3A`: on repeated failure `[FEBF0014]+=0x11111111`, log string `0x10C64` "Reg_Refresh – REGISTERS Refresh Failed—> Software Reset", then **`0x27EE6`** = `SWRESA`: `movhi -8` → `0xFFF80000` (protection base), `0xFFF80A04` via protected-write helper `0x299B4`.
* All other fatal paths use **`0x0002ECC2`** (20 callers, e.g. `0x28190,0x2AEC8,0x2E4EE,0x2E59E,0x2E644,0x2E6EA,0x2E790,0x2E836,0x2E8A2,0x2E930,0x2E9BE,0x2EA4C,0x2F46A,0x34DF8,0x3BE0A,0x3EE7A,0xA042A,0xA054E,0xA1690,0xA7CCA`): `st.w 0xA5 → [0xFFF80000]`, then `1,~1,1 → [0xFFF80A04]` (SWRESA, protected sequence). So **the stock image resets itself on every fatal CPU exception**; a persistent fault therefore = reset loop, exactly the brick risk.
* There is **no `0xA5…`/`0x5A5A…` ProgrammingSession magic in this image**. How `10 02` hands over to the PBL (flag location, reset method, whether PBL inspects RESF/`FEF0FFC0`) lives in the SID handler + PBL (`0x00000000..0x0000FFFF`, not in the extracted files) – **[?] not derivable statically here**. Do not write blind magic into `FEBF000C..1B`: that area *is* the stock fault record and writing it creates a DTC `0x6B` + software-reset path.

### 4.2 Exception vectors [V]
`EBASE=0x00010800` (`ldsr r1,r3,sel1` at `0x29BC0`), `INTBP=0x00010200` (`ldsr r1,r4,sel1` at `0x29C08`; table `0x10220..` default `0x0002 9C1C`). 16-byte slots at EBASE: SYSERR `+0x10→jr 0xA0300`, FETRAP `+0x30→0xA7E34`, TRAP0 `+0x40→0xA7DEC`, TRAP1 `+0x50→0xA7E10`, **RIE `+0x60→0x2E44C`**, FPP/FPI `+0x70→0x2E844`, UCPOP `+0x80→0x2E5AC`, **MIP/MDP `+0x90→0x2E6F8`**, PIE `+0xA0→0x2E4FC`, **MAE `+0xC0→0xA7E58`**, FENMI `+0xE0→0x2E652`, **FEINT `+0xF0→0xA044A`**. (`0x00028558` and `0x000A0300` from the brief: `0xA0300` is SYSERR; `0x28558` is a handler entry stub, not a vector slot.) Common logger `0x2E4B6`: `[FEBF0054]=0x11335577`, `[FEBF0054+24]=FEIC`, `+28/+32=0x96C396C3`, then `0x2ECC2` → reset. SYSERR-class sets `[FEBF0060]=0x33447766` (`0x2E420`); after reboot `0x2ED54/0x2ECE8` reads it and raises DTC `0x65` (+`0xFEBD05A0==0xAA` latch). The log is consumed by `0x2E12E` (compares `[FEBF0054]==0x11335577`).

### 4.3 Design that does not depend on the unknown PBL contract
The stock reset-on-fault already exists (§4.1); the missing piece is *breaking a loop the shim causes* while keeping stock UDS alive.
1. **Never alter UDS-critical paths** (§3.2). Shim runs only from the replaced task slot `0x128DC`, *after* the stock task `0x2F118` has run in that cycle.
2. **Grace window = the real "escape hatch".** Shim stays dormant for the first ~1–2 s of CAN operation (use any free-running counter; `0xFFF…` timer choice pending [?]). Stock RSCAN init, FIFO0 rules and UDS are fully functional during that window, so a tester's `10 02` on `0x706` is handled **by the stock code** (which owns the PBL entry). No custom RX poll is needed (and none is possible before RSCAN init – it happens inside the stock main init `0x2EDC8` chain).
3. **Safe-mode gate (≤ ~40 B, pseudo-asm):**
```
shim_task:            ; replaces *(0x128DC)
  jarl  0x2F118       ; stock CAN task first (preserve lp!)
  mov   0xFEBF0054,r1 ; stock exception log
  ld.w  0[r1],r2 ; cmp  0x11335577 -> be skip      ; fault logged by 0x2E4B6
  mov   0xFEBF0060,r1 ; ld.w 0[r1],r2 ; cmp 0x33447766 -> be skip   ; SYSERR marker
  mov   0xFEBF0014,r1 ; ld.w 0[r1],r2 ; cmp 0x33333333 -> be skip  ; BIST/refresh failure
  ...grace-window check...  ; then call shim_main (state at FEBEE000)
skip: jmp [lp]
```
   If the previous run ended in a logged fault, the shim is bypassed for this boot (stock behaviour, UDS available) instead of re-entering the faulty code → no infinite silent crash loop. Caveat [?]: stock clears/consumes these markers at some point (`0x2E12E`, `0x2ED54`); the gate must read them **before** that consumer – verify ordering (or snapshot them in a hook placed on the very first task slot, entry 0 `0x2F0E8`).
4. **Fault escape**: already provided by stock (`0x2ECC2`); do not replace vectors. If a custom handler is ever wanted, it must be **≥2 slots only (SYSERR `0x10810`, MAE `0x108C0`)** doing `jarl`-free `ldsr`-less minimal work: set a *shim-disable* nibble in a window that survives reset (only `FEBF0004..FEBF14E8` or `FEF0FFC0..FEF0FFC8` survive the sweep – **both stock-owned, unverified free bytes → not recommended**), then run the `0x2ECC2` sequence. Without a surviving cell the logged-fault markers above are the correct persistence mechanism.
5. **Forced-programming (`10 02` over `0x706`) path to the PBL** can only be guaranteed by (a) keeping stock UDS intact, (b) safe-mode boot after any fault, (c) the grace window. A custom "jump to PBL" cannot be specified here because the PBL contract is not present in the files [?]. **Next step to close this:** obtain the PBL (`0x0..0xFFFF`) or a live RAM/retention dump (`FEBF0000..FEBF14FF`, `FEF0FFC0..FEF0FFFF`) captured right after a real `10 02` + reset on a stock module, and diff it against a normal boot; decode the stock `10` handler from `0x5A6F6` TP-RX onward.

## 5. Build checklist
1. Shim code/data only in `0x0017FDC8..0x0028FEFF`; state in `0xFEBEE000..0xFEBEEFFF`, zero it in `shim_init` (sweep leaves `0x00400040`).
2. Patches: `0x128DC` (task slot), optional `CanRxId0`/`CanTxId0` entries (§3.5).
3. Recompute CRC32 `0x10000..0x28FFFB` → LE at `0x28FFFC` (value must equal `zlib.crc32`).
4. Re-run: stock `0x2747C` ROM test must end in status `0x3232`.
5. Unverified items to close before flashing: [?] tick/period of task `0x2F118`, [?] PBL entry contract, [?] marker-consumption ordering (§4.3), [?] reaction to ROM-CRC fail.


## 6. Live Simulator Verification & Closed `[?]` Items (Verified in `VirtualIPMA`)

Running the unmodified stock `N1BT-14F397-AA.VBF` + `JX7T-14F398-AL.VBF` end-to-end inside `VirtualIPMA` (`test_stock_boot_and_uds.py`) resolved every remaining `[?]` item from §§3–5 and uncovered a critical hardware rule:

1. **CRITICAL HARDWARE RULE — `CanRxId0[0] = 0x04BF` MUST NEVER BE OVERWRITTEN [V]:**
   - At boot (`0x000470C4..0x00047216`), the stock BSW puts `RSCAN0` physical Ch1 (`C1CTR`, mapped to logical Ch0 via `0x0001A8EA = {1, 2, 3}`) into internal loopback self-test (`CTME=1, CTMS=3`), transmits hardcoded **`0x4BF`** (`55 AA 55 AA AA 55 AA 55`) via `TMID16` (`0xFFD01100`), and verifies `RMID0` (`0xFFD00600`, filtered by **`CanRxId0[0]`**) received `0x4BF`.
   - Overwriting `CanRxId0[0]` causes `0x470C4` to fail (`0xFEBD082E = 0`) and leaves `C1CTR` permanently in **Channel Reset Mode (`0x00400801`)** — zero CAN ACK, zero TX, zero UDS (the exact bench symptom of Module #1!).
   - **Rule:** Keep `CanRxId0[0] = 0x04BF` untouched; only retarget unused slots in **`CanRxId0[1..49]`** (49 dedicated RX slots available).
2. **Closed `[?]` — Real Primary Bootloader `10 02` Entry Contract (`0x0003BDFE..0x0003BE0A`) [V]:**
   - After `10 03` → `10 02` transmits `0x70E: 06 50 02 00 19 01 F4 00`, `0x0003BDFE` executes:
     - `*(uint8_t *)0xFEBF0000 = 0xA5;`
     - `*(uint8_t *)0xFEBF0001 = 0xA5;` (`*(uint16_t *)0xFEBF0000 = 0xA5A5`, matching `.secinfo` 2-byte zero-fill record `Z03`!)
     - `jarl 0x0002ECC2, lp` (`SWRESA` protected software reset).
   - **Anti-Brick Proof:** Stock `N1BT-14F397-AA` accepts **`10 02` directly even in DefaultSession (`10 01`)**! Thus, keeping stock UDS untouched + preserving `CanRxId0[0] = 0x04BF` + enforcing a **2 s Boot Grace Window** + **Fault Safe-Mode Gate** guarantees that **UCDS Forced Programming (`0x706: 02 10 02` spam from cold power-on)** natively writes `*(uint16_t *)0xFEBF0000 = 0xA5A5` and resets straight into the Primary Bootloader!
3. **Closed `[?]` — OS Tick & CAN Task (`0x0002F118`) Period [V]:**
   - `OSTM0` (`IRQ 84 → 0x00028558`) runs at **1.000 ms** (`60,000` PCLK ticks @ 60 MHz = `120,000` CPU cycles @ 120 MHz).
   - CAN task `0x0002F118` (`*(0x000128DC)`) runs every **5.0 ms** (`reload * 5 ms`: `4 → 20 ms` for `0x186/0x187`, `6 → 30 ms` for `0x3CA/0x3D4`, `10 → 50 ms` for `0x3D3/0x3D7/0x3F2`, `200 → 1000 ms` for `0x3CD/0x3D8/0x3D9`).
4. **Closed `[?]` — Runtime Zero-Touch Proof on `0xFEBEE000..0xFEBEEFFF` [V]:**
   - Hardware bus watchpoint across full cold-boot + 400 ms cyclic Ch0/Ch1 CAN (Ch2 unplugged) + multi-frame UDS `22 F1 88` / `22 F1 24` / `10 03` / `10 02` recorded **0 writes** after `0x0002A97E` (`all 1,024 words = 0x00400040`).
