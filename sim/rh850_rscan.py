"""RSCAN0 (RS-CAN, classical CAN mode) model for the RH850/F1K-family used by the IPMA.

Register map (<base> = 0xFFD00000), from the RH850/F1K hardware manual (Section 21.4, classical mode):
  CmCFG/CmCTR/CmSTS/CmERFL   +0x00 + 0x10*m
  GCFG/GCTR/GSTS/GERFL/GTSC  +0x84/0x88/0x8C/0x90/0x94,  GAFLECTR +0x98, GAFLCFG0/1 +0x9C/0xA0
  RMNDy                      +0xA4 + 4y
  RFCCx/RFSTSx/RFPCTRx       +0xB8/0xD8/0xF8 + 4x
  CFCCk/CFSTSk/CFPCTRk       +0x118/0x178/0x1D8 + 4k  (k = m*3 + 0..2)
  FESTS FFSTS FMSTS RFISTS CFRISTS CFTISTS  +0x238 .. +0x24C
  TMCp (8b) / TMSTSp (8b)    +0x250 + p / +0x2D0 + p
  TMTRSTSy TMTARSTSy TMTCSTSy TMTASTSy TMIECy  +0x350/0x360/0x370/0x380/0x390 + 4y
  TXQCCm/TXQSTSm/TXQPCTRm    +0x3A0/0x3C0/0x3E0 + 4m,  THLCCm/THLSTSm/THLPCTRm +0x400/0x420/0x440 + 4m
  GTINTSTS0/1                +0x460 / 0x464
  GAFLIDj/Mj/P0j/P1j         +0x500 + 0x10 j  (16 rules per page, page = GAFLECTR.AFLPN)
  RMIDq/RMPTRq/RMDF0q/RMDF1q +0x600 + 0x10 q
  RFIDx.. (access window)    +0xE00 + 0x10 x,   CFIDk.. +0xE80 + 0x10 k
  TMIDp/TMPTRp/TMDF0p/TMDF1p +0x1000 + 0x10 p   (16 TX buffers per channel: p = 16*m + i)

Behavioural model
-----------------
* Global/channel mode registers: STS[2:0] mirrors CTR[2:0]; GRAMINIT is 0 (RAM init completes instantly);
  channel COMSTS (bit 7) is set when the channel is in communication mode and (bus connected or
  loopback) -- a channel with no bus partner still reports COMSTS = 1 once in communication mode.
* TX: writing TMCp.TMTR queues the frame.  On a *connected* channel the frame is ACKed after a
  frame-time delay: it is logged to ``sim.tx_log`` as (cycle, ch, id, ide, dlc, data), TMTR is
  cleared, TMSTSp.TMTRF = 0b10 (-> 0x04), TMTCSTSy bit set and the TX interrupt is requested if TMIEC
  is enabled.  On a *disconnected* channel (``ch2_bus_connected = False`` bench mode: no
  transceiver / ACK) the frame stays pending forever (TMTR stays 1) unless the firmware aborts.
* RX: ``inject_rx`` matches the programmed receive rules (all 16-rule pages are stored) for the
  channel and delivers into dedicated RX buffers (RMND bit) and / or RX / TX-RX FIFOs.
"""
import struct

M32 = 0xFFFFFFFF


