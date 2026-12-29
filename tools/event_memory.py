"""Prints the internal event memory of the FF4 camera (IPMA) as text.
Usage:  python event_memory.py answers.txt     (one answer per line to the reads 22 FD02, 22 FD16, 22 FD17, 22 4293 and 22 FD09)
       or python event_memory.py "62 FD 17 00 00 ..."
It only processes text; it never connects to the car.
Source: N1BT-14F397 host code, 0x36F06 / 0x34334 / 0x45582 / 0x455E4, DTC table 0x13D74; image fault counters: 0x8759E; angles: 0x3F22E, 0x41292."""
import os, re, sys
DTC = {0x00: "U1000-11", 0x01: "U2018-51", 0x02: "U2018-51", 0x03: "C1001-98", 0x09: "U3000-41", 0x0A: "U3000-41", 0x0B: "U3000-41", 0x0C: "U3000-41", 0x0D: "U2018-51", 0x0E: "U2018-51", 0x10: "U3000-44", 0x11: "U3000-44", 0x12: "U3000-42", 0x13: "U3000-42", 0x14: "U3000-42", 0x16: "U3000-49", 0x17: "U3000-44", 0x19: "U3000-44", 0x1B: "U3000-49", 0x1C: "U3000-49", 0x1D: "U3000-49", 0x1E: "U3000-49", 0x1F: "U3000-49", 0x20: "U3000-49", 0x21: "U3000-49", 0x22: "U3000-49", 0x23: "U3000-49", 0x24: "U3000-49", 0x25: "U3000-49", 0x26: "U2018-51", 0x27: "U3000-49", 0x28: "U3000-49", 0x29: "U3000-49", 0x2A: "U3000-49", 0x2B: "U3000-49", 0x2C: "U3000-49", 0x2D: "U3000-49", 0x2E: "U3000-49", 0x2F: "U3000-49", 0x35: "U3000-49", 0x36: "U3000-49", 0x37: "U3000-49", 0x38: "U3000-49", 0x39: "U3000-49", 0x3A: "U3000-49", 0x3B: "U3000-49", 0x3C: "U2018-51", 0x3D: "U3000-49", 0x3E: "U3003-17", 0x3F: "U3003-16", 0x40: "B120C-11", 0x41: "B120C-13", 0x42: "U3000-41", 0x43: "U3000-49", 0x49: "U3000-49", 0x4A: "U3000-49", 0x4B: "U3000-49", 0x4C: "U3000-41", 0x4D: "U3000-49", 0x4E: "U3000-49", 0x4F: "C1001-97", 0x50: "C1001-97", 0x51: "C1001-97", 0x52: "C1001-97", 0x5B: "U3000-41", 0x5E: "C1001-54", 0x60: "C1001-78", 0x61: "C1001-78", 0x62: "C1001-97", 0x63: "C1001-78", 0x64: "U3000-49", 0x65: "U3000-49", 0x66: "U3000-42", 0x67: "U3000-42", 0x68: "U3000-42", 0x69: "U3000-42", 0x6A: "U3000-42", 0x6B: "U3000-42", 0x6C: "U3000-42", 0x6D: "U3000-42", 0x6E: "U3000-42", 0x6F: "U3000-49", 0x70: "U0100-00", 0x71: "U0100-00", 0x72: "U0100-00", 0x73: "U0100-00", 0x74: "U0100-00", 0x75: "U0100-00", 0x76: "U0100-00", 0x77: "U0100-00", 0x78: "U0100-00", 0x79: "U0101-00", 0x7A: "U0121-00", 0x7B: "U0121-00", 0x7C: "U0121-00", 0x7D: "U0121-00", 0x7E: "U0121-00", 0x7F: "U0121-00", 0x80: "U0121-00", 0x81: "U0151-00", 0x82: "U0151-00", 0x83: "U0151-00", 0x84: "U0140-00", 0x85: "U0140-00", 0x86: "U0140-00", 0x87: "U0155-00", 0x88: "U0155-00", 0x89: "U0158-00", 0x8A: "U0130-00", 0x8B: "U0131-00", 0x8C: "U0212-00", 0x8D: "U0212-00", 0x8E: "U0212-00", 0x8F: "U0212-00", 0x90: "U0212-00", 0x91: "U0103-00", 0x92: "U0401-86", 0x93: "U0401-86", 0x94: "U0401-86", 0x95: "U0401-86", 0x96: "U0402-86", 0x97: "U0418-86", 0x98: "U0418-86", 0x99: "U0418-86", 0x9A: "U0418-86", 0x9B: "U0418-86", 0x9C: "U0429-86", 0x9D: "U0429-86", 0x9E: "U0429-86", 0x9F: "U0452-86", 0xA0: "U0452-86", 0xA1: "U0452-86", 0xA2: "U0423-82", 0xA3: "U0420-86", 0xA4: "U0404-86", 0xA5: "B13A6-14", 0xA6: "U3000-64", 0xA7: "C0072-00", 0xA8: "U0418-86", 0xA9: "U0401-86", 0xAA: "U0418-86", 0xAB: "U0401-86", 0xAC: "U3000-64", 0xAE: "U0418-86", 0xAF: "U0401-86", 0xB0: "U0418-86", 0xB1: "U0401-86", 0xB2: "U0418-86", 0xB3: "U0423-86", 0xB4: "U3000-64", 0xB5: "U0420-86", 0xB8: "U2300-55", 0xB9: "U2300-64", 0xBA: "U2300-64", 0xBB: "U2100-00", 0xBC: "U0420-86", 0xBE: "C1A67-08", 0xC0: "U0452-86", 0xC1: "C1A67-08", 0xC2: "C1A67-08", 0xC3: "U0405-64", 0xC4: "U0419-86", 0xC5: "U0418-86", 0xC6: "U0401-86", 0xC7: "U0429-86", 0xC8: "U3000-64", 0xC9: "U3000-64", 0xCA: "U3000-64", 0xCB: "U0121-00", 0xCC: "U0140-00", 0xCD: "U0140-00", 0xCE: "U0140-00", 0xCF: "U0131-00", 0xD0: "U0131-00", 0xD1: "U0405-64", 0xD2: "U0253-00", 0xD3: "U0422-82", 0xD4: "U3000-49", 0xD5: "U3000-49", 0xD6: "U0420-86", 0xD7: "U0452-86", 0xD8: "U0140-00", 0xD9: "U2101-64", 0xDA: "U0131-00", 0xDE: "U0252-00", 0xE1: "U3000-64", 0xE2: "U0122-00", 0xE3: "U0122-00", 0xE4: "U0232-00", 0xE5: "U0233-00", 0xFA: "U3000-49", 0xFB: "U3000-64", 0xFC: "U0423-82", 0xFD: "U0416-86", 0xFE: "U0533-86", 0xFF: "U0534-86"}
SEEN = {**{0xE9 + i: "EyeQ internal fault, bit %d" % i for i in range(9)}, **{0xF2 + i: "EyeQ internal fault, bit %d" % (i + 10) for i in range(8)},
        0xE8: "Unreliable image without an internal fault bit (may be bad focus)", 0xE1: "Permanently unreliable image, no cause",
        0xFA: "EyeQ fault 12 repeated at least five times", 0xFB: "EyeQ fault 7, 14, 15 or 16 repeated at least five times"}
