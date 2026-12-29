"""V3B part F: CLOSED LOOP between the stock camera LCA code and the shim, both as RH850 machine code in one memory.
camera FSM (1338cc, 1305fa, 13596c, 50 ms) -> stock 0x3D3 packer -> shim 0x0A5 -> shim 0x417/0x3CC/0x083/0x165 buffers -> stock unpackers -> FSM
Assumed (poked) inputs: lane geometry, ACC state, radar calibration state. usage: test_v3b_lca.py [logs]"""
import hashlib, json, math, os, pickle, struct, sys, time
from multiprocessing import Pool
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(REPO, "sim")]
BUILD = os.path.join(REPO, "build")
RAM = os.path.join(os.path.dirname(HERE), "private", "lca_ram_snapshot.bin")
LOG = os.path.join(REPO, "private", "logs", "drive")
f = lambda x: struct.pack("<f", x)
LANE = {0xfebdefd1: b"\3", 0xfebdefd2: b"\4", 0xfebdefd0: b"\1", 0xfebdefd3: b"\3", 0xfebdefd4: b"\3", 0xfebdefc8: f(3.5), 0xfebde720: f(1.82),
        0xfebdefcc: f(100.0), 0xfebdefd5: b"\0", 0xfebdefd6: b"\0", 0xfebdefb8: f(0), 0xfebdefbc: f(0), 0xfebdefc0: f(0), 0xfebdefc4: f(0),
        0xfebe10b0: f(0), 0xfebdb019: b"\0", 0xfebdb01c: b"\0", 0xfebd88d0: b"\0", 0xfebd88d1: b"\1", 0xfebdb18d: b"\1", 0xfebdb17f: b"\1",
        0xfebd7ea0: struct.pack("<I", 2), 0xfebe142c: b"\0\0", 0xfebd80c3: b"\0"}


class Servo:
    """measured Mk3.5 PSCM reaction: 0x0A5 mode 6->7 => 0x140 avail 3->1 after 20 ms, back to 3 after ~1.3 s (max 3.2 s);
    never avail != 3 while mode 6 is commanded (422 s of real driving, > 60 km/h)"""
    def __init__(self, dur): self.dur = dur; self.a5 = None; self.t = None
    def step(self, t, a5):
        if self.a5 == 6 and a5 == 7: self.t = t
        self.a5 = a5
        return 1 if self.t is not None and 0.02 <= t - self.t < self.dur else 3


