"""Stock camera event memory: which E3 fault bit lands in which bit of 22 FD02 / FD16 / FD17 (original machine code, no shim code involved).
 E3 message -> 0x5539C (receive) -> 0x36F06 (per-bit events) -> 0x34334 (save) -> DID handlers 0x40AC0 / 0x45582 / 0x455E4; erase: 0x34230 ($14), 0x342DC"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_v3b_debug as G
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAL = open(os.path.join(REPO, "private", "JX7T-14F398-AL_b0_00290000.bin"), "rb").read()
u32 = lambda v: struct.pack("<I", v)

class Ev:
    def __init__(s):
        s.c = G.Cam(); s.b = s.c.b; s.q = s.c.L.q; s.b.load_flash(0x290000, CAL); s.b.poke(0xFEBDF26C, u32(0)); s.b.poke(0xFEBD06DF, b"\0")
        s.b.poke(0xFEBE4724, bytes(32)); s.b.poke(0xFEBD05C0, u32(0xA5A5A5A5)); s.wipe()                     # first save: skip the CRC check of the empty RAM copy
        s.call(0x34334); s.b.poke(0xFEBD05C0, u32(0))

    def call(s, pc, *a, stub=()):
        q = s.q; end = s.c.U.SENT; q.stop_pcs = {end, *stub}; q.reset_state(pc); q.R[3] = 0xFEBEEF00; q.R[31] = end
        for i, v in enumerate(a): q.R[6 + i] = v
        for _ in range(50):
            q.run(400000); r = q.stop_reason
            if r == ("stop_pc", end): return q.R[10]
            assert r[0] == "stop_pc" and r[1] in stub, r
            q.R[10] = 0; pc = q.R[31]; sp = q.R[3]; keep = list(q.R); q.reset_state(pc); q.R[:] = keep
        raise AssertionError("loop")

    def wipe(s): s.call(0x34230); s.call(0x342DC)

    def did(s, h):
        s.b.poke(0xFEBEE000, bytes(64)); s.b.poke(0xFEBEE100, bytes(16)); s.b.poke(0xFEBEE108, u32(0xFEBEE000))
        s.call(h, 0xFEBEE100, stub=(0x5E502,)); return bytes(s.b.peek(0xFEBEE000, 32))

    def fault(s, w, unrel=0, times=1):
        for _ in range(times):
            for v, u in ((0, 0), (w, unrel)):
                p = bytearray(0x38); p[0x30:0x34] = u32(v); p[0x34] = u; s.c.eyeq(0xE3, bytes(p)); s.call(0x36F06)

    def read(s):
        s.call(0x34334); return [s.did(h) for h in (0x40AC0, 0x45582, 0x455E4)]

ids = lambda d: [hex(i) for i in range(256) if d[i >> 3] >> (i & 7) & 1]

if __name__ == "__main__":
    e = Ev(); out = {"clean": [ids(x) for x in e.read()]}; ok = out["clean"] == [[], [], []]
    want = {**{i: 0xE9 + i for i in range(9)}, 9: None, **{i: 0xF2 + i - 10 for i in range(10, 18)}}
    for bit in range(18):
        e.wipe(); e.fault(1 << bit); r = [ids(x) for x in e.read()]; exp = [] if want[bit] is None else [hex(want[bit])]
        out["bit%d" % bit] = r; good = r[0] == exp and r[2] == exp and r[1] == exp; ok &= good; print("bit", bit, r, "OK" if good else "DIFFERS")
    e.wipe(); e.fault(0, 1); r = [ids(x) for x in e.read()]; out["unreliable"] = r; print("unreliable, no cause", r); ok &= r[2] == ["0xe8"]
    e.wipe(); e.fault(0x200, 1); r = [ids(x) for x in e.read()]; out["glare"] = r; print("glare + unreliable", r); ok &= r[2] == ["0xe8"]
    e.wipe(); e.fault(1); a = e.read(); e.call(0x34230); z = [e.did(h) for h in (0x40AC0, 0x45582, 0x455E4)]
    out["after $14"] = [ids(x) for x in z]; print("after clearing the DTCs", out["after $14"]); ok &= ids(z[0]) == [] and ids(z[2]) == ["0xe9"]
    out["PASS"] = bool(ok); json.dump(out, open(os.path.join(G.BUILD, "v3b_test_eventmem.json"), "w"), indent=1); print("PASS" if ok else "FAIL"); sys.exit(not ok)
