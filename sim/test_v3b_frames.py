"""V3B part E: 0x298 / 0x296 / 0x29A content, shim machine code in the RH850 emulator.
 e1 stock code: 0x3D8 b5 packers -> shim 0x298 b5;  e2 stock code: 0x3D7 confidence table and mode with the shim's GGCC
 e3 all 256 x 2 Driver Alert inputs;  e4 scenes (lead / oncoming / both);  e5 random scenes vs. an independent float model
 e6 V2Z vs V3B differential: every frame bit-identical, 0x6CB too;  e7 TTC marker"""
import json, math, os, random, struct, sys, time
from multiprocessing import Pool
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(REPO, "sim")]
BUILD = os.path.join(REPO, "build")
H = dict(h3D9=3, h3D7=4, h3D4=5, h3C2=8, h3C1=9, h3D8=11, h3CD=12)
SRC_LEN = 8


class Rig:
    def __init__(self, ver, kmh=80.0, das_sw=1, day=0, real_stock=False):
        from rh850_core import Bus, CPU
        import test_v3b_unit as U
        self.U = U
        img = os.path.join(BUILD, "%s_mk35_unified.bin" % ver)
        self.sym = json.load(open(img[:-4] + ".sym.json")); self.rom = open(img, "rb").read()
        self.b = Bus(); self.rs = U.SimpleMMIO(); self.b.add_device(0xFFD00000, 0xFFD02000, self.rs)
        self.b.load_flash(0x10000, self.rom)
        self.c = CPU(self.b); self.c.stop_pcs = {U.SENT, U.STOCK_RX_COMMON, U.STOCK_RX_IND, U.STOCK_TX_HW, U.STOCK_GET_PSW}
        self.b.poke(0xFEBEE000, b"\x40\x00" * 512)
        self.t = 3000; self.kmh, self.das_sw, self.day = kmh, das_sw, day
        self.tick(0)

    def tick(self, dt=20):
        U = self.U; U.SYM = self.sym; self.t += dt; U.set_time(self.b, self.t)
        c8 = bytearray(U.make_0c8()); c8[0] = 0x10 if self.day else 0; c8[3] |= self.das_sw << 1
        for i, d in ((0x0C8, bytes(c8)), (0x160, U.make_160(self.kmh)), (0x150, bytes([0, 0, 0x40, 0, 0, 0, 0, 0])), (0x080, b"\0\0")):
            U.inject_rx(self.c, self.b, 0, i, d)

    def put(self, name, d):
        self.b.poke(self.U.get_tx_buf_addr(self.b, H[name]), bytes(d))

    def tx(self, name):
        self.U.SYM = self.sym
        return self.U.tx_call(self.c, self.b, self.rs, H[name])

    def f298(self):
        i, d = self.tx("h3D4"); assert i == 0x298; return d

    def f29a(self):
        i, d = self.tx("h3C1"); assert i == 0x29A; return d


def enc_3d7(dist=102.2, conf=0, cls=0, lat=25.5, ttc=126, vrel=0.0):
    d = int(round(dist * 10)); y = int(round(lat * 10)) + 255; v = int(round(vrel * 10)) + 1021
    y = max(0, min(511, y)); o = [0] * 8
    o[0] = d >> 2; o[1] = (d & 3) << 6 | (cls & 15) << 2 | conf & 3; o[3] = ttc & 127
    o[4] = v >> 2; o[5] = (v & 3) << 6 | y >> 3; o[6] = (y & 7) << 5
    return bytes(o)


def enc_zone(left, right, low=-0.5, dl=3, dr=3):
    A = int(round((left + 20) / .02)); C = int(round((right + 20) / .02)); B = int(round((low + 8) / .02))
    return bytes([A >> 3, (A & 7) << 5 | 1 << 1 | B >> 8, B & 255, C >> 3, (C & 7) << 5, 0, 0, dl << 4 | dr])


NOZONE = bytes([0xFF, 0xC1, 0xFE, 0xFF, 0xDF, 0xEF, 0xF0, 0xFF])
D9_GF = bytes([0, 0, 0, 1 << 2, 0, 0, 0, 0])


def merged(p, q):
    l, r = max(p, q, key=lambda c: c[0]), min(p, q, key=lambda c: c[1])
    return l[0], r[1], l[2], r[2]


