"""RH850 G3K (V850E3v5) CPU core -- fast, deterministic, bytearray-backed.

Design
------
* Instructions are decoded lazily, once per PC, into Python closures ``f() -> next_pc``
  that capture register indices / immediates.  ``cpu.cache[pc >> 1]`` holds the closure.
* Registers: ``R`` = 33-entry list (index 32 is a write sink for r0 destinations).
* Flags: ``F = [Z, S, OV, CY, SAT]`` (ints 0/1).  Remaining PSW bits live in ``cpu.psw_hi``.
* Memory: ``Bus`` with Code Flash (read-only bytearray), Local RAM, Retention RAM (bytearrays)
  and a page-indexed MMIO device map.  Write-watchpoints / memory guards are supported.
* NEVER silently ignores unknown opcodes: ``EmuError`` carries PC + bytes (+ objdump text).
"""
import struct
import subprocess

M32 = 0xFFFFFFFF
FLASH_SIZE = 0x400000
RAM_BASE, RAM_SIZE = 0xFEBC0000, 0x40000
RET_BASE, RET_SIZE = 0xFEF00000, 0x10000

OBJDUMP = r'C:\SysGCC\v850-elf\bin\v850-elf-objdump.exe'

_unpack32 = struct.Struct('<I').unpack_from
_unpack16 = struct.Struct('<H').unpack_from
_pack32 = struct.Struct('<I').pack_into
_pack16 = struct.Struct('<H').pack_into
_f32 = struct.Struct('<f')
_u32 = struct.Struct('<I')
_f64 = struct.Struct('<d')
_u64 = struct.Struct('<Q')


class EmuError(Exception):
    pass


class FlashWriteError(EmuError):
    pass


class HaltRequest(Exception):
    """Raised to stop the run loop (e.g. software reset)."""


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def s32(v):
    return v - 0x100000000 if v & 0x80000000 else v


# (bit in 32-bit word, register); bit 0 = L bit in hw1
LIST12 = [(31, 24), (30, 25), (29, 26), (28, 27), (27, 20), (26, 21), (25, 22), (24, 23),
          (23, 28), (22, 29), (21, 31), (0, 30)]

PSW_ID = 0x20
PSW_EP = 0x40
PSW_NP = 0x80
PSW_EBV = 0x8000
PSW_UM = 0x40000000

SR_PSW = (0, 5)
SR_EIPC, SR_EIPSW, SR_FEPC, SR_FEPSW = (0, 0), (0, 1), (0, 2), (0, 3)
SR_FPSR, SR_FPEPC = (0, 6), (0, 7)
SR_EIIC, SR_FEIC = (0, 13), (0, 14)
SR_CTPC, SR_CTPSW, SR_CTBP = (0, 16), (0, 17), (0, 20)
SR_EBASE, SR_INTBP, SR_RBASE = (1, 3), (1, 4), (1, 2)
SR_SCCFG, SR_SCBP = (1, 11), (1, 12)

SR_NAMES = {SR_PSW: 'PSW', SR_EIPC: 'EIPC', SR_EIPSW: 'EIPSW', SR_FEPC: 'FEPC', SR_FEPSW: 'FEPSW',
            SR_EIIC: 'EIIC', SR_FEIC: 'FEIC', SR_CTPC: 'CTPC', SR_CTPSW: 'CTPSW', SR_CTBP: 'CTBP',
            SR_EBASE: 'EBASE', SR_INTBP: 'INTBP', SR_RBASE: 'RBASE', SR_FPSR: 'FPSR',
            (5, 0): 'MPM', (1, 6): 'PID', (0, 6): 'FPSR'}


class Bus:
    """Physical memory + MMIO dispatch with watchpoints."""

    def __init__(self):
        self.flash = bytearray(b'\xFF' * FLASH_SIZE)
        self.ram = bytearray(RAM_SIZE)
        self.ret = bytearray(RET_SIZE)
        self.pages = {}          # addr>>10 -> device
        self.devices = []
        self.pc = 0              # PC of the most recent load/store (for diagnostics)
        self.watch = []          # list of (lo, hi_exclusive, callback(bus, addr, size, val, pc), name)
        self.flash_write_hook = None
        self.mmio_default = {}   # fallback register store for unmodelled MMIO
        self.unmodelled = {}     # (addr,size,'R'|'W') -> count (diagnostics)
        self.unmodelled_pc = {}
        self.strict_unmapped = False
        self.cpu = None

    # ---------------------------------------------------------------- devices
    def add_device(self, lo, hi, dev):
        """dev needs read(addr,size)->int and write(addr,size,val)."""
        self.devices.append((lo, hi, dev))
        for p in range(lo >> 10, ((hi - 1) >> 10) + 1):
            self.pages[p] = dev

    def add_watch(self, lo, hi, cb, name=''):
        self.watch.append((lo, hi, cb, name))

    def load_flash(self, addr, data):
        self.flash[addr:addr + len(data)] = data

    def _watch_check(self, addr, size, val):
        for lo, hi, cb, _n in self.watch:
            if addr < hi and addr + size > lo:
                cb(self, addr, size, val, self.pc)

    # ---------------------------------------------------------------- MMIO helpers
    def _mmio_read(self, a, size):
        dev = self.pages.get(a >> 10)
        if dev is not None:
            return dev.read(a, size)
        k = (a, size, 'R')
        self.unmodelled[k] = self.unmodelled.get(k, 0) + 1; self.unmodelled_pc.setdefault(k, self.pc)
        if self.strict_unmapped and not (0xFF000000 <= a):
            raise EmuError('read from unmapped %08X (size %d) at pc=%08X' % (a, size, self.pc))
        return self.mmio_default.get(a & ~3, 0) >> (8 * (a & 3)) & ((1 << (8 * size)) - 1)

    def _mmio_write(self, a, size, v):
        dev = self.pages.get(a >> 10)
        if dev is not None:
            dev.write(a, size, v)
            return
        k = (a, size, 'W')
        self.unmodelled[k] = self.unmodelled.get(k, 0) + 1; self.unmodelled_pc.setdefault(k, self.pc)
        if self.strict_unmapped and not (0xFF000000 <= a):
            raise EmuError('write to unmapped %08X (size %d) val=%X at pc=%08X' % (a, size, v, self.pc))
        base = a & ~3
        sh = 8 * (a & 3)
        mask = ((1 << (8 * size)) - 1) << sh
        self.mmio_default[base] = (self.mmio_default.get(base, 0) & ~mask) | ((v << sh) & mask)

    # ---------------------------------------------------------------- reads
    def rd8(self, a):
        if a < FLASH_SIZE:
            return self.flash[a]
        o = a - RAM_BASE
        if 0 <= o < RAM_SIZE:
            return self.ram[o]
        o = a - RET_BASE
        if 0 <= o < RET_SIZE:
            return self.ret[o]
        return self._mmio_read(a, 1)

    def rd16(self, a):
        if a < FLASH_SIZE - 1:
            return _unpack16(self.flash, a)[0]
        o = a - RAM_BASE
        if 0 <= o < RAM_SIZE - 1:
            return _unpack16(self.ram, o)[0]
        o = a - RET_BASE
        if 0 <= o < RET_SIZE - 1:
            return _unpack16(self.ret, o)[0]
        return self._mmio_read(a, 2)

    def rd32(self, a):
        if a < FLASH_SIZE - 3:
            return _unpack32(self.flash, a)[0]
        o = a - RAM_BASE
        if 0 <= o < RAM_SIZE - 3:
            return _unpack32(self.ram, o)[0]
        o = a - RET_BASE
        if 0 <= o < RET_SIZE - 3:
            return _unpack32(self.ret, o)[0]
        return self._mmio_read(a, 4)

    # ---------------------------------------------------------------- writes
    def wr8(self, a, v):
        o = a - RAM_BASE
        if 0 <= o < RAM_SIZE:
            self.ram[o] = v & 0xFF
            if self.watch:
                self._watch_check(a, 1, v & 0xFF)
            return
        if a < FLASH_SIZE:
            return self._flash_write(a, 1, v)
        o = a - RET_BASE
        if 0 <= o < RET_SIZE:
            self.ret[o] = v & 0xFF
            if self.watch:
                self._watch_check(a, 1, v & 0xFF)
            return
        self._mmio_write(a, 1, v & 0xFF)
        if self.watch:
            self._watch_check(a, 1, v & 0xFF)

    def wr16(self, a, v):
        o = a - RAM_BASE
        if 0 <= o < RAM_SIZE - 1:
            _pack16(self.ram, o, v & 0xFFFF)
            if self.watch:
                self._watch_check(a, 2, v & 0xFFFF)
            return
        if a < FLASH_SIZE:
            return self._flash_write(a, 2, v)
        o = a - RET_BASE
        if 0 <= o < RET_SIZE - 1:
            _pack16(self.ret, o, v & 0xFFFF)
            if self.watch:
                self._watch_check(a, 2, v & 0xFFFF)
            return
        self._mmio_write(a, 2, v & 0xFFFF)
        if self.watch:
            self._watch_check(a, 2, v & 0xFFFF)

    def wr32(self, a, v):
        o = a - RAM_BASE
        if 0 <= o < RAM_SIZE - 3:
            _pack32(self.ram, o, v & M32)
            if self.watch:
                self._watch_check(a, 4, v & M32)
            return
        if a < FLASH_SIZE:
            return self._flash_write(a, 4, v)
        o = a - RET_BASE
        if 0 <= o < RET_SIZE - 3:
            _pack32(self.ret, o, v & M32)
            if self.watch:
                self._watch_check(a, 4, v & M32)
            return
        self._mmio_write(a, 4, v & M32)
        if self.watch:
            self._watch_check(a, 4, v & M32)

    def _flash_write(self, a, size, v):
        if self.flash_write_hook:
            return self.flash_write_hook(a, size, v)
        raise FlashWriteError('write to Code Flash %08X size=%d val=%X at pc=%08X' % (a, size, v, self.pc))

    # raw (no side effects / watch) helpers for the harness
    def peek(self, a, n):
        out = bytearray()
        for i in range(n):
            x = a + i
            if x < FLASH_SIZE:
                out.append(self.flash[x])
            elif 0 <= x - RAM_BASE < RAM_SIZE:
                out.append(self.ram[x - RAM_BASE])
            elif 0 <= x - RET_BASE < RET_SIZE:
                out.append(self.ret[x - RET_BASE])
            else:
                out.append(0)
        return bytes(out)

    def peek32(self, a):
        return int.from_bytes(self.peek(a, 4), 'little')

    def poke(self, a, data):
        for i, b in enumerate(data):
            x = a + i
            if 0 <= x - RAM_BASE < RAM_SIZE:
                self.ram[x - RAM_BASE] = b
            elif 0 <= x - RET_BASE < RET_SIZE:
                self.ret[x - RET_BASE] = b
            else:
                raise EmuError('poke outside RAM %08X' % x)


