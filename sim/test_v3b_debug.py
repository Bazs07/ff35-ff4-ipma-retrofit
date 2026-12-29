"""V3B part G: raw EyeQ lane data in 0x6CB, shim + stock camera machine code in the RH850 emulator.
 The messages enter through the STOCK receive routine 0x5539C (DASP 0xA5 / 0xE0 / 0xA1 / 0xE3), so buffer address, layout and counter are not assumed.
 g1 random + corner messages vs. an independent float model;  g2 page content vs. the stock consumers (55DC8+23CA8, 558C0+21EFC/2260C/22766)
 g3 pages 0/1 bit-identical to V2Y;  g4 slot order, counter, failed transmit, ignition off;  g5 RAM written by the hook
 g6 run time and no FPU instruction;  g7 log reader on frames generated here;  g8 fault: wrong layout must be caught
 g9 page 8 flags: every value of every flag byte, one at a time;  g10 all pages bit-identical to V2Z
 g11 page 10 (EyeQ state): random messages and every used bit/byte alone; the "LKA lines cleared" bit against the stock code"""
import hashlib, json, math, os, random, re, struct, sys, time
from multiprocessing import Pool
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(REPO, "sim"), os.path.join(REPO, "tools")]
BUILD = os.path.join(REPO, "build")
IMG = os.path.join(BUILD, "v3b_mk35_unified.bin")
ORDER = [0, 1, 2, 4, 12, 1, 8, 6, 0, 1, 2, 4, 12, 1, 10, 6]
QM = {0xF0: 0, 0x69: 1, 0x96: 2}
CORNER = [0., -0., 1e-45, -1e-40, 1e-6, .0249, .0251, -.0249, -.0251, .05, 6.35, -6.35, 6.4, -6.4, 127., 1e3, -1e3, 1e9, -1e9, 3.4e38, math.inf, -math.inf, math.nan, 253.6, 254.4, 255., 300., .5, 1., .0025, .3, 3.5]


LEN = {0xA5: 0x24, 0xE0: 0x1FC, 0xA1: 0x40, 0xE3: 0x38}


class Cam:
    def __init__(self, ver="v3b"):
        import test_v3b_lca as T
        self.L = L = T.Loop(ver); self.U, self.b = L.U, L.b; self.sym = dict(L.U.SYM); self.cnt = {0xA5: 0, 0xE0: 0, 0xA1: 0, 0xE3: 0}
        self.b.poke(0xFEBD2CAC, struct.pack("<I", 2)); self.b.poke(0xFEBD2A50, bytes(8)); self.awake()

    def awake(self, on=1):
        self.U.SYM = self.sym; self.L.ms += 20; self.U.set_time(self.b, self.L.ms)
        self.L.rx(0x0C8, self.U.make_0c8(pm=7 if on else 0, lka_on=1)); self.L.rx(0x160, self.U.make_160(self.kmh if hasattr(self, "kmh") else 80.))

    def eyeq(self, mid, pay):
        """one DASP message through the stock receive routine"""
        c = self.cnt[mid]; self.b.poke(0xFEBE6604, bytes(12)); self.b.poke(0xFEBE660E, bytes([c])); self.b.poke(0xFEBE6730, pay)
        q = self.L.q; q.stop_pcs = {self.U.SENT}; q.reset_state(0x5539C); q.R[3] = 0xFEBEEF00; q.R[6], q.R[7], q.R[31] = mid, len(pay) + 4, self.U.SENT
        q.run(400000); assert q.stop_reason == ("stop_pc", self.U.SENT), q.stop_reason; self.cnt[mid] = (c + 1) & 255

    def dbg(self):
        self.U.SYM = self.sym; self.L.q.stop_pcs = self.L.stubs
        r = self.U.tx_call(self.L.q, self.b, self.L.rs, 4); assert r is None or r[0] == 0x6CB
        return r and r[1]

    def pages(self):
        o = {}
        for _ in range(16): d = self.dbg(); o[d[0] & 15] = d
        assert sorted(o) == [0, 1, 2, 4, 6, 8, 10, 12]; return o


def spp(c=(0, 0, 0, 0), w=3.5, d=(1, 3, 4), wide=0, narrow=0, q=(3, 3), rng=60., x=0):
    return struct.pack("<5f7BxfB3x", *c, w, *d, wide, narrow, *q, rng, x)


def line(c=(0, 0, 0, 0), rng=60., status=2, st=1, q=0x96, prob=1., typ=2, y=0):
    return struct.pack("<5fB3x4Bf2I", *c, rng, status, st, q, q, q, prob, typ, y)


def road(l, r, frame=0, rnd=None, fl=None):
    p = bytearray(rnd.randbytes(0x1FC) if rnd else bytes(0x1FC)); p[0x14:0x16] = struct.pack("<H", frame & 0xFFFF)
    p[0xBC:0xBC + 0x28] = l; p[0x160:0x160 + 0x28] = r
    if fl: p[0x1B0:0x1B8] = bytes(fl)
    return bytes(p)


