"""Reference model of the lane centering law and small helpers shared by the tests."""
import struct


def clampi(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def c_div(a, b):
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


class PyV2ERef:
    def __init__(self):
        self.ref_filt = 0
        self.frozen_ticks = 0
        self.cnt = 0
        self.prev_valid = 0
        self.active = 0
        self.prev3d3 = bytes(8)

    def _decay(self):
        prev = self.ref_filt - ((self.ref_filt * 12) >> 6)
        if -10 < prev < 10:
            prev = 0
        self.ref_filt = prev
        return prev

    def _pack(self, kappa, ref, cnt, mode, ramp, intns):
        u_curv = (kappa + 2048) & 0xFFF
        u_ref = (ref + 2048) & 0xFFF
        cnt &= 0x0F
        intns &= 3
        b0 = 0
        b1 = 0x0C | intns
        b3 = ((ramp & 1) << 7) | ((mode & 7) << 4) | ((u_ref >> 8) & 0x0F)
        b4 = u_ref & 0xFF
        b6 = (cnt << 4) | ((u_curv >> 8) & 0x0F)
        b7 = u_curv & 0xFF
        sum_ste = (ramp & 1) + ((u_ref >> 8) & 0x0F) + (u_ref & 0xFF) + ((u_curv >> 8) & 0x0F) + (u_curv & 0xFF) + cnt
        sum_act = intns + ((mode & 7) << 5) + (cnt << 4) + 12
        b2 = (~sum_ste) & 0xFF
        b5 = (~sum_act) & 0xFF
        return bytes([b0, b1, b2, b3, b4, b5, b6, b7])

    def step(self, src, spd, spd_valid, avail, deny, fresh, present, intns):
        if (not present) or (not spd_valid) or (spd < 2400):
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


def raw3d3(curv, rate, an, off, lat_rq=1, ramp_rq=0, b4lo=1, b7=0x7C):
    curv &= 0x7FF; rate &= 0x1FFF; an &= 0x7FF; off &= 0x3FF
    return bytes([curv >> 3, ((curv & 7) << 5) | (rate >> 8), rate & 0xFF, an >> 3, ((an & 7) << 5) | ((lat_rq & 7) << 2) | (b4lo & 3),
                  off >> 2, ((off & 3) << 6) | ((ramp_rq & 3) << 4), b7])
