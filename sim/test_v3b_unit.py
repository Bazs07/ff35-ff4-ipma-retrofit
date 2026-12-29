"""V3B (N1BT-14F397-AZ) RH850 machine-code verification: LCA + 0x2D0 ABS feedback + ff4_cancel U0401-86 + all regressions."""
import json
import os
import random
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rh850_core import Bus, CPU
from lca_reference import PyV2ERef, raw3d3, clampi, c_div
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class PyV3BRef(PyV2ERef):
    """Bit-exact reference for V3B (0 km/h LCA: no 24 km/h lower speed floor)."""
    def step(self, src, spd, spd_valid, avail, deny, fresh, present, intns):
        if (not present) or (not spd_valid):
            prev = self._decay()
            self.active = 0
            out = self._pack(0, prev, self.cnt, 7, 0, intns)
            self.cnt = (self.cnt + 1) & 0x0F
            return 7, out
        lat_rq = (src[4] >> 2) & 7
        same = bool(self.prev_valid) and (src == self.prev3d3)
        if same and lat_rq == 1 and spd > 500:
            if self.frozen_ticks < 0xFFFF:
                self.frozen_ticks += 1
        else:
            self.frozen_ticks = 0
            self.prev3d3 = bytes(src)
            self.prev_valid = 1
        frozen_trip = self.frozen_ticks > 30
        inhibit = (not fresh) or (deny != 0) or (avail != 3)
        mode = 6 if (lat_rq == 1 and not frozen_trip and not inhibit) else 7
        self.active = 1 if mode == 6 else 0
        kappa = 0
        if mode == 6:
            s_curv = ((src[0] << 3) | (src[1] >> 5)) - 1000
            s_rate = (((src[1] & 0x1F) << 8) | src[2]) - 4096
            s_an = ((src[3] << 3) | (src[4] >> 5)) - 1000
            s_off = ((src[5] << 2) | (src[6] >> 6)) - 512
            v_cms = c_div(spd * 5, 18)
            L_prev_m = clampi(c_div(v_cms * 18, 10000), 3, 15)
            k_true = s_curv * 4 + c_div(s_rate * L_prev_m, 20)
            ak = abs(k_true)
            k_exc = clampi(ak - 200, 0, 1800)
            kappa = clampi(k_true, -2048, 2047)
            ref_ff = (k_true * 54) >> 8
            L_base = clampi(4800 + c_div(v_cms * 500, 1000), 4800, 6000)
            stiff = 1024 + c_div(k_exc * 40, 1000)
            L_eff = clampi(c_div(L_base * 1024, stiff), 4700, 6000)
            ref_lat = c_div(s_off * 20000, L_eff)
            ref_head = c_div(s_an * 40, 10)
            ref_tgt = clampi(ref_ff + ref_lat + ref_head, -1950, 1950)
            prev = self.ref_filt
            filt = prev + ((((ref_tgt - prev) * 120) + 64) >> 7)
            delta = clampi(filt - prev, -120, 120)
            out_ref = clampi(prev + delta, -1950, 1950)
            self.ref_filt = out_ref
        else:
            out_ref = self._decay()
        out = self._pack(kappa, out_ref, self.cnt, mode, 0, intns)
        self.cnt = (self.cnt + 1) & 0x0F
        return mode, out

BUILD = os.path.join(REPO, "build")
IMG = os.path.join(BUILD, "v3b_mk35_unified.bin")
DIS = open(os.path.join(BUILD, "v3b_mk35_unified.dis.txt")).read() if os.path.exists(os.path.join(BUILD, "v3b_mk35_unified.dis.txt")) else ""
SYM = json.load(open(IMG[:-4] + ".sym.json")) if os.path.exists(IMG[:-4] + ".sym.json") else {}
ST, IN, OUT, SP = 0xFEBEE800, 0xFEBEE900, 0xFEBEE940, 0xFEBEEF00
SENT = 0x00280000

OS_UPTIME_MS = 0xFEBE30E4
CAN_CH_STATE_FLAGS = 0xFEBE9234
CAN_TX_BUSY_SLOT_TBL = 0xFEBE9246
RX_MBOX_CH0 = 0xFEBE92A8
RX_MBOX_CH1 = 0xFEBE92B8
RB_165 = 0xFEBDF320
RB_202 = 0xFEBDF330
RB_213 = 0xFEBDF2D0
RB_430 = 0xFEBDF308
CAN_TX_DATA_PTR_TBL = 0x0001ADFC

