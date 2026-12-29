"""RH850/F1K-family peripheral models for the virtual IPMA (N1BT-14F397-AA).

Everything here is deterministic: time is derived from the CPU instruction counter
(1 instruction = 1 CPU cycle @ CPU_HZ, OSTM/PCLK = CPU_HZ/2 = 60 MHz) plus an explicit
``fast_forward`` offset used by idle-skipping.

Models
------
* INTC1/INTC2 (EICn registers, table-reference vectors via INTBP, priority / in-service stack)
* OSTM0 / OSTM1 (interval timer & free-running counter)
* Reset controller (RESF/RESFC/RESFR, SWRESA software reset) + clock controller
  (CKSC_*_CTL -> *_ACT mirroring, oscillator/PLL enable->status) with PROTCMD write protection
* WDTA0 (counts 0xAC pets)
* DCRA0 hardware CRC32
* BIST/ECC test ROM at 0x0100A000 (see ``EccTestRom``)
* RSCAN0 is in ``rh850_rscan.py`` (imported by virtual_ipma)
"""
import struct

M32 = 0xFFFFFFFF
CPU_HZ = 120_000_000          # virtual CPU clock: 1 instruction == 1 cycle
PCLK_HZ = 60_000_000          # OSTM / peripheral clock
CYC_PER_TICK = CPU_HZ // PCLK_HZ


class RegDevice:
    """Plain register file with byte-accurate little-endian access (fallback / helper)."""

    def __init__(self, name='regs'):
        self.name = name
        self.mem = {}          # addr(word aligned) -> 32-bit value

    def _rd(self, a, size):
        base = a & ~3
        v = self.mem.get(base, 0)
        sh = 8 * (a & 3)
        return (v >> sh) & ((1 << (8 * size)) - 1)

    def _wr(self, a, size, val):
        base = a & ~3
        sh = 8 * (a & 3)
        m = ((1 << (8 * size)) - 1) << sh
        self.mem[base] = (self.mem.get(base, 0) & ~m) | ((val << sh) & m)

    def read(self, a, size):
        return self._rd(a, size)

    def write(self, a, size, val):
        self._wr(a, size, val)


# ======================================================================= INTC
class INTC:
    """EIC registers: bit12 EIRF, bit7 EIMK, bit6 EITB (table reference), bits3..0 priority."""
    INTC1_BASE = 0xFFFEEA00     # channels 0..31, 2 bytes each
    INTC2_BASE = 0xFFFFB040     # channels 32..(32+N)
    NCH = 256

    def __init__(self, sim):
        self.sim = sim
        self.eic = [0x008F] * self.NCH          # reset: masked, priority 15
        self.in_service = []                    # stack of priorities
        self.accepted = []                      # log of (cycle, ch)
        self.irq_counts = {}
        self.pmr = 0xFF

    def addr(self, ch):
        return self.INTC1_BASE + 2 * ch if ch < 32 else self.INTC2_BASE + 2 * (ch - 32)

    def _ch(self, a):
        if self.INTC1_BASE <= a < self.INTC1_BASE + 64:
            return (a - self.INTC1_BASE) >> 1
        if self.INTC2_BASE <= a < self.INTC2_BASE + 2 * (self.NCH - 32):
            return 32 + ((a - self.INTC2_BASE) >> 1)
        return None

    def read(self, a, size):
        ch = self._ch(a)
        if ch is None:
            return 0
        v = self.eic[ch]
        if size == 1:
            return (v >> (8 * (a & 1))) & 0xFF
        return v & ((1 << (8 * size)) - 1)

    def write(self, a, size, val):
        ch = self._ch(a)
        if ch is None:
            return
        v = self.eic[ch]
        if size == 1:
            sh = 8 * (a & 1)
            nv = (v & ~(0xFF << sh)) | ((val & 0xFF) << sh)
        else:
            nv = val & 0xFFFF
        # EIRF (bit 12) can only be cleared by software
        nv = (nv & ~0x1000) | (v & 0x1000 & nv)
        self.eic[ch] = nv

    def request(self, ch):
        self.eic[ch] |= 0x1000
        self.irq_counts[ch] = self.irq_counts.get(ch, 0) + 1

    def poll(self, cpu):
        """Try to accept the highest-priority pending unmasked interrupt."""
        if cpu.psw_hi & 0x20:       # PSW.ID
            return False
        best = None
        for ch, v in enumerate(self.eic):
            if v & 0x1000 and not (v & 0x80):
                p = v & 0xF
                if best is None or p < best[0]:
                    best = (p, ch)
        if best is None:
            return False
        p, ch = best
        if self.in_service and p >= min(self.in_service):
            return False
        v = self.eic[ch]
        self.eic[ch] = v & ~0x1000
        bus = cpu.bus
        if v & 0x40:
            tgt = bus.rd32((cpu.SR.get((1, 4), 0) + 4 * ch) & M32)
        else:
            tgt = (cpu.SR.get((1, 3), 0) & 0xFFFFFE00) + 0x100 + 0x10 * ch
        cpu.halted = False
        cpu.pc = cpu.take_ei_exception(cpu.pc, 0, 0x1000 + ch, direct_target=tgt)
        self.in_service.append(p)
        self.accepted.append((self.sim.cycles(), ch))
        return True

    def on_eiret(self):
        if self.in_service:
            self.in_service.pop()