def fl(v): return struct.unpack("<f", struct.pack("<f", v))[0]


def near(byte, v, lsb, signed):                                      # independent model: rounding within half an LSB, saturation, NaN code
    v = fl(v); bad = 0x80 if signed else 0xFF; lo, hi = (-127, 127) if signed else (0, 254)
    if math.isnan(v) or math.isinf(v): return byte == bad
    if byte == bad: return False
    g = byte - 256 if signed and byte > 127 else byte; x = max(lo, min(hi, v / lsb))
    return abs(g - x) <= .5 + abs(x) * 2 ** -14 + 1e-6


def model(s, L, R, frame, seq_a5, seq_e0, vis, P):
    """s, L, R: python tuples (not bytes) -> check the three pages"""
    c, w, d, wide, narrow, q, rng = s; a = P[2]
    assert (a[1] >> 5, a[1] >> 2 & 7, a[1] & 3) == (min(d[1], 7), min(d[2], 7), min(d[0], 3)), ("d", d, a.hex())
    assert (a[2] >> 7, a[2] >> 6 & 1, a[2] >> 3 & 7, a[2] & 7) == (wide != 0, narrow != 0, min(q[0], 7), min(q[1], 7)), ("q", a.hex())
    assert near(a[3], w, .05, 0) and near(a[4], c[0], .05, 1) and near(a[5], rng, 1, 0) and near(a[7], c[1], .002, 1), (s, a.hex())
    assert a[6] == (seq_a5 & 15) << 4 | {0x20: 10, 0x22: 11}.get(vis, vis if vis < 10 else 15), a.hex()
    for pg, (c, rng, status, st, q, prob, typ) in ((4, L), (6, R)):
        a = P[pg]; assert a[1] == min(typ, 15) << 4 | min(status, 15) and a[2] == QM.get(q, 3) << 6 | min(st, 3) << 4 | frame & 15, (pg, a.hex())
        assert near(a[3], prob, .005, 0) and near(a[4], c[0], .05, 1) and near(a[5], rng, 1, 0) and near(a[6], c[1], .002, 1) and a[7] == seq_e0, (pg, c, rng, prob, a.hex())


def model8(fl, L, R, frame, seq_e0, a):
    """fl: payload bytes +0x1B0..+0x1B7 (host view): x, ambiguity left, right, construction, prediction left (16 bit), right (16 bit)"""
    e = [8, (fl[1] != 0) << 7 | (fl[2] != 0) << 6 | (fl[3] != 0) << 5 | QM.get(L[4], 3) << 2 | QM.get(R[4], 3), fl[4] % 128, fl[6] % 128, fl[0],
         min(L[2], 15) << 4 | min(R[2], 15), frame & 255, seq_e0]
    assert [a[0] & 15] + list(a[1:]) == e, ("page 8", bytes(fl).hex(), a.hex(), bytes(e).hex())


def model10(a, e, host, new, d):
    """a, e: 0xA1 / 0xE3 payload; host: vision flag word of the host; new: (0xA1, 0xE3) arrived since the previous page 10"""
    w, un = struct.unpack_from("<IB", e, 0x30); p, y = struct.unpack_from("<hh", a, 0x18); lv = lambda i: min(a[i], 3)
    x = [10, sum((a[0x20 + i] != 0) << i for i in range(8)), w & 255, w >> 8 & 255, w >> 16 & 3 | (un != 0) << 2 | (a[0x12] == 1) << 3 | new[0] << 4 | new[1] << 5 | (host >> 6 & 3) << 6,
         max(-127, min(127, p)) & 255, max(-127, min(127, y)) & 255, lv(0x3E) << 6 | lv(0x2F) << 4 | lv(0x2E) << 2 | lv(0x3F)]
    assert [d[0] & 15] + list(d[1:]) == x, ("page 10", bytes(a).hex(), bytes(e).hex(), hex(host), new, d.hex(), bytes(x).hex())


def rnd_fl(r): return [r.choice((0, 0, 1, 255)) if 0 < i < 4 else r.randrange(256) for i in range(8)]


def rnd_line(r):
    fr = (lambda a, b: r.choice(CORNER) if r.random() < .25 else r.uniform(a, b))
    return (tuple(fr(-4, 4) if i == 0 else fr(-.3, .3) for i in range(4)), fr(0, 140), r.choice((0, 2, 5, 6, 200)), r.choice((0, 1, 2, 9)),
            r.choice((0xF0, 0x69, 0x96, 0)), fr(0, 1), r.choice((0, 1, 2, 4, 6, 7, 8, 0xFFFFFFFF)))


def mk(l): return line(l[0], l[1], l[2], l[3], l[4], l[5], l[6])