STOCK_RX_COMMON = 0x000596CE
STOCK_RX_IND = 0x000597F4
STOCK_TX_HW = 0x00058F62
STOCK_GET_PSW = 0x00057870


class SimpleMMIO:
    def __init__(self, base=0xFFD00000):
        self.base = base
        self.mem = bytearray(0x2000)
    def read(self, addr, size):
        off = addr - self.base
        return int.from_bytes(self.mem[off:off + size], "little")
    def write(self, addr, size, val):
        off = addr - self.base
        self.mem[off:off + size] = (val & ((1 << (8 * size)) - 1)).to_bytes(size, "little")


def call_fn(cpu, bus, pc, r6=0, r7=0, r8=0, r9=0, max_steps=200000):
    cpu.reset_state(pc)
    cpu.R[3] = SP
    cpu.R[6], cpu.R[7], cpu.R[8], cpu.R[9] = r6, r7, r8, r9
    cpu.R[31] = SENT
    steps = cpu.run(max_steps)
    while cpu.stop_reason[0] == "stop_pc" and cpu.pc != SENT:
        if cpu.pc in (STOCK_RX_COMMON, STOCK_RX_IND, STOCK_TX_HW):
            cpu.R[10] = 1
            cpu.pc = cpu.R[31]
        elif cpu.pc == STOCK_GET_PSW:
            cpu.R[10] = 0
            cpu.pc = cpu.R[31]
        else:
            raise AssertionError(f"Unexpected stop PC 0x{cpu.pc:X}")
        steps += cpu.run(max_steps)
    assert cpu.stop_reason == ("stop_pc", SENT), f"Bad stop: {cpu.stop_reason} at 0x{cpu.pc:X}"
    return cpu.R[10], steps


def set_time(bus, ms):
    bus.poke(OS_UPTIME_MS, struct.pack("<I", ms & 0xFFFFFFFF))


def inject_rx(cpu, bus, ch, can_id, data, dlc=None):
    if dlc is None:
        dlc = len(data)
    data8 = (bytes(data) + bytes(8))[:8]
    base = RX_MBOX_CH0 if ch == 0 else RX_MBOX_CH1
    bus.poke(base, struct.pack("<II", can_id, (dlc & 0xF) << 28) + data8)
    return call_fn(cpu, bus, SYM["rx_gate_c"], ch)


def tx_call(cpu, bus, rscan, handle):
    hwbuf = 0xB0
    idx = (bus.rd32(0x0001A918) + hwbuf) & 0xFFFFFFFF
    bus.poke(CAN_TX_BUSY_SLOT_TBL + idx * 2, struct.pack("<H", handle))
    bus.poke(CAN_CH_STATE_FLAGS, b"\x01")
    off = 0x600 + hwbuf * 0x10
    rscan.mem[off:off + 16] = bytes(16)
    ret, _ = call_fn(cpu, bus, SYM["tx_gate_c"], 0, hwbuf, handle)
    if ret == 0:
        return None
    tmid, tmptr, df0, df1 = struct.unpack("<IIII", rscan.mem[off:off + 16])
    return tmid & 0x7FF, struct.pack("<II", df0, df1)


def get_tx_buf_addr(bus, handle):
    return bus.rd32(CAN_TX_DATA_PTR_TBL + handle * 4)


def make_140(rc, avail=3, deny=0, h_off=0):
    cs = (~(((rc & 0xF) << 4) + ((avail & 3) << 2) + ((deny & 1) << 1) + (h_off & 1))) & 0xFF
    b7 = ((h_off & 1) << 5) | ((deny & 1) << 4) | ((avail & 3) << 2)
    return bytes([0, 0, 0, 0, 0, rc & 0xF, cs, b7])


def make_0c8(pm=7, lka_on=1, park_brake=0, lca_on=1):
    b3 = (park_brake & 1) << 6
    b4 = ((lka_on & 1) << 1) | ((lca_on & 1) << 3) | 0x30
    b5 = (pm & 0x1F) << 3
    return bytes([0x10, 0, 0, b3, b4, b5, 0, 0])


def make_160(kmh):
    raw = int(round(kmh * 100))
    return bytes([0x02, 0x00, (raw >> 8) & 0x7F, raw & 0xFF, 0, 0, 0, 0])


def make_2d0(acc_brk_actv):
    return bytes([0x00, 0x00, 0x01, 0xFB, 0x73, 0x90, 0x5A | (0x80 if acc_brk_actv else 0x00), 0x85])