# ======================================================================= OSTM
class OSTM:
    """OSTM units at base + 0x100*n:  CMP +0, CNT +4, TE +0x10, TS +0x14, TT +0x18, CTL +0x20."""

    def __init__(self, sim, base, nunits=2, irq_channels=(84, 85)):
        self.sim = sim
        self.base = base
        self.units = [dict(cmp=0, ctl=0, running=False, start=0, period=1, gen=0) for _ in range(nunits)]
        self.irq_channels = irq_channels
        self.tick_counts = [0] * nunits

    def _cnt(self, u):
        if not u['running']:
            return u['frozen'] if 'frozen' in u else 0
        ticks = (self.sim.cycles() - u['start']) // CYC_PER_TICK
        if u['ctl'] & 2:                               # free-running (counts up)
            return ticks & M32
        per = u['cmp'] + 1
        return (u['cmp'] - (ticks % per)) & M32            # interval: counts down

    def read(self, a, size):
        n, off = divmod(a - self.base, 0x100)
        if n >= len(self.units):
            return 0
        u = self.units[n]
        if off == 0x00:
            return u['cmp']
        if off == 0x04:
            return self._cnt(u)
        if off == 0x10:
            return 1 if u['running'] else 0
        if off == 0x20:
            return u['ctl']
        return 0

    def write(self, a, size, val):
        n, off = divmod(a - self.base, 0x100)
        if n >= len(self.units):
            return
        u = self.units[n]
        if off == 0x00:
            u['cmp'] = val & M32
        elif off == 0x20:
            u['ctl'] = val & 3
        elif off == 0x14:
            self._start(n, u)
        elif off == 0x18:
            u['frozen'] = self._cnt(u)
            u['running'] = False
            u['gen'] += 1

    def _start(self, n, u):
        if u['running']:
            return
        u['running'] = True
        u['start'] = self.sim.cycles()
        u['gen'] += 1
        if not (u['ctl'] & 2):                 # interval timer
            if u['ctl'] & 1:                   # interrupt generated at start too
                self._fire(n, u['gen'])
            self._sched(n, u['gen'], 1)

    def _sched(self, n, gen, k):
        u = self.units[n]
        when = u['start'] + k * (u['cmp'] + 1) * CYC_PER_TICK
        self.sim.schedule(when, lambda: self._tick(n, gen, k))

    def _tick(self, n, gen, k):
        u = self.units[n]
        if not u['running'] or u['gen'] != gen:
            return
        self._fire(n, gen)
        self._sched(n, gen, k + 1)

    def _fire(self, n, gen):
        u = self.units[n]
        self.tick_counts[n] += 1
        if u['ctl'] & 1 and n < len(self.irq_channels):
            self.sim.intc.request(self.irq_channels[n])