def g1(seed):
    r = random.Random(seed); C = Cam(); n = 0
    z = C.pages(); assert all(z[p][2] >> 6 == 3 or C.b.peek(0xFEBE82DC + (0xBC if p == 4 else 0x160) + 0x19, 1)[0] in QM for p in (4, 6))   # "no data yet" is visible
    for k in range(220):
        c = lambda a, b: CORNER[(k + seed * 7) % len(CORNER)] if r.random() < .3 else r.uniform(a, b)
        s = ((c(-4, 4), c(-.3, .3), 0., 0.), c(0, 6), tuple(r.randrange(256) if r.random() < .1 else r.randrange(6) for _ in range(3)), r.choice((0, 1, 255)), r.choice((0, 1)), (r.randrange(5), r.choice((0, 1, 3, 200))), c(0, 200))
        L, R = rnd_line(r), rnd_line(r); fr = r.randrange(65536); vis = 2
        C.awake(); C.eyeq(0xA5, spp(s[0], s[1], s[2], s[3], s[4], s[5], s[6])); F = rnd_fl(r); C.eyeq(0xE0, road(mk(L), mk(R), fr, r, F))
        if k % 5 == 0: vis = r.choice((0, 1, 2, 9, 10, 0x20, 0x22, 0x40)); C.b.poke(0xFEBD2CAC, struct.pack("<I", vis))
        model(s, L, R, fr, C.cnt[0xA5], C.cnt[0xE0], vis, (P := C.pages())); model8(F, L, R, fr, C.cnt[0xE0], P[8]); C.b.poke(0xFEBD2CAC, struct.pack("<I", 2)); n += 4
    return "g1 seed %d: %d pages from random/corner messages (seq wraps at 256 not reached: see g4)" % (seed, n), n


def g2(seed):
    r = random.Random(1000 + seed); C = Cam(); b = C.b; n = 0; H = {0: 0, 1: 2, 2: 3}
    by = lambda a: b.peek(a, 1)[0]; ft = lambda a: struct.unpack("<f", b.peek(a, 4))[0]
    for k in range(120):
        L, R = [(tuple(r.uniform(-3, 3) if i == 0 else r.uniform(-.2, .2) for i in range(4)), r.uniform(0, 128), r.choice((2, 5, 6)), 1, r.choice((0xF0, 0x69, 0x96)), r.random(), r.choice((1, 2, 4, 6, 7, 8))) for _ in "lr"]
        d = (r.randrange(4), r.randrange(6), r.randrange(6)); w, rg, c0 = r.uniform(2, 5), r.uniform(0, 150), r.uniform(-2, 2); q = (r.choice((0, 1, 3)), r.choice((0, 1, 3))); wn = (r.randrange(2), r.randrange(2))
        C.awake(); C.eyeq(0xA5, spp((c0, .01, 0, 0), w, d, wn[0], wn[1], q, rg)); F = rnd_fl(r); C.eyeq(0xE0, road(mk(L), mk(R), k, r, F)); P = C.pages()
        C.L.stock(0x55DC8, 0xFEBE19F8); C.L.stock(0x23CA8); C.L.stock(0x558C0, 0xFEBE25A8); C.L.stock(0x21EFC); C.L.stock(0x2260C); C.L.stock(0x22766)
        a = P[2]; assert (by(0xFEBDEFD0), by(0xFEBDEFD1), by(0xFEBDEFD2)) == (a[1] & 3, a[1] >> 5, a[1] >> 2 & 7)
        assert (by(0xFEBDEFD5), by(0xFEBDEFD6), by(0xFEBDEFD3), by(0xFEBDEFD4)) == (a[2] >> 7, a[2] >> 6 & 1, a[2] >> 3 & 7, a[2] & 7)
        assert near(a[3], ft(0xFEBDEFC8), .05, 0) and near(a[5], ft(0xFEBDEFCC), 1, 0) and near(a[7], -ft(0xFEBDEFBC), .002, 1)
        for p, ql, ty, stt, rng, c1 in ((4, 0xFEBDEAC0, 0xFEBDEAC2, 0xFEBDEAC5, 0xFEBDEA4C, 0xFEBDEA40), (6, 0xFEBDEAC1, 0xFEBDEAC3, 0xFEBDEAC7, 0xFEBDEA5C, 0xFEBDEA50)):
            a = P[p]; assert H[a[2] >> 6] == by(ql) and (a[1] >> 4, a[1] & 15) == (by(ty), by(stt)) and near(a[5], ft(rng), 1, 0) and near(a[6], -ft(c1), .002, 1), (p, a.hex())
        a = P[8]; assert (by(0xFEBDEAD6) != 0, by(0xFEBDEAD7) != 0, by(0xFEBDEAD8) != 0) == (a[1] >> 7 == 1, a[1] >> 6 & 1 == 1, a[1] >> 5 & 1 == 1), a.hex()
        assert (by(0xFEBDEC4E), by(0xFEBDEC4F)) == (a[2] & 0x3F, a[3] & 0x3F) and (H[a[1] >> 2 & 3], H[a[1] & 3]) == (by(0xFEBDEAC0), by(0xFEBDEAC1)), a.hex()
        assert (a[5] >> 4, a[5] & 15) == (by(0xFEBDEAC5), by(0xFEBDEAC7)), a.hex(); n += 4
    return "g2 seed %d: %d pages agree with what the stock camera code reads from the same message" % (seed, n), n


