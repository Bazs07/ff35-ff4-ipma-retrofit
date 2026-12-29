"""V3B part D: shim 0x430 AccEnbl edge -> REAL stock FUN_0011bb80 (Adaptive/Normal selection), closed over time.
Shim machine code (rx_gate_c) produces RB_430 / RB_3B3; their bits are fed to the stock function at 25 ms."""
import json, os, struct, sys, time
from multiprocessing import Pool
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(REPO, "sim")]
BUILD = os.path.join(REPO, "build")
RB_430, RB_3B3 = 0xFEBDF308, None


def run(job):
    """job = (name, version, de01, T_end, events, checks); events: (t, key, val), key in pm / cc / bus; time 0 = first awake"""
    name, ver, de01, T, events, checks = job
    from rh850_core import Bus, CPU
    from calmap import Cal
    import test_v3b_unit as U
    img = os.path.join(BUILD, "%s_mk35_unified.bin" % ver)
    U.SYM = json.load(open(img[:-4] + ".sym.json"))
    rom = open(img, "rb").read()
    c = Cal()
    bs = Bus(); bs.add_device(0xFFD00000, 0xFFD02000, U.SimpleMMIO()); bs.load_flash(0x10000, rom)
    s = CPU(bs); s.stop_pcs = {U.SENT, U.STOCK_RX_COMMON, U.STOCK_RX_IND, U.STOCK_TX_HW, U.STOCK_GET_PSW}
    bs.poke(0xFEBEE000, b"\x40\x00" * 512)
    ba = Bus(); ba.load_flash(0x10000, rom); a = CPU(ba); a.stop_pcs = {U.SENT}
    for rs, sz, fs, n in c.blocks:
        ba.poke(rs, c.d[fs - 0x290000:fs - 0x290000 + sz])
    ba.poke(0xFEBDE6E4, b"\x04"); ba.poke(0xFEBDE9F3, bytes([de01] * 5))
    st = dict(pm=0, cc=1, bus=1)           # cc: 1 = Adaptive (0x150 b2.6)
    ev = sorted(events); trace = []; edges = []; lvl = 0; last = None; res = {}; off_edges = 0
    chk = sorted(checks)
    for k in range(int(T / 0.025)):
        t = k * 0.025
        while ev and ev[0][0] <= t + 1e-9:
            _, key, val = ev.pop(0); st[key] = val
        U.set_time(bs, 3000 + k * 25)
        if st["bus"]:
            if k % 4 == 0: U.inject_rx(s, bs, 0, 0x150, bytes([0, 0, 0x40 if st["cc"] else 0, 0, 0, 0, 0, 0]))
            if k % 12 == 0: U.inject_rx(s, bs, 0, 0x360, bytes(8))    # 0x360 landing between 0x150 and 0x0C8 (seen in the car log)
            U.inject_rx(s, bs, 0, 0x0C8, U.make_0c8(pm=st["pm"]))
            if k % 6 == 1: U.inject_rx(s, bs, 0, 0x360, bytes(8))     # second 0x430 push site
        o = bs.peek(RB_430, 6); p = bs.peek(ADDR_3B3, 2)
        assert st["pm"] < 6 or not st["bus"] or o[0] & 4, "0x430 valid bit lost"
        b43 = (o[4] >> 3) & 1; ign = (p[0] >> 4) & 7
        if b43 != lvl:
            edges.append((round(t, 3), b43)); lvl = b43; off_edges += st["pm"] < 6
        ba.poke(0xFEBDF0A4, bytes([ign])); ba.poke(0xFEBDF0CE, bytes([b43])); ba.poke(0xFEBDF0AA, b"\0")
        a.reset_state(0x11BB80); a.R[3] = 0xFEBEEF00; a.R[31] = U.SENT; a.run(400000)
        assert a.stop_reason == ("stop_pc", U.SENT)
        v = ba.peek(0xFEBDB17F, 1)[0]
        if v != last: trace.append((round(t, 3), v)); last = v
        while chk and chk[0][0] <= t + 1e-9:
            tc, want = chk.pop(0); res[tc] = (v, want)
    ok = all(v == w for v, w in res.values()) and not chk and off_edges <= 1      # no chatter with ignition off
    return dict(name=name, ver=ver, de01=de01, ok=ok, flag=trace, edges_430=edges, checks={str(k): v for k, v in res.items()})


import re
ADDR_3B3 = int(re.search(r"#define RB_3B3\s.*?(0x[0-9A-Fa-f]{8})", open(os.path.join(BUILD, "..", "src", "ff4_ipma_abi_v3b.h")).read()).group(1), 16)


def jobs():
    J = []
    for d in (0, 1):
        J += [("cold_adaptive", "v3b", d, 12, [(1, "pm", 7)], [(6.5, 1), (11.9, 1)]),
              ("cold_normal", "v3b", d, 12, [(0, "cc", 0), (1, "pm", 7)], [(6.5, 0), (11.9, 0)]),
              ("switching", "v3b", d, 16, [(1, "pm", 7), (8, "cc", 0), (11, "cc", 1)], [(7.9, 1), (8.3, 0), (10.9, 0), (11.3, 1), (15.9, 1)]),
              ("ign_cycle", "v3b", d, 22, [(1, "pm", 7), (9, "pm", 0), (12, "pm", 7)], [(8.9, 1), (17.5, 1), (21.9, 1)]),
              ("normal_then_off", "v3b", d, 20, [(1, "pm", 7), (8, "cc", 0), (10, "pm", 3)], [(9.9, 0)]),
              ("crank_dip", "v3b", d, 15, [(1, "pm", 7), (3, "pm", 4), (4.5, "pm", 7)], [(10, 1), (14.9, 1)]),
              ("bus_gap_2s", "v3b", d, 20, [(1, "pm", 7), (9, "bus", 0), (11, "bus", 1)], [(8.9, 1), (16.5, 1), (19.9, 1)])]
        for i in range(9):                                      # change of choice around the arming instant
            t = 4.9 + 0.025 * i * 6
            for a0 in (0, 1):
                J.append(("race_%d_%.3f" % (a0, t), "v3b", d, 9, [(0, "cc", a0), (1, "pm", 7), (t, "cc", 1 - a0)], [(8.9, 1 - a0)]))
    J.append(("NEG_v2v_adaptive", "v2v", 0, 9, [(1, "pm", 7)], [(8.9, 1)]))
    return J


def main():
    t0 = time.time()
    with Pool(10) as p:
        R = p.map(run, jobs(), chunksize=1)
    neg = [r for r in R if r["ver"] == "v2v"]; pos = [r for r in R if r["ver"] == "v3b"]
    for r in R:
        if not r["name"].startswith("race") or not r["ok"]:
            print("%-18s DE01=%d %-4s flag=%s 430=%s" % (r["name"], r["de01"], "OK" if r["ok"] else "FAIL", r["flag"], r["edges_430"]))
    good = all(r["ok"] for r in pos) and not any(r["ok"] for r in neg)
    print("v3b %d/%d, negative control (V2V must fail): %s, %.0f s" % (sum(r["ok"] for r in pos), len(pos), not neg[0]["ok"], time.time() - t0))
    json.dump(R, open(os.path.join(BUILD, "v3b_test_d.json"), "w"), indent=1)
    return good


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