# ======================================================================= Reset / clock / protection
class ResetClock:
    """Reset controller, clock controller and write-protection (PROTCMD0 @FFF80000, PROTCMD1 @FFF88000)."""
    PROT_CMDS = {0xFFF80000: 0xFFF80004, 0xFFF88000: 0xFFF88004, 0xFFF83200: 0xFFF83204}

    def __init__(self, sim):
        self.sim = sim
        self.regs = {}
        self.resf = 0x0200
        self.resfr = 0x0200
        self.sw_reset_triggered = False
        self.sw_reset_count = 0
        self.prot_state = {}       # reg addr -> [step, value]
        self.armed = None          # PROTCMD address that was armed by 0xA5
        self.seq = None            # [addr, val1, step]
        self.prot_violations = []
        self.write_log = []
        self.osc_log = []
        # Core voltage monitor (CVM): CVMF @FFF83100, CVMDE @FFF83104 (reset value from option byte = 3 -> enabled),
        # CVMDIAG @FFF83114 (diagnostic: DIAG[1:0] == 3 forces both detection flags, boot self test #2)
        self.cvmf = 0
        self.cvmde = 3
        self.cvmdiag = 0

    # status helpers --------------------------------------------------------
    def _mirror(self, a, v):
        """Model clock-controller side effects of a committed write to register ``a``:
        * CKSC_*_CTL at X  -> *_ACT (active) at X+8 immediately mirrors the selection
        * oscillator / PLL enable-trigger regs (MOSCE/SOSCE/PLL0E/PLL1E, X & 0xFF == 0 in the
          0xFFF81xxx / 0xFFF89xxx pages): ENABLE trigger (bit0) -> status register X+4 reports
          active+stable (0x7); STOP trigger (bit1) -> 0
        """
        if (a >> 16) != 0xFFF8:
            return
        lo = a & 0xFFFF
        if lo in self.ACT_PAIRS:
            self.regs[a + 8] = v
        elif (lo & 0xFF) == 0 and ((lo >> 12) in (0x1, 0x9)):
            self.regs[a + 4] = 0x7 if (v & 1) else 0x0
            self.osc_log.append((a, v))

    # clock domains with CTL at X and ACT at X+8
    ACT_PAIRS = {0x2000, 0x2100, 0x2200, 0x2300, 0x2400, 0x2500, 0x2600, 0x2700, 0x2800,
                 0xA000, 0xA100, 0xA200, 0xA300, 0xA400, 0xA500, 0xA600, 0xA800, 0xA900,
                 0xAA00, 0xAB00, 0xAC00, 0xAD00, 0xAE00, 0xAF00, 0x2A00, 0x2B00, 0x2C00}

    def read(self, a, size):
        if a == 0xFFF80760:
            return self.resf
        if a == 0xFFF80860:
            return self.resfr
        if a in (0xFFF80004, 0xFFF88004, 0xFFF83204):  # PROTS
            return 0
        if a == 0xFFF83100:
            return self.cvmf
        if a == 0xFFF83104:
            return self.cvmde
        if a == 0xFFF83114:
            return self.cvmdiag
        v = self.regs.get(a & ~3, 0)
        sh = 8 * (a & 3)
        return (v >> sh) & ((1 << (8 * size)) - 1)

    def write(self, a, size, val):
        if a in self.PROT_CMDS:
            if (val & 0xFF) == 0xA5:
                self.armed = a
                self.seq = None
            return
        if a == 0xFFF80768:
            self.resf &= ~val
            return
        if a == 0xFFF80868:
            self.resfr &= ~val
            return
        if self.armed is not None or self.seq is not None:
            # three-write protected sequence: val, ~val, val
            if self.seq is None:
                self.seq = [a, val & M32, 1]
                self.armed = None
                return
            if self.seq[0] == a:
                step = self.seq[2]
                v1 = self.seq[1]
                msk = (1 << (8 * size)) - 1 if size < 4 else M32
                if step == 1:
                    if (val & msk) == (~v1 & msk):
                        self.seq[2] = 2
                    else:
                        self.prot_violations.append((a, val))
                        self.seq = None
                    return
                if step == 2:
                    self.seq = None
                    if (val & msk) == (v1 & msk):
                        self._commit(a, size, v1)
                    else:
                        self.prot_violations.append((a, val))
                    return
            self.seq = None
        self._commit(a, size, val)

    def _commit(self, a, size, val):
        self.write_log.append((self.sim.cycles(), a, val))
        if a == 0xFFF83100:                              # CVMF: flags cleared by writing 0
            self.cvmf &= val
            return
        if a == 0xFFF83104:
            self.cvmde = val & 3
            return
        if a == 0xFFF83114:                              # CVMDIAG
            self.cvmdiag = val & 3
            if (val & 3) == 3:
                self.cvmf |= 3
            return
        if a == 0xFFF80A04:                              # SWRESA
            if val & 1:
                self.sw_reset_triggered = True
                self.sw_reset_count += 1
                self.resf |= 0x8                         # SWRESF = bit 3 (0x08), verified at 0x0002DC98
                self.resfr |= 0x8
                self.sim.on_software_reset()
            return
        base = a & ~3
        sh = 8 * (a & 3)
        m = ((1 << (8 * size)) - 1) << sh
        nv = (self.regs.get(base, 0) & ~m) | ((val << sh) & m)
        self.regs[base] = nv
        self._mirror(base, nv)


# ======================================================================= WDTA
class WDTA:
    def __init__(self, sim, base):
        self.sim = sim
        self.base = base
        self.pets = 0
        self.bad_writes = 0
        self.pet_log_cycles = []
        self.regs = {}

    def read(self, a, size):
        return self.regs.get(a, 0)

    def write(self, a, size, val):
        if a == self.base:                      # WDTAnWDTE
            if (val & 0xFF) == 0xAC:
                self.pets += 1
                if len(self.pet_log_cycles) < 100000:
                    self.pet_log_cycles.append(self.sim.cycles())
            else:
                self.bad_writes += 1
        else:
            self.regs[a] = val


