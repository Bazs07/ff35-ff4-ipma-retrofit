"""V3B part I: lane display (0x0A5 / 0x1B5), LKA + LCA switch master, hands-on request, debug page 12.
The shim runs as RH850 machine code; EyeQ road messages go through the stock receive routine. Every frame is compared with an
independent Python model of the specification (i2), plus directed tests of the IPC switch protocol, timing and the stock language."""
import collections, itertools, hashlib, json, os, pickle, random, struct, sys, time
from multiprocessing import Pool
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(REPO, "tools")]
BUILD = os.path.join(REPO, "build")
CACHE = os.path.join(REPO, "private", "logs", "HS_0A5.pkl")          # own local cache of the car logs (trusted, made by the DBC work)
STOCK_PAIRS = {(0, 7), (7, 7), (0, 0), (5, 5), (3, 3), (0, 6), (5, 7), (3, 7)}      # subset of what the stock camera sends (34 car logs)
SEQ_E0 = 0xFEBE4B5B                                                                  # EyeQ road message counter the shim watches
CODE = {3: 0, 1: 5, 2: 3, 0: 7}                                                      # lines seen (b0 left, b1 right) -> stock code


def cs1(d): return ~((d[3] >> 7) + (d[3] & 15) + d[4] + (d[6] & 15) + d[7] + (d[6] >> 4)) & 255
def cs2(d): return ~((d[1] & 3) + 4 * (d[1] >> 4 & 7) + 32 * (d[3] >> 4 & 7) + 16 * (d[6] >> 4) + 12) & 255
def chk(d): assert d[2] == cs1(d) and d[5] == cs2(d) and d[0] == 0 and d[1] & 0x8C == 0x0C, d.hex()


class Model:
    """the V3B specification, written from the text, not from the C source"""
    def __init__(self):
        self.ign_seen = self.ign_run = 0; self.t_c8 = self.t_160 = self.t_140 = None; self.lka = self.lca = 0; self.c_lka = self.c_lca = 0; self.t_on = 0; self.t_echo = None
        self.spd = 0; self.inv = 0; self.avail = 0; self.deny = 0; self.reset(); self.seq = 0; self.t_line = None; self.master = set(); self.wait = 0; self.b4 = dict(lka=0, lca=0); self.init = 0; self.t_chg = dict(lka=None, lca=None)

    def reset(self): self.vis = 0; self.raw = 0; self.cv = [0, 0]; self.gate = 0; self.ldw = self.lka_o = 7; self.t_exit = None
    def fresh(self, t, now, lim): return t is not None and now - t <= lim
    def ign_live(self, now): return self.ign_seen and self.ign_run and now - self.t_c8 <= 1000

    def rx_0c8(self, now, pm, lka, lca):
        live = self.ign_live(now); run = pm >= 6; new = run and not (self.ign_seen and self.ign_run); known = self.spd_ok(now)
        self.b4 = dict(lka=lka, lca=lca)
        if not run:
            self.ign_run = 0; self.t_c8 = now; self.ign_seen = 1; self.lka = self.lca = 0; self.master = set(); self.wait = 0; self.init = 0
            return
        if new: self.wait = 1                                                  # ignition start: standstill or restart on the road?
        elif not live:                                                         # 0x0C8 back after a gap
            was = self.init and self.t_echo is None; self.init = 0             # only start frames went out so far (no valid echo)
            if was:                                                            # the gap began in the start phase: the IPC's LKA 0 is its copy of the start frame, no OFF request
                self.lka = self.lca = 1; self.master = {"lka", "lca"}
            else:                                                              # otherwise OFF wins
                for n, req in (("lka", lka), ("lca", lca)):
                    if not req and getattr(self, n): setattr(self, n, 0); self.t_chg[n] = now      # an OFF level is taken with the first frame
                self.master = {n for n in ("lka", "lca") if not getattr(self, n)}  # and an OFF switch is defended against the IPC's cold levels
        elif self.init and now - self.t_on >= 2000: self.init = 0              # the stock start phase is over (seen with the next 0x0C8)
        if not live: self.t_on = now; self.t_echo = None; self.c_lka = self.c_lca = 0
        if self.wait:
            if not known and now - self.t_on < 200: self.lka, self.lca, self.master = lka, lca, set()      # not known yet: the IPC levels pass through
            else:
                if known and self.spd >= 200: self.lka, self.lca, self.master = lka, lca, set()              # on the road: the IPC level as it is
                else: self.lka = self.lca = 1; self.master = {"lka", "lca"}; self.t_echo = None; self.init = 1   # standstill: both ON and master; stock start phase from the first RUN frame
                self.c_lka = self.c_lca = 0; self.wait = 0
        elif live:
            over = (now - self.t_echo >= 600) if self.t_echo is not None else (now - self.t_on >= 10000)   # 0.6 s: 3 x the echo round trip, far below the IPC's 2 s button hold
            for n, req in (("lka", lka), ("lca", lca)): self.sw(n, req, over, now)
        self.t_c8 = now; self.ign_seen = 1; self.ign_run = 1

    def sw(self, n, req, over, now):
        c = "c_" + n
        if n in self.master:                                                   # master until the IPC agrees (2 frames, after an echo) or the window is over
            if not over:
                if self.t_echo is None or now - self.t_echo < 300 or req != getattr(self, n): setattr(self, c, 0); return   # the echo needs up to 0.19 s to come back
                setattr(self, c, getattr(self, c) + 1)
                if getattr(self, c) < 2: return
            elif req != getattr(self, n): setattr(self, n, req); self.t_chg[n] = now   # the IPC kept its own level for the whole window: taken at once
            self.master.discard(n); setattr(self, c, 0); return
        # follow: OFF at once; ON only 300 ms after the last change of the state (the echo of that change must have made its round, else a ring starts)
        if req == getattr(self, n) or (req and self.fresh(self.t_chg[n], now, 300)): setattr(self, c, 0); return
        setattr(self, c, getattr(self, c) + 1)
        if getattr(self, c) >= 2: setattr(self, n, req); self.t_chg[n] = now; setattr(self, c, 0)

    def rx_160(self, now, kmh):
        self.inv = int(kmh is None)
        if kmh is not None: self.spd = int(round(kmh * 100))
        self.t_160 = now

    def rx_140(self, now, avail, deny): self.t_140 = now; self.avail = avail; self.deny = deny
    def pscm_ok(self, now): return self.fresh(self.t_140, now, 250) and self.avail == 3 and not self.deny
    def spd_ok(self, now): return not self.inv and self.fresh(self.t_160, now, 500)
    def sending(self, now): return self.ign_live(now)
    def echo_sending(self, now): return self.ign_live(now) and not self.wait   # 0x1B5 is held back until the start case is decided
    def a5_sending(self, now): return self.ign_live(now) and self.t_160 is not None and now - self.t_160 <= 1000
    def enabled(self): return bool(self.lka and self.lca and not self.wait and not self.init and not any(n in self.master and not self.b4[n] for n in ("lka", "lca")))

    def may_steer(self, now):                                                  # necessary and (with a moving request) sufficient for mode 6
        return bool(self.enabled() and now - self.t_c8 <= 500 and self.pscm_ok(now) and self.spd_ok(now))

    def a5(self, now, mode6, seq, q, vstate, hflags):
        """one 0x0A5 tick -> (LdwActvStats, LkaActvStats)"""
        if seq != self.seq: self.seq = seq; self.t_line = now
        raw = 0
        if self.fresh(self.t_line, now, 500) and vstate == 2 and hflags & 0xC0 == 0x80: raw = (q[0] == 0x96) | (q[1] == 0x96) << 1
        self.raw = raw
        for i in (0, 1):
            want, have = raw >> i & 1, self.vis >> i & 1
            if want == have: self.cv[i] = 0; continue
            self.cv[i] += 1
            if self.cv[i] >= (15 if want else 10): self.vis ^= 1 << i; self.cv[i] = 0
        if not self.spd_ok(now): self.gate = 0
        elif self.spd >= 3500: self.gate = 1
        elif self.spd < 3000: self.gate = 0
        if self.lka_o == 6 and not mode6: self.t_exit = now
        tail = self.fresh(self.t_exit, now, 200)                               # stock: (0,6) -> (0,7) -> ..., never straight to (7,7)
        if not self.lka: r = (0 if tail else 7, 7)                             # LKA off = (7,7), as the stock camera
        elif mode6: r = (0, 6)
        else:
            c = CODE[self.vis if self.gate else 0]
            r = (0 if c == 7 and tail else c, c if self.pscm_ok(now) and not self.fresh(self.t_exit, now, 600) else 7)
        self.ldw, self.lka_o = r
        return r

    def b5(self, now, hands_cam):
        """0x1B5 -> (b0, b1, b2[7:6], b3.0, b4.4)"""
        g = self.gate and self.spd_ok(now)
        if self.lka_o == 6: b0, b1 = 0x0D, 0xA0                                # steering: gate open and both lines, as stock
        else: b0, b1 = (0x0C | self.vis & 1 if g else 0, 0x80 | (self.vis >> 1) << 5 if g else 0)
        return (b0, b1, self.hands(now, hands_cam), self.lka, self.lca)

    def hands(self, now, cam):                                                 # only while the shim steers and 600 ms after it
        return cam if self.lka and self.lca and cam in (1, 2) and (self.lka_o == 6 or self.fresh(self.t_exit, now, 600)) and self.fresh(self.t_140, now, 250) else 0

    def starting(self, now): return bool(self.init and now - self.t_on < 2000)   # 0x1B5 = the stock start frame 00 00 01 D4 0A C0 FF FC
    def echo(self, now):                                                       # a valid 0x1B5 really went out
        if self.t_echo is None and not self.starting(now): self.t_echo = now


