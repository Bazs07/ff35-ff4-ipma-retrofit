"""Ford VBF container: rebuild the application file from the stock one, verify any file."""
from __future__ import annotations

import binascii
import hashlib
import re
import struct
import zlib
from pathlib import Path


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def build_app_vbf_from_stock_template(stock_vbf_bytes: bytes, rom: bytes) -> tuple[bytes, dict]:
    footer = re.search(rb"file_checksum = 0x([0-9a-fA-F]{8});\r\n\r\n\}", stock_vbf_bytes[:4096])
    if footer is None:
        raise ValueError("Missing file_checksum footer in stock N1BT-14F397-AA.VBF")
    if len(rom) != 0x280000:
        raise ValueError(f"Expected 0x280000-byte ROM, got {len(rom):#x}")

    app_crc_calc = zlib.crc32(rom[:-4]) & 0xFFFFFFFF
    app_crc_stored = struct.unpack_from("<I", rom, len(rom) - 4)[0]
    if app_crc_calc != app_crc_stored:
        raise ValueError(f"ROM internal IEEE CRC32 mismatch: calc={app_crc_calc:08X} != stored={app_crc_stored:08X}")

    # Safety assertions on ROM invariants
    slot0 = struct.unpack_from("<I", rom, 0x1B83C - 0x10000)[0]
    if slot0 != 0x000004BF:
        raise ValueError(f"CRITICAL: CanRxId0[0] != 0x04BF ({slot0:#x})!")

    block_crc16 = binascii.crc_hqx(rom, 0xFFFF)
    rebuilt_block = struct.pack(">II", 0x00010000, 0x00280000) + rom + struct.pack(">H", block_crc16)
    file_crc32 = zlib.crc32(rebuilt_block) & 0xFFFFFFFF

    start, end = footer.span(1)
    header = stock_vbf_bytes[:start] + f"{file_crc32:08x}".encode("ascii") + stock_vbf_bytes[end:footer.end()]
    vbf_out = header + rebuilt_block
    meta = {
        "vbf_size": len(vbf_out),
        "app_crc32": f"0x{app_crc_calc:08X}",
        "block_crc16": f"0x{block_crc16:04X}",
        "file_crc32": f"0x{file_crc32:08X}",
        "sha256": sha256_bytes(vbf_out),
    }
    return vbf_out, meta


def verify_any_vbf(vbf_path: Path) -> dict:
    raw = vbf_path.read_bytes()
    m = re.search(rb"file_checksum\s*=\s*0x([0-9a-fA-F]{8})\s*;", raw[:8192])
    if m is None:
        raise ValueError(f"{vbf_path.name}: missing file_checksum")
    expected_file_crc = int(m.group(1), 16)
    # Locate end of top-level header brace
    depth = 0
    pos = 0
    for i, ch in enumerate(raw):
        if ch == 0x7B:
            depth += 1
        elif ch == 0x7D:
            depth -= 1
            if depth == 0:
                pos = i + 1
                break
    body = raw[pos:]
    calc_file_crc = zlib.crc32(body) & 0xFFFFFFFF
    if calc_file_crc != expected_file_crc:
        raise ValueError(f"{vbf_path.name}: file_checksum mismatch calc={calc_file_crc:08X} != hdr={expected_file_crc:08X}")
    blocks = []
    p = 0
    while p < len(body):
        if p + 8 > len(body):
            raise ValueError(f"{vbf_path.name}: trailing garbage at {p}")
        addr, ln = struct.unpack_from(">II", body, p)
        p += 8
        if p + ln + 2 > len(body):
            raise ValueError(f"{vbf_path.name}: truncated block @0x{addr:08X}")
        payload = body[p:p + ln]
        stored_c16 = struct.unpack_from(">H", body, p + ln)[0]
        calc_c16 = binascii.crc_hqx(payload, 0xFFFF)
        if calc_c16 != stored_c16:
            raise ValueError(f"{vbf_path.name}: block @0x{addr:08X} CRC16 mismatch calc={calc_c16:04X} != {stored_c16:04X}")
        blocks.append((addr, ln, stored_c16))
        p += ln + 2
    return {
        "file": vbf_path.name,
        "size": len(raw),
        "file_crc32": f"0x{calc_file_crc:08X}",
        "blocks": [(f"0x{a:08X}", l, f"0x{c:04X}") for a, l, c in blocks],
        "sha256": sha256_bytes(raw),
    }