class Loop:
    def __init__(self, ver):
        from rh850_core import Bus, CPU
        from calmap import Cal
        import test_v3b_unit as U
        img = os.path.join(BUILD, ver + "_mk35_unified.bin")
        U.SYM = json.load(open(img[:-4] + ".sym.json")); self.U = U
        b = self.b = Bus(); self.rs = U.SimpleMMIO(); b.add_device(0xFFD00000, 0xFFD02000, self.rs); b.load_flash(0x10000, open(img, "rb").read())
        for a, p in pickle.load(open(RAM, "rb")).items(): b.poke(a, p)
        c = Cal()
        for rs, sz, fs, _ in c.blocks: b.poke(rs, c.d[fs - 0x290000:fs - 0x290000 + sz])
        b.poke(0xFEBEE000, b"\x40\x00" * 512)
        self.q = CPU(b); self.stubs = {U.SENT, U.STOCK_RX_COMMON, U.STOCK_RX_IND, U.STOCK_TX_HW, U.STOCK_GET_PSW}
        assert U.get_tx_buf_addr(b, 6) == 0xFEBDF2A0
        self.over = {}; self.ms = 3000; self.k50 = 0; self.a5 = None; self.dbg = None; self.rq = 0; U.set_time(b, self.ms)

    def stock(self, pc, r6=0):
        q = self.q; q.stop_pcs = {self.U.SENT}; q.reset_state(pc); q.R[3] = 0xFEBEEF00; q.R[6] = r6; q.R[31] = self.U.SENT
        q.run(400000); assert q.stop_reason == ("stop_pc", self.U.SENT), (hex(pc), q.stop_reason); q.stop_pcs = self.stubs

    def rx(self, cid, d):
        self.q.stop_pcs = self.stubs; self.U.inject_rx(self.q, self.b, 0, cid, d)

    def tx20(self):
        self.q.stop_pcs = self.stubs
        r = self.U.tx_call(self.q, self.b, self.rs, 6); self.a5 = None if r is None else (r[1][3] >> 4) & 7
        assert r is None or r[0] == 0x0A5
        return self.a5

    def tx30(self):                                                            # 0x1B5: the switch echo (starts the V3B master window)
        self.q.stop_pcs = self.stubs
        r = self.U.tx_call(self.q, self.b, self.rs, 13); assert r is None or r[0] == 0x1B5
        return r

    def tx50(self):
        r = self.U.tx_call(self.q, self.b, self.rs, 4)
        if r is not None and r[1][0] & 1: self.dbg = r[1][2] & 3

    def cam50(self, kmh):
        b = self.b
        for pc in (0x4b7a6, 0x4b08a, 0x4a802, 0x26f18): self.stock(pc)            # stock unpackers: 0x3CC/0x417, 0x083, 0x165, RTE copy
        for a, v in LANE.items(): b.poke(a, v)
        for a, v in self.over.items(): b.poke(a, v)
        ti = b.peek(0xfebdf0ad, 1)[0]; b.poke(0xfebe1713, bytes([ti if ti in (1, 2) else 0])); b.poke(0xfebe108c, f(kmh / 3.6))
        for pc in (0x1338cc, 0x1305fa, 0x13596c): self.stock(pc)
        b.poke(0xfebe2ef6, b.peek(0xfebdd3cd, 1)); self.stock(0x255e8); self.stock(0x25eee, 0xfebe4944)
        b.poke(0xfebe4978, f(0.0008 * math.sin(self.k50 / 9.0) + 2e-5 * (self.k50 & 1))); self.stock(0x48374)
        self.k50 += 1; self.rq = (b.peek(0xfebdf2a4, 1)[0] >> 2) & 7
        return self.rq

    ste = property(lambda s: (s.b.peek(0xFEBDF3B6, 1)[0] >> 2) & 7)
    fsm = property(lambda s: s.b.peek(0xfebdc2ac, 1)[0] & 15)


def scen(job):
    name, ver, T, events, over = job
    L = Loop(ver); U = L.U; L.over.update(over)
    v = dict(pm=7, lka=1, lca=1, avail=3, deny=0, hoff=0, servo=0, bus140=1, bus0c8=1, kmh=108.0, turn=0, inv=0); ev = sorted(events); rows = []; rc = 0; tl = None; sv = None
    for k in range(int(T * 100)):
        t = k / 100
        while ev and ev[0][0] <= t + 1e-9: _, a, x = ev.pop(0); v[a] = x
        L.ms += 10; U.set_time(L.b, L.ms)
        if v["servo"]:
            sv = sv or Servo(v["servo"]); v["avail"] = sv.step(t, L.a5)
        if k % 2 == 0:
            if v["bus0c8"]: L.rx(0x0C8, U.make_0c8(pm=v["pm"], lka_on=v["lka"], lca_on=v["lca"]))
            L.rx(0x160, bytes([2, 0, 0x7F, 0xFF, 0, 0, 0, 0]) if v["inv"] else U.make_160(v["kmh"]))
            if v["bus140"]: rc = (rc + 1) & 15; L.rx(0x140, U.make_140(rc, v["avail"], v["deny"], v["hoff"]))
            if k % 10 == 0: L.rx(0x310, bytes([0, 0, 0, 0, v["turn"] << 6, 0, 0, 0]))
        else:
            L.tx20()
        if k % 3 == 0: L.tx30()
        if k % 5 == 2: L.cam50(v["kmh"])
        if k % 5 == 3: L.tx50()
        s = (L.rq, L.a5, L.ste, L.fsm)
        # invariants, every 10 ms
        okv = v["lka"] == 1 and v["lca"] == 1 and v["pm"] >= 6                                    # V3B never steers against an IPC level, not even while it is the switch master
        if okv: tl = None
        elif tl is None: tl = t
        if L.a5 == 6: assert okv or t - tl <= 0.07, ("mode 6 with LKA/LCA/ignition off", t)        # two 0x0C8 frames (20 ms apart) + one 0x0A5 tick
        if ver == "v3b" and k > 3 and v["bus0c8"] and v["pm"] >= 6 and k % 2 == 0 and L.ste == 2: assert rows[-1][1][1] == 6 or L.a5 == 6, ("2 without mode 6", t)
        if not rows or rows[-1][1] != s: rows.append((t, s))
    return name, ver, rows, L.dbg


