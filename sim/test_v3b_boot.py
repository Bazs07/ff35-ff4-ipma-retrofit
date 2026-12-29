"""V3B (N1BT-14F397-AZ) test (b): full RH850 cold-boot:
- KL30 no-RX cold-boot silence (0 operational TX after 2 s grace until first 0x0C8 RUN; UDS 0x70E active)
- Stock Mk3.5 IPC<->IPMA LKA level handshake (0x0C8 b4.1 -> G.lka_user_on -> 0x1B5 b3.0 0xD6/0xD7 + 0x1B5 b0/b1 + 0x0A5 mode 6/7)
- Passive FDSM 0x269 idle emulator (30 ms period, 90 ms 0x55/0xAA toggle, CvmBrkReq=0)
- F188 == N1BT-14F397-AZ
"""
import json
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from virtual_ipma import VirtualIPMA
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BUILD = os.path.join(REPO, "build")
IMG = os.path.join(BUILD, "v3b_mk35_unified.bin")
CAL = os.path.join(REPO, "private", "JX7T-14F398-AL.VBF")
if "cal1285" in sys.argv:                                              # same test with the packaged 1285 mm calibration
    CAL = os.path.join(REPO, "private", "JX7T-14F398-AL_MK35_LCA_H1285.VBF")
V2B_REF = os.path.join(BUILD, "v2c_test_b_v2b.json")
CAVE_LO, CAVE_HI = 0x180000, 0x290000
OS_UPTIME = 0xFEBE30E4
RB_083 = 0xFEBDE3C8
UDS_SEQ = [
    ("10 01", [0x10, 0x01], b"\x50\x01"),
    ("10 03", [0x10, 0x03], b"\x50\x03"),
    ("22 F188", [0x22, 0xF1, 0x88], b"\x62\xF1\x88N1BT-14F397-AZ"),
    ("3E 00", [0x3E, 0x00], b"\x7E\x00"),
]


def u32(sim, a):
    return struct.unpack("<I", sim.bus.peek(a, 4))[0]


def rscan_cfg(sim):
    r = sim.rscan
    return dict(gcfg=r.gcfg, cfg=list(r.cfg), ctr_mode=[c & 0x7 for c in r.ctr], ctr=list(r.ctr), gaflcfg=list(r.gaflcfg),
                gafl={str(k): list(v) for k, v in sorted(r.gafl.items())}, rfcc=list(r.rfcc), cfcc=list(r.cfcc), tmiec=list(r.tmiec),
                thlcc=list(r.thlcc), txqcc=list(r.txqcc), regs={str(k): v for k, v in sorted(r.regs.items())})


def make_140_rom(cnt, avail=3, deny=0, handsoff=0):
    b5 = cnt & 0x0F
    b7 = ((handsoff & 1) << 5) | ((deny & 1) << 4) | ((avail & 3) << 2)
    cs = (~((b5 << 4) + (avail << 2) + (deny << 1) + handsoff)) & 0xFF
    return bytes([0, 0, 0, 0, 0, b5, cs, b7])


