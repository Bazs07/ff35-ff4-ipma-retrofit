"""V3B part H: start angle the camera hands to the vision processor (EyeQ). REAL images (V2Z, V3B) and the stock message builder
0x5207E -> 0x9CB58 / 0x8A6B2 -> serializer 0x530FC, in the RH850 emulator, with the 1285 mm and the 1418 mm calibration.
 h1 donor angle -> nominal;  h2 threshold sweep on every tenth pixel and the edges, several vehicle rows;  h3 good angle: message bit-identical to V2Z
 h4 full chain: donor angle -> nominal start -> self-calibration result stored by stock code -> next start uses the learned angle
 h5 the stored record is never written by the start path; stack use;  h6 both hooks are needed (negative control)"""
import hashlib, json, os, random, struct, sys, time
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
REPO = os.path.dirname(HERE); BUILD = os.path.join(REPO, "build"); IMG = os.path.join(BUILD, "v3b_mk35_unified.bin")
VBF = {1285: os.path.join(REPO, "private", "JX7T-14F398-AL_MK35_LCA_H1285.VBF"), 1418: os.path.join(REPO, "private", "JX7T-14F398-AL_MK35_LCA.VBF")}
STOCK = open(os.path.join(REPO, "private", "N1BT-14F397-AA_b0_00010000.bin"), "rb").read()
PX, D, LIM = 24.615385, 57.29583, 30
SITES = (0x9CBE4, 0x8A6CA)
FD09 = bytes.fromhex("FB030001FB140002")                                # the car's module 2, backup of 12-20
DE00 = bytes.fromhex("04079DDAA9101AA5366855")                          # vehicle bytes only, no VIN


def K(n): return struct.unpack_from("<I", STOCK, 0x31B0 + n * 0x28)[0]


_cal = {}
def cal(h):
    if h not in _cal:
        from virtual_ipma import parse_vbf
        _cal[h] = next(d for a, d in parse_vbf(VBF[h]) if a == 0x290000)
    return _cal[h]


def nominal(h, row): return struct.unpack_from("<i", cal(h), 0x10000 + row * 0x88 + 0xBC)[0] / 65536