class Car:
    """shim + stock EyeQ receive routine; 10 ms steps: even = receive, odd = 0x0A5"""
    def __init__(self, ver="v3b"):
        import test_v3b_debug as D
        self.D = D; self.C = C = D.Cam(ver); self.L = L = C.L; self.U = L.U; self.b = L.b; self.M = Model(); self.k = 0; self.rc = 0
        self.v = dict(pm=7, lka=1, lca=1, bus0c8=1, kmh=80.0, bus160=1, avail=3, deny=0, bus140=1, ql=0x96, qr=0x96, eyeq=1, vstate=2, hflags=0x80, rq=0, hands=0, d8=0, tsr=1)
        self.b.poke(0xFEBE82DC, bytes(0x1FC)); self.M.seq = 0; self.q = (0, 0); self.M2 = None; self.pairs = collections.Counter(); self.tr = collections.Counter(); self.prev = None; self.n = 0
        # the Cam constructor already delivered one 0x0C8 / 0x160: tell the model
        self.M.rx_0c8(L.ms, 7, 1, 1); self.M.rx_160(L.ms, 80.0); self.rnd = random.Random(1)

    now = property(lambda s: s.L.ms)

    def tx(self, h):
        self.L.q.stop_pcs = self.L.stubs; self.U.SYM = self.C.sym
        return self.U.tx_call(self.L.q, self.b, self.L.rs, h)

    def step(self, check=True):
        L, U, b, v, M = self.L, self.U, self.b, self.v, self.M; k = self.k; self.k += 1
        L.ms += 10; U.set_time(b, L.ms); now = L.ms; U.SYM = self.C.sym; out = {}
        b.poke(0xFEBD2CAC, struct.pack("<I", v["vstate"])); b.poke(0xFEBD2DB4, struct.pack("<H", v["hflags"]))
        b.poke(U.get_tx_buf_addr(b, 11), bytes([0, 0, 0, 0, 0, 0, (v["d8"] & 0xF9) | v["hands"] << 1, 0]))
        if k % 2 == 0:
            if v["bus0c8"]: L.rx(0x0C8, U.make_0c8(pm=v["pm"], lka_on=v["lka"], lca_on=v["lca"])); M.rx_0c8(now, v["pm"], v["lka"], v["lca"])
            if v["bus160"]: L.rx(0x160, bytes([2, 0, 0x7F, 0xFF, 0, 0, 0, 0]) if v["kmh"] is None else U.make_160(v["kmh"])); M.rx_160(now, v["kmh"])
            if v["bus140"]: self.rc = (self.rc + 1) & 15; L.rx(0x140, U.make_140(self.rc, v["avail"], v["deny"], 0)); M.rx_140(now, v["avail"], v["deny"])
            if check and (v["bus0c8"] or v["bus140"]):
                ste = L.ste; assert (ste != 0) == M.may_steer(now) and (ste != 2 or M.lka_o == 6), ("0x417", now, ste, vars(M))
        else:
            b.poke(U.get_tx_buf_addr(b, 6), bytes([self.rnd.randrange(256), k & 255, k >> 8 & 255, 0x7D, v["rq"] << 2, 0x80, 0x10, 0]))
            r = self.tx(6); out["a5"] = r
            if not M.sending(now) or not M.a5_sending(now):
                M.reset()
                if check: assert r is None, ("0x0A5 while it must be silent", now, r)
            else:
                assert r is not None and r[0] == 0x0A5, (now, r)
                d = r[1]; chk(d); got = (d[1] >> 4 & 7, d[3] >> 4 & 7); m6 = got[1] == 6
                exp = M.a5(now, m6, b.peek(SEQ_E0, 1)[0], self.q, v["vstate"], v["hflags"])
                if check:
                    assert got == exp, ("0x0A5 state", now, got, exp, vars(M), v)
                    assert m6 == (M.may_steer(now) and v["rq"] == 1), ("mode 6", now, m6, v, vars(M))
                    assert got in STOCK_PAIRS, got
                    if self.prev is not None and self.prev[1] == 6 and not m6: assert got[1] == 7, ("LCA must be left through x,7", self.prev, got)
                self.pairs[got] += 1
                if self.prev is not None and self.prev != got: self.tr[(self.prev, got)] += 1
                self.prev = got; self.n += 1
        if k % 5 == 2 and v["eyeq"]:
            D = self.D; self.C.eyeq(0xE0, D.road(D.line(q=v["ql"]), D.line(q=v["qr"]), k)); self.q = (v["ql"], v["qr"])     # what the last delivered message said
        if k % 3 == 0 and v["tsr"]:                                              # tsr=0: the 30 ms carrier of 0x1B5 is not running (no echo on the bus)
            r = self.tx(13); out["b5"] = r
            if not M.sending(now):
                M.reset()
                if check: assert r is None, ("0x1B5 with ignition off", now)
            elif not M.echo_sending(now):
                assert r is None, ("0x1B5 before the start case is decided", now); out.pop("b5")
            else:
                M.echo(now)
                assert r is not None and r[0] == 0x1B5; d = r[1]
                got = (d[0], d[1], d[2] >> 6, d[3] & 1, d[4] >> 4 & 1)
                if M.starting(now): assert d == bytes.fromhex("000001D40AC0FFFC"), ("0x1B5 start frame", now, d.hex())
                elif check: assert got == M.b5(now, v["hands"]) and d[3] in (0xD6, 0xD7) and d[2] & 0x37 == 0x01, ("0x1B5", now, d.hex(), M.b5(now, v["hands"]), vars(M))
                self.n += 1
        if k % 5 == 3:
            r = self.tx(4); out["dbg"] = r
            if not M.sending(now): M.reset()
            elif r is not None and r[1][0] & 15 == 12 and check:
                d = r[1]; e6 = M.raw << 6 | M.vis << 4 | M.gate << 3 | 4 | M.lka << 1 | M.lca
                e7 = M.ldw << 5 | M.lka_o << 2 | M.hands(now, v["hands"])
                assert d[2] == (v["d8"] & 0xF9) | v["hands"] << 1 and d[6] == e6 and d[7] == e7, ("page 12", now, d.hex(), hex(e6), hex(e7), vars(M))
                self.n += 1
        return out

    def run(self, sec, **kw):
        self.v.update(kw); o = []
        for _ in range(int(round(sec * 100))): o.append(self.step())
        return o

    def a5_states(self, o): return [(x["a5"][1][1] >> 4 & 7, x["a5"][1][3] >> 4 & 7) for x in o if x.get("a5")]
    def b5s(self, o): return [x["b5"][1] for x in o if x.get("b5")]