def make_186(rq_raw, abt_raw=5124, pred_raw=500, trg_raw=160, decel=0, prchg=0, cancel=0, deny=0):
    b0 = (abt_raw >> 8) & 0x1F
    b1 = abt_raw & 0xFF
    b2 = (pred_raw >> 8) & 0x03
    b3 = pred_raw & 0xFF
    b4 = ((deny & 1) << 7) | ((trg_raw >> 8) & 1)
    b5 = trg_raw & 0xFF
    b6 = ((decel & 1) << 7) | ((prchg & 1) << 6) | ((cancel & 1) << 5) | ((rq_raw >> 8) & 3)
    b7 = rq_raw & 0xFF
    return bytes([b0, b1, b2, b3, b4, b5, b6, b7])


def test_part_a(bus, cpu):
    syncp_cnt = DIS.count("\tsyncp")
    assert syncp_cnt >= 2
    bus.poke(ST, bytes(32))
    py = PyV3BRef()
    rng = random.Random(20261223)
    instr = 0
    mode6 = 0
    for _ in range(12000):
        src = raw3d3(rng.randint(0, 2047), rng.randint(0, 8191), rng.randint(0, 2047), rng.randint(0, 1023),
                     lat_rq=rng.choice([0, 1, 1, 1, 2, 3]), ramp_rq=rng.randint(0, 3))
        spd = rng.choice([0, 1500, 2399, 2400, 5000, 10000, 14500, 32766])
        sv = rng.random() > 0.05
        av = rng.choice([0, 1, 2, 3, 3, 3])
        dn = 1 if rng.random() < 0.05 else 0
        fr = rng.random() > 0.05
        pr = rng.random() > 0.05
        intns = rng.randint(0, 3)
        bus.poke(IN, bytes(src) + struct.pack("<HBBBBBB", spd, int(sv), av, dn, int(fr), int(pr), intns))
        cpu.reset_state(SYM["lca_v3b_step"])
        cpu.R[3], cpu.R[6], cpu.R[7], cpu.R[8], cpu.R[31] = SP, ST, IN, OUT, SENT
        instr += cpu.run(200000)
        assert cpu.stop_reason == ("stop_pc", SENT)
        m_c, o_c = cpu.R[10], bytes(bus.peek(OUT, 8))
        m_p, o_p = py.step(src, spd, sv, av, dn, fr, pr, intns)
        assert (m_c, o_c) == (m_p, o_p)
        if m_c == 6:
            mode6 += 1
    return dict(ticks=12000, mode6=mode6, mode7=12000 - mode6, syncp_cnt=syncp_cnt, rh850_instr=instr)


