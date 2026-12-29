"""V3B part J: "like the factory camera?" Replay of a real drive of THIS car with the factory camera and the AU steering firmware
(session_20261223_155346). The shim (RH850 machine code) gets the car's real 0x0C8 / 0x160 / 0x140 frames; which lines are usable
and when lane centering is wanted is taken from what the factory camera sent at that moment. Compared: the state fields the shim
puts into 0x0A5 and the gate / switch bits of 0x1B5 against the factory camera's own frames.
Not comparable and left out: moments when the factory camera was steering as LKA aid or warning (codes 2 / 4), which V3B never sends.
What the number means: the lines are derived from the factory frame that is compared afterwards, so this measures the shim's
state logic and timing with the same inputs, NOT the FF4 camera's vision. A second, harder figure is printed with the lines taken
from the factory 0x1B5 line bits instead (the factory codes are not a pure function of those, so it must be lower).
Two more factory recordings (car log cache of the DBC work): K1 = the only drive with the LKA button OFF (0212261948, 175 s),
lines from 0x1B5, so "LKA off = (7,7) although lines are seen" is really tested; K2 = a cold start (2911261655) from ignition off."""
import bisect, collections, csv, glob, hashlib, json, os, pickle, sys, time
from multiprocessing import Pool
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
BUILD = os.path.join(REPO, "build")
LOG = os.path.join(REPO, "private", "logs", "drive")
CACHE = os.path.join(BUILD, "v3b_stock_replay_cache.pkl")                 # own extract of the five IDs below (no other data), rebuilt if missing
IDS = (0x0A5, 0x0C8, 0x140, 0x160, 0x1B5)
VIS = {0: 3, 5: 1, 3: 2, 7: 0}                                            # factory LdwActvStats -> lines (b0 left, b1 right)
WIN = 60.0
OLD = os.path.join(REPO, "private", "logs")
CACHE2 = os.path.join(BUILD, "v3b_stock_replay_cache2.pkl")              # own extract of the two older recordings (same five IDs)


def extract_old():
    if os.path.exists(CACHE2): return pickle.load(open(CACHE2, "rb"))
    R = {}
    for name in ("0212261948", "2911261655"):
        F = {}
        for i in IDS:
            A = pickle.load(open(os.path.join(OLD, "HS_%03X.pkl" % i), "rb")); t, d = A[name]
            F[i] = ([x / 1000 for x in t], [bytes(x) for x in d])
        R[name] = F
    pickle.dump(R, open(CACHE2, "wb")); return R


def source(src): return extract() if src == "drive" else extract_old()[src]


def extract():
    if os.path.exists(CACHE): return pickle.load(open(CACHE, "rb"))
    F = {i: ([], []) for i in IDS}; t0 = None; tags = {"%08X" % i: i for i in IDS}
    for fn in sorted(glob.glob(os.path.join(LOG, "HS_*.csv"))):
        with open(fn, encoding="utf-8-sig", errors="replace") as fh:
            for line in fh:
                r = line.split(",")
                if len(r) < 14 or r[1] not in tags: continue
                try: t = int(r[0]) / 1e6; d = bytes(int(x, 16) for x in r[6:14] if x.strip())
                except ValueError: continue
                if len(d) != 8: continue
                t0 = t if t0 is None else t0; a = F[tags[r[1]]]; a[0].append(t - t0); a[1].append(d)
    pickle.dump(F, open(CACHE, "wb")); return F