# --------------------------------------------------------------------------------------------------------------- tests
def i1(_):
    A = pickle.load(open(CACHE, "rb")); n = 0; seen = collections.Counter()
    for ln in A:
        for d in A[ln][1]:
            if len(d) < 8: continue
            n += 1; seen[(d[1] >> 4 & 7, d[3] >> 4 & 7)] += 1
            assert d[2] == cs1(d) and d[5] == cs2(d), (ln, bytes(d).hex())
    assert n > 300000 and STOCK_PAIRS <= set(seen) and sum(seen[p] for p in STOCK_PAIRS) > 0.95 * n and any(k[0] not in (0, 7) for k in seen), (n, seen)
    return "i1 both 0x0A5 checksum formulas hold on %d stock car frames (LdwActvStats 0/2/3/5/7 all present); the 8 codes V3B sends are %.1f %% of them" % (n, 100 * sum(seen[p] for p in STOCK_PAIRS) / n), n


def i2(seed):
    r = random.Random(seed); c = Car(); c.rnd = random.Random(seed + 99); v = c.v; nxt = {}
    def seg(name, pick, lo, hi):
        if c.k >= nxt.get(name, 0): v[name] = pick(); nxt[name] = c.k + int(r.uniform(lo, hi) * 100)
    for _ in range(4500):
        seg("lka", lambda: r.choice((1, 1, 1, 0)), .02, 3.5); seg("lca", lambda: r.choice((1, 1, 1, 0)), .02, 3.5)
        seg("bus0c8", lambda: int(r.random() > .08), .1, 2.5); seg("pm", lambda: r.choice((7, 7, 7, 7, 7, 7, 0, 5)), .2, 4)
        seg("kmh", lambda: r.choice((r.uniform(0, 140), r.uniform(27, 38), r.uniform(60, 130), None)), .2, 3); seg("bus160", lambda: int(r.random() > .06), .1, 2)
        seg("avail", lambda: r.choice((3, 3, 3, 3, 1, 0)), .2, 3); seg("deny", lambda: int(r.random() < .05), .1, 1); seg("bus140", lambda: int(r.random() > .06), .1, 1.5)
        seg("ql", lambda: r.choice((0x96, 0x96, 0x96, 0x69, 0xF0, 0)), .05, 3); seg("qr", lambda: r.choice((0x96, 0x96, 0x96, 0x69, 0xF0, 0)), .05, 3)
        seg("eyeq", lambda: int(r.random() > .1), .2, 1.5); seg("vstate", lambda: r.choice((2, 2, 2, 2, 2, 1, 0x20)), .3, 3); seg("hflags", lambda: r.choice((0x80,) * 6 + (0xC0, 0, 0x40)), .3, 3)
        seg("rq", lambda: r.choice((1, 1, 0, 2)), .3, 4); seg("hands", lambda: r.randrange(4), .1, 2); seg("d8", lambda: r.randrange(256), .1, 2)
        c.step()
    assert len(c.pairs) >= 6 and c.pairs[(0, 6)] > 50 and c.pairs[(5, 5)] + c.pairs[(3, 3)] > 10 and c.pairs[(0, 0)] > 20, c.pairs
    return "i2 seed %d: %d frames (0x0A5, 0x1B5, page 12) and 0x417 equal to the model; states %s" % (seed, c.n, dict(sorted(c.pairs.items()))), c.n