def g3(seed):
    r = random.Random(2000 + seed); A, B = Cam("v2y"), Cam("v3b"); n = 0
    for k in range(120):
        kmh = r.uniform(0, 200); d3 = r.randbytes(8); la = r.randrange(5) > 0; av = r.choice((0, 1, 3, 3)); out = []
        for C, m in ((A, 4), (B, 8)):
            C.kmh = kmh; C.awake(); C.L.rx(0x140, C.U.make_140(k & 15, av, 0, 0)); C.b.poke(C.U.get_tx_buf_addr(C.b, 6), d3 if la else bytes(8)); C.L.tx20()
            out.append([d for d in (C.dbg() for _ in range(m)) if d[0] & 15 < 2])
        assert out[0][:2] + out[0][3:] == out[1] and len(out[0]) == 4, (k, [[x.hex() for x in o] for o in out]); n += 3      # V3B: slot 4 is page 12, not page 0
    return "g3 seed %d: %d page 0/1 frames bit-identical to V2Y" % (seed, n), n


def g4(_):
    C = Cam(); n = 0; order = ORDER; prev = None; slot = -1; seqs = set(); r = random.Random(4)
    for k in range(1200):
        if k % 4 == 0: C.awake(); C.eyeq(0xA5, spp()); C.eyeq(0xE0, road(line(), line(), k))
        if r.random() < .05:                                          # transmit refused by the driver: the page must be repeated, not lost
            U, b = C.U, C.b; idx = (b.rd32(0x1A918) + 0xB0) & 0xFFFFFFFF; b.poke(U.CAN_TX_BUSY_SLOT_TBL + idx * 2, struct.pack("<H", 4)); b.poke(U.CAN_CH_STATE_FLAGS, b"\0")
            C.L.q.stop_pcs = C.L.stubs; ret, _s = U.call_fn(C.L.q, b, C.sym["tx_gate_c"], 0, 0xB0, 4); assert ret == 0
        d = C.dbg(); p, c = d[0] & 15, d[0] >> 4; n += 1
        slot = (slot + 1) % 16; assert p == order[slot], (k, p)
        if prev: assert (c - prev[1]) % 16 == (1 if prev[0] == 1 else 0), (prev, p, c)
        prev = (p, c)
        if p in (4, 6): seqs.add(d[7])
    assert max(seqs) == 255 and 0 in seqs and len(seqs) > 100                        # message counter wraps cleanly
    for _k in range(3): C.awake(0); assert C.dbg() is None                          # ignition off: silent
    C.L.ms += 5000; assert C.dbg() is None
    C.awake(1); assert C.dbg() is not None
    return "g4 slot order / counter / refused transmit / ignition off", n


def g5(_):
    C = Cam(); r = random.Random(5); U = C.U; n = 0; regs = [(0xFEBD0000, 0xFEBF0000 - 0xFEBD0000)]; idx = (C.b.rd32(0x1A918) + 0xB0) & 0xFFFFFFFF
    slot = U.CAN_TX_BUSY_SLOT_TBL + idx * 2; ok = [(0xFEBEE000, 0xFEBEE14C), (slot, slot + 2), (U.CAN_CH_STATE_FLAGS, U.CAN_CH_STATE_FLAGS + 1)]; low = 0xFEBEEF00
    for k in range(40):
        C.awake(); [C.eyeq(m, r.randbytes(z)) for m, z in LEN.items()]; a = C.b.peek(*regs[0]); C.dbg(); z = C.b.peek(*regs[0]); n += 1
        for i in range(0, len(a), 256):
            if a[i:i + 256] != z[i:i + 256]:
                for j in range(i, i + 256):
                    if a[j] != z[j]:
                        ad = 0xFEBD0000 + j
                        if 0xFEBEE800 <= ad < 0xFEBEEF00: low = min(low, ad); continue       # emulated stack
                        assert any(x <= ad < y for x, y in ok), hex(ad)
    assert 0xFEBEEF00 - low <= 256
    return "g5 the hook writes only its own state + the TX slot, stack use <= %d bytes" % (0xFEBEEF00 - low), n


