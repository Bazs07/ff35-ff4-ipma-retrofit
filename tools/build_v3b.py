"""V3B (N1BT-14F397-AZ) build: src/mk35_v3b_shim.c -> 0x00180000 flash cave, patched into N1BT-14F397-AA stock image.
Subscribes Mk3.5 ABS 0x2D0 in CanRxId0[13] (replacing unused 0x218), updates F188 SW part number at 0x28FF1F
to N1BT-14F397-AZ, sets H_3F2 TX schedule reload/MDT to 30 ms, and recomputes app CRC32 @0x28FFFC.
"""
import glob, json, os, struct, subprocess, sys, zlib
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, BUILD = os.path.join(ROOT, "src"), os.path.join(ROOT, "build")
STOCK = os.path.join(REPO, "private", "N1BT-14F397-AA_b0_00010000.bin")
BIN = os.path.join(os.environ.get("V850_BIN", r"C:\SysGCC\v850-elf\bin"), "")
BASE, CAVE, CAVE_END = 0x10000, 0x180000, 0x28FF00
APP_END = 0x290000
CFLAGS = ("-std=gnu99 -mv850e2v3 -Os -mno-prolog-function -mno-app-regs -ffreestanding -nostdlib -fno-builtin "
          "-ffunction-sections -fdata-sections -mdisable-callt -Wall -Wextra -Werror").split()

VIN_H = os.path.join(REPO, "private", "vin.h")
if os.path.exists(VIN_H): CFLAGS += ["-include", VIN_H]
else: print("WARNING: private/vin.h missing, the image carries a placeholder VIN (test builds only)")

V2B_VBF = os.path.join(REPO, "private", "N1BT-14F397-AA_V2B_MK35_UNIFIED.VBF")
V2C_DBG_ID = 0x6CB
RX_TABLE = 0x1B83C
FIFO_RULES = 0x1A900
# Slot 13: 0x2D0 (ABS_AcsStatus AccBrkActv, replaces unused 0x218); Slot 22: 0x150 (Adaptive/Normal Cruise)
MK35_IDS = [0x010, 0x030, 0x080, 0x0C8, 0x138, 0x140, 0x160, 0x180, 0x190, 0x1A0, 0x200, 0x208, 0x2D0, 0x270, 0x2E0, 0x310,
            0x360, 0x3A2, 0x3EA, 0x250, 0x1A8, 0x150]
RELOAD_TBL, MDT_TBL = 0x1987A, 0x1978E
SCHED = {0: (10, 5, 6, 3), 4: (10, 5, 4, 3), 3: (6, 5, 6, 3), 11: (6, 3, 6, 3),
         7: (200, 5, 8, 3), 6: (200, 5, 8, 3), 5: (20, 5, 10, 3), 12: (40, 5, 10, 3)}
HOOKS = [(0x59694, 0x596CE, "rx_gate_c"), (0x58F26, 0x58F62, "tx_gate_c"), (0x59B26, 0x58F62, "tx_gate_c"),
         (0x9CBE4, 0x32B22, "align_read_c"), (0x8A6CA, 0x32B22, "align_read_c")]
SW_PART_OLD = b"N1BT-14F397-AA"
SW_PART_NEW = b"N1BT-14F397-AZ"
SW_PART_ADDR = 0x28FF1F
assert len(SW_PART_OLD) == len(SW_PART_NEW) == 14
UNTOUCHED = [(FIFO_RULES, FIFO_RULES + 0x18, "FIFO rules 0x1A900"), (0x1A8DC, 0x1A954, "CAN HW map / FIFO / hash tables 0x1A8DC..0x1A953"),
             (0x13D74, 0x1426C, "DTC table"), (0x1A954, 0x1A954 + 4 * 17, "CanTxId0"), (0x128DC, 0x128DC + 0x200, "OS task table"),
             (0x1ADFC, 0x1ADFC + 4 * 17, "CanTxDataPtr"), (RX_TABLE, RX_TABLE + 4, "CanRxId0[0] loopback 0x4BF"),
             (RX_TABLE + 4 * 23, RX_TABLE + 4 * 60, "CanRxId0[23..] + RX tail"),
             (0x28FF00, SW_PART_ADDR, "reserved tail pre-F188"), (SW_PART_ADDR + len(SW_PART_NEW), 0x28FFFC, "reserved tail post-F188")]