IMAGE = {0x50: "Full blockage (30-60 s)", 0x4F: "Translucent blockage (3-6 min)", 0x51: "Blurred image (5-12 min)", 0x62: "Bad focus (1-2 min)", 0x52: "Image fault, meaning unknown",
         0x63: "Camera angle off, seen from the motion of traffic signs (2 min)", 0x53: "Splashes (1-2 min)", 0x54: "Low sun (30-60 s)", 0x55: "Sun ray in the image (30-60 s)",
         0x56: "Foggy lights (30-60 s)", 0x57: "Smeared halo (30-60 s)", 0x58: "Smeared spots (30-60 s)", 0x59: "Own reflection (30-60 s)", 0x5A: "Image fault, meaning unknown (1-2 min)"}
WHAT = {"FD02": "FD02: since the last power-up", "FD16": "FD16: since the last clearing of the DTCs", "FD17": "FD17: whole history (not emptied by clearing the DTCs)"}


def parse(t):
    o, bad = {}, []
    for ln in t.splitlines():
        h = re.sub(r"[^0-9A-F]", "", re.sub(r"0X", "", ln.upper())); k = re.search(r"62(FD02|FD16|FD17)", h)
        if not k: continue
        d = h[k.end():]
        if len(d) < 64: bad.append("%s: only %d of 32 bytes arrived" % (k[1], len(d) // 2)); continue
        o[k[1]] = bytes.fromhex(d[:64])
    return o, bad


def angles(t):
    """(label, angles) rows from the answers 62 4293 and 62 FD09; unit 1/16 degree, signed."""
    A, bad = [], []
    for ln in t.splitlines():
        h = re.sub(r"[^0-9A-F]", "", re.sub(r"0X", "", ln.upper())); k = re.search(r"62(4293|FD09)", h)
        if not k or re.search(r"62(FD02|FD16|FD17)", h[:k.start()]): continue
        n = 3 if k[1] == "4293" else 8; d = h[k.end():]
        if len(d) < 2 * n: bad.append("%s: only %d of %d bytes arrived" % (k[1], len(d) // 2, n)); continue
        b = bytes.fromhex(d[:2 * n]); s = [(x - 256 if x > 127 else x) / 16 for x in b]
        A += [("current angle", s[1], s[0], None)] if n == 3 else [("last target calibration", s[1], s[0], b[3]), ("last calibration while driving", s[5], s[4], b[7])]
    return A, bad


def report_angles(A, bad):
    L = ["STORED CAMERA ANGLES", ""] + ["BAD LINE: " + b for b in bad]; f = lambda x: ("%+.2f" % x)
    for n, p, y, c in A: L.append("  %s: " % n + ("never done" if c == 0 else "pitch %s deg, yaw %s deg" % (f(p), f(y)) + ("" if c is None else " (%d times so far)" % c)))
    now = [p for n, p, y, c in A if n == "current angle"]
    if now: L.append("  First reading: " + ("close to the donor car's angle, so the camera has probably not learned a new angle in this car." if 0.8 <= now[0] <= 1.7 else "in the range estimated for this car (-0.5 to +0.2 deg), so it has probably learned here." if -0.8 <= now[0] <= 0.5 else "near neither the donor angle nor the estimated range, no conclusion."))
    if len(now) > 1:
        d = now[-1] - now[0]; L.append("  Pitch change between the first and the last reading: %s deg" % f(d))
        L.append("  " + ("No change: either the angle was right or self-calibration never started." if abs(d) < 0.1 else "At the edge of the accepted range (-4.05 to +2.95 deg), the real error may be larger." if not -3.95 < now[-1] < 2.85 else "Self-calibration worked. Vision uses the new angle after the next ignition start."))
    return "\n".join(L + [""])


def report(o, bad):
    L = ["INTERNAL EVENT MEMORY OF THE CAMERA", ""] + ["BAD LINE: " + b for b in bad]
    for k in ("FD17", "FD16", "FD02"):
        if k not in o: L += [WHAT[k], "  not read", ""]; continue
        e = [i for i in range(256) if o[k][i >> 3] >> (i & 7) & 1]; v = [i for i in e if i in SEEN]; r = {}
        for i in e:
            if i not in SEEN and i not in IMAGE: r.setdefault(DTC.get(i, "no DTC"), []).append("%02X" % i)
        L += [WHAT[k], "  Vision processor faults:" + (" none" if not v else "")] + ["    " + SEEN[i] for i in v]
        m = [i for i in e if i in IMAGE]
        L += ["  Permanently bad image:" + (" none" if not m else "")] + ["    %s%s" % (IMAGE[i], ", DTC: " + DTC[i] if i in DTC else ", no DTC") for i in m]
        L += ["  Other events:" + (" none" if not r else "")] + ["    %s  (internal number: %s)" % (c, ", ".join(n)) for c, n in sorted(r.items())] + [""]
    if "FD17" in o:
        L.append("ASSESSMENT"); has = lambda *a: any(o["FD17"][i >> 3] >> (i & 7) & 1 for i in a)
        if has(0x63): L.append("The camera has noticed from the motion of traffic signs that its angle is off. That takes a large error, above about 2.5-3.5 deg. It may have happened in the donor car.")
        if has(*(i for i in IMAGE if i != 0x63)): L.append("There has been a permanently bad image. Clean the windshield and the camera lens. The time is not stored.")
        if any(o["FD17"][i >> 3] >> (i & 7) & 1 for i in SEEN): L.append("There has been a vision processor fault. The memory stores no time, so it may have happened on the bench or in the car.")
        else: L.append("There is no vision processor fault in the memory, so a missing lane path was probably not caused by an internal fault. A clearing of the memory by a factory command would not show here.")
    return "\n".join(L)


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2: sys.exit(__doc__)
    a = sys.argv[1:]
    t = "\n".join(open(x, encoding="utf-8-sig", errors="replace").read() if os.path.isfile(x) else x for x in a)
    o, bad = parse(t); A, abad = angles(t)
    if not (o or bad or A or abad): sys.exit("No answer starting with 62 FD02, 62 FD16, 62 FD17, 62 4293 or 62 FD09 found.")
    if A or abad: print(report_angles(A, abad))
    if o or bad: print(report(o, bad))