def g6(_):
    M = {}
    for v in ("v2y", "v3b"):
        C = Cam(v); r = random.Random(6)
        for k in range(60):
            C.awake(); [C.eyeq(m, r.randbytes(z)) for m, z in LEN.items()]
            for _k in range(16):
                U, b = C.U, C.b; idx = (b.rd32(0x1A918) + 0xB0) & 0xFFFFFFFF; b.poke(U.CAN_TX_BUSY_SLOT_TBL + idx * 2, struct.pack("<H", 4)); b.poke(U.CAN_CH_STATE_FLAGS, b"\1")
                C.L.rs.mem[0x600 + 0xB00:0x600 + 0xB10] = bytes(16); C.L.q.stop_pcs = C.L.stubs
                _r, st = U.call_fn(C.L.q, b, C.sym["tx_gate_c"], 0, 0xB0, 4); p = C.L.rs.mem[0x600 + 0xB08] & 15; M[v, p] = max(M.get((v, p), 0), st)
    dp = IMG[:-4] + ".dis.txt"; dis = open(dp).read(); ops = re.findall(r"\t([a-z]\w*(?:\.\w+)?)", dis); fpu = [m for m in ops if re.match(r"\w+f\.\w+$|trfsr", m)]
    assert os.path.getmtime(dp) >= os.path.getmtime(IMG) - 60 and ops.count("jarl") > 20 and ops.count("ld.bu") > 20 and not fpu, (len(ops), fpu[:5])
    assert max(M["v3b", p] for p in (2, 4, 6, 8, 10)) <= 2 * max(M["v2y", 0], M["v2y", 1]), M
    return "g6 no FPU instruction; longest path (instructions): V2Y %s, V3B %s" % ({p: M["v2y", p] for p in (0, 1)}, {p: M["v3b", p] for p in (0, 1, 2, 4, 6, 8, 10)}), 960


def w0(T, k): return {x[:k].strip(): re.findall(r"\d+%|(?<!\S)-(?!\S)", x[k:]) for x in T if x.startswith(("Ambig", "Constr", "Predicted"))}