RAM_FORBIDDEN = [(0xFEBE94D8, 0xFEBE9CA8, "ch1 TX queue (Stage 0 overlap)"), (0xFEBE9200, 0xFEBE9300, "CAN driver state / RX mailbox copy"),
                 (0xFEBE14C9, 0xFEBE14E0, "TX scheduler MDT counters"), (0xFEBDF000, 0xFEBDFC00, "FF4 CAN RX/TX payload buffers"),
                 (0xFEBE30D0, 0xFEBE3140, "OS uptime / reset cause"), (0xFEBF0000, 0xFEBF0100, "PBL magic + fault record")]
GATE_RAM = (0xFEBEE000, 0xFEBEF000)


def o(a):
    return a - BASE


def enc_jarl(pc, target):
    disp = target - pc
    assert disp % 2 == 0 and -(1 << 21) <= disp < (1 << 21), "jarl out of range %X->%X" % (pc, target)
    return struct.pack("<HH", 0xFF80 | ((disp >> 16) & 0x3F), disp & 0xFFFE)


assert enc_jarl(0x59694, 0x596CE) == bytes.fromhex("80ff3a00")
assert enc_jarl(0x58F26, 0x58F62) == bytes.fromhex("80ff3c00")
assert enc_jarl(0x59B26, 0x58F62) == bytes.fromhex("bfff3cf4")


def check_offsets(cmd_flags):
    """v850 gas silently truncates load/store offsets above 16 bits: compile to assembler text and refuse any such offset."""
    import re
    s = subprocess.check_output([BIN + "v850-elf-gcc.exe"] + cmd_flags + ["-S", "-o", "-", os.path.join(SRC, "mk35_v3b_shim.c")]).decode()
    n = 0
    for m in re.finditer(r"^\s*(?:ld|st|sld|sst|set1|clr1|tst1|not1)\S*\s+(.*)$", s, re.M):
        for d in re.findall(r"(-?(?:0x)?[0-9a-fA-F]+)\[", m.group(1)):
            n += 1
            assert -32768 <= int(d, 0) <= 32767, "offset does not fit 16 bits: " + m.group(0)
    assert n > 1000, "offset check found only %d instructions" % n
    return n


def compile_shim(fault_inject, tag):
    elf = os.path.join(BUILD, tag + ".elf")
    cmd = [BIN + "v850-elf-gcc.exe"] + CFLAGS + ["-DMK35_FAULT_INJECT=%d" % int(fault_inject), "-DV2C_DBG_ID=0x%Xu" % V2C_DBG_ID, "-I", SRC,
           os.path.join(SRC, "mk35_v3b_shim.c"), "-T", os.path.join(SRC, "linker_v3b.ld"), "-Wl,--gc-sections", "-o", elf]
    subprocess.check_call(cmd)
    print("   16-bit offset check: %d loads/stores OK" % check_offsets(CFLAGS + ["-DMK35_FAULT_INJECT=%d" % int(fault_inject), "-DV2C_DBG_ID=0x%Xu" % V2C_DBG_ID, "-I", SRC]))
    binf = os.path.join(BUILD, tag + ".code.bin")
    subprocess.check_call([BIN + "v850-elf-objcopy.exe", "-O", "binary", "-j", ".text", elf, binf])
    dis = subprocess.check_output([BIN + "v850-elf-objdump.exe", "-d", "-t", elf]).decode()
    with open(os.path.join(BUILD, tag + ".dis.txt"), "w") as f:
        f.write(dis)
    syms, sizes = {}, {}
    for l in subprocess.check_output([BIN + "v850-elf-nm.exe", "-S", elf]).decode().splitlines():
        p = l.split()
        if len(p) == 4:
            syms[p[3].lstrip('_')] = int(p[0], 16)
            sizes[p[3].lstrip('_')] = int(p[1], 16)
        elif len(p) == 3:
            syms[p[2].lstrip('_')] = int(p[0], 16)
    sec = subprocess.check_output([BIN + "v850-elf-objdump.exe", "-h", elf]).decode()
    return open(binf, "rb").read(), syms, sizes, sec, dis


def max_stack_frame(dis):
    import re
    best = 0
    for m in re.finditer(r"\badd(?:i)?\s+-(\d+|0x[0-9a-f]+),\s*sp", dis):
        v = int(m.group(1), 0)
        best = max(best, v)
    return best


def ranges(idx):
    out = []
    for i in idx:
        if out and out[-1][1] == i:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return out


def v2b_rom():
    sys.path.insert(0, os.path.join(REPO, "sim"))
    from virtual_ipma import parse_vbf
    bl = parse_vbf(V2B_VBF)
    assert len(bl) == 1 and bl[0][0] == BASE and len(bl[0][1]) == APP_END - BASE
    return bl[0][1]