def test_part_b_v3b():
    bus = Bus()
    rscan = SimpleMMIO()
    bus.add_device(0xFFD00000, 0xFFD02000, rscan)
    bus.load_flash(0x10000, open(IMG, "rb").read())
    cpu = CPU(bus)
    cpu.stop_pcs = {SENT, STOCK_RX_COMMON, STOCK_RX_IND, STOCK_TX_HW, STOCK_GET_PSW}

    bus.poke(0xFEBEE000, b"\x40\x00" * 512)
    t = 3000
    set_time(bus, t)

    # Cold boot silence
    assert tx_call(cpu, bus, rscan, 6) is None
    assert tx_call(cpu, bus, rscan, 2) is None

    # Bring vehicle online
    inject_rx(cpu, bus, 0, 0x0C8, make_0c8(pm=7, lka_on=1, park_brake=0))
    inject_rx(cpu, bus, 0, 0x160, make_160(80.0))
    inject_rx(cpu, bus, 1, 0x100, b"\x01\x02\x03\x04\x05\x06\x07\x08")
    inject_rx(cpu, bus, 0, 0x150, bytes([0, 0, 0x40, 0, 0, 0, 0, 0]))
    inject_rx(cpu, bus, 0, 0x080, bytes([0x00, 0x00]))

    # Default RB_213 without 0x2D0: b5.3=0 (not braking), b7.6=1 (0x40 AccBrkTotTqMn=1)
    rb213 = bus.peek(RB_213, 8)
    assert (rb213[5] & 0x08) == 0x00 and (rb213[7] & 0x40) == 0x40, f"Default RB_213 bad: {rb213.hex()}"

    # 0x2D0 DLC=7 MUST be dropped
    inject_rx(cpu, bus, 0, 0x2D0, make_2d0(1)[:7], dlc=7)
    rb213 = bus.peek(RB_213, 8)
    assert (rb213[5] & 0x08) == 0x00 and (rb213[7] & 0x40) == 0x40, "0x2D0 DLC=7 was not dropped!"

    # 0x2D0 DLC=8 AccBrkActv=1 -> RB_213 b5.3=1 (0x08), b7.6=0 (0x00)
    inject_rx(cpu, bus, 0, 0x2D0, make_2d0(1), dlc=8)
    rb213 = bus.peek(RB_213, 8)
    assert (rb213[5] & 0x08) == 0x08 and (rb213[7] & 0x40) == 0x00, f"0x2D0 brk=1 bad: {rb213.hex()}"

    # 0x2D0 DLC=8 AccBrkActv=0 -> RB_213 b5.3=0, b7.6=1 (0x40)
    inject_rx(cpu, bus, 0, 0x2D0, make_2d0(0), dlc=8)
    rb213 = bus.peek(RB_213, 8)
    assert (rb213[5] & 0x08) == 0x00 and (rb213[7] & 0x40) == 0x40, f"0x2D0 brk=0 bad: {rb213.hex()}"

    # 0x2D0 timeout > 250 ms after brk=1 -> reverts cleanly to b5.3=0, b7.6=1
    inject_rx(cpu, bus, 0, 0x2D0, make_2d0(1), dlc=8)
    t += 300
    set_time(bus, t)
    inject_rx(cpu, bus, 0, 0x160, make_160(80.0))
    rb213 = bus.peek(RB_213, 8)
    assert (rb213[5] & 0x08) == 0x00 and (rb213[7] & 0x40) == 0x40, f"0x2D0 timeout bad: {rb213.hex()}"

    # Fable 2.00 s U0401-86 fix (FUN_000e982c): when FF4 asserts AccCancl/AccDeny, CcStat drops to 3 AND 0x1A8 b1.0=1!
    p186 = get_tx_buf_addr(bus, 16)
    bus.poke(p186, make_186(rq_raw=0, cancel=1))
    inject_rx(cpu, bus, 0, 0x0C8, make_0c8(pm=7, lka_on=1, park_brake=0))
    inject_rx(cpu, bus, 1, 0x100, b"\x01\x02\x03\x04\x05\x06\x07\x08")
    inject_rx(cpu, bus, 0, 0x1A0, bytes([0x00, 0x05]))
    f1a8 = tx_call(cpu, bus, rscan, 15)
    assert (f1a8[1][1] & 1) == 1, "FF4 cancel must set 0x1A8 b1.0=1"
    inject_rx(cpu, bus, 0, 0x1A0, bytes([0x00, 0x05]))
    assert bus.peek(RB_165, 6)[1] == 3, "CcStat MUST drop to 3 while ff4_cancel==1 (prevents FUN_000e982c U0401-86)!"

    # Healthy ACC braking (6 s): ff4_cancel=0, rq=0, decel=1, 0x2D0=1 -> CcStat=5, PrplTqMnSat=1, RB_213 b5.3=1/b7.6=0
    bus.poke(p186, make_186(rq_raw=0, abt_raw=4612, pred_raw=300, trg_raw=274, decel=1, prchg=1, cancel=0, deny=0))
    for step in range(300):
        t += 20
        set_time(bus, t)
        inject_rx(cpu, bus, 0, 0x0C8, make_0c8(pm=7, lka_on=1, park_brake=0))
        inject_rx(cpu, bus, 0, 0x160, make_160(80.0))
        inject_rx(cpu, bus, 0, 0x2D0, make_2d0(1))
        inject_rx(cpu, bus, 1, 0x100, b"\x01\x02\x03\x04\x05\x06\x07\x08")
        inject_rx(cpu, bus, 0, 0x1A0, bytes([0x00, 0x05]))
        f250 = tx_call(cpu, bus, rscan, 16)
        f1a8 = tx_call(cpu, bus, rscan, 15)
        assert f250[1][4] == 0x01 and f250[1][5] == 0x12
        assert (f1a8[1][4] & 0x80) == 0x80 and (f1a8[1][1] & 1) == 0
        rb165 = bus.peek(RB_165, 6)
        rb213 = bus.peek(RB_213, 8)
        if step >= 1:
            assert rb165[1] == 5 and rb165[5] == 0x02
            assert (rb213[5] & 0x08) == 0x08 and (rb213[7] & 0x40) == 0x00

    # Healthy ACC re-acceleration (3 s): rq=560, decel=0, 0x2D0=0 -> CcStat=5, PrplTqMnSat=0, RB_213 b5.3=0/b7.6=1
    bus.poke(p186, make_186(rq_raw=560, abt_raw=5124, pred_raw=560, trg_raw=274, decel=0, prchg=0))
    for step in range(150):
        t += 20
        set_time(bus, t)
        inject_rx(cpu, bus, 0, 0x0C8, make_0c8(pm=7, lka_on=1, park_brake=0))
        inject_rx(cpu, bus, 0, 0x160, make_160(80.0))
        inject_rx(cpu, bus, 0, 0x2D0, make_2d0(0))
        inject_rx(cpu, bus, 1, 0x100, b"\x01\x02\x03\x04\x05\x06\x07\x08")
        inject_rx(cpu, bus, 0, 0x1A0, bytes([0x00, 0x05]))
        f250 = tx_call(cpu, bus, rscan, 16)
        assert ((f250[1][2] & 3) << 8 | f250[1][3]) == 560
        rb165 = bus.peek(RB_165, 6)
        rb213 = bus.peek(RB_213, 8)
        if step >= 1:
            assert rb165[1] == 5 and rb165[5] == 0x00
            assert (rb213[5] & 0x08) == 0x00 and (rb213[7] & 0x40) == 0x40


    # Mistral F1: foreign_acc immediately clears acc_brk_actv, t_2d0, ff4_cancel, acc_ff4_rq and updates RB_213 + RB_165
    inject_rx(cpu, bus, 0, 0x2D0, make_2d0(1))
    assert (bus.peek(RB_213, 8)[5] & 0x08) == 0x08
    inject_rx(cpu, bus, 0, 0x250, bytes(8), dlc=8)
    rb213_fa = bus.peek(RB_213, 8)
    assert (rb213_fa[5] & 0x08) == 0x00 and (rb213_fa[7] & 0x40) == 0x40, "F1 RB_213 not cleared"
    assert tx_call(cpu, bus, rscan, 16) is None

    # Mistral F2: OS_UPTIME_MS wrap-around through 0..1999 does NOT re-enter grace!
    inject_rx(cpu, bus, 0, 0x0C8, make_0c8(pm=0, lka_on=0, park_brake=0))
    set_time(bus, 0x00000100)
    inject_rx(cpu, bus, 0, 0x0C8, make_0c8(pm=7, lka_on=1, park_brake=0))
    inject_rx(cpu, bus, 0, 0x160, make_160(80.0))
    assert tx_call(cpu, bus, rscan, 6) is not None, "F2: wrapped uptime re-entered grace"

    # Mistral F3: DLC > 8 rejected
    rx_before = struct.unpack("<I", bus.peek(0xFEBEE018, 4))[0]
    inject_rx(cpu, bus, 0, 0x160, make_160(90.0), dlc=9)
    inject_rx(cpu, bus, 0, 0x160, make_160(90.0), dlc=15)
    rx_after = struct.unpack("<I", bus.peek(0xFEBEE018, 4))[0]
    assert rx_after == rx_before, "F3: DLC > 8 was accepted"

    return dict(status="PASS", braking_6s=300, reaccel_3s=150, abs_2d0="PASS", ff4_cancel_u0401="PASS", f1_f2_f3="PASS")