def g7(_):
    import lane_report as S
    C = Cam(); fr = []; t = 0.; n = 0
    def drive(sec, kmh, s, l, rr, F=None):
        nonlocal t, n
        C.kmh = kmh
        for k in range(int(sec / .05)):
            C.awake(); C.eyeq(0xA5, s); C.eyeq(0xE0, road(l, rr, k, None, F)); C.eyeq(0xA1, bytes(ad)); C.eyeq(0xE3, bytes(e3)); t += .05
            C.L.rx(0x140, C.U.make_140(k & 15, 3, 0, 0)); C.L.tx20(); C.L.ms += 20; C.U.set_time(C.b, C.L.ms); C.L.tx20(); fr.append((t, 0x160, C.U.make_160(kmh))); fr.append((t, 0x6CB, C.dbg())); n += 1
    ad = bytearray(0x40); ad[0x23] = ad[0x27] = 1; e3 = bytearray(0x38); C.b.poke(0xFEBD2DB4, struct.pack("<I", 0x80))
    bad = line((0, 0, 0, 0), 0., 2, 0, 0xF0, .22, 2)
    drive(8, 45, spp((0,) * 4, 0., (0, 0, 0), q=(0, 0), rng=0.), bad, line((1.7, 0, 0, 0), 20., 2, 1, 0x69, .55), [0, 1, 0, 1, 0, 0, 0x10, 0])       # like the car on 12-23
    ad[0x20] = 1; ad[0x2F] = 2; ad[0x12] = 1; ad[0x18:0x1C] = struct.pack("<hh", 37, -500); e3[0x30:0x35] = struct.pack("<IB", 1 << 9 | 1 << 16, 1)
    drive(8, 85, spp((-.1, 0, 0, 0), 3.5, (1, 3, 4)), line((-1.75, 0, 0, 0)), line((1.75, 0, 0, 0)))      # EyeQ sign: left is negative (host 0xD4C28: width = left - right after negation)
    T = S.report(fr); j = "\n".join(T); a = [x for x in T if x.startswith(" 40-")][0]; b = [x for x in T if x.startswith(" 80-")][0]
    assert re.findall(r"\d+%", a) == ["0%", "0%", "100%", "0%", "100%", "0%", "0%", "0%"], a
    assert re.findall(r"\d+%", b) == ["100%", "0%", "0%", "100%", "0%", "0%", "100%", "100%"], b
    assert "planner yes, lines yes" in j and "2: " in j
    w = {x[:28].strip(): re.findall(r"\d+%", x[28:]) for x in T if x[:28].rstrip().endswith((", left", ", right")) or x.startswith("Constr")}       # left rejected, right medium in part 1
    assert w == {"Ambiguous line, left": ["50%", "0%", "100%", "0%"], "Ambiguous line, right": ["0%", "0%", "0%"], "Construction area": ["50%", "0%", "100%", "0%"],
                 "Predicted line, left": ["0%", "0%", "0%", "0%"], "Predicted line, right": ["50%", "0%", "0%"]}, w
    k = [x.split() for x in T if x.startswith("  0x")]; assert [(x[0], x[-2]) for x in k] == [("0x10", "10")] and "occluded line" in j and "left line (several" not in j, k
    o = S.dec(bytes([8, 0x0A, 0x03, 0x48, 0, 0x22, 0, 0])); u = S.why([(90., o)] * 3)[-6:]                                               # several kinds at once, both sides
    assert [x.split()[0] for x in u] == ["Kind", "0x01", "0x02", "Kind", "0x08", "0x40"] and all(x.endswith(" 3 frames") for x in u if x.startswith("  ")), u
    x = S.dec(fr[[i for i, f in enumerate(fr) if f[1] == 0x6CB and f[2][0] & 15 == 4][-1]][2]); assert x["q"] == 2 and x["c0"] == -1.75 and x["range"] == 60 and x["prob"] == 100.
    assert "older" in S.report([(0, 0x6CB, bytes(8))])[-1] and "There is no" in S.report([])[-1]
    z = {x[:50].rstrip(): re.findall(r"\d+%", x[50:]) for x in T[T.index([x for x in T if x.startswith("THE CAMERA'S OWN")][0]):] if "%" in x[50:]}
    assert z == {"The camera considers its vision usable": ["100%", "100%"], "The camera blanks the LKA lines": ["0%", "0%"], "Image flagged unreliable": ["50%", "100%"],
                 "Low sun, blurred or smeared image, halo": ["50%", "100%"], "Splashes": ["0%", "0%"], "Full or translucent blockage": ["0%", "0%"],
                 "Blur, strongest level: 2 of 3": ["50%", "100%"], "Fault word bit 9 (bad focus)": ["50%", "100%"], "Fault word bit 16 (meaning unknown)": ["50%", "100%"],
                 "The self-calibration result is valid": ["50%", "100%"]}, z
    assert "pitch +1.5 deg, yaw -5.2 deg or more (+37 and -127 pixels)" in j and "reported neither" not in j
    y = [(v, S.dec(d)) for v, d in ((90., bytes([10, 0x88, 0, 0, 0xB0, 0, 0, 0])),) * 2]; assert "The camera reported neither a blockage nor an image fault." in S.state(y) and "30 km/h" in S.state(y)[-1]
    y = S.state([(90., S.dec(bytes([10, 0x88, 0, 0, 0xA0, 0, 0, 0])))]); assert "unknown" in y[-1] and not any("blockage" in x and "%" in x or "reported neither" in x for x in y), y       # only 0xE3 arrives
    y = S.state([(90., S.dec(bytes([10, 0x88, 0, 0, 0x90, 0, 0, 0])))]); assert any("No fault word" in x for x in y) and not any("reported neither" in x for x in y), y         # only 0xA1
    y = S.dec(bytes([10, 0x76, 0, 0, 0xB0, 0, 0, 0b11100100])); assert (y["semi"], y["blur"], y["full"], y["frozen"]) == (3, 2, 1, 0)
    y = [x[:50].rstrip() for x in S.state([(90., y)]) if "100%" in x[50:]]; assert y == ["The camera considers its vision usable", "Splashes", "Full or translucent blockage", "Unnamed image fault, flag 1", "Unnamed image fault, flag 5", "Unnamed image fault, flag 6",
        "Full blockage, strongest level: 1 of 3", "Translucent blockage, strongest level: 3 of 3", "Blur, strongest level: 2 of 3"], y
    assert w0(T, 28)["Predicted line, right"] == ["50%", "0%", "-", "0%"] and w0(T, 28)["Predicted line, left"] == ["0%", "0%", "0%", "0%"], w0(T, 28)
    nd = [(0, 0x160, C.U.make_160(70.)), (0, 0x160, b"\0\0\xff\xff\0\0\0\0")] + [(0, 0x6CB, bytes([4, 0x22, q << 6, 200, 0x80, 0xFF, 0x80, i])) for i, q in enumerate((3, 3, 2, 2))]; u = S.report(nd)      # no data yet + invalid numbers + invalid speed
    assert [x.split() for x in u if x.startswith(" 70-")] == [["70-79", "100%", "0%", "0%", "-", "-", "-", "-", "-"]], u
    u = S.report([(0, 0x6CB, bytes([1, 0, 0, 0, 0, 0, 0, 85]))] + nd[2:]); assert any(x.startswith(" 80-") for x in u), u                 # log without 0x160
    import tempfile                                                                                          # the CSV layout of the logger, header lines included
    with tempfile.TemporaryDirectory() as td:
        os.mkdir(os.path.join(td, "HS")); td = os.path.join(td, "[1]"); os.mkdir(td); q = os.path.join(td, "x_HS_1.csv")
        with open(q, "w") as h: h.write("Time Stamp,ID,Extended,Dir,Bus,LEN,D1,D2,D3,D4,D5,D6,D7,D8\n" + "".join("%d,%08X,false,Rx,0,%d,%s,\n" % (t * 1e6, i, len(d), ",".join("%02X" % x for x in d)) for t, i, d in fr))
        assert [(i, bytes(d)) for _t, i, d in S.read(td)] == [(i, bytes(d)) for _t, i, d in fr] and S.report(S.read(q)) == T and not S.files(os.path.join(td, "missing"))
    m = [x.split() for x in T[T.index([x for x in T if x.startswith("MEASURED")][0]) + 2:][:2]]; assert m[1] == ["80-89", "3.50", "m", "60", "m", "+0.10", "m", "+1.75", "m", "-1.75", "m"] and m[0][1:] == ["-", "-", "-", "-", "-1.70", "m"], m
    assert "arrived" in S.state([(90., S.dec(bytes([10] + [0] * 7)))])[-1]
    q = T[T.index([x for x in T if x.startswith("LANE ASSIST STATE")][0]):][:14]; qj = "\n".join(q)
    assert "LKA) on 100%" in q[1] and "LCA) on 100%" in q[1] and "   both lines seen: " in qj and "no usable line" in qj and "only the" not in qj and "line only" not in qj and "not ready" not in qj, q
    assert all(45 <= int(x[:-1]) <= 55 for x in re.findall(r"\d+%", q[3])) and len(re.findall(r"\d+%", q[3])) == 4 and "Hands-on request to the cluster (0x1B5): none: 100%" in qj, q
    assert not any(x.startswith("LANE ASSIST STATE") for x in S.report([f for f in fr if f[1] != 0x6CB or f[2][0] & 15 != 12]))                    # older firmware: no section
    return "g7 log reader and bench decoder on emulator frames", n