def at(rows, t): return [s for x, s in rows if x <= t + 1e-9][-1]
def on(s): return s[0] == 1 and s[1] == 6 and s[2] == 2 and s[3] == 8
def first(rows, t, cond): return next((round(x - t, 2) for x, s in rows if x >= t and cond(s)), None)
def never(rows): return all(s[0] == 0 and s[1] in (7, None) for _, s in rows)
def steady(rows, a, b): return on(at(rows, a)) and all(on(s) for x, s in rows if a <= x <= b)


def lka_field(r, a, b): return {s[1] for x, s in r if a <= x <= b}


def back(lim): return lambda r: on(at(r, 4.9)) and first(r, 5.0, lambda s: s[1] != 6) is not None and first(r, 5.0, lambda s: s[1] != 6) <= lim[0] and (first(r, lim[1], on) is not None and first(r, lim[1], on) <= lim[2])
S = [("1 motorway 108 km/h", "v3b", 12, [], {}, lambda r: first(r, 0, on) <= 0.6 and steady(r, 0.7, 12)),
     ("2 NEGATIVE control: V2X", "v2x", 6, [], {}, never),
     ("3 LKA button off 5..6.5 s", "v3b", 13, [(5, "lka", 0), (6.5, "lka", 1)], {}, back((0.07, 6.5, 5))),
     ("4 PSCM deny 5..5.2 s", "v3b", 12, [(5, "deny", 1), (5.2, "deny", 0)], {}, back((0.05, 5.2, 5))),
     ("5 PSCM avail 3->1 at 5 s", "v3b", 9, [(5, "avail", 1)], {}, lambda r: on(at(r, 4.9)) and all(s[1] == 7 and s[2] == 0 for x, s in r if x >= 5.05) and at(r, 9)[0] == 0),
     ("6 0x140 lost at 5 s", "v3b", 8, [(5, "bus140", 0)], {}, lambda r: on(at(r, 4.9)) and at(r, 5.32)[1:3] == (7, 0) and at(r, 8)[0] == 0),
     ("7 0x140 gap 180 ms", "v3b", 8, [(5, "bus140", 0), (5.18, "bus140", 1)], {}, lambda r: steady(r, 1, 8)),
     ("8 0x0C8 gap 300 ms", "v3b", 8, [(5, "bus0c8", 0), (5.3, "bus0c8", 1)], {}, lambda r: steady(r, 1, 8)),
     ("9 0x0C8 lost at 5 s", "v3b", 8, [(5, "bus0c8", 0)], {}, lambda r: on(at(r, 4.9)) and at(r, 5.6)[1:3] == (7, 0) and at(r, 7)[1] is None),
     ("10 ignition off at 5 s", "v3b", 7, [(5, "pm", 0)], {}, lambda r: on(at(r, 4.9)) and at(r, 5.05)[1:3] == (None, 0) and at(r, 7)[0] == 0),
     ("11 ACC only standby", "v3b", 5, [], {0xfebd7ea0: struct.pack("<I", 1)}, never),
     ("12 radar not calibrated", "v3b", 5, [], {0xfebd88d1: b"\0"}, never),
     ("13 PSCM avail=1 always", "v3b", 5, [(0, "avail", 1)], {}, never),
     ("14 LKA level 0 from the start at 108 km/h (camera restarted on the road): stays off", "v3b", 9, [(0, "lka", 0)], {}, lambda r: all(s[1] != 6 and s[2] == 0 for x, s in r) and at(r, 9)[0] == 0 and at(r, 9)[1] == 7),
     ("23 LCA switch off 5..6.5 s", "v3b", 13, [(5, "lca", 0), (6.5, "lca", 1)], {}, back((0.07, 6.5, 5))),
     ("24 LCA level 0 from the start at 108 km/h (camera restarted on the road): stays off", "v3b", 9, [(0, "lca", 0)], {}, lambda r: all(s[1] != 6 and s[2] == 0 for x, s in r) and at(r, 9)[0] == 0 and at(r, 9)[1] == 7),
     ("25 one 0x0C8 frame with LCA 0 and one with LKA 0 (glitch)", "v3b", 8, [(5, "lca", 0), (5.02, "lca", 1), (6, "lka", 0), (6.02, "lka", 1)], {}, lambda r: steady(r, 1, 8)),
     ("26 servo 1.3 s, LCA switch off 5..5.5", "v3b", 20, [(0, "servo", 1.3), (5, "lca", 0), (5.5, "lca", 1)], {}, lambda r: back((0.07, 5.5, 5))(r) and steady(r, 11, 20)),
     ("15 turn signal 5..7 s", "v3b", 14, [(5, "turn", 1), (7, "turn", 0)], {}, lambda r: on(at(r, 4.9)) and first(r, 5, lambda s: s[1] != 6) <= 1 and first(r, 7, on) <= 6.5),
     ("16 invalid speed at 5 s", "v3b", 8, [(5, "inv", 1)], {}, lambda r: on(at(r, 4.9)) and at(r, 5.1)[1:3] == (7, 0)),
     ("17 45 km/h", "v3b", 6, [(0, "kmh", 45.0)], {}, lambda r: steady(r, 1, 6)),
     ("18 servo model 1.3 s, start", "v3b", 12, [(0, "servo", 1.3)], {}, lambda r: first(r, 0, on) <= 0.6 and steady(r, 0.7, 12)),
     ("19 servo 1.3 s, LKA off 5..5.5", "v3b", 20, [(0, "servo", 1.3), (5, "lka", 0), (5.5, "lka", 1)], {}, lambda r: back((0.07, 5.5, 5))(r) and steady(r, 11, 20)),
     ("20 servo 3.2 s, LKA off 5..5.5", "v3b", 20, [(0, "servo", 3.2), (5, "lka", 0), (5.5, "lka", 1)], {}, lambda r: back((0.07, 5.5, 5))(r) and steady(r, 11, 20)),
     ("21 servo 1.3 s, turn 5..7", "v3b", 20, [(0, "servo", 1.3), (5, "turn", 1), (7, "turn", 0)], {}, lambda r: on(at(r, 4.9)) and first(r, 5, lambda s: s[1] != 6) <= 1 and first(r, 7, on) <= 6.5 and steady(r, 14, 20)),
     ("22 servo 3.2 s, turn 5..5.6", "v3b", 20, [(0, "servo", 3.2), (5, "turn", 1), (5.6, "turn", 0)], {}, lambda r: on(at(r, 4.9)) and steady(r, 13, 20))]


