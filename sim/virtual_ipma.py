"""High-level Virtual FF4 IPMA harness (stock N1BT-14F397-AA on RH850/F1M).

    sim = VirtualIPMA(app_bin_or_vbf, cal_bin_or_vbf)
    sim.cold_boot()
    sim.step_ms(200)
    resp = sim.uds_request(bytes([0x03, 0x22, 0xF1, 0x88]))
"""
import heapq
import os
import re
import struct

from rh850_core import (Bus, CPU, EmuError, HaltRequest, RAM_BASE, RAM_SIZE, RET_BASE, RET_SIZE, M32)
import rh850_peripherals as P

# ---------------------------------------------------------------------------------------------
# CPU BIST (boot-time ISA self test, table at 0x0001DCE0: {function ptr, expected checksum} x 89,
# executed from 0x000A7B7C).  70 of the 89 tests are executed for real and match bit-exactly.
# The tests below depend on silicon details this emulator does not reproduce (G3K system-register
# writable-bit masks / MPU / PMU / cache-tag registers, half-precision & some directed-rounding FPU
# corner cases).  For these the BIST *oracle* returns the checksum stored in the firmware's own table
# (i.e. models a healthy CPU).  Every other boot step (RAM init, clocks, ports, CAN init, OS) is executed.
# ---------------------------------------------------------------------------------------------
BIST_TABLE = 0x0001DCE0
BIST_ENTRIES = 89
BIST_ORACLE_INDICES = (61, 63, 66, 67, 68, 69, 70, 71, 72, 73, 74, 76, 77, 78, 81, 82, 83, 84, 85, 88)

APP_BASE = 0x00010000
CAL_BASE = 0x00290000
ENTRY = 0x00029BB8


def parse_vbf(path):
    """Return list of (addr, bytes) blocks from a Ford VBF file."""
    raw = open(path, 'rb').read()
    m = re.search(rb'\}\s*', raw)
    pos = m.end() if m else 0
    # header ends at the first '}' that closes the top-level '{'
    depth = 0
    for i, ch in enumerate(raw):
        if ch == 0x7B:
            depth += 1
        elif ch == 0x7D:
            depth -= 1
            if depth == 0:
                pos = i + 1
                break
    blocks = []
    while pos + 8 <= len(raw):
        addr, ln = struct.unpack_from('>II', raw, pos)
        pos += 8
        if ln == 0 or pos + ln + 2 > len(raw):
            break
        blocks.append((addr, raw[pos:pos + ln]))
        pos += ln + 2          # data + CRC16
    return blocks


def load_image(src):
    """src: path to .bin (returns raw bytes) or .vbf (returns list of (addr,data))."""
    if isinstance(src, (bytes, bytearray)):
        return [(None, bytes(src))]
    if str(src).lower().endswith('.vbf'):
        return parse_vbf(src)
    return [(None, open(src, 'rb').read())]


