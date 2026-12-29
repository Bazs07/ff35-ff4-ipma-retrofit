#!/usr/bin/env python3
"""Build the Focus Mk3.5 calibration for the FF4 camera from the stock JX7T-14F398-AL.VBF.
  1. Vehicle geometry (SWP4 vehicle type 7): width, wheelbase, steering ratio, camera position.
     Camera height: the camera uses the default (1285 mm) only if DID DE04 is zero; otherwise DE04 + the offset at 0x2A045C.
     HEIGHT_OFFSET 498 is right ONLY for a camera with DE04 = 626C4C (787 mm): 787 + 498 = 1285 mm.
  2. Bracket angle limit 3.5 -> 4.5 deg; fault masks for modules and the heater this car does not have.
  3. Lane centering: master switch default ON, no coupling to ACC.
  4. Internal CRC32s, VBF block CRC16 and file checksum are recomputed.
Reads private/JX7T-14F398-AL.VBF, writes private/JX7T-14F398-AL_MK35_LCA_H1285.VBF."""
import binascii
import hashlib
import re
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cal_tool as caltool  # noqa: E402

PRIVATE = HERE.parent / "private"
STOCK_CAL_VBF = PRIVATE / "JX7T-14F398-AL.VBF"
OUT_DIR = PRIVATE
OUT_VBF = OUT_DIR / "JX7T-14F398-AL_MK35_LCA_H1285.VBF"
OUT_BIN = HERE.parent / "build" / "JX7T-14F398-AL_MK35_LCA_H1285.bin"
HEIGHT_OFFSET = 498

CAL_BASE = 0x00290000

VT7_BASE = 0x002A0440

MASK_ADDRS = {
    "M0_Inhibit": 0x00290330,
    "M1_IgnLatch": 0x00290350,
    "M2_Snapshot": 0x00290370,
    "M5_MasterEn": 0x002903D0,
}

SUPPRESS_FAULTS = {
    # Camera heater (no windshield heater element wired on Mk3.5)
    0x40: "B120C-11 (Camera heater short to ground)",
    0x41: "B120C-13 (Camera heater open circuit)",
    0xA5: "B13A6-14 (Heater/aux circuit short/open)",
    # Mk4-only modules absent on Focus Mk3.5
    0x91: "U0103-00 (Lost comm with GSM)",
    0xE2: "U0122-00 (Lost comm with VDM #1)",
    0xE3: "U0122-00 (Lost comm with VDM #2)",
    0x89: "U0158-00 (Lost comm with HUD)",
    0xE4: "U0232-00 (Lost comm with SODL)",
    0xE5: "U0233-00 (Lost comm with SODR)",
    0xDE: "U0252-00 (Lost comm with LCMB)",
    0xD2: "U0253-00 (Lost comm with APIM CGEA1.3)",
}


def parse_vbf(vbf_bytes: bytes):
    depth = 0
    in_hdr = False
    hdr_end = -1
    for i, b in enumerate(vbf_bytes):
        if b == ord("{"):
            depth += 1
            in_hdr = True
        elif b == ord("}"):
            depth -= 1
            if in_hdr and depth == 0:
                hdr_end = i + 1
                break
    assert hdr_end > 0, "Could not locate VBF header end"
    header = vbf_bytes[:hdr_end]
    body = vbf_bytes[hdr_end:]
    addr, length = struct.unpack_from(">II", body, 0)
    payload = body[8 : 8 + length]
    crc16 = struct.unpack_from(">H", body, 8 + length)[0]
    assert 8 + length + 2 == len(body), "Unexpected trailing bytes in VBF"
    return header, addr, payload, crc16


def rebuild_vbf(header: bytes, addr: int, payload: bytes) -> bytes:
    blk_crc16 = binascii.crc_hqx(payload, 0xFFFF)
    rebuilt_block = struct.pack(">II", addr, len(payload)) + payload + struct.pack(">H", blk_crc16)
    file_crc32 = zlib.crc32(rebuilt_block) & 0xFFFFFFFF
    hdr_str = header.decode("ascii")
    # Preserve exact case style of stock file_checksum (check if uppercase or lowercase)
    m = re.search(r"file_checksum\s*=\s*0x([0-9A-Fa-f]{8})", hdr_str)
    assert m, "file_checksum not found in header"
    hex_fmt = f"{file_crc32:08X}" if m.group(1).isupper() else f"{file_crc32:08x}"
    new_hdr_str, n = re.subn(
        r"(file_checksum\s*=\s*0x)[0-9A-Fa-f]{8}",
        rf"\g<1>{hex_fmt}",
        hdr_str,
        count=1,
    )
    assert n == 1, "Failed to update file_checksum in VBF header"
    return new_hdr_str.encode("ascii") + rebuilt_block