def g8(_):
    r = random.Random(8); C = Cam(); s = ((.4, .01, 0., 0.), 3.4, (1, 3, 4), 0, 0, (3, 1), 55.); L, R = rnd_line(r), rnd_line(r)
    L = L[:4] + (0x96,) + L[5:]; R = R[:4] + (0x69,) + R[5:]
    C.awake(); C.eyeq(0xA5, spp(*s)); C.eyeq(0xE0, road(mk(L), mk(R), 5)); P = C.pages(); a = (C.cnt[0xA5], C.cnt[0xE0], 2)
    model(s, L, R, 5, *a, P); hit = 0
    for alt in ((s, R, L, 5, *a, P), (s, L, R, 6, *a, P), (s[:2] + ((1, 4, 3),) + s[3:], L, R, 5, *a, P), (s[:6] + (56.6,), L, R, 5, *a, P), (s, L, R, 5, a[0] + 1, a[1], 2, P)):
        try: model(*alt)
        except AssertionError: hit += 1
    assert hit == 5; return "g8 negative control: 5/5 wrong layouts are caught", 5


def g9(_):
    C = Cam(); n = 0; L = R = ((0.,) * 4, 60., 2, 1, 0x96, 1., 2)
    for i in range(8):
        for v in (range(256) if i in (4, 6) else (0, 1, 2, 128, 255)):
            F = [0] * 8; F[i] = v
            if n % 8 == 0: C.awake()
            C.eyeq(0xE0, road(mk(L), mk(R), n, None, F))
            while (d := C.dbg())[0] & 15 != 8: pass
            model8(F, L, R, n, C.cnt[0xE0], d); n += 1
    return "g9 every flag byte alone: only its own field moves, unused bits never leak", n


def g10(seed):
    r = random.Random(3000 + seed); A, B = Cam("v3a"), Cam("v3b"); n = 0
    for k in range(120):
        a5, e0, a1, e3, d3 = (r.randbytes(z) for z in (0x24, 0x1FC, 0x40, 0x38, 8)); kmh = r.uniform(0, 200); out = []
        for C in (A, B):
            C.kmh = kmh; C.awake(); C.eyeq(0xA5, a5); C.eyeq(0xE0, e0); C.eyeq(0xA1, a1); C.eyeq(0xE3, e3); C.L.rx(0x140, C.U.make_140(k & 15, 3, 0, 0)); C.b.poke(C.U.get_tx_buf_addr(C.b, 6), d3); C.L.tx20(); out.append([C.dbg() for _ in range(16)])
        assert [d[0] & 15 for d in out[1]] == ORDER and all(x == y or (y[0] & 15 == 12 and x[0] == y[0] & 0xF0) for i, (x, y) in enumerate(zip(*out))), k; n += 16
    return "g10 seed %d: %d frames, every page except the new 12 bit-identical to V3A" % (seed, n), n


