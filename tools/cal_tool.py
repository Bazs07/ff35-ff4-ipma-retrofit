#!/usr/bin/env python3
"""
ff4_ipma_cal_tool.py — Ford Focus Mk4 (C519) IPMA Calibration Inspector, Verifier & CRC32 Rebuilder

Supports:
  1. RH850 Calibration (`JX7T-14F398-AL_b0_00290000.bin`, base 0x00290000, 425,984 bytes):
     - SWP1 (Host Cals, 0x00290000..0x0029FFFF): IEEE 802.3 CRC32 over [0x00000..GISF+4)
     - SWP4 (VFP Customer + AHBC Cals, 0x002A0000..0x002A7FFF, GISF @ 0x002A39C0): IEEE 802.3 CRC32
     - SWP2 (Autocode ADAS Cals, 0x002A8000..0x002F7FFF, GISF @ 0x002F7FF8): IEEE 802.3 CRC32
       (Note: Host_Calibration.c logs 0x2A0000 as SWP4 and 0x2A8000 as SWP2; both names are shown clearly.)
  2. EyeQ3 Calibration (`N1BT-14F398-BA_b0_B1FD0000.bin` SWP3 ROMFS & `b1_B1FE0000.bin` SWP5):
     - CRC-32/MPEG-2 (poly 0x04C11DB7, init=0x00000000, no reflect, no final XOR)
     - Verifies GISF footer CRC32 AND all 18 per-file ROMFS CRCs in SWP3 (`0xFA77FA77`).
  3. Inspection of VehicleType (0..89) geometry, Region (0..8) AHBC tables, SWP1 DTC masks,
     and all 34 Autocode TLV sub-blocks in 0x002A8000..0x002BF470.
  4. Rebuilding / fixing CRCs (`--fix`) with optional output path (`-o`).

Usage:
  python ff4_ipma_cal_tool.py verify <JX7T-14F398-AL.bin>
  python ff4_ipma_cal_tool.py verify-eyeq3 <SWP3.bin> [SWP5.bin]
  python ff4_ipma_cal_tool.py inspect <JX7T-14F398-AL.bin> [--vt 7] [--region 0] [--blocks]
  python ff4_ipma_cal_tool.py fix-crc <JX7T-14F398-AL.bin> -o <out.bin>
  python ff4_ipma_cal_tool.py unpack-romfs <SWP3.bin> -o <out_dir>
"""

import argparse
import os
import struct
import sys
import zlib

RH850_BASE = 0x00290000

RH850_SUBBLOCKS = [
    # (name, log_name, rel_start, rel_end, flash_base)
    ("SWP1", "Host Cals", 0x00000, 0x10000, 0x00290000),
    ("SWP4_at_2A0000", "VFP Customer+AHBC Cals (0x2A0000)", 0x10000, 0x18000, 0x002A0000),
    ("SWP2_at_2A8000", "Autocode ADAS Cals (0x2A8000)", 0x18000, 0x68000, 0x002A8000),
]