def window(w):
    import test_v3b_lane as LN
    src, lines, a, b = w; F = source(src); c = LN.Car(); v = c.v; M = c.M; U = c.U; L = c.L
    import struct
    cold = src == "2911261655"; t_set = 0.0 if cold else 4.0; off = collections.Counter(); ev = []
    if cold: c.run(1.5, pm=0, kmh=0.)                                      # K2: from ignition off
    c.b.poke(0xFEBD2CAC, struct.pack("<I", 2)); c.b.poke(0xFEBD2DB4, struct.pack("<H", 0x80))          # EyeQ in normal operation, vision usable
    idx = {i: bisect.bisect_left(F[i][0], a) for i in IDS}
    def last(i, t):
        j = bisect.bisect_right(F[i][0], t) - 1
        return F[i][1][j] if j >= 0 and t - F[i][0][j] < 0.3 else None
    agree = collections.Counter(); conf = collections.Counter(); gate = collections.Counter(); n = skip = 0; sw = collections.Counter()
    for k in range(int((b - a) * 100)):
        t = a + k / 100; s = last(0x0A5, t); kk = c.k; c.k += 1
        L.ms += 10; U.set_time(c.b, L.ms); now = L.ms; U.SYM = c.C.sym
        for i in (0x0C8, 0x160, 0x140):                                    # the car's own frames, in time order per ID
            while idx[i] < len(F[i][0]) and F[i][0][idx[i]] <= t:
                d = F[i][1][idx[i]]; idx[i] += 1; L.rx(i, d)
        if s is not None:
            ldw, lka = s[1] >> 4 & 7, s[3] >> 4 & 7
            vis = VIS.get(ldw, 3 if ldw in (2, 4) else 0); v["rq"] = int(lka == 6)
            if lines == "1b5":                                             # what the factory camera showed as seen, whatever its codes said
                x = last(0x1B5, t); vis = 0 if x is None else int(x[0] & 3 != 0) | int(x[1] >> 5 & 3 != 0) << 1
            v["ql"], v["qr"] = (0x96 if vis & 1 else 0xF0), (0x96 if vis & 2 else 0xF0)
        if kk % 5 == 2:
            D = c.D; c.C.eyeq(0xE0, D.road(D.line(q=v["ql"]), D.line(q=v["qr"]), kk))
        if kk % 2:
            c.b.poke(U.get_tx_buf_addr(c.b, 6), bytes([kk * 7 & 255, kk & 255, kk >> 8 & 255, 0x7D, v["rq"] << 2, 0x80, 0x10, 0]))
            r = c.tx(6)
            if r is None or s is None: continue
            d = r[1]; LN.chk(d); got = (d[1] >> 4 & 7, d[3] >> 4 & 7); ref = (s[1] >> 4 & 7, s[3] >> 4 & 7)
            assert got in LN.STOCK_PAIRS, got
            x = last(0x1B5, t)
            if cold: ev.append((round(t, 2), "a5", got))
            if x is not None and x[3] == 0xD6: off[got] += 1               # factory camera had LKA switched off
            if ref[0] in (1, 2, 4) or ref[1] in (2, 4) or t - a < t_set: skip += 1; continue      # LKA aid / warning; first 4 s = settling
            n += 1; agree[got == ref] += 1; conf[(ref, got)] += 1
        if kk % 4 == 0:
            r = c.tx(13); x = last(0x1B5, t)
            if cold and r is not None: ev.append((round(t, 2), "b5", (r[1][3], r[1][4] >> 4 & 1)))
            if r is not None and x is not None and t - a >= t_set and not cold:
                d = r[1]; gate[(d[0] >> 2, d[1] >> 7) == (x[0] >> 2, x[1] >> 7)] += 1; sw[(d[3] & 1, d[4] >> 4 & 1) == (x[3] & 1, x[4] >> 4 & 1)] += 1
    return w, n, skip, agree[True], dict(conf), gate[True], sum(gate.values()), sw[True], sum(sw.values()), dict(off), ev