def g11(_):
    r = random.Random(11); C = Cam(); b = C.b; n = 0; a = seen_a = bytes(0x40); e = seen_e = bytes(0x38)
    def p10():
        while (d := C.dbg())[0] & 15 != 10: pass
        return d
    def chk(send=(1, 1)):
        nonlocal n
        if n % 8 == 0: C.awake()
        if send[0]: C.eyeq(0xA1, a)
        if send[1]: C.eyeq(0xE3, e)
        h = struct.unpack("<I", b.peek(0xFEBD2DB4, 4))[0]; model10(a, e, h, send, p10()); n += 1
    b.poke(0xFEBE6628, bytes(0x40)); b.poke(0xFEBE6680, bytes(0x38)); chk((0, 0))                    # nothing received yet: visible as "no new data"
    for i in range(0x40):                                                                              # every byte alone: unused bytes must not leak
        for v in (1, 2, 3, 4, 127, 128, 255): a = bytearray(0x40); a[i] = v; chk()
    a = bytes(0x40)
    for i in range(0x38):
        for v in (1, 128, 255): e = bytearray(0x38); e[i] = v; chk()
    for k in range(150):
        a, e = r.randbytes(0x40), r.randbytes(0x38); a = a[:0x12] + bytes([r.choice((0, 1, 1, 2, 255))]) + a[0x13:0x18] + struct.pack("<hh", *(r.choice((-32768, 32767, -128, -127, 127, 128, r.randrange(-150, 150))) for _ in "py")) + a[0x1C:]
        b.poke(0xFEBD2DB4, struct.pack("<H", r.randrange(1 << 16)))                    # any host state
        s = (r.randrange(2), r.randrange(2))
        if not s[0]: a = seen_a
        if not s[1]: e = seen_e
        chk(s); seen_a, seen_e = a, e
    while C.dbg()[0] & 15 != 8: pass                                                                   # refused transmit of page 10: the arrival flags must not be lost
    for _k in range(7): C.dbg()
    C.eyeq(0xA1, a); C.eyeq(0xE3, e); U = C.U; idx = (b.rd32(0x1A918) + 0xB0) & 0xFFFFFFFF; b.poke(U.CAN_TX_BUSY_SLOT_TBL + idx * 2, struct.pack("<H", 4)); b.poke(U.CAN_CH_STATE_FLAGS, b"\0")
    C.L.q.stop_pcs = C.L.stubs; ret, _s = U.call_fn(C.L.q, b, C.sym["tx_gate_c"], 0, 0xB0, 4); assert ret == 0
    d = C.dbg(); assert d[0] & 15 == 10 and d[4] >> 4 & 3 == 3, d.hex(); n += 1
    good = mk(((1.7, 0., 0., 0.), 60., 2, 1, 0x96, 1., 2)); q = {}; m = bytearray(road(good, good)); m[0x24:0x38] = struct.pack("<5f", 1.7, .01, 0, 0, 60.); m[0x44:0x58] = struct.pack("<5f", -1.7, .02, 0, 0, 60.)
    for h in (0x80, 0xC0):                                                                             # stock code: bit 6 clears the LKA lines only
        b.poke(0xFEBD2DB4, struct.pack("<H", h)); C.awake(); C.eyeq(0xE0, bytes(m)); C.L.stock(0x558C0, 0xFEBE25A8); C.L.stock(0x21EFC); d = p10(); assert d[4] >> 6 == h >> 6
        q[h] = (b.peek(0xFEBDEAC0, 2),) + tuple(round(struct.unpack("<f", b.peek(x, 4))[0], 3) for x in (0xFEBDEA64, 0xFEBDEA78, 0xFEBDEA70, 0xFEBDEA84))
    assert q == {0x80: (b"\3\3", -.01, -.02, 60., 60.), 0xC0: (b"\3\3", 0., 0., 0., 0.)}, q
    return "g11 page 10: every byte alone, random messages, arrival flags; bit 6 clears the LKA lines in the stock code, not the two lane lines", n


JOBS = [(g1, s) for s in range(4)] + [(g2, 0), (g2, 1), (g3, 0), (g3, 1), (g4, 0), (g5, 0), (g6, 0), (g7, 0), (g8, 0), (g9, 0), (g10, 0), (g10, 1), (g11, 0)]


def go(j):
    try: return (True,) + j[0](j[1])
    except Exception as x:
        import traceback; return False, "%s(%s) FAIL %r\n%s" % (j[0].__name__, j[1], x, traceback.format_exc()[-900:]), 0


def main():
    t0 = time.time(); sys.stdout.reconfigure(encoding="utf-8")
    with Pool(8) as p: R = p.map(go, JOBS, chunksize=1)
    for ok, s, n in R: print("OK  " if ok else "FAIL", s, "(%d)" % n)
    ok = all(r[0] for r in R); print("part G: %d/%d, %.0f s" % (sum(r[0] for r in R), len(R), time.time() - t0))
    json.dump(dict(status="PASS" if ok else "FAIL", img_sha256=hashlib.sha256(open(IMG, "rb").read()).hexdigest(), results=[(r[0], r[1]) for r in R]), open(os.path.join(BUILD, "v3b_test_g.json"), "w"), indent=1)
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