class Ipc:
    """IPC as measured (4 logged starts + button logs): LKA = the echo bit sent back 100 ms later, valid or not, except for 2 s after a
    button press; LCA = its own menu level, which the echo does not move. copy_lca=1: the other possibility, LCA copied like LKA.
    cold = levels before the first echo; nvm: an IPC that keeps both levels by itself and never copies the echo"""
    def __init__(self, car, cold=(0, 1), nvm=None, copy_lca=0, delay=100):
        self.c = car; self.delay = delay; self.q = collections.deque(); self.hold = {}; self.req = dict(lka=cold[0], lca=cold[1]); self.nvm = nvm; self.copy = ("lka", "lca") if copy_lca else ("lka",)
    def press(self, n): self.req[n] ^= 1; self.hold[n] = self.c.now + 2000
    def run(self, sec, events=()):
        ev = sorted(events); o = []; t0 = self.c.now
        for _ in range(int(sec * 100)):
            t = (self.c.now - t0) / 1000
            while ev and ev[0][0] <= t + 1e-9: self.press(ev.pop(0)[1])
            while self.q and self.q[0][0] <= self.c.now:
                _, e = self.q.popleft()
                for n in self.copy:
                    if self.hold.get(n, 0) <= self.c.now and self.nvm is None: self.req[n] = e[n]
            if self.nvm is not None: self.req.update(self.nvm)
            self.c.v.update(lka=self.req["lka"], lca=self.req["lca"]); x = self.c.step(); o.append(x)
            if x.get("b5"): d = x["b5"][1]; self.q.append((self.c.now + self.delay, dict(lka=d[3] & 1, lca=d[4] >> 4 & 1)))
        return o


START = bytes.fromhex("000001D40AC0FFFC")                                     # the stock camera's 0x1B5 for the first ~1.97 s after RUN
def split(b):
    """0x1B5 frames of a standstill start -> (number of start frames, the valid frames after them)"""
    k = next((i for i, x in enumerate(b) if x != START), len(b)); assert all(x != START for x in b[k:]); return k, b[k:]


def ign_off(c, sec=1.5, **kw):
    c.run(sec, pm=0, **kw); c.v["pm"] = 7


def drive(c, ipc, kmh=80.):
    c.v["kmh"] = kmh; ipc.run(.5)