def main():
    t0 = time.time()
    sim = VirtualIPMA(IMG, CAL, ch2_bus_connected=False)
    hole_w = []
    sim.cold_boot(settle_ms=250)
    sim.bus.add_watch(0xFEBEE000, 0xFEBEF000, lambda _b, a, s, v, pc: hole_w.append((a, pc)), "hole")

    res = {}
    assert sim.bus.peek(0xFEBD082E, 1)[0] == 1 and sim.bus.peek(0xFEBE9234, 3).hex() == "050505"
    v2b_ref = json.load(open(V2B_REF))
    cfg, ref = json.loads(json.dumps(rscan_cfg(sim))), v2b_ref["cfg_boot"]
    assert ref["gafl"]["13"][0] == 0x218 and ref["gafl"]["22"][0] == 0x040          # the two RX IDs swapped on purpose since V2T
    ref["gafl"]["13"][0], ref["gafl"]["22"][0] = 0x2D0, 0x150
    assert cfg == ref
    res["rscan_boot_eq_v2b"] = True

    for lab, req, exp in UDS_SEQ:
        r = sim.uds_request(req)
        assert r is not None and r[:len(exp)] == exp, f"UDS grace {lab} failed: {r}"
    res["uds_grace_ag_ok"] = True

    # Advance past 2000 ms grace WITHOUT any RX -> must emit ZERO operational frames!
    m_pre = len(sim.tx_log)
    while u32(sim, OS_UPTIME) < 2450 and not sim._stop_flag:
        sim.step_ms(50)
    op_no_rx = [(t, cid, d.hex()) for t, ch, cid, _, d in sim.tx_log[m_pre:] if ch == 0 and cid not in (0x70E, 0x76C, 0x4BF)]
    assert len(op_no_rx) == 0, f"Operational TX during no-RX cold boot: {op_no_rx[:5]}"
    res["no_rx_cold_boot_silent"] = True
    assert sim.bus.peek(0xFEBD0998, 1)[0] == 0, "0x417 state must be 0 without bus"

    a3d3 = u32(sim, 0x1ADFC + 4 * 6)
    tick_seq = [0]
    busy = [False]

    def current_3d3():
        return bytes([125, 0x10, tick_seq[0] & 3, 125, 0x04, 140, 0x30, 0])  # lat_rq=1

    def pin(_b, a, sz, v, pc):
        if not busy[0] and not (CAVE_LO <= pc < CAVE_HI):
            busy[0] = True
            sim.bus.poke(a3d3, current_3d3())
            busy[0] = False

    sim.bus.add_watch(a3d3, a3d3 + 8, pin, "pin3d3")
    sim.bus.poke(a3d3, current_3d3())

    rc = [0]

    def run_phase(ms, b4_c8, kmh, pm=6, avail=3):
        m0 = len(sim.tx_log)
        spd = int(kmh * 100)
        c8 = bytes([0x10, 0, 0, 0x02, b4_c8, pm << 3, 0, 3])
        s160 = bytes([2, 0, (spd >> 8) & 0x7F, spd & 0xFF, 0, 0, 0, 0])
        for _ in range(ms // 10):
            tick_seq[0] += 1
            rc[0] = (rc[0] + 1) & 0xF
            sim.bus.poke(a3d3, current_3d3())
            sim.inject_can_rx(0, 0x0C8, c8)
            sim.inject_can_rx(0, 0x160, s160)
            sim.inject_can_rx(0, 0x140, make_140_rom(rc[0], avail, 0, 0))
            sim.step_ms(10)
        return sim.tx_log[m0:]

    # 1) Cold start with the IPC's cold levels 0x0C8 b4=0xF5 (LKA 0, LCA 0), 0 km/h, PSCM not available (as at standstill). V3B is the master
    #    (0x1B5 is held back until the first speed frame has shown that the car stands), and like the stock camera it sends the start
    #    frame 00 00 01 D4 0A C0 FF FC for 2.00 s after RUN; 0x0A5 state (7,7), 0x269 at 30 ms with 55/AA toggle
    tx1 = run_phase(360, b4_c8=0xF5, kmh=0, avail=1)
    b1b5_1 = [d for _, ch, cid, _, d in tx1 if ch == 0 and cid == 0x1B5]
    a5_1 = [d for _, ch, cid, _, d in tx1 if ch == 0 and cid == 0x0A5]
    f269 = [(t, d) for t, ch, cid, _, d in tx1 if ch == 0 and cid == 0x269]
    START = bytes.fromhex("000001D40AC0FFFC")
    assert len(b1b5_1) >= 8 and all(bytes(d) == START for d in b1b5_1), f"1B5 start: {b1b5_1[-1].hex()}"
    assert a5_1 and all((d[1] >> 4 & 7, d[3] >> 4 & 7) == (7, 7) for d in a5_1), a5_1[-1].hex()
    assert all(d[5] == ~((d[1] & 3) + 4 * (d[1] >> 4 & 7) + 32 * (d[3] >> 4 & 7) + 16 * (d[6] >> 4) + 12) & 255 for d in a5_1)
    assert len(f269) >= 8, f"Expected >=8 0x269 frames at 30 ms in 360 ms, got {len(f269)}"
    assert {d[4] for _, d in f269} == {0x55, 0xAA}, f"0x269 alive didn't toggle 55/AA: {[d.hex() for _, d in f269]}"
    assert all(d[:4] == bytes([0, 0, 5, 0x29]) and d[5:] == bytes([0x85, 0xFF, 0x00]) for _, d in f269)
    # Check 0x083 stays clean (no bogus LKA button bits)
    rb83 = bytes(sim.bus.peek(RB_083, 6))
    assert rb83[2] == 0 and rb83[5] == 0, f"RB_083 not clean: {rb83.hex()}"
    res["fdsm_269_30ms_ok"] = True
    res["start_master_lka_lca_on_ok"] = True
    assert sim.bus.peek(0xFEBD0998, 1)[0] == 0, "0x417 state at start: PSCM not available"

    # 1b) The IPC shows what it copied from the start frame (b4=0xFD: LKA 0, LCA 1), still 0 km/h. After 2.00 s the echo becomes valid:
    #     0x1B5 b3==0xD7 (LKA ON), b4.4==1 (LCA ON), b0/b1==00 00 (standstill); 0x0A5 stays (7,7), 0x417 unavailable
    tx1b = run_phase(1800, b4_c8=0xFD, kmh=0, avail=1)
    b1b5_1b = b1b5_1 + [d for _, ch, cid, _, d in tx1b if ch == 0 and cid == 0x1B5]
    k1b = next(i for i, d in enumerate(b1b5_1b) if bytes(d) != START)
    assert 62 <= k1b <= 69, f"1B5 start frames: {k1b}"
    assert len(b1b5_1b) - k1b >= 3 and all(d[0] == 0x00 and d[1] == 0x00 and d[3] == 0xD7 and d[4] & 0x10 and d[2] >> 6 == 0 for d in b1b5_1b[k1b:]), f"1B5 after start: {b1b5_1b[-1].hex()}"
    assert all((d[1] >> 4 & 7, d[3] >> 4 & 7) == (7, 7) for _, ch, cid, _, d in tx1b if ch == 0 and cid == 0x0A5)
    assert sim.bus.peek(0xFEBD0998, 1)[0] == 0, "0x417 state in the start phase"
    res["stock_start_frame_frames"] = k1b

    # 2) The IPC has copied the echo (b4=0xFF), still 0 km/h: nothing changes
    tx2 = run_phase(150, b4_c8=0xFF, kmh=0, avail=1)
    b1b5_2 = [d for _, ch, cid, _, d in tx2 if ch == 0 and cid == 0x1B5]
    assert b1b5_2[-1][3] == 0xD7 and b1b5_2[-1][0] == 0x00 and b1b5_2[-1][1] == 0x00 and b1b5_2[-1][4] & 0x10, f"1B5 standstill ON: {b1b5_2[-1].hex()}"
    res["lka_on_standstill_echo_d7_ok"] = True

    # 3) Drive 80 km/h -> 0x0A5 mode 6 with state (0,6), 0x1B5 b0/b1==0D A0 (steering: gate open and both lines, as stock), b3==0xD7
    tx3 = run_phase(200, b4_c8=0xFF, kmh=80)
    a5_3 = [d for _, ch, cid, _, d in tx3 if ch == 0 and cid == 0x0A5]
    b1b5_3 = [d for _, ch, cid, _, d in tx3 if ch == 0 and cid == 0x1B5]
    assert (a5_3[-1][1] >> 4 & 7, a5_3[-1][3] >> 4 & 7) == (0, 6), "0x0A5 did not enter mode 6!"
    assert b1b5_3[-1][0] == 0x0D and b1b5_3[-1][1] == 0xA0 and b1b5_3[-1][3] == 0xD7, f"1B5 active: {b1b5_3[-1].hex()}"
    res["lka_on_mode6_and_1b5_active_ok"] = True
    assert sim.bus.peek(0xFEBD0998, 1)[0] == 2, "camera did not receive LatCtlSte=2: %d" % sim.bus.peek(0xFEBD0998, 1)[0]
    res["camera_sees_417_in_progress"] = True

    # 4) After the 3 s master window: LCA switch OFF (b4=0xF7: b4.3=0, LKA stays 1) at 80 km/h
    #    -> 0x0A5 leaves mode 6 through (0,7) (stock; (7,7) follows after 200 ms as no line data exists in this run), 0x1B5 b4.4==0 with b3 still 0xD7, 0x417 unavailable
    run_phase(2400, b4_c8=0xFF, kmh=80)
    tx4 = run_phase(200, b4_c8=0xF7, kmh=80)
    a5_4 = [d for _, ch, cid, _, d in tx4 if ch == 0 and cid == 0x0A5]
    b1b5_4 = [d for _, ch, cid, _, d in tx4 if ch == 0 and cid == 0x1B5]
    st4 = [(d[1] >> 4 & 7, d[3] >> 4 & 7) for d in a5_4]
    assert st4[0] == (0, 6) and st4[-1] == (0, 7) and set(st4) <= {(0, 6), (0, 7)} and st4.index((0, 7)) <= 4, st4   # LCA is left through (0,7) (200 ms; no EyeQ lines in this run)
    assert b1b5_4[-1][3] == 0xD7 and not b1b5_4[-1][4] & 0x10 and b1b5_4[-1][0] == 0x0C and b1b5_4[-1][1] == 0x80, f"1B5 LCA off: {b1b5_4[-1].hex()}"
    res["lca_switch_off_ok"] = True
    assert sim.bus.peek(0xFEBD0998, 1)[0] == 0, "0x417 state after LCA switch off"

    # 4b) LCA back ON, LKA button OFF (b4=0xFD): 0x1B5 b3==0xD6, b4.4==1, gate bits stay (stock), 0x0A5 state (7,7) as stock, 0x417 unavailable
    tx4 = run_phase(200, b4_c8=0xFD, kmh=80)
    a5_4 = [d for _, ch, cid, _, d in tx4 if ch == 0 and cid == 0x0A5]
    b1b5_4 = [d for _, ch, cid, _, d in tx4 if ch == 0 and cid == 0x1B5]
    assert (a5_4[-1][1] >> 4 & 7, a5_4[-1][3] >> 4 & 7) == (7, 7) and all(d[3] >> 4 & 7 != 6 for d in a5_4), "0x0A5 with LKA OFF"
    assert b1b5_4[-1][0] == 0x0C and b1b5_4[-1][1] == 0x80 and b1b5_4[-1][3] == 0xD6 and b1b5_4[-1][4] & 0x10, f"1B5 OFF: {b1b5_4[-1].hex()}"
    res["lka_off_echo_d6_ok"] = True
    assert sim.bus.peek(0xFEBD0998, 1)[0] == 0, "0x417 state after LKA off"

    # 5) Ignition OFF (pm=0) -> 0 operational TX!
    tx5 = run_phase(150, b4_c8=0xF7, kmh=0, pm=0)
    op_off = [cid for _, ch, cid, _, _ in tx5 if ch == 0 and cid not in (0x70E, 0x76C, 0x4BF)]
    assert len(op_off) == 0, f"Operational TX while ign OFF: {op_off[:5]}"
    res["ign_off_silent_ok"] = True
    assert sim.bus.peek(0xFEBD0998, 1)[0] == 0, "0x417 state after ignition off"
    res["camera_sees_417_unavailable"] = True

    for lab, req, exp in UDS_SEQ:
        r = sim.uds_request(req)
        assert r is not None and r[:len(exp)] == exp, f"UDS post {lab} failed: {r}"
    res["uds_post_ag_ok"] = True

    outside = [w for w in hole_w if not (CAVE_LO <= w[1] < CAVE_HI)]
    assert len(outside) == 0
    end = v2b_ref["cfg_end"]
    end["gafl"]["13"][0], end["gafl"]["22"][0] = 0x2D0, 0x150
    assert json.loads(json.dumps(rscan_cfg(sim))) == end
    res["rscan_end_eq_v2b"] = True
    res["status"] = "PASS"
    res["img_sha256"] = __import__("hashlib").sha256(open(IMG, "rb").read()).hexdigest()
    res["secs"] = round(time.time() - t0, 1)
    out = "v3b_test_b.json"
    if "cal1285" in sys.argv:
        out = "v3b_test_b_cal1285.json"
        res["cal_file"], res["cal_sha256"] = os.path.basename(CAL), __import__("hashlib").sha256(open(CAL, "rb").read()).hexdigest()
    json.dump(res, open(os.path.join(BUILD, out), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
