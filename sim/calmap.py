"""IPMA calibration lookup: retention-RAM address (0xFEF0xxxx) -> flash value in the SWP2 cal file.

Block table taken from Track 4 (RE_TRACK4_CALIBRATIONS/autocode_part{1,2}_map.json): each autocode
calibration block is copied flash -> RAM by FUN_0009c0de.  Blocks with several variants/profiles
(BLK_01: 12 variants, BLK_10: 4 profiles, BLK_27: 8 records) are read at variant 0 unless told otherwise.

usage (python):
    from calmap import Cal
    c = Cal()
    c.f32(0xFEF02A60)            # -> float
    c.u8(0xFEF02AAC, n=10)       # -> list
    c.where(0xFEF02A60)          # -> (block, flash_addr)
CLI:  python calmap.py 0xFEF02A60 [f32|u8|u16|u32|s16|s32] [count] [variant]
"""
import json, struct, sys
import os
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CAL_BIN = os.path.join(REPO, "private", "JX7T-14F398-AL_b0_00290000.bin")
CAL_BASE = 0x00290000
T4 = os.path.join(REPO, "sim")


class Cal:
    def __init__(self):
        self.d = open(CAL_BIN, 'rb').read()
        self.blocks = []
        for fn in ('autocode_part1_map.json', 'autocode_part2_map.json'):
            j = json.load(open(T4 + '/' + fn, encoding='utf-8'))
            for name, b in j['blocks'].items():
                if not b.get('ram_start'):
                    continue
                self.blocks.append((int(b['ram_start'], 16), int(b['size_bytes']), int(b['flash_start'], 16), name))
        self.blocks.sort()

    def where(self, ram, variant=0):
        for rs, sz, fs, name in self.blocks:
            if rs <= ram < rs + sz:
                return name, fs + (ram - rs) + variant * sz
        return None, None

    def raw(self, ram, n, variant=0):
        name, fl = self.where(ram, variant)
        if fl is None:
            raise KeyError('0x%08X not in a known calibration block' % ram)
        o = fl - CAL_BASE
        return self.d[o:o + n]

    def _get(self, ram, fmt, n, variant):
        sz = struct.calcsize(fmt)
        v = [struct.unpack('<' + fmt, self.raw(ram + i * sz, sz, variant))[0] for i in range(n)]
        return v[0] if n == 1 else v

    def f32(self, ram, n=1, variant=0): return self._get(ram, 'f', n, variant)
    def u8(self, ram, n=1, variant=0): return self._get(ram, 'B', n, variant)
    def u16(self, ram, n=1, variant=0): return self._get(ram, 'H', n, variant)
    def u32(self, ram, n=1, variant=0): return self._get(ram, 'I', n, variant)
    def s16(self, ram, n=1, variant=0): return self._get(ram, 'h', n, variant)
    def s32(self, ram, n=1, variant=0): return self._get(ram, 'i', n, variant)


if __name__ == '__main__':
    c = Cal()
    if len(sys.argv) < 2:
        for rs, sz, fs, name in c.blocks:
            print('%s ram 0x%08X..0x%08X flash 0x%08X size %d' % (name, rs, rs + sz, fs, sz))
        sys.exit(0)
    ram = int(sys.argv[1], 16)
    typ = sys.argv[2] if len(sys.argv) > 2 else 'f32'
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    var = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    print(c.where(ram, var)[0], '0x%08X' % c.where(ram, var)[1], getattr(c, typ)(ram, n, var))