def i3(_):
    n = 0; grp = lambda it: [k for k, _g in itertools.groupby(it)]
    def moving(lka=1, lca=1, h2=0):                                                # a car on the road, both switches as given, IPC in step with it
        c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c, copy_lca=h2); ipc.run(3); drive(c, ipc)
        for nm, want in (("lka", lka), ("lca", lca)):
            if not want: ipc.run(.3, [(0.1, nm)])
        ipc.run(3); assert (c.M.lka, c.M.lca) == (lka, lca) and ipc.req == dict(lka=lka, lca=lca)
        return c, ipc
    # 1) start at standstill: the stock start frame for 2.00 s (the IPC copies its LKA 0), then LKA ON whatever the IPC showed before; the IPC
    #    agrees 0.1 s later. LCA: ON if the IPC copies the echo (copy_lca) or its menu says ON; a menu that says OFF wins after 0.6 s.
    for cold in ((0, 1), (0, 0), (1, 0), (1, 1)):
        for h2 in (0, 1):
            c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c, cold, copy_lca=h2); o = ipc.run(1.5); assert ipc.req["lka"] == 0 and c.L.ste == 0, (cold, h2)   # copied from the start frame
            o += ipc.run(2.5); n += len(o); k, b = split(c.b5s(o)); lca = 1 if h2 or cold[1] else 0
            assert 64 <= k <= 68 and b and all(x[3] == 0xD7 for x in b), (cold, h2, k)
            if lca: assert all(x[4] & 0x10 for x in b), (cold, h2)
            else: j = next(i for i, x in enumerate(b) if not x[4] & 0x10); assert 18 <= j <= 23 and all(not x[4] & 0x10 for x in b[j:]), (cold, j)
            assert ipc.req == dict(lka=1, lca=lca) and (c.M.lka, c.M.lca) == (1, lca) and not c.M.master, (cold, h2, c.M.master)
            drive(c, ipc); assert (c.a5_states(c.run(1, rq=1))[-1] == (0, 6)) == bool(lca)   # and LCA really steers
    # 1b) the IPC drops both levels for 60 ms right after the first valid echo: nothing latches
    for cold in ((0, 1), (1, 1)):
        c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c, cold); o = ipc.run(2.0); keep = dict(ipc.req); c.v.update(lka=0, lca=0); o += c.run(.06); ipc.req = keep; o += ipc.run(1.5); n += len(o)
        k, b = split(c.b5s(o)); assert all(x[3] == 0xD7 and x[4] & 0x10 for x in b) and ipc.req == dict(lka=1, lca=1) and not c.M.master, cold
    # 1c) speed jumps to 80 km/h with a steering request during the start phase: no steering while the echo still says "not valid"
    c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c, (1, 1), nvm=dict(lka=1, lca=1)); c.v.update(rq=1); ipc.run(.04); c.v["kmh"] = 80.; o = ipc.run(4); n += len(o)
    st = c.a5_states(o); i6 = next(i for i, x in enumerate(st) if x[1] == 6); assert 2.0 <= (i6 * .02 + .04) <= 2.1 and all(x[1] != 6 for x in st[:i6]), i6     # this IPC holds both levels ON: free as soon as the start phase is over
    # 2) buttons while driving
    c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); ipc.run(3); drive(c, ipc)
    o = ipc.run(8, [(1.0, "lka"), (5.0, "lka")]); b = c.b5s(o); n += len(o)       # LKA button: off, 4 s later on again
    assert grp(x[3] for x in b) == [0xD7, 0xD6, 0xD7] and all(x[4] & 0x10 for x in b) and ipc.req == dict(lka=1, lca=1)
    k = next(i for i, x in enumerate(b) if x[3] == 0xD6); assert 33 <= k <= 36, k                                  # taken 40..60 ms after the press
    o = ipc.run(1, [(0.5, "lka")]); s = c.a5_states(o); assert s[-1] == (7, 7) and c.L.ste == 0; ipc.run(3); assert ipc.req["lka"] == 0 and c.M.lka == 0   # stays off after the hold
    ipc.run(3, [(0.5, "lka")]); assert ipc.req["lka"] == 1 and c.M.lka == 1
    c.run(.5, rq=1); assert c.a5_states(c.run(.2))[-1] == (0, 6)
    o = ipc.run(4, [(1.0, "lca")]); s = c.a5_states(o); b = c.b5s(o); n += len(o)   # LCA switch off while steering
    assert grp(x[4] >> 4 & 1 for x in b) == [1, 0] and all(x[3] == 0xD7 for x in b)
    i6 = [i for i, x in enumerate(s) if x[1] == 6]; assert i6 and max(i6) <= 53 and c.L.ste == 0, max(i6)      # <= 60 ms after the request
    assert s[max(i6) + 1][1] == 7 and s[-1] == (0, 0) and ipc.req["lca"] == 0, s[-1]                      # lane display goes on, IPC keeps it off
    o = ipc.run(4, [(0.5, "lca")]); assert c.a5_states(o)[-1] == (0, 6) and ipc.req["lca"] == 1          # on again
    for gap in (0.03, 0.3):                                                    # two presses in quick succession end where the driver left it
        o = ipc.run(4, [(0.5, "lka"), (0.5 + gap, "lka")]); assert ipc.req == dict(lka=1, lca=1) and c.M.lka == 1 and c.b5s(o)[-1][3] == 0xD7, gap
    # 3) a press at any moment of a standstill start is taken: the master window (0.6 s from the first valid echo) is shorter than the IPC's 2 s hold
    for tp in (0.01, 0.05, 0.2, 0.5, 1.0, 1.5, 1.9, 2.0, 2.2, 2.5, 3.0, 3.5):
        c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); o = ipc.run(6.5, [(tp, "lca")]); k, b = split(c.b5s(o)); n += len(o)       # LCA menu: off
        assert grp(x[4] >> 4 & 1 for x in b) == [1, 0] and all(x[3] == 0xD7 for x in b) and ipc.req == dict(lka=1, lca=0) and (c.M.lka, c.M.lca) == (1, 0) and not c.M.master, tp
        c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); o = ipc.run(6.5, [(tp, "lka")]); k, b = split(c.b5s(o)); n += len(o)       # LKA button
        if tp <= 2.0: assert all(x[3] == 0xD7 for x in b) and ipc.req == dict(lka=1, lca=1) and c.M.lka == 1, tp   # the IPC still showed LKA 0 (start frame): the press asks for ON, which it gets
        else: assert grp(x[3] for x in b) == [0xD7, 0xD6] and ipc.req == dict(lka=0, lca=1) and c.M.lka == 0, tp   # the IPC showed ON already: the press is OFF
    # 4) an IPC that keeps "LCA off" by itself: the echo stands for 0.6 s, but the shim never steers against that level
    c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c, nvm=dict(lka=1, lca=0)); c.v.update(rq=1); ipc.run(.04); c.v["kmh"] = 80.; o = ipc.run(8); k0, b = split(c.b5s(o)); n += len(o)
    k = next(i for i, x in enumerate(b) if not x[4] & 0x10); assert 18 <= k <= 23 and all(not x[4] & 0x10 for x in b[k:]) and all(x[3] == 0xD7 for x in b), k
    assert all(x[1] != 6 for x in c.a5_states(o)) and c.a5_states(c.run(1))[-1] == (0, 0)
    # 5) 0x0C8 gap (> 1 s): OFF wins
    c, ipc = moving(lka=0); c.run(1.5, bus0c8=0); c.v["bus0c8"] = 1; ipc.run(5); assert c.M.lka == 0 and ipc.req["lka"] == 0 and c.M.lca == 1      # OFF stays OFF
    for nm in ("lka", "lca"):                                                  # OFF pressed during a 1.2 s gap or right after it: taken, no steering against it
        for tp in (0.3, 0.9, 1.19, 1.25, 1.7):
            c, ipc = moving(); c.v["rq"] = 1; ipc.run(1); assert c.a5_states(c.run(.1))[-1] == (0, 6)
            c.v["bus0c8"] = 0; ipc.run(1.2, [(tp, nm)] if tp < 1.2 else []); c.v["bus0c8"] = 1
            o = ipc.run(4, [(tp - 1.2, nm)] if tp >= 1.2 else []); st = c.a5_states(o); n += len(o)
            late = [i for i, x in enumerate(st) if x[1] == 6]
            if tp < 1.2: assert not late, (nm, tp, late[:3])                                              # pressed in the gap: mode 6 never returns
            else: assert not late or max(late) <= (tp - 1.2) * 50 + 3, (nm, tp, max(late))                # pressed after it: <= 60 ms
            assert getattr(c.M, nm) == 0 and ipc.req[nm] == 0 and c.a5_states(c.run(1))[-1][1] != 6, (nm, tp)
    c, ipc = moving(lca=0, h2=1); c.v["rq"] = 1; c.run(1.5, bus0c8=0); c.v["bus0c8"] = 1; ipc.req = dict(lka=0, lca=1); ipc.q.clear(); o = ipc.run(3); n += len(o)   # an IPC that copies both echoes fell back to its cold levels (LKA 0, LCA 1)
    assert c.M.lca == 0 and ipc.req["lca"] == 0 and c.M.lka == 0 and all(x[1] != 6 for x in c.a5_states(o))          # LCA does not come back; LKA goes off with the IPC (safe side)
    c, ipc = moving(lca=0); c.run(1.5, bus0c8=0); c.v["bus0c8"] = 1; o = ipc.run(4, [(0.05, "lca")]); assert c.M.lca == 1 and ipc.req["lca"] == 1    # ON pressed right after the gap: taken (the IPC holds it past the window)
    # 6) ignition start while the car is moving (camera restarted on the road): the IPC level is taken as it is, nothing comes back ON
    for req in (dict(lka=0, lca=1), dict(lka=1, lca=0), dict(lka=0, lca=0), dict(lka=1, lca=1)):
        for late160 in (0, 1):                                                 # late160: the first speed frame arrives after the first 0x0C8
            for kmh in (80., 2.5):
                c, ipc = moving(**req); c.v["rq"] = 1; ipc.run(1); c.run(1.5, pm=0, bus160=1 - late160, kmh=kmh); c.v.update(pm=7, bus160=1); o = ipc.run(3); b = c.b5s(o); n += len(o)
                assert b and all(x[3] & 1 == req["lka"] and x[4] >> 4 & 1 == req["lca"] for x in b), (req, late160, kmh, [x.hex() for x in b[:3]])
                assert ipc.req == req and (c.a5_states(o)[-1] == (0, 6)) == (req == dict(lka=1, lca=1)), (req, c.a5_states(o)[-1])   # the rig's PSCM is ready at any speed
                if req != dict(lka=1, lca=1): assert all(x[1] != 6 for x in c.a5_states(o))
    # 7) no speed frame at an ignition start: no echo for 200 ms, then it counts as a standstill start
    c = Car(); ign_off(c, bus160=0); ipc = Ipc(c); o = ipc.run(1); b = [x.get("b5") for x in o]; n += len(o)
    k = next(i for i, x in enumerate(b) if x is not None); assert 19 <= k <= 22 and all(x[1] == START for x in b[k:] if x is not None), k
    o = ipc.run(2.5); n += len(o); k, b = split(c.b5s(o)); assert 28 <= k <= 36 and all(x[3] == 0xD7 and x[4] & 0x10 for x in b) and ipc.req == dict(lka=1, lca=1) and not c.M.master, k
    # 8) no echo can be sent: the state stands for 10 s but the shim does not steer against the IPC level; then the IPC is followed
    c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); c.v.update(tsr=0, rq=1); ipc.run(.04); c.v["kmh"] = 80.; o = ipc.run(9.8); assert c.M.lka == 1 and c.M.lca == 1 and all(x[1] != 6 for x in c.a5_states(o))
    o = ipc.run(0.4); n += len(o); assert c.M.lka == 0 and c.M.lca == 1 and c.a5_states(o)[-1] == (7, 7) and c.L.ste == 0
    c.v["tsr"] = 1; o = ipc.run(4); assert all(x[3] == 0xD6 for x in c.b5s(o)) and ipc.req["lka"] == 0                              # echo back: stays off until the driver presses
    ipc.run(3, [(0.5, "lka")]); assert c.M.lka == 1 and ipc.req["lka"] == 1
    c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); c.v["tsr"] = 0; ipc.run(4); c.v["tsr"] = 1; o = ipc.run(6); n += len(o)                   # echo starts 4 s late: the window starts with it
    assert all(x[3] == 0xD7 and x[4] & 0x10 for x in c.b5s(o)) and ipc.req == dict(lka=1, lca=1)
    return "i3 switch protocol with an IPC model: standstill start with the stock start frame (4 cold levels x 2 IPC kinds, level dip, speed jump), buttons, press at 12 moments of a start, IPC with its own LCA level, 0x0C8 gaps with presses in and after them, restart on the road (16 cases), no speed frame, late / missing echo", n + 4000


