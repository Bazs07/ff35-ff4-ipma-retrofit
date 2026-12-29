"""RH850 G3K single / double precision FPU (opcode group 0x3F, hw2 low-11 = 0x4xx/0x5xx).

IEEE-754 round-to-nearest-even for arithmetic (Python float, which is exact for single precision
add/sub/mul/div/sqrt because double has >= 2p+2 bits); directed FPSR.RM rounding is honoured for
float->int conversions and for double->single narrowing.  FPSR exception flags (XC / XP) are set
for the invalid / div-by-zero / overflow / inexact cases; FP exception traps (FPSR.XE) are not raised
(the stock firmware leaves XE = 0).  Register pairs (even/odd) hold doubles, low word in the even reg.
"""
import math
import struct
from fractions import Fraction

M32 = 0xFFFFFFFF
_f32 = struct.Struct('<f')
_u32 = struct.Struct('<I')
_d64 = struct.Struct('<d')
_u64 = struct.Struct('<Q')

# RH850 default (generated) quiet NaN has all mantissa bits set
QNAN32 = 0x7FFFFFFF
QNAN64 = 0x7FFFFFFFFFFFFFFF


def is_snan32(b):
    return (b & 0x7F800000) == 0x7F800000 and (b & 0x007FFFFF) != 0 and not (b & 0x00400000)


def is_snan64(b):
    return (b & 0x7FF0000000000000) == 0x7FF0000000000000 and (b & 0x000FFFFFFFFFFFFF) != 0 and not (b & 0x0008000000000000)


SR_FPSR = (0, 6)
# FPSR: CC[31:24] | FS 21 | FN 20 | PEM 18 | RM[17:16] | XC[15:10] (E V Z O U I) | XE[9:5] | XP[4:0] (V Z O U I)
XP_V, XP_Z, XP_O, XP_U, XP_I = 0x10, 0x08, 0x04, 0x02, 0x01


def f32_from_bits(b):
    return _f32.unpack(_u32.pack(b & M32))[0]


def bits_from_f32(f):
    return _u32.unpack(_f32.pack(f))[0]


def f64_from_bits(b):
    return _d64.unpack(_u64.pack(b))[0]


def bits_from_f64(f):
    return _u64.unpack(_d64.pack(f))[0]


def _next32(r, toward_zero=False, up=None):
    b = bits_from_f32(r)
    if r == 0:
        return f32_from_bits(1 if (up is True) else 0x80000001)
    if toward_zero:
        b -= 1
    elif (r > 0) == (up is True):
        b += 1
    else:
        b -= 1
    return f32_from_bits(b)


def round_to_f32(x, rm=0):
    """Round python float x to a representable float32 -> (python float, XP flags)."""
    flags = 0
    if x != x or math.isinf(x):
        return x, flags
    try:
        r = _f32.unpack(_f32.pack(x))[0]
    except OverflowError:
        flags |= XP_O | XP_I
        mx = 3.4028234663852886e+38
        if rm == 0 or (rm == 2 and x > 0) or (rm == 3 and x < 0):
            return math.copysign(math.inf, x), flags
        return math.copysign(mx, x), flags
    if r != x:
        flags |= XP_I
        if rm == 1 and abs(r) > abs(x):
            r = _next32(r, toward_zero=True)
        elif rm == 2 and r < x:
            r = _next32(r, up=True)
        elif rm == 3 and r > x:
            r = _next32(r, up=False)
        if r != 0 and abs(r) < 1.1754943508222875e-38:
            flags |= XP_U
    return r, flags


def _set_flags(cpu, flags):
    """flags: V Z O U I as bits 4..0.  XC (cause) = this instruction's flags, XP (sticky) |= flags."""
    fp = cpu.fp
    fp['xc'] = flags & 0x1F
    fp['xp'] |= flags & 0x1F


def _rm(cpu):
    return cpu.fp['rm']


def _fs_result(x, flags_in=0, rm=0):
    b, fl = round_to_f32(x, rm)
    if b != b:
        return QNAN32, flags_in
    return bits_from_f32(b), flags_in | fl


def _int_round(x, mode):
    """mode: 1 trunc, 2 ceil, 3 floor, 4 nearest-even"""
    if mode == 1:
        return math.trunc(x)
    if mode == 2:
        return math.ceil(x)
    if mode == 3:
        return math.floor(x)
    return round(x)