def enum_dist(m):
    return sum(m >= x for x in (15, 25, 50, 75, 100, 125, 150, 175, 200, 300, 400, 500, 600, 700, 800))


def car(x, y, w=1.8):                                                 # vehicle seen by the camera -> border left, right [deg], enum
    f = lambda v: max(-19.9, min(20.8, math.degrees(math.atan2(v, x))))      # 0x3D4 border range
    return f(y + w / 2), f(y - w / 2), enum_dist(x)


def das_ref(b, sw):
    if not sw: return 0x28
    st, w, l = b >> 6, b >> 3 & 3, b & 7
    return (0 if w == 3 or st == 0 else w) << 6 | (l if 1 <= l <= 5 else 5) << 3 | st << 1 | 1


def e1(_):
    """REAL stock setters write 0x3D8 b5, shim converts"""
    r = Rig("v3b"); U = r.U; n = 0; buf = U.get_tx_buf_addr(r.b, H["h3D8"]); seen = {}
    r.c.stop_pcs = {U.SENT, U.STOCK_RX_COMMON, U.STOCK_RX_IND, U.STOCK_TX_HW, U.STOCK_GET_PSW}
    def stock(pc, v):
        r.c.reset_state(pc); r.c.R[3] = U.SP; r.c.R[6] = v; r.c.R[31] = U.SENT; r.c.run(200000)
        while r.c.stop_reason == ("stop_pc", U.STOCK_GET_PSW): r.c.R[10] = 0; r.c.pc = r.c.R[31]; r.c.run(200000)
        assert r.c.stop_reason == ("stop_pc", U.SENT), (r.c.stop_reason, hex(r.c.pc))
    for st in range(4):
        for w in range(3):
            for l in range(1, 6):
                stock(0x6237E, st); stock(0x622D4, w); stock(0x6227E, l)
                raw = r.b.peek(buf, 8)[5]
                assert raw == st << 6 | w << 3 | l, "stock 0x3D8 b5 layout: %02X" % raw
                got = r.f298()[5]; assert got == das_ref(raw, 1); seen[(st, l, w)] = got; n += 1
    # every value seen from the factory camera in the car (2026-12-23) must be reproducible from the matching state
    fac = {(1, 5, 0): 0x2B, (1, 3, 0): 0x1B, (3, 5, 0): 0x2F, (3, 4, 0): 0x27, (3, 3, 0): 0x1F, (2, 5, 0): 0x2D, (2, 4, 0): 0x25}
    assert all(seen[k] == v for k, v in fac.items())
    return "e1 stock 0x3D8 packers -> 0x298 b5", n


def e2(_):
    """REAL stock FUN_000e2f0e: level -> confidence; FUN_000e8042: which config byte unlocks the fused mode"""
    from calmap import Cal
    from rh850_core import Bus, CPU
    SENT = 0x280000; c = Cal(); rom = open(os.path.join(BUILD, "v3b_mk35_unified.bin"), "rb").read()
    def mk():
        b = Bus(); b.load_flash(0x10000, rom); p = CPU(b); p.stop_pcs = {SENT}
        for rs, sz, fs, n in c.blocks: b.poke(rs, c.d[fs - 0x290000:fs - 0x290000 + sz])
        return b, p
    def call(b, p, pc):
        p.reset_state(pc); p.R[3] = 0xFEBEEF00; p.R[31] = SENT; p.run(400000); assert p.stop_reason == ("stop_pc", SENT)
    conf = []
    for lv in range(7):
        b, p = mk(); b.poke(0xFEBDC0B4, struct.pack("<f", float(lv))); b.poke(0xFEBDC0E8, b"\x01"); b.poke(0xFEBDC0E9, b"\x01")
        call(b, p, 0xE2F0E); conf.append(b.peek(0xFEBD861C, 1)[0])
    assert conf == [0, 1, 1, 2, 2, 3, 0], conf
    mode = {}
    for cfg in (0, 1, 2, 3, 4):
        b, p = mk(); b.poke(0xFEBDE6E5, bytes([cfg])); b.poke(0xFEBEB815, b"\x01")
        for _k in range(400): call(b, p, 0xE8042)
        mode[cfg] = b.peek(0xFEBD875A, 1)[0]
    assert mode[3] == 2 and all(mode[k] == 1 for k in (0, 1, 2, 4)), mode
    return "e2 stock confidence table %s, mode by config %s" % (conf, mode), 7 + 5