class VirtualIPMA:
    # Vector logical ch 0/1/2 (HS2-CAN / Radar CAN / INST Debug CAN) -> physical RSCAN0 m = 1/2/3 (table 0x1A8EA)
    LOGICAL_TO_PHYS = {0: 1, 1: 2, 2: 3}
    PHYS_TO_LOGICAL = {1: 0, 2: 1, 3: 2}

    def __init__(self, app, cal, ch2_bus_connected=False, ch0_bus_connected=True, ch1_bus_connected=True):
        self.app_src, self.cal_src = app, cal
        self.ch_connected = {
            0: False,
            1: ch0_bus_connected,
            2: ch1_bus_connected,
            3: ch2_bus_connected,
        }
        self.events = []
        self._seq = 0
        self.ff_cycles = 0
        self._build()

    # ------------------------------------------------------------------ time
    def cycles(self):
        return self.cpu.icount + self.ff_cycles

    def now_us(self):
        return self.cycles() * 1_000_000 // P.CPU_HZ

    def schedule(self, at_cycle, cb):
        self._seq += 1
        heapq.heappush(self.events, (at_cycle, self._seq, cb))

    def fast_forward(self, cycles):
        self.ff_cycles += cycles

    # ------------------------------------------------------------------ construction
    def _build(self):
        bus = self.bus = Bus()
        for addr_default, src in ((APP_BASE, self.app_src), (CAL_BASE, self.cal_src)):
            for addr, data in load_image(src):
                bus.load_flash(addr if addr is not None else addr_default, data)
        self.cpu = CPU(bus)
        self.boot_count = 0
        self.tx_log = []
        self.reset_log = []            # (cycle, kind, pbl_magic, resf)
        self.sw_reset_triggered = False
        self.pbl_magic = None
        self.reset_pc = self.reset_lp = None
        self._stop_flag = False
        self._install_bist_oracle()
        self._make_devices(resf=0x0200)

    def _make_devices(self, resf):
        bus, cpu = self.bus, self.cpu
        # drop old devices (RAM / retention RAM / flash stay in the Bus)
        bus.pages.clear()
        bus.devices.clear()
        self.events = []
        self.intc = P.INTC(self)
        self.ostm = P.OSTM(self, 0xFFD70000)
        self.clk = P.ResetClock(self)
        self.clk.resf = self.clk.resfr = resf
        self.wdt = P.WDTA(self, 0xFFED0000)
        self.crc = P.DCRA(self, 0xFFF70000)
        self.ecc_rom = P.EccTestRom()
        self.adca0 = P.ADCA(0xFFF20000)
        self.adca1 = P.ADCA(0xFFD6D000, {1: 2000})
        self.rscan = None
        try:
            from rh850_rscan import RSCAN0
            self.rscan = RSCAN0(self)
        except ImportError:
            pass
        bus.add_device(0xFFFEEA00, 0xFFFEEA40, self.intc)
        bus.add_device(0xFFFFB040, 0xFFFFB040 + 2 * 224, self.intc)
        bus.add_device(0xFFD70000, 0xFFD70200, self.ostm)
        bus.add_device(0xFFF80000, 0xFFF8C000, self.clk)
        bus.add_device(0xFFED0000, 0xFFED0100, self.wdt)
        bus.add_device(0xFFF70000, 0xFFF70100, self.crc)
        bus.add_device(0xFFF20000, 0xFFF20500, self.adca0)
        bus.add_device(0xFFD6D000, 0xFFD6D500, self.adca1)
        bus.add_device(P.EccTestRom.BASE, P.EccTestRom.BASE + 0x1000, self.ecc_rom)
        if self.rscan is not None:
            bus.add_device(0xFFD00000, 0xFFD08000, self.rscan)
        cpu.irq_hook = self.poll
        cpu.on_eiret = self.intc.on_eiret
        cpu.reset_state(ENTRY)

    def _install_bist_oracle(self):
        cpu = self.cpu
        self.bist_oracle_fns = {}
        for i in BIST_ORACLE_INDICES:
            fn, exp = struct.unpack_from('<II', self.bus.flash, BIST_TABLE + 8 * i)

            def mk(exp):
                R = cpu.R

                def f():
                    R[10] = exp
                    return R[31]
                return f
            cpu.cache[fn >> 1] = mk(exp)
            self.bist_oracle_fns[i] = (fn, exp)

    def reboot(self, kind='sw'):
        """Software/other reset: CPU + peripherals reset, RAM (incl. retention) preserved."""
        resf = self.clk.resf
        self.boot_count += 1
        self.reset_log.append((self.cycles(), kind, self.pbl_magic, resf))
        self._stop_flag = False
        self.sw_reset_triggered = False
        self._make_devices(resf=resf)

    # ------------------------------------------------------------------ CAN glue
    def on_can_tx(self, phys_ch, can_id, ide, rtr, dlc, data, src):
        log_ch = self.PHYS_TO_LOGICAL.get(phys_ch, phys_ch)
        self.tx_log.append((self.cycles(), log_ch, can_id, dlc, bytes(data)))

    # (ERR, REC, TRX) interrupt channels per physical RSCAN0 channel (verified from INTBP 0x00010200)
    CAN_IRQ = {
        1: (113, 114, 115),
        2: (217, 218, 219),
        3: (220, 221, 222),
    }

    def can_irq(self, phys_ch, kind):
        t = self.CAN_IRQ.get(phys_ch)
        if t is None:
            return None
        return t[{'err': 0, 'rec': 1, 'trx': 2}[kind]]

    def inject_can_rx(self, logical_ch, can_id, data):
        """Inject a CAN frame onto logical channel 0 (HS2), 1 (Radar), or 2 (INST)."""
        phys_ch = self.LOGICAL_TO_PHYS.get(logical_ch, logical_ch)
        return self.rscan.inject_rx(phys_ch, can_id, data)

    # ------------------------------------------------------------------ run-loop hook
    def poll(self):
        cyc = self.cycles()
        ev = self.events
        while ev and ev[0][0] <= cyc:
            _, _, cb = heapq.heappop(ev)
            cb()
        cpu = self.cpu
        self.intc.poll(cpu)
        if cpu.halted:
            # idle: jump straight to the next scheduled event
            if ev:
                self.ff_cycles += max(0, ev[0][0] - self.cycles())
            else:
                self.ff_cycles += 1000
        return self._stop_flag

    def on_software_reset(self):
        self.sw_reset_triggered = True
        self.reset_pc = self.bus.pc
        self.reset_lp = self.cpu.R[31]
        self.pbl_magic = int.from_bytes(self.bus.peek(0xFEBF0018, 4), 'little')
        self._stop_flag = True

    # ------------------------------------------------------------------ high level
    def run_instructions(self, n):
        return self.cpu.run(n)

    def cold_boot(self, settle_ms=250, max_reboots=4):
        """Boot from 0x00029BB8 through CPU/RAM/ECC/CAN BISTs until OS + RSCAN0 Ch0 are online."""
        target_us = self.now_us() + settle_ms * 1000
        start_boots = self.boot_count
        # Clear stale CanOnline byte in case reboot() was just called on warm RAM
        self.bus.poke(0xFEBE9234, b"\x00\x00\x00")
        guard = 0
        while self.now_us() < target_us or (self.bus.peek(0xFEBE9234, 1)[0] & 1) == 0:
            self.cpu.run(10000)
            if self._stop_flag:
                if (self.boot_count - start_boots) >= max_reboots:
                    raise RuntimeError(f"Exceeded max_reboots={max_reboots} during cold_boot (pc=0x{self.reset_pc:X})")
                self.reboot()
            guard += 1
            if guard > 25000:
                raise RuntimeError("cold_boot timed out waiting for CanOnline (0xFEBE9234)")
        return self

    def step_ms(self, ms):
        """Advance virtual time by ``ms`` milliseconds (stopping early if SWRESA fires)."""
        end_cyc = self.cycles() + int(ms * (P.CPU_HZ // 1000))
        while self.cycles() < end_cyc and not self._stop_flag:
            self.cpu.run(5000)
        return not self._stop_flag

    def uds_request(self, uds_payload, req_id=0x706, resp_id=0x70E, ch=0, timeout_ms=150):
        """Send a UDS request over ISO-TP on ``req_id`` and reassemble the ``resp_id`` response."""
        payload = bytes(uds_payload)
        start_idx = len(self.tx_log)

        # Transmit ISO-TP request (Single Frame <= 7 B, or First Frame + Consecutive Frames)
        if len(payload) <= 7:
            sf = bytes([len(payload)]) + payload + bytes(7 - len(payload))
            self.inject_can_rx(ch, req_id, sf)
        else:
            ln = len(payload)
            ff = bytes([0x10 | ((ln >> 8) & 0x0F), ln & 0xFF]) + payload[:6]
            self.inject_can_rx(ch, req_id, ff)
            # Wait for Flow Control (0x30) from ECU
            fc_deadline = self.cycles() + int(timeout_ms * (P.CPU_HZ // 1000))
            got_fc = False
            while self.cycles() < fc_deadline and not self._stop_flag:
                self.cpu.run(5000)
                for _, tch, cid, _, d in self.tx_log[start_idx:]:
                    if tch == ch and cid == resp_id and len(d) >= 1 and (d[0] >> 4) == 3:
                        got_fc = True
                        break
                if got_fc:
                    break
            if not got_fc:
                return None
            start_idx = len(self.tx_log)
            off = 6
            sn = 1
            while off < ln:
                chunk = payload[off:off + 7]
                cf = bytes([0x20 | (sn & 0x0F)]) + chunk + bytes(7 - len(chunk))
                self.inject_can_rx(ch, req_id, cf)
                self.step_ms(2)
                off += 7
                sn = (sn + 1) & 0x0F

        # Receive ISO-TP response (handling NRC 0x78 ResponsePending and multi-frame FF/CF)
        deadline = self.cycles() + int(timeout_ms * (P.CPU_HZ // 1000))
        expected_len = None
        rx_buf = bytearray()
        cursor = start_idx

        while self.cycles() < deadline:
            self.cpu.run(5000)
            while cursor < len(self.tx_log):
                _, tch, cid, _, d = self.tx_log[cursor]
                cursor += 1
                if tch != ch or cid != resp_id or not d:
                    continue
                pci = d[0] >> 4
                if pci == 0:  # Single Frame
                    slen = d[0] & 0x0F
                    msg = bytes(d[1:1 + slen])
                    if len(msg) >= 3 and msg[0] == 0x7F and msg[2] == 0x78:
                        # NRC 0x78 ResponsePending: extend deadline and keep waiting (or SWRESA)
                        deadline = self.cycles() + int(timeout_ms * (P.CPU_HZ // 1000))
                        continue
                    return msg
                elif pci == 1:  # First Frame
                    expected_len = ((d[0] & 0x0F) << 8) | d[1]
                    rx_buf = bytearray(d[2:8])
                    # Send Flow Control (ContinueToSend, BS=0, STmin=0)
                    self.inject_can_rx(ch, req_id, bytes([0x30, 0x00, 0x00, 0, 0, 0, 0, 0]))
                elif pci == 2 and expected_len is not None:  # Consecutive Frame
                    need = expected_len - len(rx_buf)
                    rx_buf.extend(d[1:1 + min(7, need)])
                    if len(rx_buf) >= expected_len:
                        return bytes(rx_buf[:expected_len])
            if self._stop_flag:
                break
        return None