def run(i):
    n, ver, T, ev, ov, chk = S[i]; t0 = time.time()
    name, ver, rows, dbg = scen((n, ver, T, ev, ov))
    return n, bool(chk(rows)), rows, dbg, round(time.time() - t0)


def load_log(a, b):
    import csv, glob
    KEEP = {0x0C8, 0x140, 0x160, 0x310, 0x1A0}; F = []; t0 = None
    for fn in sorted(glob.glob(os.path.join(LOG, "HS_*.csv"))):
        with open(fn, encoding="utf-8-sig", errors="replace") as fh:
            for r in csv.reader(fh):
                if len(r) < 7 or r[0] == "Time Stamp": continue
                t = int(r[0]) / 1e6; t0 = t if t0 is None else t0; t -= t0
                if t < a: continue
                if t > b: return F
                c = int(r[1], 16)
                if c in KEEP: F.append((t, c, bytes(int(x, 16) for x in r[6:14] if x)))
    return F


def replay(w):
    """real car frames of the factory-camera drive; ACC state from the logged PCM 0x1A0.
    Above 60 km/h the 0x140 avail answers the SHIM (Servo model), not the factory camera that was driving in the log; deny/hands-off stay real."""
    a, b = w; F = load_log(a, b); L = Loop("v3b"); U = L.U; i = 0; kmh = 0; acc = 0; rows = []; n = tot = 0; allow = 0; sv = Servo(1.3); av = 3; rc = 0; raw = "raw" in sys.argv
    for k in range(int((b - a) * 100)):
        t = a + k / 100; L.ms += 10; U.set_time(L.b, L.ms)
        while i < len(F) and F[i][0] <= t:
            _, c, d = F[i]; i += 1
            if c == 0x160: kmh = ((d[2] & 0x7F) << 8 | d[3]) / 100
            if c == 0x1A0: acc = d[1] & 7; continue
            if c == 0x140 and kmh > 60 and not raw:
                rc = (rc + 1) & 15; d = U.make_140(rc, av, d[7] >> 4 & 1, d[7] >> 5 & 1)
            L.rx(c, d)
        av = sv.step(t, L.a5); L.over[0xfebd7ea0] = struct.pack("<I", 2 if acc == 5 else 1)
        if k % 2: L.tx20()
        if k % 5 == 2: L.cam50(kmh)
        if k % 5 == 3: L.tx50()
        s = (L.rq, L.a5, L.ste, L.fsm, acc, L.b.peek(0xfebe1713, 1)[0], (L.b.peek(0xFEBDF3B0, 1)[0] >> 4) & 3)
        tot += 1; n += on(s); allow += acc == 5
        if not rows or rows[-1][1] != s: rows.append((round(t, 2), s))
    return w, n / tot, allow / tot, rows, kmh