def e3(_):
    n = 0
    for sw in (0, 1):
        r = Rig("v3b", das_sw=sw)
        for z in (NOZONE, enc_zone(-2, -3)):
            r.put("h3D4", z)
            for v in range(256):
                r.put("h3D8", [0, 0, 0, 0, 0, v, 0, 0])
                assert r.f298()[5] == das_ref(v, sw), (sw, v); n += 1
    return "e3 Driver Alert 256x2, with and without light zone", n


def scene(r, tgt, cars, day=0):
    """one 20 ms step; returns (0x298, 0x29A); the zones vary by 1 LSB so that the frozen-zone watchdog stays quiet"""
    r.tick(); r.put("h3D9", D9_GF); r.put("h3D8", [0] * 8); r.put("h3D7", enc_3d7(**tgt) if tgt else enc_3d7())
    for i, h in enumerate(("h3D4", "h3C1", "h3C2")):
        r.put(h, enc_zone(cars[i][0], cars[i][1], dl=cars[i][2], dr=cars[i][-1]) if i < len(cars) else NOZONE)
    return r.f298(), r.f29a()


def e4(_):
    r = Rig("v3b"); w = Rig("v2w"); out = []
    L = lambda x, y=0., conf=2, v=0., cls=1: dict(dist=x, conf=conf, cls=cls, lat=y, ttc=126, vrel=v)
    S = [("lead 40 m, conf 2", L(40), [car(40, 0)], 6), ("lead 40 m, conf 3", L(40, conf=3), [car(40, 0)], 6),
         ("lead 12 m", L(12), [car(12, .3)], 6), ("lead 75 m, 1 m left", L(75, 1.), [car(75, 1.)], 6),
         ("lead 75 m, lat sign reversed", L(75, -1.), [car(75, 1.)], 6), ("lead in curve 60 m, 3 m left", L(60, 3.), [car(60, 3.)], 6),
         ("lead 40 m, conf 1", L(40, conf=1), [car(40, 0)], 2), ("light only, no target", None, [car(40, 0)], 2),
         ("oncoming only", None, [car(80, 3.5)], 2), ("lead + oncoming 40 m", L(40), [car(40, 0), car(40, 3.5)], 2),
         ("lead + oncoming 80 m", L(40), [car(40, 0), car(80, 3.5)], 2), ("lead + oncoming 200 m", L(40), [car(40, 0), car(200, 3.5)], 2),
         ("lead 75 m + oncoming 300 m", L(75), [car(75, 0), car(300, 3.5)], 2), ("dark lead + oncoming 150 m", L(40), [car(150, 3.5)], 2),
         ("standing target", L(40, v=-22.2), [car(40, 0)], 2), ("target driving toward us", L(40, v=-45.), [car(40, 0)], 2),
         ("pedestrian class", L(40, cls=4), [car(40, 0)], 2), ("nothing", None, [], 9)]
    for n, t, cs, want in S:
        a, b = scene(r, t, cs); a0, _ = scene(w, t, cs); c = a[6] & 15
        prec = b[0] << 8 | b[1]; onc = b[4] << 8 | b[5]
        assert c == want, (n, c, want)
        assert (want == 6) == (prec != 0x8000) and (want == 2) == (onc != 0x8000), (n, b.hex())
        out.append("%-32s V2W %02X -> V3B %02X" % (n, a0[6] & 15, c))
    return "e4 scenes:\n     " + "\n     ".join(out), len(S)