def main():
    t0 = time.time(); F = extract(); T = F[0x0A5][0][-1]; O = extract_old()
    wins = [("drive", "ldw", x, x + WIN) for x in [T * i / 13 for i in range(1, 13)] if x + WIN < T]
    alt = [("drive", "1b5", x, y) for _, _, x, y in wins]
    k1 = [("0212261948", "1b5", x, x + 50.0) for x in (180.0, 230.0, 280.0, 330.0)]; k2 = [("2911261655", "1b5", 0.0, 12.0)]
    with Pool(4) as p: RA = p.map(window, wins + alt + k1 + k2, chunksize=1)
    R = RA[:len(wins)]; R2 = RA[len(wins):2 * len(wins)]; RK1 = RA[2 * len(wins):-1]; RK2 = RA[-1]
    n = sum(r[1] for r in R); ok = sum(r[3] for r in R); skip = sum(r[2] for r in R); conf = collections.Counter()
    for r in R: conf.update(r[4])
    g = sum(r[5] for r in R) / max(1, sum(r[6] for r in R)); s = sum(r[7] for r in R) / max(1, sum(r[8] for r in R))
    print("drive length %.0f s, %d windows of %.0f s; %d comparable 0x0A5 frames, %d left out (factory LKA aid / warning, window start)" % (T, len(wins), WIN, n, skip))
    print("0x0A5 state equal to the factory camera (same inputs, lines from the factory codes): %.1f %%" % (100 * ok / n))
    print("0x1B5 speed gate bits equal: %.1f %%   LKA / LCA switch echo equal: %.1f %%" % (100 * g, 100 * s))
    print("largest differences (factory -> V3B): " + ", ".join("%s->%s %.1f%%" % (a, b, 100 * c / n) for (a, b), c in sorted(((k, c) for k, c in conf.items() if k[0] != k[1]), key=lambda z: -z[1])[:8]))
    by = collections.Counter(); tot = collections.Counter()
    for (a, b), c in conf.items(): tot[a] += c; by[a] += c * (a == b)
    print("per factory state: " + ", ".join("%s %.0f%% of %d" % (k, 100 * by[k] / tot[k], tot[k]) for k in sorted(tot, key=lambda z: -tot[z])))
    n2 = sum(r[1] for r in R2); ok2 = sum(r[3] for r in R2); c2 = collections.Counter()
    for r in R2: c2.update(r[4])
    non6 = sum(c for (a, b), c in c2.items() if a[1] != 6); non6ok = sum(c for (a, b), c in c2.items() if a[1] != 6 and a == b)
    print("harder figure, lines from the factory 0x1B5 line bits: %.1f %% of %d frames (without the LCA frames: %.1f %%)" % (100 * ok2 / n2, n2, 100 * non6ok / max(1, non6)))
    print("   its largest differences (factory -> V3B): " + ", ".join("%s->%s %.1f%%" % (a, b, 100 * c / n2) for (a, b), c in sorted(((k, c) for k, c in c2.items() if k[0] != k[1]), key=lambda z: -z[1])[:8]))
    # K1: the drive with the LKA button off
    off = collections.Counter(); ck = collections.Counter()
    for r in RK1: off.update(r[9]); ck.update(r[4])
    nk = sum(r[1] for r in RK1); okk = sum(r[3] for r in RK1); noff = sum(off.values()); sk = sum(r[7] for r in RK1) / max(1, sum(r[8] for r in RK1))
    print("K1 LKA button off (0212261948): %d frames while the factory echo was OFF, V3B sent (7,7) in %.2f %% (other: %s); whole segment equal %.1f %%, switch echo equal %.2f %%"
          % (noff, 100 * off[(7, 7)] / max(1, noff), {k: v for k, v in off.items() if k != (7, 7)}, 100 * okk / max(1, nk), 100 * sk))
    k1ok = noff > 8000 and off[(7, 7)] / noff >= 0.995 and sum(v for k, v in off.items() if k[1] != 7) <= 5 and sk >= 0.995 and all(a[1] == 6 for (a, b), c in ck.items() if b[1] == 6)     # a few frames at the two button edges; never steering when the factory camera was not and all(a[1] == 6 for (a, b), c in ck.items() if b[1] == 6)
    # K2: cold start
    ev = RK2[10]; FS = O["2911261655"]; t_run = next(t for t, d in zip(*FS[0x0C8]) if d[5] >> 3 >= 6); t_fac = next(t for t, d in zip(*FS[0x1B5]) if d[3] == 0xD7)
    t_ipc = next(t for t, d in zip(*FS[0x0C8]) if d[4] & 2 and t > t_fac - 0.5)
    b5 = [(t, x) for t, k, x in ev if k == "b5"]; a5 = [(t, x) for t, k, x in ev if k == "a5"]
    t_first = b5[0][0]; t_on = next(t for t, x in b5 if x[0] == 0xD7)
    print("K2 cold start (2911261655): ignition RUN at %.2f s; factory echo ON at +%.2f s, the IPC follows %.0f ms later; V3B start frame from +%.2f s, echo ON at +%.2f s"
          % (t_run, t_fac - t_run, 1000 * (t_ipc - t_fac), t_first - t_run, t_on - t_run))
    k2ok = (t_first >= t_run - 0.02 and abs(t_on - t_fac) <= 0.10 and all(x == (0xD7, 1) for t, x in b5 if t >= t_on) and all(x == (0xD4, 0) or t >= t_on for t, x in b5)     # the stock start frame, then ON: as the factory camera
            and all(x[1] != 6 for t, x in a5) and a5 and all(x == (7, 7) for t, x in a5))
    print("   K1 %s, K2 %s" % ("ok" if k1ok else "FAIL", "ok" if k2ok else "FAIL"))
    good = n > 20000 and ok / n >= 0.90 and g >= 0.98 and s >= 0.999 and all(a[1] == 6 for (a, b), c in conf.items() if b[1] == 6) and k1ok and k2ok      # never steering when the factory camera was not
    good = good and all(a[1] == 6 for (a, b), c in c2.items() if b[1] == 6)
    json.dump(dict(status="PASS" if good else "FAIL", img_sha256=hashlib.sha256(open(os.path.join(BUILD, "v3b_mk35_unified.bin"), "rb").read()).hexdigest(),
                   frames=n, left_out=skip, state_equal=round(ok / n, 4), gate_equal=round(g, 4), switch_equal=round(s, 4), state_equal_lines_from_1b5=round(ok2 / n2, 4),
                   lka_off_frames=noff, lka_off_77=round(off[(7, 7)] / max(1, noff), 4), cold_start_echo_on_s=round(t_on - t_run, 2), factory_echo_on_s=round(t_fac - t_run, 2),
                   confusion=[[list(a), list(b), c] for (a, b), c in conf.most_common()]), open(os.path.join(BUILD, "v3b_test_j.json"), "w"), indent=1)
    print("part J: %s, %.0f s" % ("PASS" if good else "FAIL", time.time() - t0))
    return good


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