def i9(_):
    """round-3 review findings: no ring between the switch state and the IPC level, presses and gaps in the start phase"""
    n = 0; grp = lambda it: [k for k, _g in itertools.groupby(it)]
    def settled(c, ipc, o, nm="lka"):                                          # last 3 s: no change of the echo, state and IPC level equal
        b = c.b5s(o)[-100:]; e = {(x[3] & 1) if nm == "lka" else (x[4] >> 4 & 1) for x in b}
        return len(e) == 1 and getattr(c.M, nm) == ipc.req[nm] == e.pop()
    def moving(lka, delay):
        c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c, delay=delay); ipc.run(3); drive(c, ipc)
        if not lka: ipc.run(.3, [(0.1, "lka")])
        ipc.run(3); assert c.M.lka == lka == ipc.req["lka"]
        return c, ipc
    for delay in (70, 190):
        # a) LKA off, 0x0C8 gap of 1.6 s with an ON press in it, timed so that the IPC's 2 s hold ends where the master window ends
        for tp in (0.17, 0.19, 0.21, 0.23, 0.25, 0.27, 0.29):
            c, ipc = moving(0, delay); c.v["bus0c8"] = 0; ipc.run(1.6, [(tp, "lka")]); c.v["bus0c8"] = 1; o = ipc.run(7); n += len(o)
            assert settled(c, ipc, o), ("ring after a gap", delay, tp, grp(x[3] for x in c.b5s(o))[:12])
        # b) driving, LKA on: 0x0C8 shows LKA 0 for 2 and for 3 frames although the IPC did not ask for it
        for dip in (.04, .06):
            c, ipc = moving(1, delay); ipc.run(1); c.v["lka"] = 0; c.run(dip); o = ipc.run(6); n += len(o)
            assert settled(c, ipc, o) and len(grp(x[3] for x in c.b5s(o))) <= 2, ("ring after a level dip", delay, dip, grp(x[3] for x in c.b5s(o))[:12])
        # c) press in follow mode at a moment when the echo of the last change is still on its way (two presses 60..400 ms apart)
        for gap in (.06, .1, .15, .2, .3, .4):
            for first in (0, 1):
                c, ipc = moving(first, delay); o = ipc.run(7, [(1.0, "lka"), (1.0 + gap, "lka")]); n += len(o)
                assert settled(c, ipc, o) and c.M.lka == first, ("double press", delay, gap, first)
    # d) cold start, ON press at 0.5 s, OFF press at 1.0 s: the OFF press is still held when the master window ends -> OFF
    c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); o = ipc.run(8, [(0.5, "lka"), (1.0, "lka")]); n += len(o); assert settled(c, ipc, o) and c.M.lka == 0
    for p2 in (0.52, 0.6, 0.7, 1.5, 1.9, 2.05, 2.3, 2.6, 3.0):                  # any second press: no ring, state and IPC equal at the end
        c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); o = ipc.run(8, [(0.5, "lka"), (p2, "lka")]); n += len(o); assert settled(c, ipc, o), p2
    # e) 0x0C8 gap (> 1 s) that begins inside the start phase: the IPC's LKA 0 (its copy of the start frame) is not an OFF request
    for g0, g1 in ((0.3, 1.4), (0.9, 2.2), (1.5, 2.7), (1.9, 3.2)):
        c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); ipc.run(g0); c.v["bus0c8"] = 0; ipc.run(g1 - g0); c.v["bus0c8"] = 1; o = ipc.run(5); n += len(o)
        b = c.b5s(o); assert all(x != START for x in b) and settled(c, ipc, o) and c.M.lka == 1 and c.M.lca == 1 and not c.M.master, (g0, g1)
    #    the gap begins late in the start phase, valid echoes go out during it (the IPC shows ON), the driver presses LKA OFF in the gap: OFF stays
    for g0 in (1.05, 1.5, 1.9):
        for delay in (70, 190):
            c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c, delay=delay); c.v["rq"] = 1; ipc.run(g0); c.v["bus0c8"] = 0; ipc.run(2.4 - g0); assert ipc.req["lka"] == 1, (g0, delay)
            ipc.run(1.5, [(0.0, "lka")]); c.v.update(bus0c8=1, kmh=80.); o = ipc.run(6); n += len(o)
            assert settled(c, ipc, o) and c.M.lka == 0 and all(x[1] != 6 for x in c.a5_states(o)), ("OFF press in a gap at the end of the start phase", g0, delay)
    #    ... and an OFF press of the LCA menu during such a gap is taken, with no steering against it
    c = Car(); ign_off(c, kmh=0.); ipc = Ipc(c); c.v["rq"] = 1; ipc.run(.3); c.v.update(bus0c8=0, kmh=80.); ipc.run(1.1, [(0.5, "lca")]); c.v["bus0c8"] = 1; o = ipc.run(5); n += len(o)
    assert c.M.lca == 0 and ipc.req["lca"] == 0 and all(x[1] != 6 for x in c.a5_states(o))
    # f) warm start (IPC shows ON, ON), steering request, PSCM ready, the first speed frame comes after the first 0x0C8: no mode 6 before the start phase is over
    c = Car(); ign_off(c, bus160=0, kmh=0.); c.v.update(bus160=1, rq=1, lka=1, lca=1); o = c.run(1.9); n += len(o); st = c.a5_states(o)
    assert st and all(x[1] != 6 for x in st) and c.L.ste == 0, [x for x in st if x[1] == 6][:3]
    return "i9 no ring between switch state and IPC level (gap + press, level dip, double presses, IPC delay 70 / 190 ms), double press and 0x0C8 gap in the start phase, no steering before the start case is decided", n