SWP2_AUTOCODE_BLOCKS = [
    (0x002A808C, 0x002AA36C, 0xFEF00130, "BLK_01_VehVariant_Corridor_ObjSel (12x744B)"),
    (0x002AA36C, 0x002AC990, 0xFEF00418, "BLK_02_ACC_Longitudinal_Headway_CurveSpd"),
    (0x002AC990, 0x002B3BD4, None,       "BLK_03_Flash_ACC_3D_Maps_Headway_Jerk"),
    (0x002B3BD4, 0x002B3C38, 0xFEF02A3C, "BLK_04_ACC_AEB_DecelRamp_GapPresets"),
    (0x002B3C38, 0x002B3CB8, 0xFEF02AA0, "BLK_05_ACC_AEB_MasterArb_CANMux"),
    (0x002B3CB8, 0x002B3E68, 0xFEF02B20, "BLK_06_ACC_AEB_BrakeFSM_StopAndGo"),
    (0x002B3E68, 0x002B3F28, 0xFEF02CD0, "BLK_07_DriverOverride_DynamicInhibit"),
    (0x002B3F28, 0x002B4094, 0xFEF02D90, "BLK_08_ACC_AEB_Availability_FaultSupv"),
    (0x002B4094, 0x002B4164, 0xFEF02EFC, "BLK_09_EgoCorridor_PathPredGate"),
    (0x002B4164, 0x002B6A94, 0xFEF02FC0, "BLK_10_LKA_LDW_LCA_LateralEnvelope (4x2636B)"),
    (0x002B6A94, 0x002B6B04, 0xFEF03A0C, "BLK_11_TargetQuality_Persistence"),
    (0x002B6B04, 0x002B6F88, 0xFEF03A7C, "BLK_12_RoadCurvature_RangeAtten"),
    (0x002B6F88, 0x002B72A0, 0xFEF03F00, "BLK_13_EgoMotion_Bicycle_Kalman"),
    (0x002B72A0, 0x002B72DC, 0xFEF04218, "BLK_14_TrackPersistence_CollisionDebounce"),
    (0x002B72DC, 0x002B7344, 0xFEF04254, "BLK_15_TargetKinematics_SensorToEgo"),
    (0x002B7344, 0x002B73C4, 0xFEF042BC, "BLK_16_AEB_FCW_TTC_LateralMiss"),
    (0x002B73C4, 0x002B7760, 0xFEF0433C, "BLK_17_FCW_AEB_WarningGrids_StopDist"),
    (0x002B7760, 0x002B7BC0, 0xFEF046D8, "BLK_18_AEB_FCW_DualCh_Kinematics_TTC"),
    (0x002B7BC0, 0x002B8018, 0xFEF04B38, "BLK_19_AEB_FCW_BrakeStages_YawInhibit"),
    (0x002B8018, 0x002B80CC, 0xFEF04F90, "BLK_20_AEB_ObjectClass_Weighting"),
    (0x002B80CC, 0x002B8134, 0xFEF05044, "BLK_21_TSR_SignFilter_CondRules_Cancel"),
    (0x002B8134, 0x002B8160, 0xFEF050AC, "BLK_22_TSR_Persistence_HMI_Marshal"),
    (0x002B8160, 0x002B842C, 0xFEF050D8, "BLK_23_LKA_LCA_SpeedCurvGates_Override"),
    (0x002B842C, 0x002B8804, 0xFEF053A4, "BLK_24_LKA_LCA_TLC_Corridor_TorqueLim"),
    (0x002B8804, 0x002B896C, 0xFEF0577C, "BLK_25_LKA_LCA_ModeArb_CurveIntegral"),
    (0x002B896C, 0x002B89F8, 0xFEF058E4, "BLK_26_LKA_LCA_TurnRadius_TorqueInhibit"),
    (0x002B8A04, 0x002BE764, 0xFEF05970, "BLK_27_AHB_GlareFree_8RegionMatrix (8x2988B)"),
    (0x002BE764, 0x002BE948, 0xFEF0651C, "BLK_28_IACC_ISA_SpeedLimiter_Gates"),
    (0x002BE948, 0x002BF078, 0xFEF06700, "BLK_29_LCA_TJA_LateralPath_4StKalman"),
    (0x002BF078, 0x002BF180, 0xFEF06E30, "BLK_30_GlareFree_6Slot_LightZoneArb"),
    (0x002BF180, 0x002BF1E4, 0xFEF06F38, "BLK_31_DAS_4State_HysteresisMonitor"),
    (0x002BF1E4, 0x002BF23C, 0xFEF06F9C, "BLK_32_LDW_DAS_Speed50mph_Heading"),
    (0x002BF23C, 0x002BF460, 0xFEF06FF4, "BLK_33_3Track_KinematicTrajPredictor"),
    (0x002BF460, 0x002BF470, 0xFEF07218, "BLK_34_3Track_SensorBankMux"),
]