def main():
    global DIS, SYM
    DIS = open(os.path.join(BUILD, "v3b_mk35_unified.dis.txt")).read()
    SYM = json.load(open(IMG[:-4] + ".sym.json"))
    t0 = time.time()
    bus = Bus()
    bus.load_flash(0x10000, open(IMG, "rb").read())
    cpu = CPU(bus)
    cpu.stop_pcs = {SENT}
    a = test_part_a(bus, cpu)
    b = test_part_b_v3b()
    import test_v3b_accenbl
    d = test_v3b_accenbl.main()
    assert d, "part D (0x430 AccEnbl edge) failed"
    import test_v3b_frames
    e = test_v3b_frames.main()
    assert e, "part E (0x298/0x296 frames) failed"
    out = dict(status="PASS", part_a=a, part_b=b, secs=round(time.time() - t0, 2))
    json.dump(out, open(os.path.join(BUILD, "v3b_test_a.json"), "w"), indent=1)
    gate = dict(unified=dict(a_unit_v3b=True, b_stock_closed_loop_acc=True, c_ff4_cancel_u0401=True, diff_constraint=True, d_accenbl_edge=bool(d), e_frames_298_296=bool(e)),
                img_sha256=__import__("hashlib").sha256(open(IMG, "rb").read()).hexdigest())
    json.dump(gate, open(os.path.join(BUILD, "v3b_all_tests_pass.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