def crc16(d, c=0xFFFF):
    for x in d:
        c ^= x << 8
        for _ in range(8): c = (c << 1 ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
    return c


class Crc:                                                              # RH850 data CRC unit used by the record manager (0x315F8)
    def __init__(self): self.c = 0xFFFF; self.n = 0
    def read(self, a, n): return self.c if a & 0xFF == 4 else 0
    def write(self, a, n, v):
        if a & 0xFF == 4: self.c = v & 0xFFFF
        elif a & 0xFF == 0: self.c = crc16([v & 0xFF], self.c); self.n += 1


class Cam:
    def __init__(self, ver, h=1285, row=7, patch=None):
        import test_v3b_lca as T
        self.L = T.Loop(ver); b = self.b = self.L.b; self.h = h; self.crc = Crc(); b.add_device(0xFFF70000, 0xFFF70100, self.crc); b.load_flash(0x290000, cal(h))
        for pc, by in (patch or {}).items(): b.load_flash(pc, by)
        b.poke(K(1) + 0x2E, DE00[:1]); b.poke(K(1) + 0x3F, bytes([row])); b.poke(K(1) + 8, struct.pack("<HH", 787, 787)); b.poke(0xFEBD0844, bytes(4))
        b.poke(0xFEBD30DC, struct.pack("<I", 2)); b.poke(0xFEBD2B54, struct.pack("<I", 2)); self.minsp = None

    def rec(self, pitch, yaw, flag, tac, state=3):
        b = self.b; b.poke(K(9), bytes(0x7C)); b.poke(K(9) + 8, struct.pack("<Ihh", state, pitch, yaw)); b.poke(K(9) + 0x10, FD09); b.poke(K(9) + 0x19, bytes([flag])); b.poke(K(9) + 0x1C, struct.pack("<b", tac)); self.seal()

    def seal(self):                                                     # valid RAM + shadow copy, unlocked, as after a normal start
        b = self.b; d = b.peek(K(9), 0x7C); h, _, sh, sd = struct.unpack_from("<4I", STOCK, 0x31AC + 9 * 0x28)
        b.poke(sd, d); b.poke(h + 4, struct.pack("<H", crc16(d))); b.poke(sh + 4, struct.pack("<H", crc16(d))); b.poke(0xFEBE448C + 9 * 8, struct.pack("<I", 0x58585858))

    def call(self, pc, *r, stk=(), stop=()):
        L = self.L; q = L.q; q.stop_pcs = {L.U.SENT} | set(stop); q.reset_state(pc); q.R[3] = 0xFEBEEF00 - 0x40; q.R[31] = L.U.SENT
        for i, v in enumerate(r): q.R[6 + i] = v
        for i, v in enumerate(stk): self.b.poke(q.R[3] + 4 * i, struct.pack("<I", v))
        q.run(400000); s = q.stop_reason; q.stop_pcs = L.stubs; assert "stop_pc" in str(s), (hex(pc), s)

    def start(self):
        b = self.b; k = b.peek(K(9), 0x7C), b.peek(K(1), 0x80)
        self.call(0x5207E); hd = 0xFEBEE000; keep = b.peek(hd, 8); b.poke(hd, bytes([3, 1, 0x80, 0x55]) + struct.pack("<I", 0x12A))
        self.call(0x530FC, hd, 0xFEBE4C78, 0xFEBE4C64, 0xFEBE4C28, stk=(0xFEBE4C24,), stop=(0x53696,)); b.poke(hd, keep)
        assert (b.peek(K(9), 0x7C), b.peek(K(1), 0x80)) == k, "stored record changed by the start path"
        m = bytearray(b.peek(0xFEBD2B68, 0x13C)); m[4] = 0; return bytes(m)                       # [4] = message counter


def angle(m):                                                                                     # what the EyeQ start code 0xC61ADAF4 takes
    return struct.unpack_from("<h", m, 0x98)[0] / PX if m[0xA0] else struct.unpack_from("<f", m, 0xC8)[0] * D


def h1(h):
    a, z = Cam("v3b", h), Cam("v2z", h); n = 0; o = []
    for p, y, t in ((30, -8, 20), (12, -8, 3), (31, 40, 20), (120, 0, 80), (-120, 5, -80), (18, 0, 12), (-44, 0, -29)):
        a.rec(p, y, 1, t); z.rec(p, y, 1, t); ma, mz = a.start(), z.start(); far = abs(p - int(nominal(h, 7) * 1410)) > LIM; n += 1
        z.rec(p, y, 0, t); assert not far or (ma == z.start() and ma[0xA0] == 0 and abs(angle(ma) - nominal(h, 7) * D / 1) < .3), (p, angle(ma))
        assert far or ma == mz; assert mz[0xA0] == 1
        assert ma[0xD0:0xD2] == mz[0xD0:0xD2] == struct.pack("<H", h), ma[0xD0:0xD2].hex()
        o.append("%+.2f->%+.2f" % (angle(mz), angle(ma)))
    return "h1 cal %d: start angle V2Z -> V3B: %s; far ones = stock 'not calibrated' message, height %d mm" % (h, ", ".join(o), h), n


def h2(h):
    r = random.Random(h); c = Cam("v3b", h); n = 0; kept = []
    for row in (7, 0, 10, 16, 38):
        c.b.poke(K(1) + 0x3F, bytes([row])); nom = int(nominal(h, row) * 1410)
        for p in sorted(set(range(-130, 131, 10)) | {nom + s * (LIM + e) for s in (1, -1) for e in (-1, 0, 1, 2)}):
            for f in (1, 0) if p % 20 == 0 else (1,):
                c.rec(p, r.randrange(-60, 61), f | r.randrange(128) * 2, r.randrange(-30, 40)); g = c.start()[0xA0]; n += 1
                assert bool(g) == bool(f and abs(p - nom) <= LIM), (row, p, f, nom, g)
                if row == 7 and g: kept.append(p)
    return "h2 cal %d: %d cases, kept range of the car's row %+d..%+d px = %+.2f..%+.2f deg" % (h, n, min(kept), max(kept), min(kept) / PX, max(kept) / PX), n


def h3(h):
    r = random.Random(3 + h); a, z = Cam("v3b", h), Cam("v2z", h); n = 0
    for _ in range(40):
        nom = int(nominal(h, 7) * 1410); v = (nom + r.randrange(-LIM, LIM + 1), r.randrange(-60, 61), r.randrange(256), r.randrange(-40, 40), r.choice((0, 1, 3, 4)))
        a.rec(*v); z.rec(*v); assert a.start() == z.start(), v; n += 1
    return "h3 cal %d: %d messages with a good or an unset stored angle bit-identical to V2Z" % (h, n), n


def h4(h):
    """0x89F26 = stock task that stores the EyeQ self-calibration result (message 0xA1: +0x12 valid, +0x18 pitch, +0x1A yaw, absolute px)"""
    import test_v3b_debug as G
    c = Cam("v3b", h); d = G.Cam.__new__(G.Cam); d.L, d.U, d.b, d.sym, d.cnt = c.L, c.L.U, c.b, dict(c.L.U.SYM), {0xA1: 0}; o = []; n = 0
    c.b.poke(0xFEBD2CAC, struct.pack("<I", 2))
    for learned in (-8, 3, 16, -30):
        c.rec(30, -8, 1, 20); m = c.start(); assert m[0xA0] == 0
        a1 = bytearray(0x40); a1[0x12] = 1; a1[0x18:0x1C] = struct.pack("<hh", learned, -6)
        d.eyeq(0xA1, bytes(a1)); c.call(0x89F26)
        assert c.crc.n >= 0x7C, "record checksum not exercised"
        got = struct.unpack("<hh", c.b.peek(K(9) + 0xC, 4)), c.b.peek(K(9) + 0x19, 1)[0] & 1
        assert got == ((learned, -6), 1), ("stored", got, learned)
        hp = struct.unpack_from("<I", STOCK, 0x31AC + 9 * 0x28)[0]; assert c.b.peek(hp + 4, 2) == struct.pack("<H", crc16(c.b.peek(K(9), 0x7C))), "stored record checksum"
        m = c.start(); assert m[0xA0] == 1 and struct.unpack_from("<hh", m, 0x98) == (learned, -6), (m[0xA0], m[0x98:0x9C].hex()); n += 1
        o.append("%+.2f" % (learned / PX))
    return "h4 cal %d: donor +1.22 -> nominal start -> learned %s deg stored by stock code -> next start uses exactly that" % (h, ", ".join(o)), n


def h5(_):
    rom, z = open(IMG, "rb").read(), open(os.path.join(BUILD, "v3a_mk35_unified.bin"), "rb").read(); s = json.load(open(IMG[:-4] + ".sym.json")); e = s["align_read_c"]
    ea = json.load(open(os.path.join(BUILD, "v3a_mk35_unified.sym.json")))["align_read_c"]
    df = [i + 0x10000 for i in range(len(rom)) if rom[i] != z[i]]; ok = lambda a: 0x180000 <= a < 0x28FF00 or any(p <= a < p + 4 for p in SITES + (0x59694, 0x58F26, 0x59B26)) or a == 0x28FF2C or a >= 0x28FFFC
    assert df and all(map(ok, df)), [hex(a) for a in df if not ok(a)][:5]
    assert rom[e - 0x10000:e - 0x10000 + 0x90] == z[ea - 0x10000:ea - 0x10000 + 0x90], "align_read_c differs from V3A"
    use = {}
    for v in ("v2z", "v3b"):
        c = Cam(v); c.rec(30, -8, 1, 20); q = c.L.q; lo = [q.R[3]]; b = c.b; b.poke(0xFEBEE800, b"\xA5" * 0x600); c.start()
        m = b.peek(0xFEBEE800, 0x600); use[v] = 0x600 - next(i for i, x in enumerate(m) if x != 0xA5)
    assert use["v3b"] - use["v2z"] <= 64, use
    return "h5 differs from V3A only inside the code cave, in the hook targets, part number, CRC (%d bytes); align_read_c is byte-identical; deepest stack of the start path V2Z %d B, V3B %d B" % (len(df), use["v2z"], use["v3b"]), len(df)


def h6(_):
    o = []
    for pc in SITES:                                                                               # one hook put back to stock: donor angle must leak through
        c = Cam("v3b", patch={pc: STOCK[pc - 0x10000:pc - 0x10000 + 4]}); c.rec(30, -8, 1, 20); m = c.start(); o.append(angle(m)); assert abs(angle(m) - nominal(1285, 7) * D) > 1, (hex(pc), angle(m))
    return "h6 negative control: with only one of the two hooks the start angle is still wrong (%s deg)" % ", ".join("%+.2f" % x for x in o), 2


JOBS = [(f, h) for f in (h1, h2, h3, h4) for h in (1285, 1418)] + [(h5, 0), (h6, 0)]


def go(j):
    try: return (True,) + j[0](j[1])
    except Exception as x:
        import traceback; return False, "%s(%s) FAIL %r\n%s" % (j[0].__name__, j[1], x, traceback.format_exc()[-900:]), 0


def main():
    t0 = time.time(); sys.stdout.reconfigure(encoding="utf-8")
    with Pool(5) as p: R = p.map(go, JOBS, chunksize=1)
    for ok, s, n in R: print("OK  " if ok else "FAIL", s, "(%d)" % n)
    ok = all(r[0] for r in R); print("part H: %d/%d, %.0f s" % (sum(r[0] for r in R), len(R), time.time() - t0))
    json.dump(dict(status="PASS" if ok else "FAIL", img_sha256=hashlib.sha256(open(IMG, "rb").read()).hexdigest(), cal_sha256={str(h): hashlib.sha256(open(p, "rb").read()).hexdigest() for h, p in VBF.items()},
                   results=[(r[0], r[1]) for r in R]), open(os.path.join(BUILD, "v3b_test_h.json"), "w"), indent=1)
    return ok


if __name__ == "__main__": sys.exit(not main())