def main():
    t0 = time.time()
    if "logs" in sys.argv:
        with Pool(8) as p:
            for w, r, al, rows, kmh in p.imap(replay, [(300, 325), (400, 425), (500, 525), (960, 985), (1100, 1125), (1320, 1345), (925, 950), (575, 600)]):
                drops = [(x, s) for (x0, s0), (x, s) in zip(rows, rows[1:]) if on(s0) and not on(s)]
                print("log %s s: LCA active %.0f %% (PCM ACC active %.0f %%), drops %d %s" % (w, 100 * r, 100 * al, len(drops), drops[:4]))
        print("%.0f s" % (time.time() - t0)); return True
    with Pool(10) as p: R = p.map(run, range(len(S)), chunksize=1)
    for n, ok, rows, dbg, sec in R:
        print("%s %-28s dbg=%s %ds" % ("OK  " if ok else "FAIL", n, dbg, sec))
        if not ok or "-v" in sys.argv: print("      (t, (request, 0x0A5 mode, 0x417, camera state))", rows[:6], "..", rows[-10:])
    good = all(r[1] for r in R); print("part F: %d/%d, %.0f s" % (sum(r[1] for r in R), len(R), time.time() - t0))
    json.dump(dict(status="PASS" if good else "FAIL", img_sha256=hashlib.sha256(open(os.path.join(BUILD, "v3b_mk35_unified.bin"), "rb").read()).hexdigest(),
                   scenarios=[(r[0], r[1], r[2]) for r in R]), open(os.path.join(BUILD, "v3b_test_f.json"), "w"))
    return good


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
