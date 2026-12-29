# Software versions and pairing

Compared statically: host `JX7T-14F397-AE`, `-AH`, `-AJ` and `N1BT-14F397-AA`; vision `JX7T-14F397-BD`, `-BF`, `-BK` and `N1BT-14F397-BA`; the matching calibrations.

## Files

| Part | File | Address | Integrity |
|---|---|---|---|
| Host application | `N1BT-14F397-AA` | `0x00010000`, 2.5 MB | CRC-32 at `0x28FFFC` |
| Host calibration | `JX7T-14F398-AL` | `0x00290000`, 416 KB | three blocks, each `GISF` + CRC-32 |
| Vision application | `N1BT-14F397-BA` | `0xB0000000`, 29 MB | `GISF` |
| Vision calibration | `N1BT-14F398-BA` | `0xB1FD0000`, `0xB1FE0000` | CRC-32/MPEG-2, init 0 |
| Flash driver | `H1BT-14F399-AB` | RAM `0xFEBD0000` | not permanent |

VBF 3.0, uncompressed. No signature was found in the files. The primary bootloader (`0x0` to `0xFFFF`) is in none of them, so its behaviour is unknown.

## Pairing

Keep the set together: `N1BT-14F397-AA` + `JX7T-14F398-AL` + `N1BT-14F397-BA` + `N1BT-14F398-BA`.

- The host compares a 4-character id in the vision header: AE, AH, AJ want `0808` (BD, BF); AA wants `3898` (BK, BA).
- The host checks the calibration at fixed addresses: AA expects the end of one block at `0x2A39C0` (AL), AH at `0x2A2964` (AG, AH).
- What a mismatch really does (DTC, function off) is unknown.

## Host differences

- AE, AH and AJ are the same generation: same 46 DTCs, 58 DIDs and transmit list. AH added receive ids `0x082`, `0x263`, `0x423`, `0x44C`.
- AA is a new generation, about 40 % similar to AH. It is closer to the host of larger Ford models (83 % and 67 %).
- New in AA: 7 DTCs (`U0122`, `U0232`, `U0233`, `U0252`, `U0416`, `U0533`, `U0534`), receive ids `0x23A`, `0x45A`, `0x45C`, `0x464`, DIDs `D711`, `D712`, `FD15`, `FD16`, `FD17`, and road preview and barrier data from the vision processor.
- **The shim fits AA only.** The same hook points exist in AH at other addresses (receive `0x59694` is `0x5491E`, transmit `0x58F26` is `0x541B0`), but tables and RAM layout differ.

## Vision differences

- BA uses a newer boot manager (7.1.37) than BF (7.1.35).
- Vision calibration BF to BA changes almost only braking and collision warning: pedestrian, bicycle, crossing traffic, brake support. Lane, traffic sign, lens and camera files are unchanged; one high beam parameter differs.

## Vision calibration container

18 plain text files in a ROMFS (magic `0xFA77FA77`). To repack, recompute the CRCs in this order: each file, header field `0x90`, header field `0x88` (its range contains `0x90`), then the outer `GISF`.
`python tools/cal_tool.py unpack-romfs` extracts them. `default.calib` has unused switches such as `rmStopLineActive`, `runAnimals` and `detectLTAP` set to false. Nothing shows that the functions behind them work.