def build_image(flavour):
    os.makedirs(BUILD, exist_ok=True)
    fault_inject = flavour == "fault_inject"
    tag = "v3b_mk35_" + flavour
    stock = open(STOCK, "rb").read()
    assert len(stock) == APP_END - BASE
    assert zlib.crc32(stock[:-4]) & 0xFFFFFFFF == 0xE076C33C == struct.unpack_from("<I", stock, len(stock) - 4)[0]
    code, syms, sizes, sec, dis = compile_shim(fault_inject, tag)
    assert CAVE + len(code) <= CAVE_END, "code overflows cave"
    for line in sec.splitlines():
        p = line.split()
        if len(p) >= 4 and p[1] in (".data", ".bss"):
            assert int(p[2], 16) == 0, "unexpected %s content" % p[1]
    g, gsz = syms["g_gate"], sizes.get("g_gate", 0)
    assert gsz > 0 and GATE_RAM[0] <= g and g + gsz <= GATE_RAM[1], (hex(g), gsz)
    for lo, hi, name in RAM_FORBIDDEN:
        assert g + gsz <= lo or g >= hi, "g_gate overlaps %s" % name
    for n in ("rx_gate_c", "tx_gate_c", "lca_v3b_step", "align_read_c"):
        assert CAVE <= syms[n] < CAVE + len(code), n
    cave = stock[o(CAVE):o(CAVE_END)]
    assert cave == b"\x40\x00" * (len(cave) // 2), "cave is not pure 40 00 fill"

    rom = bytearray(stock)
    rom[o(CAVE):o(CAVE) + len(code)] = code
    allowed = {"cave": set(range(o(CAVE), o(CAVE) + len(code)))}
    hk = set()
    for pc, tgt, sym in HOOKS:
        assert stock[o(pc):o(pc) + 4] == enc_jarl(pc, tgt), "stock bytes at 0x%X are not jarl 0x%X" % (pc, tgt)
        rom[o(pc):o(pc) + 4] = enc_jarl(pc, syms[sym])
        hk |= set(range(o(pc), o(pc) + 4))
    allowed["hooks"] = hk
    if flavour in ("unified", "fault_inject"):
        assert struct.unpack_from("<I", stock, o(RX_TABLE))[0] == 0x04BF
        rx = set()
        for i, cid in enumerate(MK35_IDS, start=1):
            a = o(RX_TABLE + 4 * i)
            assert struct.unpack_from("<I", stock, a)[0] < 0x800, "slot %d is not a plain std ID" % i
            struct.pack_into("<I", rom, a, cid)
            rx |= set(range(a, a + 4))
        allowed["CanRxId0[1..22]"] = rx
        sc = set()
        for idx, (orl, omd, nrl, nmd) in SCHED.items():
            assert stock[o(RELOAD_TBL) + idx] == orl and stock[o(MDT_TBL) + idx] == omd, "sched idx %d old values differ" % idx
            rom[o(RELOAD_TBL) + idx] = nrl
            rom[o(MDT_TBL) + idx] = nmd
            sc |= {o(RELOAD_TBL) + idx, o(MDT_TBL) + idx}
        allowed["TX schedule reload/MDT"] = sc
    # Update F188 SW part number (N1BT-14F397-AA -> N1BT-14F397-AZ)
    assert rom[o(SW_PART_ADDR):o(SW_PART_ADDR) + len(SW_PART_OLD)] == SW_PART_OLD, "F188 string mismatch at 0x28FF1F"
    rom[o(SW_PART_ADDR):o(SW_PART_ADDR) + len(SW_PART_NEW)] = SW_PART_NEW
    allowed["F188 SW part number @0x28FF1F"] = set(range(o(SW_PART_ADDR), o(SW_PART_ADDR) + len(SW_PART_NEW)))
    # V3B = V3A + lane display / LCA switch / hands-on logic: outside the code cave, the hook targets and the last letter of the
    # part number every byte of the app must equal the tested V3A image
    prev = os.path.join(BUILD, "v3a_mk35_%s.bin" % flavour)
    if os.path.exists(prev):                       # regression check against the previous version
        z = open(prev, "rb").read()
        new = set(range(o(CAVE), o(CAVE_END))) | allowed["hooks"] | {o(SW_PART_ADDR) + 13}
        dz = [hex(i + BASE) for i in range(len(rom) - 4) if rom[i] != z[i] and i not in new]
        assert not dz, "differs from V3A outside the code cave: %s" % dz[:10]
    crc = zlib.crc32(bytes(rom[:-4])) & 0xFFFFFFFF
    struct.pack_into("<I", rom, len(rom) - 4, crc)
    allowed["app CRC32 @0x28FFFC"] = set(range(len(rom) - 4, len(rom)))

    # ---- build-time assertions
    assert struct.unpack_from("<I", rom, o(RX_TABLE))[0] == 0x04BF, "CanRxId0[0] changed"
    for lo, hi, name in UNTOUCHED:
        assert rom[o(lo):o(hi)] == stock[o(lo):o(hi)], "%s (0x%X) changed" % (name, lo)
    if os.path.exists(V2B_VBF):                    # regression check against the first bench-proven version
        v2b = v2b_rom()
        h3f2_sched = {o(RELOAD_TBL) + 0, o(MDT_TBL) + 0}
        rx_changed = {0x1B870, 0x1B871, 0x1B894, 0x1B895}  # slot 13 (0x218->0x2D0) and slot 22 (0x040->0x150)
        for k in ("hooks", "CanRxId0[1..22]", "TX schedule reload/MDT"):
            for i in allowed.get(k, ()):
                assert k == "hooks" or i in h3f2_sched or (i + BASE) in rx_changed or rom[i] == v2b[i], "%s byte 0x%X differs from the V2B VBF" % (k, i + BASE)
        for i in range(len(rom) - 4):
            if not (o(CAVE) <= i < o(CAVE_END)) and i not in allowed["hooks"] and i not in allowed["F188 SW part number @0x28FF1F"] and i not in h3f2_sched:
                assert rom[i] == v2b[i] or (i + BASE) in rx_changed, "byte 0x%X differs from the V2B VBF outside allowed" % (i + BASE)
    all_allowed = set().union(*allowed.values())
    diffs = [i for i in range(len(rom)) if rom[i] != stock[i]]
    bad = [hex(d + BASE) for d in diffs if d not in all_allowed]
    assert not bad, "unexpected modified bytes: %s" % bad[:10]
    assert zlib.crc32(bytes(rom[:-4])) & 0xFFFFFFFF == struct.unpack_from("<I", rom, len(rom) - 4)[0], "bad CRC"
    rep = []
    for lo, hi in ranges(diffs):
        cat = [k for k, v in allowed.items() if lo in v]
        rep.append(dict(lo="0x%06X" % (lo + BASE), hi="0x%06X" % (hi - 1 + BASE), n=hi - lo, what=cat[0] if cat else "?"))
    out = os.path.join(BUILD, tag + ".bin")
    open(out, "wb").write(rom)
    json.dump(syms, open(os.path.join(BUILD, tag + ".sym.json"), "w"), indent=1)
    info = dict(flavour=flavour, code_bytes=len(code), cave="0x%X..0x%X" % (CAVE, CAVE + len(code) - 1),
                g_gate="0x%X" % g, g_gate_size=gsz, g_gate_end="0x%X" % (g + gsz - 1), lca_off="0x%X" % (syms["g_gate"]),
                rx_gate_c="0x%X" % syms["rx_gate_c"], tx_gate_c="0x%X" % syms["tx_gate_c"], align_read_c="0x%X" % syms["align_read_c"], lca_v3b_step="0x%X" % syms["lca_v3b_step"],
                app_crc32="0x%08X" % crc, dbg_id="0x%03X" % V2C_DBG_ID, diff_bytes=len(diffs), diff_ranges=rep, max_stack_frame=max_stack_frame(dis),
                sha256=__import__("hashlib").sha256(bytes(rom)).hexdigest())
    json.dump(info, open(os.path.join(BUILD, tag + ".diff.json"), "w"), indent=1)
    print("%s: code=%d B, g_gate=0x%X..0x%X (%d B), %d diff bytes in %d ranges, app CRC32=0x%08X, max stack frame %d B" % (
        os.path.basename(out), len(code), g, g + gsz - 1, gsz, len(diffs), len(rep), crc, info["max_stack_frame"]))
    for r in rep:
        if r["what"] != "cave":
            print("   %s..%s (%d B) %s" % (r["lo"], r["hi"], r["n"], r["what"]))
    return out


if __name__ == "__main__":
    fl = sys.argv[1:] or ["unified", "fault_inject"]
    for f in fl:
        build_image(f)
    assert not glob.glob(os.path.join(BUILD, "*.vbf")) and not glob.glob(os.path.join(BUILD, "*.VBF"))
    print("build OK (no .VBF written)")