class CPU:
    def __init__(self, bus):
        self.bus = bus
        bus.cpu = self
        self.R = [0] * 33
        self.F = [0, 0, 0, 0, 0]          # Z S OV CY SAT
        self.psw_hi = PSW_ID               # reset: ID=1
        self.SR = {}
        self.pc = 0
        self.cache = [None] * (FLASH_SIZE >> 1)
        self.icount = 0
        self.irq_hook = None               # callable() -> bool, polled between chunks
        self.trace = None                  # optional callable(pc)
        self.break_pcs = set()
        self.stop_pcs = set()
        self.stop_reason = None
        self.halted = False
        self.fp = dict(cc=0, xc=0, xp=0, rm=0, xe=0, misc=0, epc=0, ec=0)
        self.ll_addr = None
        self.ll_val = 0
        self.cache_ops = 0
        self.on_eiret = None
        # self-clearing SR bits: (sel,reg) -> mask   e.g. ICCTRL(4,24).ICHCLR(bit8) clears when done
        self.sr_autoclear = {(4, 24): 0x100}
        self.call_hooks = {}               # pc -> callable(cpu) that fully replaces the instruction stream at pc (returns next pc)
        self.fpu_cc = 0

    def reset_state(self, entry):
        """CPU reset (RAM untouched).  Decode cache is kept (flash is immutable)."""
        self.R = self.R  # keep list identity (closures captured it)
        for i in range(33):
            self.R[i] = 0
        for i in range(5):
            self.F[i] = 0
        self.psw_hi = PSW_ID
        self.SR.clear()
        self.pc = entry
        self.halted = False
        self.stop_reason = None

    # ----------------------------------------------------------------- PSW / SRs
    def get_psw(self):
        F = self.F
        return (self.psw_hi & ~0x1F & M32) | F[0] | (F[1] << 1) | (F[2] << 2) | (F[3] << 3) | (F[4] << 4)

    def set_psw(self, v):
        F = self.F
        F[0] = v & 1
        F[1] = (v >> 1) & 1
        F[2] = (v >> 2) & 1
        F[3] = (v >> 3) & 1
        F[4] = (v >> 4) & 1
        self.psw_hi = v & ~0x1F & M32

    def read_sr(self, sel, reg):
        k = (sel, reg)
        if k == SR_PSW:
            return self.get_psw()
        if sel == 0 and reg in self.FP_SRS:
            return self.fp_read(reg)
        return self.SR.get(k, 0)

    def write_sr(self, sel, reg, v):
        k = (sel, reg)
        v &= M32
        if k == SR_PSW:
            self.set_psw(v)
        elif sel == 0 and reg in self.FP_SRS:
            self.fp_write(reg, v)
        else:
            self.SR[k] = v

    # ----------------------------------------------------------------- FPU system-register views
    # Underlying state in self.fp:  cc[7:0] condition codes, xc[5:0] cause (E V Z O U I), xp[4:0] sticky (V Z O U I),
    # rm[1:0] rounding mode, xe[4:0] exception enables.
    #   FPSR(0,6)  = CC<<24 | misc | RM<<16 | XC<<10 | XE<<5 | XP
    #   FPST(0,8)  = XP<<8 | XC            FPCC(0,9) = CC          FPCFG(0,10) = RM<<8 | XE
    def fp_read(self, reg):
        fp = self.fp
        if reg == 6:
            return ((fp['cc'] << 24) | fp['misc'] | (fp['rm'] << 16) | (fp['xc'] << 10) | (fp['xe'] << 5) | fp['xp']) & M32
        if reg == 7:
            return fp['epc']
        if reg == 8:
            return ((fp['xp'] & 0x1F) << 8) | (fp['xc'] & 0x3F)
        if reg == 9:
            return fp['cc'] & 0xFF
        if reg == 10:
            return ((fp['rm'] & 3) << 8) | (fp['xe'] & 0x1F)
        if reg == 11:
            return fp['ec']
        return 0

    def fp_write(self, reg, v):
        fp = self.fp
        v &= M32
        if reg == 6:
            fp['cc'] = (v >> 24) & 0xFF
            fp['rm'] = (v >> 16) & 3
            fp['xc'] = (v >> 10) & 0x3F
            fp['xe'] = (v >> 5) & 0x1F
            fp['xp'] = v & 0x1F
            fp['misc'] = v & 0x00F80000 & ~0x00030000
        elif reg == 7:
            fp['epc'] = v
        elif reg == 8:
            fp['xp'] = (v >> 8) & 0x1F
            fp['xc'] = v & 0x3F
        elif reg == 9:
            fp['cc'] = v & 0xFF
        elif reg == 10:
            fp['rm'] = (v >> 8) & 3
            fp['xe'] = v & 0x1F
        elif reg == 11:
            fp['ec'] = v

    FP_SRS = (6, 7, 8, 9, 10, 11)

    # ----------------------------------------------------------------- exceptions
    def take_ei_exception(self, ret_pc, offset_or_target, code, direct_target=None, ep=False):
        """EI-level exception entry: maskable interrupt (ep=False) or TRAP / SYSCALL (ep=True -> PSW.EP = 1)."""
        self.SR[SR_EIPC] = ret_pc & M32
        self.SR[SR_EIPSW] = self.get_psw()
        self.SR[SR_EIIC] = code
        self.psw_hi = ((self.psw_hi | PSW_ID) & ~PSW_EP) | (PSW_EP if ep else 0)
        return direct_target if direct_target is not None else (self.SR.get(SR_EBASE, 0) & 0xFFFFFE00) + offset_or_target

    def take_fe_exception(self, ret_pc, offset, code):
        self.SR[SR_FEPC] = ret_pc & M32
        self.SR[SR_FEPSW] = self.get_psw()
        self.SR[SR_FEIC] = code
        self.psw_hi = self.psw_hi | PSW_NP | PSW_EP | PSW_ID
        return (self.SR.get(SR_EBASE, 0) & 0xFFFFFE00) + offset

    def interrupt(self, channel_target, code):
        """Accept a maskable interrupt: returns True if taken (PSW.ID == 0)."""
        if self.psw_hi & PSW_ID:
            return False
        self.pc = self.take_ei_exception(self.pc, 0, code, direct_target=channel_target)
        return True

    # ----------------------------------------------------------------- errors
    def disasm_ref(self, pc, nbytes=8):
        try:
            out = subprocess.run([OBJDUMP, '-D', '-b', 'binary', '-m', 'v850e2v3', '--adjust-vma=0x0',
                                  '--start-address=0x%x' % pc, '--stop-address=0x%x' % (pc + nbytes),
                                  '__flash__'], capture_output=True, text=True, input=None).stdout
            return out
        except Exception:
            return ''

    def unknown(self, pc, why=''):
        raw = self.bus.peek(pc, 8)
        txt = ''
        try:
            import tempfile
            import os
            with tempfile.NamedTemporaryFile(delete=False, suffix='.bin') as f:
                f.write(raw)
                fn = f.name
            out = subprocess.run([OBJDUMP, '-D', '-b', 'binary', '-m', 'v850e2v3', '--adjust-vma=0x%x' % pc, fn],
                                 capture_output=True, text=True).stdout
            os.unlink(fn)
            txt = ' | objdump: ' + ' / '.join(l.strip() for l in out.splitlines()[7:10])
        except Exception:
            pass
        raise EmuError('unknown/unsupported opcode at PC=%08X bytes=%s %s%s' % (pc, raw.hex(' '), why, txt))

    # ----------------------------------------------------------------- run loop
    def run(self, max_instr, chunk=64):
        """Execute up to max_instr instructions.  Returns number executed.
        Between chunks the optional irq_hook() is polled (cpu.icount is kept current at chunk
        granularity so peripherals can derive deterministic time from it).  Stops on stop_pcs."""
        cache = self.cache
        pc = self.pc
        n = 0
        base = self.icount
        stop = self.stop_pcs
        hooks = self.call_hooks
        irq = self.irq_hook
        self.stop_reason = None
        try:
            while n < max_instr:
                self.icount = base + n
                if irq is not None:
                    self.pc = pc
                    r = irq()
                    pc = self.pc
                    if r:                      # hook requests the run loop to return
                        self.stop_reason = ('hook', pc)
                        break
                    if self.halted:            # idle: let the hook fast-forward time
                        n += 1
                        continue
                lim = min(chunk, max_instr - n)
                if stop or hooks:
                    for _ in range(lim):
                        if pc in stop:
                            self.stop_reason = ('stop_pc', pc)
                            self.pc = pc
                            self.icount = base + n
                            return n
                        h = hooks.get(pc)
                        if h is not None:
                            pc = h(self)
                            n += 1
                            continue
                        f = cache[pc >> 1]
                        if f is None:
                            f = self.decode(pc)
                        pc = f()
                        n += 1
                else:
                    for _ in range(lim):
                        f = cache[pc >> 1]
                        if f is None:
                            f = self.decode(pc)
                        pc = f()
                    n += lim
        except HaltRequest:
            self.stop_reason = ('halt', pc)
        except IndexError:
            # pc outside Code Flash: executing from RAM -> handled by the slow path below
            self.pc = pc
            self.icount = base + n
            if pc >= FLASH_SIZE:
                return n + self._run_slow(max_instr - n, chunk)
            raise EmuError('instruction fetch outside Code Flash: PC=%08X lp=%08X sp=%08X' % (pc, self.R[31], self.R[3]))
        except EmuError:
            self.pc = pc
            self.icount = base + n
            raise
        self.pc = pc
        self.icount = base + n
        return n

    def _run_slow(self, max_instr, chunk):
        """Uncached single-step loop used while PC is outside Code Flash (RAM execution)."""
        n = 0
        irq = self.irq_hook
        base = self.icount
        pc = self.pc
        while n < max_instr:
            if pc < FLASH_SIZE:
                self.pc = pc
                return n + self.run(max_instr - n, chunk)
            if n % chunk == 0:
                self.icount = base + n
                if irq is not None:
                    self.pc = pc
                    if irq():
                        self.stop_reason = ('hook', pc)
                        break
                    pc = self.pc
            if pc in self.stop_pcs:
                self.stop_reason = ('stop_pc', pc)
                break
            f = self.decode(pc)
            pc = f()
            n += 1
        self.pc = pc
        self.icount = base + n
        return n

    def step(self):
        pc = self.pc
        f = self.cache[pc >> 1] if pc < FLASH_SIZE else None
        if f is None:
            f = self.decode(pc)
        self.pc = f()
        self.icount += 1

    # ================================================================= decoder
    def h(self, a):
        if a < FLASH_SIZE - 1:
            return _unpack16(self.bus.flash, a)[0]
        return self.bus.rd16(a)

    def decode(self, pc):
        if pc & 1:
            raise EmuError('instruction fetch from misaligned address %08X' % pc)
        if pc >= FLASH_SIZE:
            # execution from RAM (boot-time RAM/ECC self tests): decode uncached, never stored
            if not (RAM_BASE <= pc < RAM_BASE + RAM_SIZE or RET_BASE <= pc < RET_BASE + RET_SIZE):
                raise EmuError('instruction fetch from non-executable address %08X' % pc)
            return self._decode(pc)
        f = self._decode(pc)
        self.cache[pc >> 1] = f
        return f

    def _decode(self, pc):
        bus = self.bus
        R = self.R
        F = self.F
        cpu = self
        h = self.h
        hw = h(pc)
        reg2 = hw >> 11
        op6 = (hw >> 5) & 0x3F
        reg1 = hw & 0x1F
        rd2 = reg2 if reg2 else 32          # destination index (r0 -> sink)
        rd1 = reg1 if reg1 else 32
        rd8, rd16, rd32 = bus.rd8, bus.rd16, bus.rd32
        wr8, wr16, wr32 = bus.wr8, bus.wr16, bus.wr32
        pc2 = pc + 2
        pc4 = pc + 4
        pc6 = pc + 6
        self_sat = self.sat

        # -------- flag helpers ---------------------------------------------
        def addf(a, b):
            r = a + b
            res = r & M32
            F[0] = 1 if res == 0 else 0
            F[1] = res >> 31
            F[3] = r >> 32
            F[2] = ((~(a ^ b) & (a ^ res)) >> 31) & 1
            return res

        def subf(a, b):          # a - b
            res = (a - b) & M32
            F[0] = 1 if res == 0 else 0
            F[1] = res >> 31
            F[3] = 1 if a < b else 0
            F[2] = (((a ^ b) & (a ^ res)) >> 31) & 1
            return res

        def logf(r):
            r &= M32
            F[0] = 1 if r == 0 else 0
            F[1] = r >> 31
            F[2] = 0
            return r

        def cond(c):
            return CONDS[c](F)

        # -------- Format III Bcond ------------------------------------------
        if (hw >> 7) & 0xF == 0xB:
            disp = sx((((hw >> 11) << 3) | ((hw >> 4) & 7)) << 1, 9)
            tgt = (pc + disp) & M32
            c = hw & 0xF
            if c == 5:
                return lambda: tgt
            if c == 0xD:   # BSA = SAT
                return lambda: tgt if F[4] else pc2
            cf = CONDS[c]
            return lambda: tgt if cf(F) else pc2

        # -------- 16-bit general formats -----------------------------------
        if op6 == 0x00:
            if hw in (0x001C, 0x001D, 0x001E, 0x001F) or hw == 0x0000:
                return lambda: pc2          # nop / synci / synce / syncm / syncp
            if reg2 == 0:
                return lambda: pc2          # mov reg1, r0 -> no effect
            def f():
                R[rd2] = R[reg1]
                return pc2
            return f
        if op6 == 0x01:
            def f():
                R[rd2] = logf(~R[reg1])
                return pc2
            return f
        if op6 == 0x02:
            if reg1 == 0:
                if reg2 == 0:   # RIE
                    return lambda: cpu.take_fe_exception(pc, 0x60, 0x60)
                vec = reg2
                return lambda: cpu.take_fe_exception(pc2, 0x30, 0x30 | vec)
            if reg2 == 0:       # SWITCH reg1
                def f():
                    base = pc2 + (R[reg1] << 1)
                    return (pc2 + (sx(rd16(base & M32), 16) << 1)) & M32
                return f

            def f():                         # DIVH reg1, reg2
                a = s32(R[reg2])
                b = sx(R[reg1], 16)
                if b == 0:
                    F[2] = 1
                    F[0] = 0
                    F[1] = 0
                    return pc2
                q = abs(a) // abs(b)
                if (a < 0) != (b < 0):
                    q = -q
                F[2] = 1 if q > 0x7FFFFFFF else 0
                q &= M32
                F[0] = 1 if q == 0 else 0
                F[1] = q >> 31
                R[rd2] = q
                return pc2
            return f
        if op6 == 0x03:
            if reg2 == 0:                               # JMP [reg1]
                return lambda: R[reg1]
            if hw & 0x10:                               # SLD.HU disp4[ep], reg2
                d = (hw & 0xF) << 1

                def f():
                    R[rd2] = rd16((R[30] + d) & M32)
                    return pc2
                return f
            d = hw & 0xF

            def f():                                    # SLD.BU
                R[rd2] = rd8((R[30] + d) & M32)
                return pc2
            return f
        if op6 in (0x04, 0x05, 0x06, 0x07) and reg2 == 0:
            k = op6 - 4
            if reg1 == 0:
                return lambda: pc2

            def f():
                v = R[reg1]
                R[reg1] = (v & 0xFF, sx(v, 8) & M32, v & 0xFFFF, sx(v, 16) & M32)[k]
                return pc2
            return f
        if op6 in (0x04, 0x05, 0x06):                   # satsubr satsub satadd reg1,reg2
            def f():
                a, b = R[reg2], R[reg1]
                if op6 == 0x04:                       # SATSUBR: reg2 = reg1 - reg2
                    r = s32(b) - s32(a)
                    cy = 1 if b < a else 0
                elif op6 == 0x05:                     # SATSUB: reg2 = reg2 - reg1
                    r = s32(a) - s32(b)
                    cy = 1 if a < b else 0
                else:                                 # SATADD
                    r = s32(a) + s32(b)
                    cy = 1 if a + b > M32 else 0
                R[rd2] = self_sat(r, cy)
                return pc2
            return f
        if op6 == 0x07:                                 # MULH reg1, reg2
            def f():
                R[rd2] = (sx(R[reg2], 16) * sx(R[reg1], 16)) & M32
                return pc2
            return f
        if op6 == 0x08:
            def f():
                R[rd2] = logf(R[reg2] | R[reg1])
                return pc2
            return f
        if op6 == 0x09:
            def f():
                R[rd2] = logf(R[reg2] ^ R[reg1])
                return pc2
            return f
        if op6 == 0x0A:
            def f():
                R[rd2] = logf(R[reg2] & R[reg1])
                return pc2
            return f
        if op6 == 0x0B:
            def f():
                logf(R[reg2] & R[reg1])
                return pc2
            return f
        if op6 == 0x0C:
            def f():
                R[rd2] = subf(R[reg1], R[reg2])
                return pc2
            return f
        if op6 == 0x0D:
            def f():
                R[rd2] = subf(R[reg2], R[reg1])
                return pc2
            return f
        if op6 == 0x0E:
            def f():
                R[rd2] = addf(R[reg2], R[reg1])
                return pc2
            return f
        if op6 == 0x0F:
            def f():
                subf(R[reg2], R[reg1])
                return pc2
            return f
        if op6 in (0x10, 0x11) and reg2 == 0:           # CALLT imm6
            imm6 = hw & 0x3F

            def f():
                cpu.SR[SR_CTPC] = pc2
                cpu.SR[SR_CTPSW] = cpu.get_psw()
                ctbp = cpu.SR.get(SR_CTBP, 0)
                return (ctbp + rd16((ctbp + (imm6 << 1)) & M32)) & M32
            return f
        if op6 == 0x10:                                 # MOV imm5, reg2
            v = sx(reg1, 5) & M32

            def f():
                R[rd2] = v
                return pc2
            return f
        if op6 == 0x11:                                 # SATADD imm5, reg2
            v = sx(reg1, 5)
            vu = v & M32

            def f():
                a = R[reg2]
                R[rd2] = self_sat(s32(a) + v, 1 if a + vu > M32 else 0)
                return pc2
            return f
        if op6 == 0x12:                                 # ADD imm5, reg2
            v = sx(reg1, 5) & M32

            def f():
                R[rd2] = addf(R[reg2], v)
                return pc2
            return f
        if op6 == 0x13:                                 # CMP imm5, reg2
            v = sx(reg1, 5) & M32

            def f():
                subf(R[reg2], v)
                return pc2
            return f
        if op6 in (0x14, 0x15, 0x16):                   # SHR SAR SHL imm5
            n = reg1
            if op6 == 0x14:
                def f():
                    v = R[reg2]
                    R[rd2] = logf(v >> n)
                    F[3] = (v >> (n - 1)) & 1 if n else 0
                    return pc2
            elif op6 == 0x15:
                def f():
                    v = R[reg2]
                    R[rd2] = logf(s32(v) >> n)
                    F[3] = (v >> (n - 1)) & 1 if n else 0
                    return pc2
            else:
                def f():
                    v = R[reg2]
                    R[rd2] = logf(v << n)
                    F[3] = (v >> (32 - n)) & 1 if n else 0
                    return pc2
            return f
        if op6 == 0x17:
            if reg2 != 0:                               # MULH imm5, reg2
                v = sx(reg1, 5)

                def f():
                    R[rd2] = (sx(R[reg2], 16) * v) & M32
                    return pc2
                return f
            disp = sx(h(pc2) | (h(pc4) << 16), 32)    # JR/JARL disp32
            tgt = (pc + disp) & M32
            if reg1 == 0:
                return lambda: tgt

            def f():
                R[rd1] = pc6
                return tgt
            return f
        t = (hw >> 7) & 0xF
        if 0x6 <= t <= 0xA:                             # SLD/SST short
            d7 = hw & 0x7F
            if t == 0x6:
                def f():
                    v = rd8((R[30] + d7) & M32)
                    R[rd2] = (v | 0xFFFFFF00) if v & 0x80 else v
                    return pc2
            elif t == 0x7:
                def f():
                    bus.pc = pc
                    wr8((R[30] + d7) & M32, R[reg2])
                    return pc2
            elif t == 0x8:
                d = d7 << 1

                def f():
                    v = rd16((R[30] + d) & M32)
                    R[rd2] = (v | 0xFFFF0000) if v & 0x8000 else v
                    return pc2
            elif t == 0x9:
                d = d7 << 1

                def f():
                    bus.pc = pc
                    wr16((R[30] + d) & M32, R[reg2])
                    return pc2
            else:
                d = (d7 >> 1) << 2
                if hw & 1:
                    def f():
                        bus.pc = pc
                        wr32((R[30] + d) & M32, R[reg2])
                        return pc2
                else:
                    def f():
                        R[rd2] = rd32((R[30] + d) & M32)
                        return pc2
            return f

        # -------- 32-bit formats --------------------------------------------
        hw2 = h(pc2)
        if op6 == 0x30:                                 # ADDI imm16, reg1, reg2
            v = sx(hw2, 16) & M32

            def f():
                R[rd2] = addf(R[reg1], v)
                return pc4
            return f
        if op6 == 0x31:
            if reg2 == 0:                               # MOV imm32, reg1
                v = hw2 | (h(pc4) << 16)

                def f():
                    R[rd1] = v
                    return pc6
                return f
            v = sx(hw2, 16)                             # MOVEA

            def f():
                R[rd2] = (R[reg1] + v) & M32
                return pc4
            return f
        if op6 in (0x32, 0x33) and reg2 == 0:           # DISPOSE imm5, list12 [, reg1]
            imm5 = (hw >> 1) & 0x1F
            regs = [r for bit, r in LIST12 if ((hw2 >> (bit - 16)) & 1 if bit else hw & 1)]
            regs.sort(reverse=True)                  # r31/lp sits at the lowest address
            jr = hw2 & 0x1F

            def f():
                bus.pc = pc
                sp = (R[3] + imm5 * 4) & M32
                for r in regs:
                    R[r] = rd32(sp)
                    sp = (sp + 4) & M32
                R[3] = sp
                return R[jr] if jr else pc4
            return f
        if op6 == 0x32:                                 # MOVHI
            v = (hw2 << 16) & M32

            def f():
                R[rd2] = (R[reg1] + v) & M32
                return pc4
            return f
        if op6 == 0x33:                                 # SATSUBI imm16, reg1, reg2
            v = sx(hw2, 16)
            vu = v & M32

            def f():
                a = R[reg1]
                R[rd2] = self_sat(s32(a) - v, 1 if a < vu else 0)
                return pc4
            return f
        if op6 == 0x34:
            def f():
                R[rd2] = logf(R[reg1] | hw2)
                return pc4
            return f
        if op6 == 0x35:
            def f():
                R[rd2] = logf(R[reg1] ^ hw2)
                return pc4
            return f
        if op6 == 0x36:
            def f():
                R[rd2] = logf(R[reg1] & hw2)
                return pc4
            return f
        if op6 == 0x37:
            if reg2 != 0:                               # MULHI
                v = sx(hw2, 16)

                def f():
                    R[rd2] = (sx(R[reg1], 16) * v) & M32
                    return pc4
                return f
            if hw2 & 1:                                 # LOOP reg1, disp16 (backward)
                dl = hw2 & 0xFFFE
                tgt = (pc - dl) & M32

                def f():
                    v = addf(R[reg1], M32)          # LOOP flags follow ADD reg1, -1 (verified by ISA self test)
                    R[rd1] = v
                    return tgt if v != 0 else pc4
                return f
            disp = h(pc2) | (h(pc4) << 16)               # JMP disp32[reg1]

            def f():
                return (R[reg1] + disp) & M32
            return f
        if op6 == 0x38:                                 # LD.B
            d = sx(hw2, 16)

            def f():
                bus.pc = pc
                v = rd8((R[reg1] + d) & M32)
                R[rd2] = (v | 0xFFFFFF00) if v & 0x80 else v
                return pc4
            return f
        if op6 == 0x39:                                 # LD.H / LD.W
            if hw2 & 1:
                d = sx(hw2 & 0xFFFE, 16)

                def f():
                    bus.pc = pc
                    R[rd2] = rd32((R[reg1] + d) & M32)
                    return pc4
            else:
                d = sx(hw2, 16)

                def f():
                    bus.pc = pc
                    v = rd16((R[reg1] + d) & M32)
                    R[rd2] = (v | 0xFFFF0000) if v & 0x8000 else v
                    return pc4
            return f
        if op6 == 0x3A:                                 # ST.B
            d = sx(hw2, 16)

            def f():
                bus.pc = pc
                wr8((R[reg1] + d) & M32, R[reg2])
                return pc4
            return f
        if op6 == 0x3B:                                 # ST.H / ST.W
            if hw2 & 1:
                d = sx(hw2 & 0xFFFE, 16)

                def f():
                    bus.pc = pc
                    wr32((R[reg1] + d) & M32, R[reg2])
                    return pc4
            else:
                d = sx(hw2, 16)

                def f():
                    bus.pc = pc
                    wr16((R[reg1] + d) & M32, R[reg2])
                    return pc4
            return f
        if op6 in (0x3C, 0x3D):
            if hw2 & 1 == 0:                            # JR / JARL disp22
                disp = sx(((hw & 0x3F) << 16) | hw2, 22)
                tgt = (pc + disp) & M32
                if reg2 == 0:
                    return lambda: tgt

                def f():
                    R[rd2] = pc4
                    return tgt
                return f
            if reg2 != 0:                               # LD.BU disp16[reg1], reg2
                d = sx((hw2 & 0xFFFE) | ((hw >> 5) & 1), 16)

                def f():
                    bus.pc = pc
                    R[rd2] = rd8((R[reg1] + d) & M32)
                    return pc4
                return f
            nib = hw2 & 0xF
            if nib in (0x5, 0x7, 0x9, 0xD, 0xF):
                # 23-bit displacement load/store  (op6 0x3C: lb lh lw sb sw / 0x3D: lbu lhu sh)
                hw3 = h(pc4)
                low7 = (hw2 >> 4) & 0x7F
                r3_ = hw2 >> 11
                rd3_ = r3_ if r3_ else 32
                if nib == 0x5:
                    kind = 'lb' if op6 == 0x3C else 'lbu'
                elif nib == 0x7:
                    kind = 'lh' if op6 == 0x3C else 'lhu'
                    low7 &= 0x7E
                elif nib == 0x9:
                    kind = 'lw' if op6 == 0x3C else 'ld'
                    low7 &= 0x7C
                elif nib == 0xD:
                    kind = 'sb' if op6 == 0x3C else 'sh'
                    if kind == 'sh':
                        low7 &= 0x7E
                else:
                    kind = 'sw' if op6 == 0x3C else 'sd'
                    low7 &= 0x7C
                d = sx((hw3 << 7) | low7, 23)
                npc = pc + 6

                def f():
                    bus.pc = pc
                    a = (R[reg1] + d) & M32
                    if kind == 'lb':
                        v = rd8(a)
                        R[rd3_] = (v | 0xFFFFFF00) if v & 0x80 else v
                    elif kind == 'lbu':
                        R[rd3_] = rd8(a)
                    elif kind == 'lh':
                        v = rd16(a)
                        R[rd3_] = (v | 0xFFFF0000) if v & 0x8000 else v
                    elif kind == 'lhu':
                        R[rd3_] = rd16(a)
                    elif kind == 'lw':
                        R[rd3_] = rd32(a)
                    elif kind == 'sb':
                        wr8(a, R[r3_])
                    elif kind == 'sh':
                        wr16(a, R[r3_])
                    elif kind == 'ld':           # LD.DW: reg3 (even) / reg3+1
                        R[rd3_] = rd32(a)
                        if r3_ + 1 < 32:
                            R[r3_ + 1] = rd32((a + 4) & M32)
                    elif kind == 'sd':           # ST.DW
                        wr32(a, R[r3_])
                        wr32((a + 4) & M32, R[r3_ + 1] if r3_ + 1 < 32 else 0)
                    else:
                        wr32(a, R[r3_])
                    return npc
                return f
            lowb = hw2 & 0x1F                           # reg2 == 0: PREPARE
            if lowb in (0x01, 0x03, 0x0B, 0x13, 0x1B):
                imm5 = (hw >> 1) & 0x1F
                regs = [r for bit, r in LIST12 if ((hw2 >> (bit - 16)) & 1 if bit else hw & 1)]
                regs.sort()                          # r20 is pushed first (highest address)
                size = 4
                ep_mode = None
                if lowb != 0x01:
                    ff = (lowb >> 3) & 3
                    if ff == 0:
                        ep_mode = ('sp',)
                    elif ff == 1:
                        ep_mode = ('v', sx(h(pc4), 16) & M32)
                        size = 6
                    elif ff == 2:
                        ep_mode = ('v', (h(pc4) << 16) & M32)
                        size = 6
                    else:
                        ep_mode = ('v', h(pc4) | (h(pc + 6) << 16))
                        size = 8
                npc = pc + size

                def f():
                    bus.pc = pc
                    sp = R[3]
                    for r in regs:
                        sp = (sp - 4) & M32
                        wr32(sp, R[r])
                    sp = (sp - imm5 * 4) & M32
                    R[3] = sp
                    if ep_mode is not None:
                        R[30] = sp if ep_mode[0] == 'sp' else ep_mode[1]
                    return npc
                return f
            return self.unknown(pc, '(0x3C/0x3D reg2=0 hw2 form)')
        if op6 == 0x3E:                                 # SET1/NOT1/CLR1/TST1 bit#3, disp16[reg1]
            bit = (hw >> 11) & 7
            kind = hw >> 14
            d = sx(hw2, 16)
            m = 1 << bit

            def f():
                bus.pc = pc
                a = (R[reg1] + d) & M32
                old = rd8(a)
                F[0] = 0 if old & m else 1
                if kind == 0:
                    wr8(a, old | m)
                elif kind == 1:
                    wr8(a, old ^ m)
                elif kind == 2:
                    wr8(a, old & ~m)
                return pc4
            return f
        if op6 == 0x3F:
            return self._decode_3f(pc, hw, hw2, reg1, reg2, rd1, rd2, addf, subf, logf)
        return self.unknown(pc, '(op6=%02X)' % op6)

    # ------------------------------------------------------------------
    def _decode_3f(self, pc, hw, hw2, reg1, reg2, rd1, rd2, addf, subf, logf):
        bus = self.bus
        R = self.R
        F = self.F
        cpu = self
        rd8, rd16, rd32 = bus.rd8, bus.rd16, bus.rd32
        wr8, wr16, wr32 = bus.wr8, bus.wr16, bus.wr32
        h = self.h
        pc4 = pc + 4
        s = hw2 & 0x7FF
        r3 = hw2 >> 11
        rd3 = r3 if r3 else 32

        # LD.HU disp16[reg1], reg2
        if hw2 & 1 and reg2 != 0 and hw != 0x07E0:
            d = sx(hw2 & 0xFFFE, 16)

            def f():
                bus.pc = pc
                R[rd2] = rd16((R[reg1] + d) & M32)
                return pc4
            return f
        # Bcond disp17  (hw = 0x07E0 | reg1) with hw2 bit0 = 1
        if (hw & 0xFFE0) == 0x07E0 and hw2 & 1:
            c = reg1 & 0xF
            d17 = sx(((reg1 & 0x10) << 12) | (hw2 & 0xFFFE), 17)
            tgt = (pc + d17) & M32
            if c == 5:
                return lambda: tgt
            if c == 0xD:
                return lambda: tgt if F[4] else pc4
            cf = CONDS[c]
            return lambda: tgt if cf(F) else pc4

        # ---- system register access --------------------------------------
        if s == 0x020:                                  # LDSR reg1, regID, selID
            regid, sel = reg2, hw2 >> 11
            k = (sel, regid)
            amask = ~cpu.sr_autoclear.get(k, 0) & M32
            if sel == 0 and regid in cpu.FP_SRS:
                def f():
                    cpu.fp_write(regid, R[reg1])
                    return pc4
                return f

            def f():
                v = R[reg1]
                if k == SR_PSW:
                    cpu.set_psw(v)
                else:
                    cpu.SR[k] = v & amask
                return pc4
            return f
        if s == 0x040:                                  # STSR regID, reg2, selID
            regid, sel = reg1, hw2 >> 11
            k = (sel, regid)
            if sel == 0 and regid in cpu.FP_SRS:
                def f():
                    R[rd2] = cpu.fp_read(regid)
                    return pc4
                return f

            def f():
                R[rd2] = cpu.get_psw() if k == SR_PSW else cpu.SR.get(k, 0)
                return pc4
            return f
        if hw2 == 0x0160 and (hw & 0x7E0) == 0x7E0:
            if hw == 0x07E0:                            # DI
                def f():
                    cpu.psw_hi |= PSW_ID
                    return pc4
                return f
            if hw == 0x87E0:                            # EI
                def f():
                    cpu.psw_hi &= ~PSW_ID
                    return pc4
                return f
            if (hw >> 11) == 0x1A:                      # SYSCALL vec8
                vec = reg1 | (((hw2 >> 11) & 7) << 5)

                def f():
                    scbp = cpu.SR.get(SR_SCBP, 0)
                    sccfg = cpu.SR.get(SR_SCCFG, 0) & 0xFF
                    v = vec if vec <= sccfg else 0
                    ent = rd32((scbp + v * 4) & M32)
                    return cpu.take_ei_exception(pc4, 0, 0x8000 | vec, direct_target=(scbp + ent) & M32, ep=True)
                return f
        if s == 0x160 and (hw & 0xF800) in (0x4000, 0x6000) and (hw & 0x7E0) == 0x7E0:
            # PUSHSP rh-rt (hw1[15:11]=01000) / POPSP rh-rt (01100): rh = reg1, rt = hw2[15:11]
            rh, rt = reg1, r3
            regs_l = list(range(rh, rt + 1)) if rh <= rt else []
            if (hw & 0xF800) == 0x4000:
                def f():
                    bus.pc = pc
                    sp = R[3]
                    for r in regs_l:
                        sp = (sp - 4) & M32
                        wr32(sp, R[r])
                    R[3] = sp
                    return pc4
            else:
                def f():
                    bus.pc = pc
                    sp = R[3]
                    for r in reversed(regs_l):
                        if r:
                            R[r] = rd32(sp)
                        sp = (sp + 4) & M32
                    R[3] = sp
                    return pc4
            return f
        if s == 0x160 and (hw & 0xF800) == 0xC000 and (hw & 0x7E0) == 0x7E0:
            # JARL [reg1], reg3  (hw1 = 11000 111111 RRRRR, hw2 = reg3 : 00101100000)
            link = rd3

            def f():
                tgt = R[reg1]
                R[link] = pc4
                return tgt
            return f
        if s == 0x160 and hw == 0xFFFF and hw2 == 0xF160:          # CLL: clear the load-link flag
            def f():
                cpu.ll_addr = None
                return pc4
            return f
        if s == 0x160 and (hw & 0xF800) == 0xF800 and (hw & 0x7E0) == 0x7E0:
            # CACHE cacheop,[reg1] / PREF: instruction-cache maintenance -> functional no-op
            # (the I-cache is not modelled; SR group 4 ICTAG/ICDATA are plain storage)
            def f():
                cpu.cache_ops += 1
                return pc4
            return f
        if hw2 == 0x0148 and hw == 0x07E0:              # EIRET
            def f():
                npc = cpu.SR.get(SR_EIPC, 0)
                cpu.set_psw(cpu.SR.get(SR_EIPSW, 0))
                if cpu.on_eiret is not None:
                    cpu.on_eiret()
                return npc
            return f
        if hw2 == 0x014A and hw == 0x07E0:              # FERET
            def f():
                npc = cpu.SR.get(SR_FEPC, 0)
                cpu.set_psw(cpu.SR.get(SR_FEPSW, 0))
                return npc
            return f
        if hw2 == 0x0144 and hw == 0x07E0:              # CTRET
            def f():
                npc = cpu.SR.get(SR_CTPC, 0)
                cpu.set_psw(cpu.SR.get(SR_CTPSW, 0))
                return npc
            return f
        if hw2 == 0x0100 and (hw & 0xFFE0) == 0x07E0:   # TRAP vector5
            vec = reg1
            off = 0x40 if vec < 16 else 0x50
            return lambda: cpu.take_ei_exception(pc4, off, 0x40 + vec, ep=True)
        if hw2 == 0x0120 and hw == 0x07E0:              # HALT
            def f():
                cpu.halted = True
                return pc4
            return f

        # ---- bit ops on [reg1] ---------------------------------------------
        if s in (0x0E0, 0x0E2, 0x0E4, 0x0E6):
            kind = (s - 0xE0) >> 1

            def f():
                bus.pc = pc
                a = R[reg1]
                old = rd8(a)
                m = 1 << (R[reg2] & 7)
                F[0] = 0 if old & m else 1
                if kind == 0:
                    wr8(a, old | m)
                elif kind == 1:
                    wr8(a, old ^ m)
                elif kind == 2:
                    wr8(a, old & ~m)
                return pc4
            return f
        # ---- shifts -----------------------------------------------------------
        if s in (0x080, 0x0A0, 0x0C0):                  # SHR SAR SHL reg1, reg2
            def f():
                n = R[reg1] & 31
                v = R[reg2]
                if s == 0x080:
                    r = v >> n
                    c = (v >> (n - 1)) & 1 if n else 0
                elif s == 0x0A0:
                    r = s32(v) >> n
                    c = (v >> (n - 1)) & 1 if n else 0
                else:
                    r = v << n
                    c = (v >> (32 - n)) & 1 if n else 0
                R[rd2] = logf(r)
                F[3] = c
                return pc4
            return f
        if s in (0x082, 0x0A2, 0x0C2):                  # SHR SAR SHL reg1, reg2, reg3
            def f():
                n = R[reg1] & 31
                v = R[reg2]
                if s == 0x082:
                    r = v >> n
                    c = (v >> (n - 1)) & 1 if n else 0
                elif s == 0x0A2:
                    r = s32(v) >> n
                    c = (v >> (n - 1)) & 1 if n else 0
                else:
                    r = v << n
                    c = (v >> (32 - n)) & 1 if n else 0
                R[rd3] = logf(r)
                F[3] = c
                return pc4
            return f
        # shifts with imm5 in reg1:  SHR imm5,reg2,reg3 (0x082 with bit?)  -> handled by unknown if encountered
        if s in (0x0C4, 0x0C6):                         # ROTL imm5 / reg1
            def f():
                n = (reg1 if s == 0x0C4 else R[reg1]) & 31
                v = R[reg2]
                r = ((v << n) | (v >> (32 - n))) & M32 if n else v
                R[rd3] = logf(r)
                F[3] = (r & 1) if n else 0
                return pc4
            return f
        # ---- BINS --------------------------------------------------------------
        if (s & 0x7F1) in (0x090, 0x0B0, 0x0D0):
            kind = (s >> 4) & 7
            lsb = ((s >> 1) & 7) | (((hw2 >> 11) & 1) << 3)
            msb = (hw2 >> 12) & 0xF
            if kind == 0b001:
                msb += 16
                lsb += 16
            elif kind == 0b011:
                msb += 16
            width = msb - lsb + 1
            m = ((1 << width) - 1) << lsb

            def f():
                R[rd2] = logf((R[reg2] & ~m) | ((R[reg1] << lsb) & m))
                return pc4
            return f
        # ---- SETF / SASF -------------------------------------------------------
        if hw2 == 0x0000 and not (hw & 0x10):
            c = reg1 & 0xF
            cf = CONDS[c]

            def f():
                R[rd2] = 1 if (F[4] if c == 0xD else cf(F)) else 0
                return pc4
            return f
        if hw2 == 0x0200 and not (hw & 0x10):
            c = reg1 & 0xF
            cf = CONDS[c]

            def f():
                R[rd2] = ((R[reg2] << 1) | (1 if (F[4] if c == 0xD else cf(F)) else 0)) & M32
                return pc4
            return f
        # ---- CMOV ----------------------------------------------------------------
        if (s & 0x7E1) == 0x300 or (s & 0x7E1) == 0x320:
            c = (s >> 1) & 0xF
            cf = CONDS[c]
            if (s & 0x7E1) == 0x300:
                imm = sx(reg1, 5) & M32

                def f():
                    R[rd3] = imm if (F[4] if c == 0xD else cf(F)) else R[reg2]
                    return pc4
            else:
                def f():
                    R[rd3] = R[reg1] if (F[4] if c == 0xD else cf(F)) else R[reg2]
                    return pc4
            return f
        # ---- ADF / SBF ------------------------------------------------------------
        if (s & 0x7E1) in (0x3A0, 0x380) and ((s >> 1) & 0xF) == 0xD:
            adding = (s & 0x7E1) == 0x3A0
            sat_ = self.sat

            def f():                                    # SATADD / SATSUB reg1, reg2, reg3
                a, b = R[reg1], R[reg2]
                if adding:
                    R[rd3] = sat_(s32(a) + s32(b), 1 if a + b > M32 else 0)
                else:
                    R[rd3] = sat_(s32(b) - s32(a), 1 if b < a else 0)
                return pc4
            return f
        if (s & 0x7E1) in (0x3A0, 0x380):
            c = (s >> 1) & 0xF
            cf = CONDS[c]
            isadf = (s & 0x7E1) == 0x3A0

            def f():
                ci = 1 if (F[4] if c == 0xD else cf(F)) else 0
                a, b = R[reg1], R[reg2]
                if isadf:
                    r = a + b + ci
                    res = r & M32
                    F[3] = r >> 32
                    F[2] = ((~(a ^ b) & (a ^ res)) >> 31) & 1
                else:
                    r = b - a - ci
                    res = r & M32
                    F[3] = 1 if r < 0 else 0
                    F[2] = (((b ^ a) & (b ^ res)) >> 31) & 1
                F[0] = 1 if res == 0 else 0
                F[1] = res >> 31
                R[rd3] = res
                return pc4
            return f
        # ---- MUL / MULU ----------------------------------------------------------
        if s == 0x220 or s == 0x222:
            signed = s == 0x220

            def f():
                if signed:
                    p = s32(R[reg1]) * s32(R[reg2])
                else:
                    p = R[reg1] * R[reg2]
                R[rd2] = p & M32
                R[rd3] = (p >> 32) & M32
                return pc4
            return f
        if (s & 0x7C3) in (0x240, 0x242):
            signed = (s & 0x7C3) == 0x240
            imm9 = ((((s >> 2) & 0xF) << 5) | reg1)
            if signed:
                imm9 = sx(imm9, 9)

            def f():
                p = (s32(R[reg2]) if signed else R[reg2]) * imm9
                R[rd2] = p & M32
                R[rd3] = (p >> 32) & M32
                return pc4
            return f
        # ---- DIV family -----------------------------------------------------------
        if s in (0x280, 0x282, 0x2C0, 0x2C2, 0x2FC, 0x2FE):
            signed = s in (0x280, 0x2C0, 0x2FC)
            half = s in (0x280, 0x282)

            def f():
                a = R[reg2]
                b = R[reg1]
                if half:
                    b = sx(b, 16) if signed else b & 0xFFFF
                    if signed:
                        a = s32(a)
                elif signed:
                    a, b = s32(a), s32(b)
                if b == 0:
                    F[2] = 1
                    F[0] = 0
                    F[1] = 0
                    return pc4
                q = abs(a) // abs(b)
                if (a < 0) != (b < 0):
                    q = -q
                rem = a - q * b
                F[2] = 1 if (signed and q > 0x7FFFFFFF) else 0
                q &= M32
                F[0] = 1 if q == 0 else 0
                F[1] = q >> 31
                R[rd2] = q
                R[rd3] = rem & M32
                return pc4
            return f
        # ---- byte/half swaps --------------------------------------------------------
        if s in (0x340, 0x342, 0x344, 0x346):
            k = s

            def f():
                v = R[reg2]
                if k == 0x340:      # BSW
                    r = int.from_bytes(v.to_bytes(4, 'little'), 'big')
                    cy = any(((r >> (8 * i)) & 0xFF) == 0 for i in range(4))
                    z = r == 0
                elif k == 0x342:    # BSH: swap the two bytes of each halfword
                    r = ((v & 0x00FF00FF) << 8) | ((v >> 8) & 0x00FF00FF)
                    cy = (r & 0xFF) == 0 or (r & 0xFF00) == 0
                    z = (r & 0xFFFF) == 0
                elif k == 0x344:    # HSW: swap halfwords
                    r = ((v & 0xFFFF) << 16) | (v >> 16)
                    cy = (r & 0xFFFF) == 0 or (r >> 16) == 0
                    z = r == 0
                else:               # HSH: value unchanged, flags from the low halfword
                    r = v
                    cy = (r & 0xFFFF) == 0
                    z = cy
                R[rd3] = r
                F[1] = r >> 31
                F[0] = 1 if z else 0
                F[2] = 0
                F[3] = 1 if cy else 0
                return pc4
            return f
        # ---- bit search ---------------------------------------------------------------
        if s in (0x360, 0x362, 0x364, 0x366):
            kind = s

            def f():
                v = R[reg2]
                want = 0 if kind in (0x360, 0x364) else 1
                res = 0
                if kind in (0x360, 0x362):          # from LSB (right)
                    for i in range(32):
                        if ((v >> i) & 1) == want:
                            res = i + 1
                            break
                else:                               # from MSB (left)
                    for i in range(32):
                        if ((v >> (31 - i)) & 1) == want:
                            res = i + 1
                            break
                R[rd3] = res
                F[0] = 1 if res == 0 else 0
                F[1] = 0
                F[2] = 0
                F[3] = 1 if res == 32 or (res == 0 and False) else 0
                if res == 0:
                    F[3] = 0
                return pc4
            return f
        # ---- MAC / MACU: reg4||reg4+1 = reg1 * reg2 + reg3||reg3+1  (reg3, reg4 even) ------
        if (s & 0x7E1) in (0x3C0, 0x3E0):
            signed = (s & 0x7E1) == 0x3C0
            r3e = r3 & ~1
            r4e = ((s >> 1) & 0xF) * 2

            def f():
                if signed:
                    p = s32(R[reg1]) * s32(R[reg2])
                else:
                    p = R[reg1] * R[reg2]
                acc = R[r3e] | (R[r3e + 1] << 32)
                v = (p + acc) & 0xFFFFFFFFFFFFFFFF
                if r4e:
                    R[r4e] = v & M32
                R[r4e + 1] = (v >> 32) & M32
                return pc4
            return f
        # ---- LDL.W / STC.W (load-linked / store-conditional) -----------------------------
        if s == 0x378:
            def f():
                bus.pc = pc
                a = R[reg1]
                cpu.ll_addr = a
                v = rd32(a)
                cpu.ll_val = v
                R[rd3] = v
                return pc4
            return f
        if s == 0x37A:
            def f():
                bus.pc = pc
                a = R[reg1]
                if cpu.ll_addr == a and rd32(a) == cpu.ll_val:     # link broken by an intervening store
                    wr32(a, R[r3])
                    R[rd3] = 1
                else:
                    R[rd3] = 0
                cpu.ll_addr = None
                return pc4
            return f
        # ---- CAXI ---------------------------------------------------------------------
        if s == 0x0EE:
            def f():
                bus.pc = pc
                a = R[reg1]
                tok = rd32(a)
                res = subf(R[reg2], tok)
                if res == 0:
                    wr32(a, R[rd3])
                R[rd3] = tok
                return pc4
            return f
        # ---- floating point --------------------------------------------------------------
        fp = _fpu_decode(self, pc, hw, hw2, reg1, reg2, rd2, r3, rd3)
        if fp is not None:
            return fp
        return self.unknown(pc, '(0x3F ext s=%03X)' % s)

    # saturation helper: flags follow the hardware (verified against the boot-time ISA self test):
    #   S / Z describe the *saturated* result, CY = carry/borrow, OV = signed overflow, SAT |= OV (sticky)
    def sat(self, r, cy=0):
        F = self.F
        if r > 0x7FFFFFFF:
            res = 0x7FFFFFFF
            F[2] = 1
            F[4] = 1
        elif r < -0x80000000:
            res = 0x80000000
            F[2] = 1
            F[4] = 1
        else:
            res = r & M32
            F[2] = 0
        F[0] = 1 if res == 0 else 0
        F[1] = res >> 31
        F[3] = cy
        return res


# self_sat is resolved at decode time through the closure of the CPU instance
def _make_sat():
    pass


# Condition code evaluators:  V C Z NH S T LT LE NV NC NZ H NS SA GE GT
CONDS = [
    lambda F: F[2],
    lambda F: F[3],
    lambda F: F[0],
    lambda F: F[3] | F[0],
    lambda F: F[1],
    lambda F: 1,
    lambda F: F[1] ^ F[2],
    lambda F: (F[1] ^ F[2]) | F[0],
    lambda F: 1 - F[2],
    lambda F: 1 - F[3],
    lambda F: 1 - F[0],
    lambda F: 1 - (F[3] | F[0]),
    lambda F: 1 - F[1],
    lambda F: F[4],
    lambda F: 1 - (F[1] ^ F[2]),
    lambda F: 1 - ((F[1] ^ F[2]) | F[0]),
]


def _fpu_decode(cpu, pc, hw, hw2, reg1, reg2, rd2, r3, rd3):
    from rh850_fpu import decode_fpu
    return decode_fpu(cpu, pc, hw, hw2, reg1, reg2, rd2, r3, rd3)