def e5(seed):
    """random scenes vs. independent float model; hard rule: any second car clearly outside the lead's silhouette -> never 06"""
    rnd = random.Random(seed); r = Rig("v3b"); n6 = n = skip = danger = 0
    for _ in range(1500):
        x = rnd.uniform(6, 95); y = rnd.uniform(-4.5, 4.5); conf = rnd.choice((0, 1, 2, 2, 2, 3)); cls = rnd.choice((0, 1, 1, 1, 1, 4))
        v = rnd.uniform(-40, 0); kmh = rnd.uniform(20, 150); r.kmh = kmh; sgn = rnd.choice((1, -1))
        cars = [car(x * rnd.uniform(.85, 1.02), sgn * y)] if rnd.random() < .8 else []
        onc = rnd.random() < .4
        if onc:
            cars.append(car(rnd.uniform(15, 400), rnd.uniform(2.8, 6)))
            if len(cars) == 2 and rnd.random() < .5: cars = [merged(*cars)]       # camera reports both cars as one zone
        a, _b = scene(r, dict(dist=x, conf=conf, cls=cls, lat=y, ttc=126, vrel=v), cars); got = a[6] & 15
        if not cars: assert got in (8, 9); n += 1; continue
        l = max(c[0] for c in cars); q = min(c[1] for c in cars); env = 57.3 / x + 1.; ctr = 57.3 * y / x
        m = max(min(s * ctr + env - l, q - s * ctr + env) for s in (1, -1))
        bk = enum_dist(x); ok = min(min(c[2], c[-1]) for c in cars) >= bk - 1 and max(max(c[2], c[-1]) for c in cars) <= bk and len(cars) == 1
        absv = kmh / 3.6 + v
        if abs(m) < .06 or abs(absv - 2) < .25 or abs(x - 80) < .1 or abs(abs(y) - 4) < .1 or min(abs(x - k) for k in (15, 25, 50, 75)) < .1 or l > 20.7 or q < -19.8:
            skip += 1; continue
        want = 6 if conf >= 2 and cls == 1 and x <= 80 and abs(y) <= 4 and absv > 2 and m > 0 and ok else 2
        assert got == want, (x, y, conf, cls, v, kmh, cars, m, ok, got, want); n += 1; n6 += got == 6
        if onc and got == 6: danger += 1
    return "e5 random seed %d: %d checked, %d preceding, %d skipped at limits, %d x 06 with an oncoming car present" % (seed, n, n6, skip, danger), n


def e8(x):
    """grid: lead + oncoming car, as two zones and merged into one"""
    r = Rig("v3b"); bad = [[], []]; hid = n = 0
    for y in (-1.5, -.8, 0., .8, 1.5):
        for xo in (10, 15, 20, 30, 40, 50, 60, 70, 80, 100, 125, 150, 200, 300):
            for yo in (2.8, 3.5, 4.5):
                for m in (0, 1):
                    p, q = car(x, y), car(xo, yo); n += 1
                    a, _ = scene(r, dict(dist=x, conf=2, cls=1, lat=y, ttc=126, vrel=0.), [merged(p, q)] if m else [p, q])
                    if a[6] & 15 != 6: continue
                    out = max(q[0] - p[0], p[1] - q[1])                    # how far the oncoming car sticks out of the lead's silhouette
                    if m and xo > x and out <= 0: hid += 1; continue       # fully occluded by the lead
                    bad[m].append((x, y, xo, yo, round(out, 2)))
    assert not bad[0], bad[0]
    lim = 1. + 57.3 * .1 / x + .04                              # shim margin + (2.0 m - 1.8 m) / 2 silhouette + 2 LSB
    assert all(k[4] <= lim and enum_dist(k[2]) <= enum_dist(x) for k in bad[1]), bad[1]
    return "e8 lead %d m + oncoming: two zones 0 wrong; merged into one: %d fully occluded, %d visible by about 1 deg at equal distance %s" % (x, hid, len(bad[1]), bad[1]), n