def decode_fpu(cpu, pc, hw, hw2, reg1, reg2, rd2, r3, rd3):
    R = cpu.R
    F = cpu.F
    op = hw2 & 0x7FF
    pc4 = pc + 4

    def wr(r, v):
        if r:
            R[r] = v & M32

    def rd64(r):
        return R[r] | (R[r + 1] << 32) if r < 31 else R[r]

    def wr64(r, bits):
        wr(r, bits & M32)
        if r + 1 < 32:
            wr(r + 1, (bits >> 32) & M32)

    # ----------------------------------------------------------------- compare / trfsr / cmovf
    if hw == 0x07E0 and hw2 < 0x0800 and (op & 0x7F1) == 0x400:       # TRFSR fcbit
        bit = (op >> 1) & 7

        def f():
            F[0] = (cpu.fp['cc'] >> bit) & 1
            return pc4
        return f

    if (op & 0x7F1) in (0x420, 0x430):                                # CMPF.S / CMPF.D
        dbl = (op & 0x7F1) == 0x430
        bit = (op >> 1) & 7
        cond5 = hw2 >> 11
        base, neg = cond5 & 15, cond5 >> 4

        def f():
            if dbl:
                a, b = f64_from_bits(rd64(reg2)), f64_from_bits(rd64(reg1))
            else:
                a, b = f32_from_bits(R[reg2]), f32_from_bits(R[reg1])
            un = a != a or b != b
            res = (bool(base & 4) and not un and a < b) or (bool(base & 2) and not un and a == b) or \
                  (bool(base & 1) and un)
            if neg:
                res = not res
            fp = cpu.fp
            fp['cc'] = (fp['cc'] & ~(1 << bit)) | ((1 if res else 0) << bit)
            _set_flags(cpu, XP_V if (un and (base & 8)) else 0)
            return pc4
        return f

    if (op & 0x7E1) in (0x400, 0x410):                               # CMOVF.S / CMOVF.D (reg1,reg2->reg3)
        dbl = (op & 0x7E1) == 0x410
        bit = (op >> 1) & 7

        def f():
            cc = (cpu.fp['cc'] >> bit) & 1
            if dbl:
                wr64(r3, rd64(reg1) if cc else rd64(reg2))
            else:
                wr(r3, R[reg1] if cc else R[reg2])
            return pc4
        return f

    # ----------------------------------------------------------------- binary arithmetic
    binops = {0x460: ('add', 0), 0x462: ('sub', 0), 0x464: ('mul', 0), 0x468: ('max', 0),
              0x46A: ('min', 0), 0x46E: ('div', 0),
              0x470: ('add', 1), 0x472: ('sub', 1), 0x474: ('mul', 1), 0x478: ('max', 1),
              0x47A: ('min', 1), 0x47E: ('div', 1)}
    if op in binops:
        kind, dbl = binops[op]

        def f():
            rm = _rm(cpu)
            if dbl:
                ra, rb = rd64(reg2), rd64(reg1)
                a, b = f64_from_bits(ra), f64_from_bits(rb)
                sn = is_snan64(ra) or is_snan64(rb)
            else:
                ra, rb = R[reg2], R[reg1]
                a, b = f32_from_bits(ra), f32_from_bits(rb)
                sn = is_snan32(ra) or is_snan32(rb)
            fl = XP_V if sn else 0
            ix = False                        # inexact in the (double) intermediate operation
            x = 0.0
            if a != a or b != b:
                x = math.nan
            elif kind == 'add' or kind == 'sub':
                bb = b if kind == 'add' else -b
                x = a + bb
                if math.isinf(x):
                    if not (math.isinf(a) or math.isinf(bb)):
                        fl |= XP_O | XP_I
                elif x != x:
                    fl |= XP_V                # inf - inf
                else:
                    s_ = x - a
                    ix = ((a - (x - s_)) + (bb - s_)) != 0.0          # TwoSum error term
            elif kind == 'mul':
                x = a * b
                if x != x:
                    fl |= XP_V                # 0 * inf
                elif math.isinf(x):
                    if not (math.isinf(a) or math.isinf(b)):
                        fl |= XP_O | XP_I
                else:
                    ix = math.fma(a, b, -x) != 0.0
            elif kind == 'div':
                if b == 0:
                    if a == 0:
                        x = math.nan
                        fl |= XP_V
                    else:
                        x = math.copysign(math.inf, a) * math.copysign(1.0, b)
                        fl |= XP_Z
                elif math.isinf(a) and math.isinf(b):
                    x = math.nan
                    fl |= XP_V
                else:
                    x = a / b
                    if math.isinf(x):
                        if not math.isinf(a):
                            fl |= XP_O | XP_I
                    elif not math.isinf(a) and not math.isinf(b):
                        ix = math.fma(x, b, -a) != 0.0
            elif kind == 'max':
                x = b if b > a else a
            else:
                x = b if b < a else a
            if x != x:
                if dbl:
                    wr64(r3, QNAN64)
                else:
                    wr(r3, QNAN32)
                _set_flags(cpu, fl)
                return pc4
            if dbl:
                if ix:
                    fl |= XP_I
                    if x != 0 and abs(x) < 2.2250738585072014e-308:
                        fl |= XP_U
                wr64(r3, bits_from_f64(x))
            else:
                bits, fl2 = _fs_result(x, 0, rm)
                fl |= fl2
                if ix:
                    fl |= XP_I
                wr(r3, bits)
            _set_flags(cpu, fl)
            return pc4
        return f

    # ----------------------------------------------------------------- unary: abs / neg / sqrt / recip / rsqrt
    if op in (0x448, 0x458) and reg1 in (0, 1):
        dbl = op == 0x458
        sub = reg1

        def f():
            if dbl:
                b = rd64(reg2)
                b = (b & ~(1 << 63)) if sub == 0 else (b ^ (1 << 63))
                wr64(r3, b)
            else:
                b = R[reg2]
                wr(r3, (b & 0x7FFFFFFF) if sub == 0 else (b ^ 0x80000000))
            return pc4
        return f
    if op in (0x44E, 0x45E) and reg1 in (0, 1, 2):
        dbl = op == 0x45E
        sub = reg1

        def f():
            if dbl:
                rx = rd64(reg2)
                x = f64_from_bits(rx)
                sn = is_snan64(rx)
            else:
                rx = R[reg2]
                x = f32_from_bits(rx)
                sn = is_snan32(rx)
            fl = XP_V if sn else 0
            ix = False
            if x != x:
                y = math.nan
            elif sub == 0:                         # SQRTF
                if x < 0:
                    y = math.nan
                    fl |= XP_V
                elif math.isinf(x):
                    y = x
                else:
                    y = math.sqrt(x)
                    ix = math.fma(y, y, -x) != 0.0
            elif sub == 1:                         # RECIPF
                if x == 0:
                    y = math.copysign(math.inf, x)
                    fl |= XP_Z
                elif math.isinf(x):
                    y = math.copysign(0.0, x)
                else:
                    y = 1.0 / x
                    ix = math.fma(y, x, -1.0) != 0.0
            else:                                  # RSQRTF
                if x < 0:
                    y = math.nan
                    fl |= XP_V
                elif x == 0:
                    y = math.copysign(math.inf, x)
                    fl |= XP_Z
                elif math.isinf(x):
                    y = 0.0
                else:
                    y = 1.0 / math.sqrt(x)
                    ix = Fraction(y) ** 2 * Fraction(x) != 1
            if y != y:
                if dbl:
                    wr64(r3, QNAN64)
                else:
                    wr(r3, QNAN32)
                _set_flags(cpu, fl)
                return pc4
            if dbl:
                if ix:
                    fl |= XP_I
                wr64(r3, bits_from_f64(y))
            else:
                bits, fl2 = _fs_result(y, 0, _rm(cpu))
                fl |= fl2
                if ix:
                    fl |= XP_I
                wr(r3, bits)
            _set_flags(cpu, fl)
            return pc4
        return f

    # ----------------------------------------------------------------- float -> int
    # 0x440 S->W  0x444 S->L  0x450 D->W  0x454 D->L ; reg1[2:0] 1 trnc 2 ceil 3 floor 4 cvt(RM); bit4 unsigned
    if op in (0x440, 0x444, 0x450, 0x454) and (reg1 & 7) in (1, 2, 3, 4):
        dbl = op in (0x450, 0x454)
        lng = op in (0x444, 0x454)
        mode = reg1 & 7
        uns = bool(reg1 & 0x10)

        def f():
            x = f64_from_bits(rd64(reg2)) if dbl else f32_from_bits(R[reg2])
            bitsz = 64 if lng else 32
            fl = 0
            if x != x:
                v = (1 << bitsz) - 1 if uns else (1 << (bitsz - 1)) - 1
                fl |= XP_V
            elif math.isinf(x):
                if x > 0:
                    v = (1 << bitsz) - 1 if uns else (1 << (bitsz - 1)) - 1
                else:
                    v = 0 if uns else (1 << (bitsz - 1))
                fl |= XP_V
            else:
                m = mode
                if m == 4:
                    m = {0: 4, 1: 1, 2: 2, 3: 3}[_rm(cpu)]
                i = _int_round(x, m)
                lo, hi = (0, (1 << bitsz) - 1) if uns else (-(1 << (bitsz - 1)), (1 << (bitsz - 1)) - 1)
                if i < lo or i > hi:
                    fl |= XP_V
                    i = lo if i < lo else hi
                elif i != x:
                    fl |= XP_I
                v = i & ((1 << bitsz) - 1)
            if lng:
                wr64(r3, v)
            else:
                wr(r3, v)
            _set_flags(cpu, fl)
            return pc4
        return f

    # ----------------------------------------------------------------- fused multiply-add family (single)
    # 0x4E0 FMAF.S  reg3 = reg3 + reg1*reg2      0x4E2 FMSF.S  reg3 = reg1*reg2 - reg3
    # 0x4E4 FNMAF.S reg3 = -(reg1*reg2 + reg3)   0x4E6 FNMSF.S reg3 = reg3 - reg1*reg2
    if op in (0x4E0, 0x4E2, 0x4E4, 0x4E6):
        k = op

        def f():
            a, b, c = f32_from_bits(R[reg1]), f32_from_bits(R[reg2]), f32_from_bits(R[r3])
            fl = 0
            if a != a or b != b or c != c:
                wr(r3, QNAN32)
                return pc4
            try:
                p_ = a * b                        # exact in double precision (24x24 bit mantissas)
                if k == 0x4E0:
                    x = p_ + c
                elif k == 0x4E2:
                    x = p_ - c
                elif k == 0x4E4:
                    x = -(p_ + c)
                else:
                    x = c - p_
            except OverflowError:
                x = math.inf
            if x != x:
                fl |= XP_V
            bits, fl = _fs_result(x, fl, _rm(cpu))
            wr(r3, bits)
            _set_flags(cpu, fl)
            return pc4
        return f

    # ----------------------------------------------------------------- int -> float / precision change
    # 0x442: reg1 0 W->S, 1 L->S (+0x10 unsigned) ; 0x452: 0 W->D 1 L->D (+0x10 unsigned), 2 S->D, 3 D->S
    if op == 0x442 and (reg1 & 0xF) in (0, 1):
        lng = bool(reg1 & 1)
        uns = bool(reg1 & 0x10)

        def f():
            v = rd64(reg2) if lng else R[reg2]
            if not uns:
                if lng:
                    v = v - (1 << 64) if v >> 63 else v
                else:
                    v = v - (1 << 32) if v >> 31 else v
            bits, fl = _fs_result(float(v), 0, _rm(cpu))
            wr(r3, bits)
            _set_flags(cpu, fl)
            return pc4
        return f
    if op == 0x452 and (reg1 & 0xF) in (0, 1, 2, 3):
        kind = reg1 & 0xF
        uns = bool(reg1 & 0x10)

        def f():
            fl = 0
            if kind in (0, 1):
                v = rd64(reg2) if kind == 1 else R[reg2]
                if not uns:
                    if kind == 1:
                        v = v - (1 << 64) if v >> 63 else v
                    else:
                        v = v - (1 << 32) if v >> 31 else v
                wr64(r3, bits_from_f64(float(v)))
            elif kind == 2:                      # CVTF.SD  single -> double
                x = f32_from_bits(R[reg2])
                wr64(r3, QNAN64 if x != x else bits_from_f64(x))
            else:                                # CVTF.DS  double -> single
                x = f64_from_bits(rd64(reg2))
                bits, fl = _fs_result(x, 0, _rm(cpu))
                wr(r3, bits)
            if fl:
                _set_flags(cpu, fl)
            return pc4
        return f
    return None