def i4(_):
    c = Car(); c.run(1); n = 0
    for h in range(4):                                                         # not steering: never
        o = c.run(.1, hands=h, d8=0xFF); assert c.b5s(o)[-1][2] >> 6 == 0; n += 1
    c.run(1, rq=1, hands=0); assert c.a5_states(c.run(.1))[-1] == (0, 6)
    for h in range(4):
        for d8 in (0, 0xFF, 0x55, 0xAA):
            o = c.run(.1, hands=h, d8=d8); b = c.b5s(o)[-1]; n += 1; assert b[2] >> 6 == (h if h in (1, 2) else 0) and b[2] & 0x3F in (0x01, 0x09), (h, b.hex())
    o = c.run(.7, bus140=0, hands=2); assert c.b5s(o)[-1][2] >> 6 == 0; c.run(1.5, bus140=1); assert c.a5_states(c.run(.1))[-1] == (0, 6)   # PSCM silent: no request
    o = c.run(2, rq=0, hands=2); h = [x[2] >> 6 for x in c.b5s(o)]; k = h.index(0); assert set(h[:k]) == {2} and 19 <= k <= 22 and not any(h[k:]), (k, h[:30])   # 600 ms after steering
    c.run(1.5, rq=1); c.run(.2, lka=0, hands=2); assert c.b5s(c.run(.1))[-1][2] >> 6 == 0 and c.M.lka == 0            # LKA off: no request
    return "i4 hands-on request 0x3D8 b6[2:1] -> 0x1B5 b2[7:6] only while the shim steers and 600 ms after: 1 -> 1, 2 -> 2, 0 and 3 -> 0; nothing with the PSCM silent or LKA off", n


def i5(_):
    c = Car(); c.run(1, kmh=0.); up = dn = None; n = 0
    for x in range(0, 500):
        kmh = x / 10; b = c.b5s(c.run(.06, kmh=kmh))[-1]; n += 1
        if b[0] and up is None: up = kmh
    for x in range(500, 200, -1):
        kmh = x / 10; b = c.b5s(c.run(.06, kmh=kmh))[-1]; n += 1
        if not b[0] and dn is None: dn = kmh
    assert up == 35.0 and dn == 29.9, (up, dn)
    c.run(4, kmh=80.); o = c.run(.5, lka=0); b = c.b5s(c.run(.2))[-1]; assert b[:2] == bytes([0x0D, 0xA0]) and b[3] == 0xD6, b.hex()      # LKA off: gate and line bits stay (stock)
    assert c.a5_states(c.run(.1))[-1] == (7, 7)                                                                                    # LKA off = (7,7), as the stock camera
    b = c.b5s(c.run(.7, kmh=None))[-1]; assert b[:2] == b"\0\0"                                                                        # invalid speed
    return "i5 speed gate on at 35.0, off below 30.0 km/h; gate and line bits also with LKA off; closed with invalid speed", n


def first_change(states, t0=0):
    return next((i for i, s in enumerate(states) if s != states[0]), None)