def e6(seed):
    rnd = random.Random(seed); a, b = Rig("v3a"), Rig("v3b"); n = dbg = 0; ids = set(); steer = False
    hs = list(range(2, 17))
    for k in range(260):
        day = rnd.random() < .3; kmh = rnd.uniform(0, 140)
        pay = {h: bytes(rnd.randrange(256) for _ in range(8)) for h in hs}
        if k % 2: pay[4] = enc_3d7(rnd.uniform(5, 80), rnd.randrange(4), 1, 0., rnd.choice((126, 126, rnd.randrange(128))), rnd.uniform(-20, 0)); pay[5] = enc_zone(*car(40, 0)); pay[8] = pay[9] = NOZONE
        res = []
        for r in (a, b):
            r.day, r.kmh = day, kmh; r.tick()
            r.U.inject_rx(r.c, r.b, 1, 0x100, bytes(8)); r.U.inject_rx(r.c, r.b, 0, 0x1A0, bytes([0, 5]))
            for h, d in pay.items(): r.b.poke(r.U.get_tx_buf_addr(r.b, h), d)
            res.append([r.U.tx_call(r.c, r.b, r.rs, h) for h in hs])
        for x, y in zip(*res):
            assert (x is None) == (y is None)
            if x is None: continue
            n += 1; assert x[0] == y[0]
            dbg += x[0] == 0x6CB
            p, q = bytearray(x[1]), bytearray(y[1])
            if x[0] == 0x0A5:                                        # V3B: state fields in the stock language, LaChecksum2 follows
                ldw, lka, m = q[1] >> 4 & 7, q[3] >> 4 & 7, p[3] >> 4 & 7
                assert p[1] >> 4 == 0 and m in (6, 7) and (lka == 6) == (m == 6) and (ldw, lka) in ((0, 6), (7, 7), (0, 7)), (p.hex(), q.hex())
                assert q[5] == ~((q[1] & 3) + 4 * ldw + 32 * lka + 16 * (q[6] >> 4) + 12) & 255 and p[5] == ~((p[1] & 3) + 32 * m + 16 * (p[6] >> 4) + 12) & 255
                for z in (p, q): z[1] &= 0x8F; z[3] &= 0x8F; z[5] = 0
                steer = lka == 6
            if x[0] == 0x1B5:                                        # V3B: gate / line bits b0, b1; hands-on b2[7:6]; LCA switch echo b4.4
                if steer: assert q[0] == 0x0D and q[1] == 0xA0, q.hex()                                  # steering: gate open and both lines, as stock
                else: assert q[0] in (0, 0x0C) and q[1] in (0, 0x80) and (q[0] == 0) == (q[1] == 0) == (kmh < 30 or (kmh < 35 and q[0] == 0)), (kmh, q.hex())
                h = pay[11][6] >> 1 & 3; h = 0 if h == 3 else h                                          # hands-on: only while / right after steering (timing: part I)
                assert (q[2] >> 6 == h if steer else q[2] >> 6 in (0, h)) and p[2] >> 6 == 0 and q[4] & 0x10, (steer, h, q.hex())
                for z in (p, q): z[0] = z[1] = 0; z[2] &= 0x3F; z[4] &= 0xEF
            if x[0] == 0x6CB and q[0] & 15 == 12: assert p[0] & 15 == 0 and p[0] >> 4 == q[0] >> 4; p = q
            assert p == q, (hex(x[0]), x[1].hex(), y[1].hex())
            ids.add(x[0])
        assert a.b.peek(0xFEBDF000, 0xC00) == b.b.peek(0xFEBDF000, 0xC00)          # buffers the camera reads
    assert dbg >= 250 and {0x0A5, 0x298, 0x29A, 0x29B, 0x296, 0x1B5, 0x269} <= ids, (dbg, ids)
    return "e6 V3A/V3B differential (0x6CB too) seed %d: %d frames, %d IDs identical apart from the new fields" % (seed, n, len(ids)), n


def e7(_):
    r = Rig("v3b"); hit = {}
    for h in range(2, 17):                                           # find the 0x296 carrier
        f = r.U.tx_call(r.c, r.b, r.rs, h)
        if f and f[0] == 0x296: carrier = h
    for ttc in range(128):
        r.put("h3D7", enc_3d7(ttc=ttc))
        for _k in range(3):
            d = r.U.tx_call(r.c, r.b, r.rs, carrier)[1]
            if d[0] >> 6 == 0: hit[ttc] = d[5]
    assert all(hit[t] == (t if t < 126 else 255) for t in range(128)), hit
    return "e7 TTC 0..127", 128


JOBS = [(e8, x) for x in (8, 12, 20, 30, 40, 50, 60, 75)] + [(e1, 0), (e2, 0), (e3, 0), (e4, 0), (e7, 0)] + [(e5, s) for s in range(4)] + [(e6, s) for s in range(3)]


def go(j):
    try: return (True,) + j[0](j[1])
    except Exception as x:
        import traceback; return False, "%s(%s) FAIL %r\n%s" % (j[0].__name__, j[1], x, traceback.format_exc()[-700:]), 0


def main():
    t0 = time.time()
    with Pool(8) as p: R = p.map(go, JOBS, chunksize=1)
    for ok, s, n in R: print("OK  " if ok else "FAIL", s, "(%d)" % n)
    print("part E: %d/%d, %.0f s" % (sum(r[0] for r in R), len(R), time.time() - t0))
    return all(r[0] for r in R)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