def crc32_ieee(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def crc32_mpeg2_init0(data: bytes) -> int:
    """CRC-32/MPEG-2 with initial value 0x00000000 (used by EyeQ3 SWP3/SWP5 & ROMFS)."""
    crc = 0x00000000
    for b in data:
        crc ^= (b << 24)
        for _ in range(8):
            if crc & 0x80000000:
                crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF
            else:
                crc = (crc << 1) & 0xFFFFFFFF
    return crc


def crc16_ccitt_false(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8)
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def verify_rh850_cal(data: bytes, verbose: bool = True) -> bool:
    if len(data) != 0x68000:
        print(f"[WARN] Expected 425,984 bytes (0x68000), got {len(data)} (0x{len(data):X})")
    all_ok = True
    for name, desc, start, end, fbase in RH850_SUBBLOCKS:
        blk = data[start:end]
        gisf_ptr, = struct.unpack_from("<I", blk, 0)
        gisf_rel = gisf_ptr - fbase
        if not (0 <= gisf_rel <= len(blk) - 8) or blk[gisf_rel:gisf_rel + 4] != b"GISF":
            # fallback search
            gisf_rel = blk.rfind(b"GISF")
            if gisf_rel == -1:
                print(f"[FAIL] {name}: GISF marker not found!")
                all_ok = False
                continue
        stored_crc, = struct.unpack_from("<I", blk, gisf_rel + 4)
        calc_crc = crc32_ieee(blk[:gisf_rel + 4])
        ok = (calc_crc == stored_crc)
        all_ok = all_ok and ok
        if verbose:
            status = "PASS" if ok else "FAIL"
            part_str = ""
            if name == "SWP2_at_2A8000":
                part_str = blk[0x6C:0x7C].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            elif name == "SWP4_at_2A0000":
                part_str = blk[0x4C:0x58].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            elif name == "SWP1":
                part_str = blk[0x530:0x542].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            print(
                f"[{status}] {name:<15s} ({desc}) | "
                f"0x{fbase:08X}..0x{fbase+gisf_rel+8:08X} | "
                f"GISF@0x{fbase+gisf_rel:08X} | stored=0x{stored_crc:08X} calc=0x{calc_crc:08X} | id='{part_str}'"
            )
    return all_ok


def fix_rh850_cal_crc(data: bytearray) -> bytearray:
    out = bytearray(data)
    for name, desc, start, end, fbase in RH850_SUBBLOCKS:
        blk = out[start:end]
        gisf_ptr, = struct.unpack_from("<I", blk, 0)
        gisf_rel = gisf_ptr - fbase
        if not (0 <= gisf_rel <= len(blk) - 8) or blk[gisf_rel:gisf_rel + 4] != b"GISF":
            gisf_rel = blk.rfind(b"GISF")
        old_crc, = struct.unpack_from("<I", blk, gisf_rel + 4)
        new_crc = crc32_ieee(bytes(blk[:gisf_rel + 4]))
        struct.pack_into("<I", out, start + gisf_rel + 4, new_crc)
        changed = "UPDATED" if old_crc != new_crc else "UNCHANGED"
        print(f"[{changed}] {name:<15s} GISF+4 @ 0x{fbase+gisf_rel+4:08X}: 0x{old_crc:08X} -> 0x{new_crc:08X}")
    return out


def verify_eyeq3(swp3_path: str, swp5_path: str = None) -> bool:
    all_ok = True
    with open(swp3_path, "rb") as f:
        swp3 = f.read()
    gisf3 = swp3.rfind(b"GISF")
    stored3, = struct.unpack_from("<I", swp3, gisf3 + 4)
    calc3 = crc32_mpeg2_init0(swp3[:gisf3 + 4])
    ok3 = (calc3 == stored3)
    all_ok = all_ok and ok3
    part3 = swp3[4:28].split(b"\x00", 1)[0].decode("ascii", errors="replace")
    cnc3 = swp3[0x4C:0x5C].split(b"\x00", 1)[0].decode("ascii", errors="replace")
    print(f"[{'PASS' if ok3 else 'FAIL'}] EyeQ3 SWP3 ('{part3}', CnC='{cnc3}') GISF@+0x{gisf3:X}: stored=0x{stored3:08X} calc=0x{calc3:08X}")

    # Verify ROMFS 0xFA77FA77, its 2 header CRCs, and all 18 files
    romfs_off = 0x80
    magic, dir_size, hdr_crc_dir, total_size, hdr_crc_all, num_files = struct.unpack_from("<6I", swp3, romfs_off)
    if magic != 0xFA77FA77:
        print(f"[FAIL] Unexpected ROMFS magic 0x{magic:08X}")
        all_ok = False
    else:
        data_base = romfs_off + dir_size
        calc_dir_crc = crc32_mpeg2_init0(swp3[romfs_off + 0x0C : data_base])
        calc_all_crc = crc32_mpeg2_init0(swp3[romfs_off + 0x14 : romfs_off + total_size])
        ok_hdr_dir = (calc_dir_crc == hdr_crc_dir)
        ok_hdr_all = (calc_all_crc == hdr_crc_all)
        all_ok = all_ok and ok_hdr_dir and ok_hdr_all
        print(f"[{'PASS' if ok_hdr_dir else 'FAIL'}] EyeQ3 SWP3 ROMFS DirCRC  @+0x88: stored=0x{hdr_crc_dir:08X} calc=0x{calc_dir_crc:08X}")
        print(f"[{'PASS' if ok_hdr_all else 'FAIL'}] EyeQ3 SWP3 ROMFS FullCRC @+0x90: stored=0x{hdr_crc_all:08X} calc=0x{calc_all_crc:08X}")
        files_ok = 0
        for i in range(num_files):
            eoff = romfs_off + 0x20 + i * 0x100
            entry = swp3[eoff:eoff + 0x100]
            fname = entry[:0xE0].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            f_off, f_size, _, f_crc = struct.unpack_from("<4I", entry, 0xE0)
            fdata = swp3[data_base + f_off : data_base + f_off + f_size]
            c = crc32_mpeg2_init0(fdata)
            if c == f_crc:
                files_ok += 1
            else:
                print(f"  [FAIL] ROMFS file {fname}: stored=0x{f_crc:08X} calc=0x{c:08X}")
                all_ok = False
        print(f"[{'PASS' if files_ok == num_files else 'FAIL'}] EyeQ3 SWP3 ROMFS: {files_ok}/{num_files} files passed per-file CRC-32/MPEG-2(init=0)")

    if swp5_path:
        with open(swp5_path, "rb") as f:
            swp5 = f.read()
        gisf5 = swp5.rfind(b"GISF")
        stored5, = struct.unpack_from("<I", swp5, gisf5 + 4)
        calc5 = crc32_mpeg2_init0(swp5[:gisf5 + 4])
        ok5 = (calc5 == stored5)
        all_ok = all_ok and ok5
        cnc5 = swp5[0x4C:0x5C].split(b"\x00", 1)[0].decode("ascii", errors="replace")
        print(f"[{'PASS' if ok5 else 'FAIL'}] EyeQ3 SWP5 (CnC='{cnc5}') GISF@+0x{gisf5:X}: stored=0x{stored5:08X} calc=0x{calc5:08X}")
    return all_ok


def unpack_romfs(swp3_path: str, out_dir: str):
    with open(swp3_path, "rb") as f:
        swp3 = f.read()
    romfs_off = 0x80
    magic, dir_size, _, total_size, _, num_files = struct.unpack_from("<6I", swp3, romfs_off)
    assert magic == 0xFA77FA77, f"Invalid ROMFS magic 0x{magic:08X}"
    data_base = romfs_off + dir_size
    for i in range(num_files):
        eoff = romfs_off + 0x20 + i * 0x100
        entry = swp3[eoff:eoff + 0x100]
        fname = entry[:0xE0].split(b"\x00", 1)[0].decode("ascii", errors="replace")
        f_off, f_size, _, f_crc = struct.unpack_from("<4I", entry, 0xE0)
        fdata = swp3[data_base + f_off : data_base + f_off + f_size]
        assert crc32_mpeg2_init0(fdata) == f_crc, f"CRC mismatch on {fname}"
        # the name comes from the image: never write outside out_dir
        if not fname or "\\" in fname or ":" in fname or fname.startswith("/") or ".." in fname.split("/"):
            raise ValueError(f"unsafe file name in image: {fname!r}")
        dst = os.path.join(out_dir, fname.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as out_f:
            out_f.write(fdata)
        print(f"  Extracted {fname:<30s} ({f_size:6d} B, CRC 0x{f_crc:08X} OK)")


def inspect_rh850_cal(data: bytes, vt: int = None, region: int = None, show_blocks: bool = False):
    verify_rh850_cal(data, verbose=True)
    if vt is not None:
        assert 0 <= vt < 90, "VehicleType must be 0..89"
        base = 0x002A0088 + vt * 0x88
        row = struct.unpack_from("<34i", data, base - RH850_BASE)
        print(f"\n=== VFP Customer Calibration: VehicleType {vt} (0x{base:08X}) ===")
        print(f"  Vehicle Width (+0x08)          : {row[2]} mm")
        print(f"  Wheelbase (+0x10)              : {row[4]} mm")
        print(f"  Steering Ratio (+0x14, Q16)    : {row[5]/65536.0:.4f}:1")
        print(f"  Camera Height Default (+0x18)  : {row[6]} mm (wheel-arch offset +0x1C: {row[7]} mm)")
        print(f"  Camera Lateral Offset (+0x28)  : {row[10]} mm")
        print(f"  Camera Pitch (+0x34, Q16)      : {row[13]/65536.0:.5f} rad ({row[13]/65536.0*57.29578:+.3f} deg)")
        print(f"  Bumper-to-Camera Dist (+0x38)  : {row[14]} mm")
        print(f"  Hood / Front Track (+0x48/4C)  : {row[18]} mm / {row[19]} mm")
        print(f"  FoV Up / Down (+0x2C/30, Q16)  : {row[11]/65536.0:.5f} / {row[12]/65536.0:.5f} rad")
    if region is not None:
        assert 0 <= region <= 8, "Region must be 0..8"
        base = 0x002A30FC + region * 0xF8
        row = struct.unpack_from("<62i", data, base - RH850_BASE)
        print(f"\n=== VFP AHBC Sensitivity Calibration: Region {region} (0x{base:08X}) ===")
        print(f"  Enable (+0x00)                 : {row[0]}")
        print(f"  Region Offset (+0x04, Q16)     : {row[1]/65536.0:.4f}")
        print(f"  Timers (+0x10..0x1C, Q16 s)    : {row[4]/65536.0:.2f}s, {row[5]/65536.0:.2f}s, {row[6]/65536.0:.2f}s, {row[7]/65536.0:.2f}s")
        print(f"  Dist/Lux (+0x20..0x2C)         : {row[8]}, {row[9]}, {row[10]}, {row[11]}")
        print(f"  Region Speed/Lux (+0x94/98/AC) : {row[37]}, {row[38]}, mode={row[43]}")
        print(f"  Speed Gate (+0xA4 / +0xD8, Q16): {row[41]/65536.0:.2f} / {row[54]/65536.0:.2f} m/s ({row[54]/65536.0*3.6:.1f} km/h)")
    if show_blocks:
        print("\n=== SWP2 Autocode Sub-Blocks (0x002A808C..0x002BF470) ===")
        for f0, f1, ram, label in SWP2_AUTOCODE_BLOCKS:
            off = f0 - RH850_BASE
            bid, ver, bsz = struct.unpack_from("<3I", data, off)
            ram_s = f"0x{ram:08X}" if ram else "FLASH-ONLY"
            print(f"  0x{f0:08X}..0x{f1:08X} ({f1-f0:5d} B) -> RAM {ram_s:<10s} | TLV id={bid:2d} ver={ver&0xFFFF}.{ver>>16} len=0x{bsz:04X} | {label}")


def main():
    ap = argparse.ArgumentParser(description="FF4 IPMA Calibration Inspector & CRC32 Tool")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ver = sub.add_parser("verify", help="Verify RH850 JX7T-14F398-AL SWP1/SWP2/SWP4 CRC32s")
    p_ver.add_argument("cal_bin")

    p_eq3 = sub.add_parser("verify-eyeq3", help="Verify EyeQ3 N1BT-14F398-BA SWP3/SWP5 CRC32s")
    p_eq3.add_argument("swp3_bin")
    p_eq3.add_argument("swp5_bin", nargs="?")

    p_ins = sub.add_parser("inspect", help="Inspect RH850 calibration tables & blocks")
    p_ins.add_argument("cal_bin")
    p_ins.add_argument("--vt", type=int, default=7, help="VehicleType index (0..89, default 7 = Focus Mk4)")
    p_ins.add_argument("--region", type=int, default=0, help="AHBC Region index (0..8)")
    p_ins.add_argument("--blocks", action="store_true", help="List all 34 SWP2 Autocode blocks")

    p_fix = sub.add_parser("fix-crc", help="Recompute and update all 3 GISF CRC32s in RH850 cal binary")
    p_fix.add_argument("cal_bin")
    p_fix.add_argument("-o", "--output", required=True)

    p_unp = sub.add_parser("unpack-romfs", help="Unpack and verify all 18 files from EyeQ3 SWP3 ROMFS")
    p_unp.add_argument("swp3_bin")
    p_unp.add_argument("-o", "--output", required=True)

    args = ap.parse_args()

    if args.cmd == "verify":
        with open(args.cal_bin, "rb") as f:
            ok = verify_rh850_cal(f.read())
        sys.exit(0 if ok else 1)
    elif args.cmd == "verify-eyeq3":
        ok = verify_eyeq3(args.swp3_bin, args.swp5_bin)
        sys.exit(0 if ok else 1)
    elif args.cmd == "inspect":
        with open(args.cal_bin, "rb") as f:
            inspect_rh850_cal(f.read(), vt=args.vt, region=args.region, show_blocks=args.blocks)
    elif args.cmd == "fix-crc":
        with open(args.cal_bin, "rb") as f:
            raw = bytearray(f.read())
        fixed = fix_rh850_cal_crc(raw)
        with open(args.output, "wb") as f:
            f.write(fixed)
        ok = verify_rh850_cal(bytes(fixed))
        sys.exit(0 if ok else 1)
    elif args.cmd == "unpack-romfs":
        unpack_romfs(args.swp3_bin, args.output)


if __name__ == "__main__":
    main()