class RSCAN0:
    BASE = 0xFFD00000
    NCH = 6                       # channels modelled (F1M has 6 channels; IPMA uses physical 1, 2, 3)
    NTM = 96                      # TX buffers (16 per channel x 6 channels)
    NRM = 96
    NRF = 8
    NCF = 18
    NRULES = 16 * 32

    # interrupt channel numbers (INTC): per N1BT INTBP table at 0x00010200
    IRQ_GERR = 22
    IRQ_GRECC = 23
    IRQ_CH = {1: (113, 114, 115), 2: (217, 218, 219), 3: (220, 221, 222)}    # physical m -> (ERR, REC, TRX)

    def __init__(self, sim):
        self.sim = sim
        self.regs = {}                         # generic word storage (offset -> u32)
        self.gctr = 0x5
        self.gcfg = 0
        self.gerfl = 0
        self.cfg = [0] * 6
        self.ctr = [0x5] * 6                   # channel stop mode after reset (CSLPR=1, CHMDC=1)
        self.erfl = [0] * 6
        self.gaflectr = 0
        self.gaflcfg = [0, 0]
        self.gafl = {}                         # rule index -> [id, mask, p0, p1]
        self.rmnd = [0, 0, 0]
        self.rm = [[0, 0, 0, 0] for _ in range(self.NRM)]
        self.rfcc = [0] * self.NRF
        self.cfcc = [0] * self.NCF
        self.rfq = [[] for _ in range(self.NRF)]     # received frames queue per RX FIFO
        self.rfif = [0] * self.NRF                   # RFIF bit 3 per RX FIFO
        self.cfq = [[] for _ in range(self.NCF)]     # received frames queue per CF (rx mode)
        self.cftx = [[] for _ in range(self.NCF)]    # tx fifo contents (tx/gateway mode)
        self.rfpc_hist = [0] * self.NRF
        self.tmc = [0] * self.NTM
        self.tmsts = [0] * self.NTM
        self.tm = [[0, 0, 0, 0] for _ in range(self.NTM)]   # TMID, TMPTR, TMDF0, TMDF1
        self.tmtrsts = [0] * 4
        self.tmtarsts = [0] * 4
        self.tmtcsts = [0] * 4
        self.tmtasts = [0] * 4
        self.tmiec = [0] * 4
        self.cf_win = {}                       # k -> [id, ptr, df0, df1] write window for tx fifos
        self.rf_win = {}
        self.thlcc = [0] * 6
        self.txqcc = [0] * 6
        self.rfists = 0
        self.cfrists = 0
        self.cftists = 0
        self.gtintsts = [0, 0]
        self.gts0 = 0
        self.rx_log = []                       # (cycle, ch, id, data, delivered_to)
        self.rx_dropped = []
        self.access_log = []
        self.log_enabled = False
        self.mode_log = []
        self.tx_pending = {}                   # p -> scheduled flag
        self.tx_fifo_sent = 0

    # ------------------------------------------------------------------ helpers
    def ch_connected(self, ch):
        return self.sim.ch_connected.get(ch, True)

    def _log(self, kind, a, size, val):
        if self.log_enabled and len(self.access_log) < 200000:
            self.access_log.append((self.sim.cycles(), kind, a - self.BASE, size, val, self.sim.bus.pc))

    @staticmethod
    def _slice(word, a, size):
        sh = 8 * (a & 3)
        return (word >> sh) & ((1 << (8 * size)) - 1)

    @staticmethod
    def _merge(old, a, size, val):
        sh = 8 * (a & 3)
        m = ((1 << (8 * size)) - 1) << sh
        return (old & ~m) | ((val << sh) & m)

    # ------------------------------------------------------------------ state helpers
    def gsts(self):
        return self.gctr & 7

    def csts(self, m):
        ctr = self.ctr[m]
        sts = ctr & 7
        if (ctr & 3) == 0 and not (ctr & 4) and (self.gctr & 7) == 0:
            sts |= 0x80                                    # COMSTS: communication ready
        elif (ctr & 3) == 0 and not (ctr & 4):
            sts |= 0x80
        return sts

    def _tm_ch(self, p):
        return p >> 4

    def _tm_bitpos(self, p):
        return p >> 5, p & 31

    # ------------------------------------------------------------------ read
    def read(self, a, size):
        off = a - self.BASE
        v = self._read_word(off & ~3, off)
        val = self._slice(v, off, size) if size < 4 else v
        self._log('R', a, size, val)
        return val

    def _read_word(self, w, off):
        if w < 0x60 and (w & 0xF) in (0, 4, 8, 0xC):
            m = w >> 4
            if m < 6:
                r = w & 0xF
                if r == 0:
                    return self.cfg[m]
                if r == 4:
                    return self.ctr[m]
                if r == 8:
                    return self.csts(m)
                return self.erfl[m]
        if w == 0x84:
            return self.gcfg
        if w == 0x88:
            return self.gctr
        if w == 0x8C:
            return self.gsts()
        if w == 0x90:
            return self.gerfl
        if w == 0x94:
            return (self.sim.cycles() // 240) & 0xFFFF
        if w == 0x98:
            return self.gaflectr
        if w == 0x9C:
            return self.gaflcfg[0]
        if w == 0xA0:
            return self.gaflcfg[1]
        if w == 0xA4:                               # RSCAN0RMNB (RH850/F1M: RMND0..2 live at 0xA8/0xAC/0xB0)
            return 0
        if 0xA8 <= w < 0xB4:
            return self.rmnd[(w - 0xA8) >> 2]
        if 0xB8 <= w < 0xD8:
            return self.rfcc[(w - 0xB8) >> 2]
        if 0xD8 <= w < 0xF8:
            return self._rfsts((w - 0xD8) >> 2)
        if 0xD8 <= w < 0xF8:
            x = (w - 0xD8) >> 2
            if not (nv & 0x08):
                self.rfif[x] = 0
                self.rfists &= ~(1 << x)
            return
        if 0xF8 <= w < 0x118:
            return 0
        if 0x118 <= w < 0x178:
            return self.cfcc[(w - 0x118) >> 2]
        if 0x178 <= w < 0x1D8:
            return self._cfsts((w - 0x178) >> 2)
        if 0x1D8 <= w < 0x238:
            return 0
        if w == 0x238:
            return self._fests()
        if w == 0x23C:
            return self._ffsts()
        if w == 0x240:
            return 0
        if w == 0x244:
            return self.rfists
        if w == 0x248:
            return self.cfrists
        if w == 0x24C:
            return self.cftists
        if 0x250 <= w < 0x250 + self.NTM:
            i = w - 0x250
            return sum(self.tmc[i + k] << (8 * k) for k in range(4) if i + k < self.NTM)
        if 0x2D0 <= w < 0x2D0 + self.NTM:
            i = w - 0x2D0
            return sum(self.tmsts[i + k] << (8 * k) for k in range(4) if i + k < self.NTM)
        if 0x350 <= w < 0x360:
            return self.tmtrsts[(w - 0x350) >> 2] if (w - 0x350) >> 2 < 4 else 0
        if 0x360 <= w < 0x370:
            return self.tmtarsts[(w - 0x360) >> 2]
        if 0x370 <= w < 0x380:
            return self.tmtcsts[(w - 0x370) >> 2]
        if 0x380 <= w < 0x390:
            return self.tmtasts[(w - 0x380) >> 2]
        if 0x390 <= w < 0x3A0:
            return self.tmiec[(w - 0x390) >> 2]
        if 0x3A0 <= w < 0x3C0:
            return self.txqcc[((w - 0x3A0) >> 2) % 6]
        if 0x3C0 <= w < 0x3E0:
            return 0x1 if True else 0         # TXQEMP
        if 0x400 <= w < 0x420:
            return self.thlcc[((w - 0x400) >> 2) % 6]
        if 0x420 <= w < 0x440:
            return 0x1                         # THLEMP
        if w == 0x460:
            return self.gtintsts[0]
        if w == 0x464:
            return self.gtintsts[1]
        if 0x500 <= w < 0x500 + 0x100:
            j = (w - 0x500) >> 4
            f = ((w - 0x500) >> 2) & 3
            idx = (self.gaflectr & 0x1F) * 16 + j
            return self.gafl.get(idx, [0, 0, 0, 0])[f]
        if 0x600 <= w < 0x600 + 0x10 * self.NRM:
            q = (w - 0x600) >> 4
            return self.rm[q][((w - 0x600) >> 2) & 3]
        if 0xE00 <= w < 0xE80:
            x = (w - 0xE00) >> 4
            return self._rf_window(x, ((w - 0xE00) >> 2) & 3)
        if 0xE80 <= w < 0x1000:
            k = (w - 0xE80) >> 4
            return self._cf_window(k, ((w - 0xE80) >> 2) & 3)
        if 0x1000 <= w < 0x1000 + 0x10 * self.NTM:
            p = (w - 0x1000) >> 4
            return self.tm[p][((w - 0x1000) >> 2) & 3]
        return self.regs.get(w, 0)

    # ---- FIFO status
    def _depth(self, cc):
        return (0, 4, 8, 16, 32, 48, 64, 128)[(cc >> 8) & 7]

    def _rfsts(self, x):
        q = self.rfq[x]
        cnt = len(q)
        v = 0
        if cnt == 0:
            v |= 1
        if self.rfcc[x] & 1 and cnt >= self._depth(self.rfcc[x]) > 0:
            v |= 2
        v |= (cnt & 0xFF) << 8
        if getattr(self, 'rfif', None) and self.rfif[x]:
            v |= 8
        return v

    def _cfsts(self, k):
        q = self.cfq[k] if self._cfm(k) == 0 else self.cftx[k]
        cnt = len(q)
        v = 0
        if cnt == 0:
            v |= 1
        if self.cfcc[k] & 1 and cnt >= max(1, self._depth(self.cfcc[k])):
            v |= 2
        v |= (cnt & 0xFF) << 8
        if self._cfm(k) != 1 and self.cfq[k]:
            v |= 8 if (self.cfrists >> k) & 1 else 0
        if (self.cftists >> k) & 1:
            v |= 0x10
        return v

    def _fests(self):
        v = 0
        for x in range(self.NRF):
            if not self.rfq[x]:
                v |= 1 << x
        for k in range(self.NCF):
            q = self.cfq[k] if self._cfm(k) == 0 else self.cftx[k]
            if not q:
                v |= 1 << (8 + k)
        return v & 0xFFFFF

    def _ffsts(self):
        return 0

    def _cfm(self, k):
        return (self.cfcc[k] >> 16) & 3

    def _rf_window(self, x, f):
        q = self.rfq[x]
        if not q:
            return 0
        fr = q[0]
        return self._frame_word(fr, f)

    def _cf_window(self, k, f):
        q = self.cfq[k]
        if self._cfm(k) == 1:
            return self.cf_win.get(k, [0, 0, 0, 0])[f]
        if not q:
            return 0
        return self._frame_word(q[0], f)

    @staticmethod
    def _frame_word(fr, f):
        # fr: dict id, ide, rtr, dlc, data, ptr, ts
        if f == 0:
            return (fr['id'] & 0x1FFFFFFF) | (0x40000000 if fr.get('rtr') else 0) | (0x80000000 if fr['ide'] else 0)
        if f == 1:
            return (fr['dlc'] << 28) | (fr.get('ptr', 0) & 0xFFFF) | ((fr.get('ts', 0) & 0xFFFF) << 0 if False else 0)
        d = fr['data'].ljust(8, b'\0')
        return int.from_bytes(d[0:4] if f == 2 else d[4:8], 'little')

    # ------------------------------------------------------------------ write
    def write(self, a, size, val):
        off = a - self.BASE
        self._log('W', a, size, val)
        w = off & ~3
        # byte-wide registers (TMCp / TMSTSp) handled individually
        if 0x250 <= off < 0x250 + self.NTM:
            self._wr_tmc(off - 0x250, val & 0xFF if size == 1 else val, size)
            return
        if 0x2D0 <= off < 0x2D0 + self.NTM:
            p = off - 0x2D0
            for k in range(size):
                pp = p + k
                if pp < self.NTM:
                    b = (val >> (8 * k)) & 0xFF
                    # TMTRF (bits 2:1, mask 0x06) cleared by writing 0; TMTSTS (bit 0) read-only
                    self.tmsts[pp] = (self.tmsts[pp] & ~0x06) | (self.tmsts[pp] & b & 0x06)
                    if (self.tmsts[pp] & 0x06) == 0:
                        y, bit = pp >> 5, pp & 31
                        self.tmtcsts[y] &= ~(1 << bit)
                        self.tmtasts[y] &= ~(1 << bit)
            return
        old = self._read_word(w, w)
        nv = self._merge(old, off, size, val) if size < 4 else val & M32
        self._write_word(w, off, size, val, nv, old)

    def _write_word(self, w, off, size, val, nv, old):
        if w < 0x60 and (w & 0xF) in (0, 4, 8, 0xC):
            m = w >> 4
            if m < 6:
                r = w & 0xF
                if r == 0:
                    if (self.ctr[m] & 3) == 1:           # CmCFG writable only in channel reset mode
                        self.cfg[m] = nv
                elif r == 4:
                    self._set_ctr(m, nv)
                elif r == 0xC:
                    self.erfl[m] &= nv | ~0xFFFF         # write 0 to clear
                return
        if w == 0x84:
            if (self.gctr & 3) == 1:
                self.gcfg = nv
            return
        if w == 0x88:
            self._set_gctr(nv)
            return
        if w == 0x90:
            self.gerfl &= nv
            return
        if w == 0x98:
            self.gaflectr = nv & 0x11F
            return
        if w == 0x9C:
            self.gaflcfg[0] = nv
            return
        if w == 0xA0:
            self.gaflcfg[1] = nv
            return
        if w == 0xA4:
            return
        if 0xA8 <= w < 0xB4:
            y = (w - 0xA8) >> 2
            self.rmnd[y] &= nv                      # write 0 to clear
            return
        if 0xB8 <= w < 0xD8:
            self.rfcc[(w - 0xB8) >> 2] = nv & 0xFFFF1F07 if False else nv
            return
        if 0xD8 <= w < 0xF8:
            x = (w - 0xD8) >> 2
            if not (nv & 0x08):
                self.rfif[x] = 0
                self.rfists &= ~(1 << x)
            return
        if 0xF8 <= w < 0x118:
            x = (w - 0xF8) >> 2
            if (nv & 0xFF) == 0xFF and self.rfq[x]:
                self.rfq[x].pop(0)
                self._rf_update_if(x)
            return
        if 0x118 <= w < 0x178:
            k = (w - 0x118) >> 2
            self.cfcc[k] = nv
            return
        if 0x1D8 <= w < 0x238:
            k = (w - 0x1D8) >> 2
            if (nv & 0xFF) == 0xFF:
                self._cf_pointer_advance(k)
            return
        if w == 0x244:
            self.rfists &= nv
            return
        if w == 0x248:
            self.cfrists &= nv
            return
        if w == 0x24C:
            self.cftists &= nv
            return
        if 0x250 <= w < 0x250 + self.NTM or 0x2D0 <= w < 0x2D0 + self.NTM:
            return
        if 0x350 <= w < 0x360:
            return
        if 0x360 <= w < 0x370:
            return
        if 0x370 <= w < 0x380:
            y = (w - 0x370) >> 2
            self.tmtcsts[y] &= nv                    # TMTCSTS cleared by writing 0? (RO in HW)
            return
        if 0x380 <= w < 0x390:
            return
        if 0x390 <= w < 0x3A0:
            self.tmiec[(w - 0x390) >> 2] = nv
            return
        if 0x3A0 <= w < 0x3C0:
            self.txqcc[((w - 0x3A0) >> 2) % 6] = nv
            return
        if 0x400 <= w < 0x420:
            self.thlcc[((w - 0x400) >> 2) % 6] = nv
            return
        if w == 0x460:
            self.gtintsts[0] &= nv
            return
        if w == 0x464:
            self.gtintsts[1] &= nv
            return
        if 0x500 <= w < 0x600:
            j = (w - 0x500) >> 4
            f = ((w - 0x500) >> 2) & 3
            idx = (self.gaflectr & 0x1F) * 16 + j
            ent = self.gafl.setdefault(idx, [0, 0, 0, 0])
            ent[f] = nv
            return
        if 0x600 <= w < 0x600 + 0x10 * self.NRM:
            q = (w - 0x600) >> 4
            self.rm[q][((w - 0x600) >> 2) & 3] = nv
            return
        if 0xE00 <= w < 0xE80:
            return
        if 0xE80 <= w < 0x1000:
            k = (w - 0xE80) >> 4
            f = ((w - 0xE80) >> 2) & 3
            self.cf_win.setdefault(k, [0, 0, 0, 0])[f] = nv
            return
        if 0x1000 <= w < 0x1000 + 0x10 * self.NTM:
            p = (w - 0x1000) >> 4
            self.tm[p][((w - 0x1000) >> 2) & 3] = nv
            return
        self.regs[w] = nv

    # ------------------------------------------------------------------ mode control
    def _set_gctr(self, nv):
        old = self.gctr
        # GSLPR (bit2): stop mode request; GMDC[1:0]: 0 operating, 1 reset, 2 test
        if nv & 4:
            nv = (nv & ~3) | (self.gctr & 3 if False else 1) | 4
            nv = (nv & ~3) | 1 | 4
        self.gctr = nv & 7 | (nv & 0x100)
        self.mode_log.append((self.sim.cycles(), 'GCTR', old, self.gctr))

    def _set_ctr(self, m, nv):
        old = self.ctr[m]
        if (self.gctr & 7) == 5 or (self.gctr & 4):
            # global in stop mode: channel stays in reset/stop
            pass
        if nv & 4:
            nv = (nv & ~3) | 1
        self.ctr[m] = (nv & 0xFFFF0000 | nv & 0x7 | (nv & 0xFF00 if False else 0)) if False else nv
        self.mode_log.append((self.sim.cycles(), 'C%dCTR' % m, old, nv))

    # ------------------------------------------------------------------ TX
    def _wr_tmc(self, p, val, size):
        for k in range(size if size <= 4 else 1):
            pp = p + k
            if pp >= self.NTM:
                break
            b = (val >> (8 * k)) & 0xFF
            self._tmc_byte(pp, b)

    def _tmc_byte(self, p, b):
        y, bit = p >> 5, p & 31
        if b & 1 and not (self.tmtrsts[y] >> bit) & 1:
            # transmit request
            ch = p >> 4
            self.tmc[p] = b & 0x7
            self.tmtrsts[y] |= 1 << bit
            self.tmsts[p] = 0x09                           # TMTRM (bit 3) = 1, TMTSTS (bit 0) = 1, TMTRF cleared
            self.tmtcsts[y] &= ~(1 << bit)
            self.tmtasts[y] &= ~(1 << bit)
            self._start_tx(ch, p)
        if b & 2 and (self.tmtrsts[y] >> bit) & 1:
            self.tmtarsts[y] |= 1 << bit
            self.tmc[p] |= 2
            self._abort_tx(p)

    def _frame_us(self, ch, dlc):
        return 220

    def _start_tx(self, ch, p):
        if (self.gctr & 7) != 0 or (self.ctr[ch] & 7) != 0:
            return
        self.tx_pending[p] = True
        loopback = bool(self.ctr[ch] & 0x01000000)
        if loopback:
            at = self.sim.cycles() + 200
            self.sim.schedule(at, lambda p=p: self._tx_complete(p))
        elif self.ch_connected(ch):
            at = self.sim.cycles() + self._frame_us(ch, 8) * 120
            self.sim.schedule(at, lambda p=p: self._tx_complete(p))

    def _tx_complete(self, p):
        if not self.tx_pending.get(p):
            return
        y, bit = p >> 5, p & 31
        if not (self.tmtrsts[y] >> bit) & 1:
            return
        ch = p >> 4
        idw, ptr, d0, d1 = self.tm[p]
        ide = bool(idw & 0x80000000)
        rtr = bool(idw & 0x40000000)
        can_id = idw & (0x1FFFFFFF if ide else 0x7FF)
        dlc = (ptr >> 28) & 0xF
        n = min(dlc, 8)
        data = (d0.to_bytes(4, 'little') + d1.to_bytes(4, 'little'))[:n]
        loopback = bool(self.ctr[ch] & 0x01000000)
        ctms = (self.ctr[ch] >> 25) & 3
        if not (loopback and ctms == 3):                   # CTMS=0b11 internal self-test stays off physical bus
            self.sim.on_can_tx(ch, can_id, ide, rtr, dlc, data, p)
        self.tx_pending.pop(p, None)
        self.tmtrsts[y] &= ~(1 << bit)
        self.tmtcsts[y] |= 1 << bit
        self.tmc[p] &= ~1
        self.tmsts[p] = 0x04                       # TMTRM = 0, TMTRF = 0b10 (transmitted), TMTSTS = 0
        if loopback and ctms in (2, 3):
            self.inject_rx(ch, can_id, data, ide=ide, rtr=rtr)
        if (self.tmiec[y] >> bit) & 1:
            self.gtintsts[y] |= 1 << ch
            self._irq_tx(ch)

    def _abort_tx(self, p):
        y, bit = p >> 5, p & 31
        self.tx_pending.pop(p, None)
        self.tmtrsts[y] &= ~(1 << bit)
        self.tmtarsts[y] &= ~(1 << bit)
        self.tmtasts[y] |= 1 << bit
        self.tmc[p] &= ~3
        self.tmsts[p] = 0x02                       # TMTRF = 0b01 (aborted)

    def _irq_tx(self, ch):
        irq = self.sim.can_irq(ch, 'trx')
        if irq is not None:
            self.sim.intc.request(irq)

    # ------------------------------------------------------------------ TX/RX FIFOs
    def _cf_pointer_advance(self, k):
        m = self._cfm(k)
        if m == 0:                                  # receive FIFO: advance read pointer
            if self.cfq[k]:
                self.cfq[k].pop(0)
        elif m == 1 or m == 2:                      # transmit: commit the window message
            w = self.cf_win.get(k, [0, 0, 0, 0])
            self.cftx[k].append(list(w))
            self._cf_tx_kick(k)

    def _cf_tx_kick(self, k):
        """TX FIFO: bound to the channel's TX buffers via CFTML / link; model: transmit immediately."""
        ch = k // 3
        while self.cftx[k]:
            w = self.cftx[k].pop(0)
            idw, ptr, d0, d1 = w
            ide = bool(idw & 0x80000000)
            can_id = idw & (0x1FFFFFFF if ide else 0x7FF)
            dlc = (ptr >> 28) & 0xF
            data = (d0.to_bytes(4, 'little') + d1.to_bytes(4, 'little'))[:min(dlc, 8)]
            if self.ch_connected(ch):
                self.sim.on_can_tx(ch, can_id, ide, bool(idw & 0x40000000), dlc, data, 100 + k)
                self.cftists |= 1 << k
                if self.cfcc[k] & 4:
                    self._irq_tx(ch)
            else:
                self.cftx[k].insert(0, w)
                break

    def _rf_update_if(self, x):
        pass

    # ------------------------------------------------------------------ RX injection
    def _rules_for_channel(self, ch):
        """Rule index range [start, start+n) for physical channel ch (RNC0..RNC5 packed big-byte in GAFLCFG0/1)."""
        rnc = [((self.gaflcfg[m >> 2] >> (24 - 8 * (m & 3))) & 0xFF) for m in range(6)]
        start = sum(rnc[:ch])
        n = rnc[ch] if ch < 6 else 0
        return start, n

    def inject_rx(self, ch, can_id, data, ide=False, rtr=False):
        """Deliver a received frame as the CAN controller would.  Returns list of delivery targets."""
        if (self.gctr & 7) != 0 or (self.ctr[ch] & 7) != 0:
            self.rx_dropped.append((ch, can_id, 'controller not in operating/communication mode'))
            return []
        start, n = self._rules_for_channel(ch)
        targets = []
        for i in range(start, start + n):
            ent = self.gafl.get(i)
            if ent is None:
                continue
            gid, gmask, p0, p1 = ent
            rule_ide = bool(gid & 0x80000000)
            rule_rtr = bool(gid & 0x40000000)
            mask_ide = bool(gmask & 0x80000000)
            mask_rtr = bool(gmask & 0x40000000)
            if mask_ide and rule_ide != ide:
                continue
            if mask_rtr and rule_rtr != rtr:
                continue
            idmask = gmask & 0x1FFFFFFF
            if ((gid ^ can_id) & idmask) != 0:
                continue
            # matched
            dlc_min = (p0 >> 28) & 0xF
            if len(data) < dlc_min:
                continue
            ptr = p0 & 0xFFFF
            fr = dict(id=can_id, ide=ide, rtr=rtr, dlc=len(data), data=bytes(data), ptr=ptr, ts=0, ch=ch)
            delivered = []
            if p0 & 0x00008000:                      # GAFLRMV (bit 15): dedicated RX buffer (bits 14:8)
                q = (p0 >> 8) & 0x7F
                self._deliver_rmb(q, fr)
                delivered.append(('RMB', q))
            rfmask = p1 & 0xFF
            for x in range(self.NRF):
                if (rfmask >> x) & 1 and self.rfcc[x] & 1:
                    self._deliver_rf(x, fr)
                    delivered.append(('RF', x))
            cfmask = (p1 >> 8) & 0xFFF
            for k in range(self.NCF):
                if (cfmask >> k) & 1 and self.cfcc[k] & 1 and self._cfm(k) in (0, 2):
                    self._deliver_cf(k, fr)
                    delivered.append(('CF', k))
            targets.extend(delivered)
            break                                   # first matching rule wins
        self.rx_log.append((self.sim.cycles(), ch, can_id, bytes(data), list(targets)))
        return targets

    def _deliver_rmb(self, q, fr):
        e = self.rm[q]
        e[0] = (fr['id'] & 0x1FFFFFFF) | (0x80000000 if fr['ide'] else 0) | (0x40000000 if fr['rtr'] else 0)
        e[1] = (fr['dlc'] << 28) | (fr['ptr'] & 0xFFFF)
        d = fr['data'].ljust(8, b'\0')
        e[2] = int.from_bytes(d[0:4], 'little')
        e[3] = int.from_bytes(d[4:8], 'little')
        self.rmnd[q >> 5] |= 1 << (q & 31)

    def _deliver_rf(self, x, fr):
        depth = self._depth(self.rfcc[x])
        if len(self.rfq[x]) >= max(depth, 1):
            self.rx_dropped.append((fr['ch'], fr['id'], 'RF%d full' % x))
            return
        self.rfq[x].append(fr)
        self.rfif[x] = 1
        if self.rfcc[x] & 2:                         # RFIE
            self.rfists |= 1 << x
            self.sim.intc.request(self.IRQ_GRECC)

    def _deliver_cf(self, k, fr):
        depth = self._depth(self.cfcc[k])
        if len(self.cfq[k]) >= max(depth, 1):
            self.rx_dropped.append((fr['ch'], fr['id'], 'CF%d full' % k))
            return
        self.cfq[k].append(fr)
        if self.cfcc[k] & 2:                         # CFRXIE
            self.cfrists |= 1 << k
            irq = self.sim.can_irq(k // 3, 'rec')
            if irq is not None:
                self.sim.intc.request(irq)
