# private/

Everything here except this file is ignored by git. Never commit Ford files, logs or the VIN.

| File | What | SHA-256 |
|---|---|---|
| `N1BT-14F397-AA.VBF` | stock camera application | `286cc280f92b49b221ca36ab2ca4a9a36803cfca0196cf179a128f33ec1231a9` |
| `N1BT-14F397-AA_b0_00010000.bin` | its only data block | `f8ed2a6c0edbb068f8f04d85b422933ffb24065632f93761e32a8b84bb45736d` |
| `JX7T-14F398-AL.VBF` | stock calibration | `1ef2a8f44203ae1a2cf0dac5bba190747954ed07ec4bf6e483a18d2ee6c65da6` |
| `JX7T-14F398-AL_b0_00290000.bin` | its only data block | `fe9f9f78db453bf09b6d433f23643781acc6a08d852ea6317b608527e698a6f3` |
| `H1BT-14F399-AB.VBF` | secondary bootloader (packaging) | `763c42b0cd4afbfef375bb2aa558384610f6ca1f843e07f79cf95ea3f1a0df12` |
| `JX7T-14F398-AL_MK35_LCA_H1285.VBF` | written by `tools/build_cal.py` | `c660dba372f6f3eaa1390bbd5ae9069b3620355b986605b9fede379866822089` |
| `JX7T-14F398-AL_MK35_LCA.VBF` | older calibration, only for test H | `a69879eacf55bf2e8f8fee094aaa1954f9ea63601bf0a69db856a80da393b51d` |
| `N1BT-14F397-AA_V2B_MK35_UNIFIED.VBF` | optional, extra regression check in the build | `ad5f12edc0bc74eee04a3efa0d9e838dabd4dd2795ba0f93328e0a1513e91c48` |
| `lca_ram_snapshot.bin` | emulator RAM after a boot with lane centering ready, tests F to J | |
| `vin.h` | the car's VIN, see below | |
| `logs/HS_{0A5,0C8,140,160,1B5}.pkl` | old logs of the factory camera, tests I and J | |
| `logs/drive/*.csv` | one HS-CAN drive with the factory camera, tests F and J | |

The older images (`v2v` to `v2z_mk35_unified.bin` with `.sym.json`) and `v2c_test_b_v2b.json` go into `build/`.

`vin.h` holds the 17 characters of the VIN:

```c
#define K_VIN_BYTES { 'X','X','X','X','X','X','X','X','X','X','X','X','X','X','X','X','X' }
```

Without it the image is built with this placeholder and the packager refuses to run.

To extract a data block:

```
python -c "import sys; sys.path.insert(0,'sim'); from virtual_ipma import parse_vbf; open('private/N1BT-14F397-AA_b0_00010000.bin','wb').write(parse_vbf('private/N1BT-14F397-AA.VBF')[0][1])"
```