# ======================================================================= DCRA0 (CRC)
_CRC_TABLE = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = (_c >> 1) ^ 0xEDB88320 if _c & 1 else _c >> 1
    _CRC_TABLE.append(_c)


class DCRA:
    """Data CRC unit: CIN @+0 (32-bit input), COUT @+4 (CRC state), CTL @+0x20 (0 = CRC32)."""

    def __init__(self, sim, base):
        self.base = base
        self.state = 0
        self.ctl = 0
        self.words = 0

    def read(self, a, size):
        off = a - self.base
        if off == 4:
            return self.state
        if off == 0x20:
            return self.ctl
        return 0

    def write(self, a, size, val):
        off = a - self.base
        if off == 0:
            s = self.state
            for sh in (0, 8, 16, 24):
                s = (s >> 8) ^ _CRC_TABLE[(s ^ (val >> sh)) & 0xFF]
            self.state = s
            self.words += 1
        elif off == 4:
            self.state = val & M32
        elif off == 0x20:
            self.ctl = val & 0xFF


# ======================================================================= ECC / BIST test ROM
class EccTestRom:
    """Read-only test-vector ROM at 0x0100A000 consumed by the boot-time ECC self test
    (0x0009FADE -> memcmp(0x0100A000 + 16*k, stack_pattern, 16)).

    The expected 16-byte blocks (derived from the test code at 0x9FB06..0x9FC24):
      k = 0..8      : all zero
      k = 9..136    : single set bit  (bit index 127 - (k-9))   [byte = idx>>3, bit = idx&7]
      k = 137       : 0xFF * 16
      k = 138       : all zero
      k = 139       : all zero except byte[15] = 0xC0
    """
    BASE = 0x0100A000
    SIZE = 16 * 140

    def __init__(self):
        buf = bytearray(self.SIZE)
        for k in range(9, 137):
            idx = 127 - (k - 9)
            buf[16 * k + (idx >> 3)] = 1 << (idx & 7)
        buf[16 * 137:16 * 138] = b'\xFF' * 16
        buf[16 * 139 + 15] = 0xC0
        self.buf = bytes(buf)

    def read(self, a, size):
        o = a - self.BASE
        if 0 <= o <= self.SIZE - size:
            return int.from_bytes(self.buf[o:o + size], 'little')
        return 0

    def write(self, a, size, val):
        pass


# ======================================================================= ADCA0 / ADCA1 (power & thermal rails)
class ADCA(RegDevice):
    """RH850 ADCA virtual-channel data registers (+0x100 + 2*ch, 12-bit counts 0..4095).

    Calibrated directly against JX7T-14F398-AL (0x290300 & 0x290504) and N1BT 0x2C8B0 / 0x34900:
      ch0  (+0x100): 1500  (3.3V rail; valid 1442..1551)
      ch1  (+0x102): 2650  (12.53V * 0.004730 V/LSB)
      ch5  (+0x10A): 3500  (valid 3161..3821)
      ch6  (+0x10C): 2650  (12.53V rail; valid 9.0..16.5V)
      ch7  (+0x10E): 2000  (NTC board temp ~25C; valid < 3793)
      ch8  (+0x110): 3100  (5.02V rail; valid 2856..3377)
      ch9  (+0x112): 2000  (rail/temp)
      ch10 (+0x114): 2245  (1.81V EyeQ3 rail; valid 2163..2328)
      ch11 (+0x116): 2650  (12.53V switched/IGN rail)
      ch12 (+0x118): 2650  (12.53V KL30 battery rail; valid 1201..3556 = 5.7..16.8V)
    """

    DEFAULT_CHANNELS = {
        0: 1500, 1: 2650, 2: 2048, 3: 2048,
        4: 2048, 5: 3500, 6: 2650, 7: 2000,
        8: 3100, 9: 2000, 10: 2245, 11: 2650,
        12: 2650, 13: 2048, 14: 2048, 15: 2048,
    }

    def __init__(self, base, channels=None):
        super().__init__('adca')
        self.base = base
        ch_map = dict(self.DEFAULT_CHANNELS)
        if channels:
            ch_map.update(channels)
        for ch, val in ch_map.items():
            self._wr(base + 0x100 + 2 * ch, 2, val)

    def write(self, a, size, val):
        # Keep virtual-channel conversion results read-only; store control writes
        if not (self.base + 0x100 <= a < self.base + 0x140):
            self._wr(a, size, val)


# ======================================================================= generic MMIO store with logging
class GenericRegs(RegDevice):
    """Catch-all for peripherals that are not behaviourally modelled: stores & returns values."""

    def __init__(self, name, sim=None):
        super().__init__(name)
        self.sim = sim
        self.log = []

    def write(self, a, size, val):
        self._wr(a, size, val)
        if len(self.log) < 5000:
            self.log.append((a, size, val))