def i6(_):
    c = Car(); c.run(2, ql=0, qr=0); assert c.a5_states(c.run(.1))[-1] == (7, 7); n = 0
    s = c.a5_states(c.run(1, ql=0x96)); k = first_change(s); assert s[k] == (5, 5) and 15 <= k <= 19, k               # 300 ms (+ the 50 ms message period)
    s = c.a5_states(c.run(1, qr=0x96)); k = first_change(s); assert s[k] == (0, 0) and 15 <= k <= 19, k
    s = c.a5_states(c.run(1, ql=0x69)); k = first_change(s); assert s[k] == (3, 3) and 10 <= k <= 14, k               # medium is not enough; 200 ms
    s = c.a5_states(c.run(1, ql=0x96, qr=0xF0)); assert s[-1] == (5, 5) and set(s) <= {(3, 3), (7, 7), (5, 5)}, set(s)
    c.run(1, qr=0x96); s = c.a5_states(c.run(2, eyeq=0)); k = first_change(s); assert s[k] == (7, 7) and 33 <= k <= 39, k   # EyeQ silent: 500 ms + 200 ms
    s = c.a5_states(c.run(1, eyeq=1)); k = first_change(s); assert s[k] == (0, 0) and 15 <= k <= 20, k
    for kw, back in ((dict(vstate=1), dict(vstate=2)), (dict(hflags=0xC0), dict(hflags=0x80)), (dict(hflags=0), dict(hflags=0x80))):
        s = c.a5_states(c.run(.5, **kw)); assert s[-1] == (7, 7), kw; c.run(.5, **back); n += 1
    s = c.a5_states(c.run(.5, avail=1)); assert s[-1] == (0, 7) and set(s) <= {(0, 0), (0, 7)}                         # PSCM not ready: LkaActvStats 7, lines stay
    s = c.a5_states(c.run(.5, avail=3)); assert s[-1] == (0, 0)
    s = c.a5_states(c.run(.6, bus140=0)); assert s[-1] == (0, 7); c.run(.3, bus140=1)
    s = c.a5_states(c.run(1, kmh=25.)); assert s[-1] == (7, 7)                                                        # below the gate
    s = c.a5_states(c.run(.3, kmh=90.)); assert s[-1] == (0, 0)                                                       # lines were tracked meanwhile
    c.run(.5, pm=0); c.v["pm"] = 7; s = c.a5_states(c.run(.25)); assert set(s) == {(7, 7)}, set(s)                     # after ignition off the display starts empty
    return "i6 debounce 300 / 200 ms, medium grade, silent EyeQ, vision state, host line blanking, PSCM not ready, speed gate, restart", n + 12


def i7(_):
    c = Car(); c.run(1.5); n = 0
    for dur, why in ((1.5, dict(rq=0)), (1.5, dict(deny=1)), (1.5, dict(avail=1))):
        c.run(1.5, rq=1, deny=0, avail=3); o = c.run(.1); assert c.a5_states(o)[-1] == (0, 6) and c.b5s(o)[-1][:2] == bytes([0x0D, 0xA0])
        s = c.a5_states(c.run(dur, **why)); k = next(i for i, x in enumerate(s) if x[1] != 6); n += 1
        assert s[k] == (0, 7) and all(x == (0, 7) for x in s[k:k + 31]), (why, s[k:k + 33])                          # 600 ms of (0,7), both ends included
        if why == dict(rq=0): assert s[k + 31] == (0, 0) and k <= 1, (k, s[k + 31])
    c.run(1.5, rq=1, deny=0, avail=3, ql=0, qr=0); o = c.run(.1); assert c.a5_states(o)[-1] == (0, 6) and c.b5s(o)[-1][:2] == bytes([0x0D, 0xA0])   # steering without good lines: shown as stock shows LCA
    s = c.a5_states(c.run(1, rq=0)); k = next(i for i, x in enumerate(s) if x[1] != 6); n += 1
    assert all(x == (0, 7) for x in s[k:k + 11]) and all(x == (7, 7) for x in s[k + 11:]), s[k:k + 14]              # no line code follows: (0,7) for 200 ms, then (7,7)
    c.run(1.5, rq=1, ql=0x96, qr=0x96); assert c.a5_states(c.run(.1))[-1] == (0, 6)
    s = c.a5_states(c.run(1, lka=0)); k = next(i for i, x in enumerate(s) if x[1] != 6); n += 1
    assert k <= 3 and all(x == (0, 7) for x in s[k:k + 11]) and all(x == (7, 7) for x in s[k + 11:]), s[k:k + 14]   # LKA off while steering: stock (0,6) -> (0,7) 180 ms -> (7,7)
    return "i7 LCA is left through (0,7): 600 ms before the lines return, 200 ms when none follow or LKA is off; 0x1B5 shows both lines while steering", n


def i8(_):
    """directed frame bytes: nothing but the three state fields and LaChecksum2 differs from V3A in 0x0A5"""
    a, b = Car("v3a"), Car("v3b"); n = 0
    for kw in (dict(), dict(rq=1), dict(ql=0), dict(qr=0), dict(lka=0), dict(lka=1, rq=1, ql=0x96, qr=0x96)):
        for c in (a, b): c.v.update(kw)
        for j in range(450):
            x, y = a.step(check=False), b.step(check=False)
            if "a5" in x and j >= 150:                                 # V3B takes a switch level two 0x0C8 frames later: compare once settled
                p, q = bytearray(x["a5"][1]), bytearray(y["a5"][1]); chk(q); n += 1
                assert (p[3] >> 4 & 7 == 6) == (q[3] >> 4 & 7 == 6), (kw, p.hex(), q.hex())
                for z in (p, q): z[1] &= 0x8F; z[3] &= 0x8F; z[5] = 0
                assert p == q, (kw, p.hex(), q.hex())
    assert n == 6 * 150
    return "i8 0x0A5 angle, curvature, ramp, counter and LaChecksum1 byte-identical to V3A in 6 situations (steering included)", n


JOBS = [(i1, 0)] + [(i2, s) for s in range(4)] + [(i3, 0), (i9, 0), (i4, 0), (i5, 0), (i6, 0), (i7, 0), (i8, 0)]


def go(j):
    try: return (True,) + j[0](j[1])
    except Exception as x:
        import traceback; return False, "%s(%s) FAIL %r\n%s" % (j[0].__name__, j[1], x, traceback.format_exc()[-1500:]), 0


def main():
    t0 = time.time()
    with Pool(4) as p: R = p.map(go, JOBS, chunksize=1)
    for ok, msg, n in R: print("%s %s (%d)" % ("OK  " if ok else "FAIL", msg, n))
    good = all(r[0] for r in R); print("part I: %d/%d, %.0f s" % (sum(r[0] for r in R), len(R), time.time() - t0))
    json.dump(dict(status="PASS" if good else "FAIL", img_sha256=hashlib.sha256(open(os.path.join(BUILD, "v3b_mk35_unified.bin"), "rb").read()).hexdigest(),
                   tests=[(r[1], r[2]) for r in R]), open(os.path.join(BUILD, "v3b_test_i.json"), "w"), indent=1)
    return good


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