def main():
    stock_vbf_bytes = STOCK_CAL_VBF.read_bytes()
    header, addr, stock_payload, stock_crc16 = parse_vbf(stock_vbf_bytes)
    assert addr == CAL_BASE and len(stock_payload) == 0x68000
    assert rebuild_vbf(header, addr, stock_payload) == stock_vbf_bytes
    assert caltool.verify_rh850_cal(stock_payload, verbose=False)

    buf = bytearray(stock_payload)

    # 1. Focus Mk3.5 Geometry (SWP4 VT=7)
    def patch_i32(flash_addr: int, new_val: int, label: str):
        off = flash_addr - CAL_BASE
        old_val, = struct.unpack_from("<i", buf, off)
        struct.pack_into("<i", buf, off, new_val)
        print(f"  [SWP4] 0x{flash_addr:08X} {label:<28s}: {old_val} -> {new_val}")

    patch_i32(VT7_BASE + 0x08, 1823, "Vehicle Width (mm)")
    patch_i32(VT7_BASE + 0x10, 2648, "Wheelbase (mm)")
    patch_i32(VT7_BASE + 0x14, int(round(14.80 * 65536)), "Steering Ratio (14.80:1 Q16)")
    patch_i32(VT7_BASE + 0x18, 1285, "Camera Height Default (mm)")
    patch_i32(VT7_BASE + 0x1C, HEIGHT_OFFSET, "Camera height added to DE04 (mm)")
    patch_i32(VT7_BASE + 0x28, -4, "Camera Lateral Offset (mm)")
    patch_i32(VT7_BASE + 0x38, 1450, "Bumper-to-Camera Dist (mm)")

    # 2. SWP1 bracket limit + DTC masks
    struct.pack_into("<f", buf, 0x002904C4 - CAL_BASE, 4.5)
    for fid in sorted(SUPPRESS_FAULTS):
        b_idx = fid >> 3
        bit_m = 1 << (fid & 7)
        for mbase in MASK_ADDRS.values():
            off = (mbase - CAL_BASE) + b_idx
            buf[off] &= (~bit_m & 0xFF)

    # 3. LCA fixes (TJA default ON + ACC-independent LCA)
    patches_u8 = [
        (0x002B812A, 0x02, 0x00, "fef050a2 TJA master switch mode (2->0 = always ON)"),
        (0x002BEA99, 0x01, 0x00, "fef06851 LCA-ACC coupling (1->0 = ACC-independent)"),
    ]
    for faddr, exp_old, new_val, desc in patches_u8:
        off = faddr - CAL_BASE
        got = buf[off]
        assert got == exp_old, f"0x{faddr:08X}: expected 0x{exp_old:02X}, got 0x{got:02X}"
        buf[off] = new_val
        print(f"  [LCA ] 0x{faddr:08X} {desc}: 0x{got:02X} -> 0x{new_val:02X}")

    # 4. Recompute all 3 internal GISF IEEE CRC32s
    buf = caltool.fix_rh850_cal_crc(buf)
    assert caltool.verify_rh850_cal(bytes(buf), verbose=True), "Internal GISF CRC verification failed!"

    # 5. Seal into VBF 3.0 & verify
    OUT_BIN.parent.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_BIN.write_bytes(bytes(buf))
    out_vbf_bytes = rebuild_vbf(header, addr, bytes(buf))
    OUT_VBF.write_bytes(out_vbf_bytes)

    h2, a2, p2, c2 = parse_vbf(out_vbf_bytes)
    assert a2 == CAL_BASE and p2 == bytes(buf) and binascii.crc_hqx(p2, 0xFFFF) == c2
    sha = hashlib.sha256(out_vbf_bytes).hexdigest()
    m_cs = re.search(r"file_checksum\s*=\s*0x([0-9A-Fa-f]{8})", h2.decode("ascii"))
    print(f"[PASS] {OUT_VBF} ({len(out_vbf_bytes):,} B, CRC16=0x{c2:04X}, file_checksum=0x{m_cs.group(1)}, sha256={sha})")


if __name__ == "__main__":
    main()
