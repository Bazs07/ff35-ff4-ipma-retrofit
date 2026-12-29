#!/usr/bin/env python3
"""Report of the raw lane data in debug frame 0x6CB of an HS-CAN log (camera firmware N1BT-14F397-AX or newer).
Usage:  python lane_report.py <log folder or .csv> [output.txt]
In a folder only the .csv files with HS in their name are read.
Pages (low 4 bits of byte 0): 2 = lane planner output, 4 = left line, 6 = right line BEFORE the planner,
8 = why the camera is unsure (ambiguous line, construction area, predicted line),
10 = the camera's own state (blockage, blur, self-calibration, fault word),
12 = lane assist state (from V3B / -AZ): what the shim sends to the car and what the camera itself would ask for."""
import collections, glob, os, statistics, sys

MIN = ("rejected", "medium", "good", "no data")


def s8(v): return None if v == 0x80 else (v - 256 if v > 127 else v)
def u8(v): return None if v == 0xFF else v
def s8b(v): return v - 256 if v > 127 else v
def k(v, m): return None if v is None else round(v * m, 4)


def dec(d):
    """one 8-byte 0x6CB frame -> dict (page, cnt, fields); pages 0 and 1: page and cnt only"""
    p = d[0] & 15; o = dict(page=p, cnt=d[0] >> 4)
    if p == 2:
        o.update(d1=d[1] >> 5, d2=d[1] >> 2 & 7, d0=d[1] & 3, wide=d[2] >> 7, narrow=d[2] >> 6 & 1, ql=d[2] >> 3 & 7, qr=d[2] & 7,
                 width=k(u8(d[3]), .05), c0=k(s8(d[4]), .05), range=u8(d[5]), seq=d[6] >> 4, vision=d[6] & 15, c1=k(s8(d[7]), .002))
    elif p in (4, 6):
        o.update(type=d[1] >> 4, status=d[1] & 15, q=d[2] >> 6, st=d[2] >> 4 & 3, frame=d[2] & 15, prob=k(u8(d[3]), .5),
                 c0=k(s8(d[4]), .05), range=u8(d[5]), c1=k(s8(d[6]), .002), seq=d[7])
    elif p == 8:
        o.update(ambl=d[1] >> 7, ambr=d[1] >> 6 & 1, ca=d[1] >> 5 & 1, ql=d[1] >> 2 & 3, qr=d[1] & 3, predl=d[2] & 127, predr=d[3] & 127,
                 x1b0=d[4], stl=d[5] >> 4, str=d[5] & 15, frame=d[6], seq=d[7])
    elif p == 12:
        o.update(cam_lka=d[1] >> 5, cam_ldw=d[1] >> 2 & 7, cam_intns=d[1] & 3, dsply=d[2] >> 3, cam_hands=d[2] >> 1 & 3,
                 ref=round(((d[3] << 4 | d[4] >> 4) - 2048) * .05, 2), ramp=d[4] >> 3 & 1, v2=d[4] >> 1 & 3, have3ca=d[4] & 1, curv=round(((d[5] << 4) - 2048) * 5e-6, 6),
                 raw_r=d[6] >> 7, raw_l=d[6] >> 6 & 1, vis_r=d[6] >> 5 & 1, vis_l=d[6] >> 4 & 1, gate=d[6] >> 3 & 1, have3d8=d[6] >> 2 & 1, lka_on=d[6] >> 1 & 1, lca_on=d[6] & 1,
                 ldw=d[7] >> 5, lka=d[7] >> 2 & 7, hands=d[7] & 3)
    elif p == 10:
        o.update(obst=d[1], fault=d[2] | d[3] << 8 | (d[4] & 3) << 16, unrel=d[4] >> 2 & 1, cal=d[4] >> 3 & 1, newa=d[4] >> 4 & 1, newe=d[4] >> 5 & 1,
                 drop=d[4] >> 6 & 1, visok=d[4] >> 7, pitch=s8b(d[5]), yaw=s8b(d[6]), semi=d[7] >> 6, blur=d[7] >> 4 & 3, full=d[7] >> 2 & 3, frozen=d[7] & 3)
    return o


def files(path): return [path] if os.path.isfile(path) else sorted(glob.glob(os.path.join(glob.escape(path), "**", "*HS*.csv"), recursive=True))


def read(path):
    for f in files(path):
        with open(f, encoding="utf-8", errors="replace") as h:
            for l in h:
                p = l.rstrip().split(",")
                if len(p) > 6 and p[0].isdigit():
                    try: yield int(p[0]) / 1e6, int(p[1], 16), bytes(int(x, 16) for x in p[6:6 + int(p[5])] if x)
                    except ValueError: continue


def med(a, f): return (f % statistics.median(a)) if a else "-"
def pct(a, b): return "%3d%%" % round(100 * a / b) if b else "  - "


KINDS = ((0x01, "fork / exit / guardrail shadow"), (0x02, "missing line from the other side"), (0x04, "virtual line from the other side"), (0x08, "missing line, short (15 m) estimate"),
         (0x10, "extension of an occluded line"), (0x20, "short line stretched by speed"), (0x40, "motorway exit on the right"))     # EyeQ packing 0xC5EEF36C


def why(W):
    """summary of page 8; W: list of (speed, decoded page)"""
    W = [(v, o) for v, o in W if o["ql"] != 3 or o["qr"] != 3]        # 3 = no road data yet
    if not W: return []
    L = ["", "WHY THE CAMERA IS UNSURE (%d frames)" % len(W), "                                all    above 60 km/h     on rejected line    on good line"]
    for name, f, q in (("Ambiguous line, left", lambda o: o["ambl"], "ql"), ("Ambiguous line, right", lambda o: o["ambr"], "qr"), ("Construction area", lambda o: o["ca"], None),
                       ("Predicted line, left", lambda o: o["predl"], "ql"), ("Predicted line, right", lambda o: o["predr"], "qr")):
        g = lambda c: (sum(1 for v, o in W if c(v, o) and f(o)), sum(1 for v, o in W if c(v, o)))
        bad = (lambda v, o: o[q] == 0) if q else (lambda v, o: 0 in (o["ql"], o["qr"])); good = (lambda v, o: o[q] == 2) if q else (lambda v, o: o["ql"] == o["qr"] == 2)
        L.append("%-28s  %s         %s              %s              %s" % ((name,) + tuple(pct(*g(c)) for c in (lambda v, o: True, lambda v, o: v >= 60, bad, good))))
    for name, key in (("left", "predl"), ("right", "predr")):
        c = [(sum(1 for _v, o in W if o[key] & b), b, t) for b, t in KINDS]
        if any(n for n, _b, _t in c): L.append("Kind of prediction, %s line (several at once are possible):" % name)
        L += ["  0x%02X %-40s %d frames" % (b, t, n) for n, b, t in sorted(c, key=lambda x: (-x[0], x[1])) if n]
    return L


OBST = ((0x01, "Low sun, blurred or smeared image, halo"), (0x04, "Splashes"), (0x10, "Full or translucent blockage"),
        (0x02, "Unnamed image fault, flag 1"), (0x20, "Unnamed image fault, flag 5"), (0x40, "Unnamed image fault, flag 6"))     # EyeQ packing 0xC5EF09B4, names proven by running 0xC5E73644 + 0xC5EF08C8; bits 3 and 7 are 1 at rest
LEVEL = (("full", "Full blockage"), ("semi", "Translucent blockage"), ("blur", "Blur"), ("frozen", "Frozen windshield"))
PXDEG = 24.615385


def state(W):
    """summary of page 10; W: list of (speed, decoded page)"""
    if not W: return []
    L = ["", "THE CAMERA'S OWN STATE (%d frames)" % len(W)]
    A, E = ([(v, o) for v, o in W if o[x]] for x in ("newa", "newe"))                   # 0xA1 / 0xE3 arrive separately
    L.append("New data arriving: self-check %s, vision fault word %s" % tuple("yes (in %d frames)" % len(X) if X else "NO" for X in (A, E)))
    row = lambda X, name, f: "%-50s %s         %s" % ((name,) + tuple(pct(sum(1 for _v, o in Y if f(o)), len(Y)) for Y in (X, [(v, o) for v, o in X if v >= 60])))
    L += ["", "%-50s all    above 60 km/h" % "", row(W, "The camera considers its vision usable", lambda o: o["visok"]), row(W, "The camera blanks the LKA lines", lambda o: o["drop"])]
    if E: L.append(row(E, "Image flagged unreliable", lambda o: o["unrel"]))
    else: L.append("No fault word arrived, so the reliability is unknown.")
    if A: L += [row(A, t, lambda o, b=b: o["obst"] & b) for b, t in OBST if b in (1, 4, 16) or any(o["obst"] & b for _v, o in A)]
    for key, t in LEVEL:
        m = max([o[key] for _v, o in A], default=0)
        if m: L.append(row(A, "%s, strongest level: %d of 3" % (t, m), lambda o: o[key]))
    for b in range(18):
        if any(o["fault"] >> b & 1 for _v, o in E): L.append(row(E, "Fault word bit %d (%s)" % (b, "bad focus" if b == 9 else "meaning unknown"), lambda o: o["fault"] >> b & 1))
    if not A: return L + ["No self-check arrived, so blockage and self-calibration are unknown."]
    if E and not any(o["unrel"] or o["fault"] for _v, o in E) and not any(o["obst"] & 0x77 or any(o[key] for key, _t in LEVEL) for _v, o in A): L.append("The camera reported neither a blockage nor an image fault.")
    L += ["", row(A, "The self-calibration result is valid", lambda o: o["cal"])]
    C = [o for _v, o in A if o["cal"]]
    if C:
        p, y = (round(statistics.median(o[x] for o in C)) for x in ("pitch", "yaw")); t = lambda v: ("%+.1f deg" % (v / PXDEG)) + (" or more" if abs(v) == 127 else "")
        L.append("Measured angles: pitch %s, yaw %s (%+d and %+d pixels)" % (t(p), t(y), p, y))
    else: L.append("Self-calibration needs a drive above 30 km/h with both lines in view.")
    return L


SENT = {(0, 7): "both lines seen, steering not ready (or lane centering has just ended)", (7, 7): "no usable line (or too slow)", (0, 0): "both lines seen", (5, 5): "only the left line seen",
        (3, 3): "only the right line seen", (0, 6): "lane centering steers", (5, 7): "left line only, steering not ready", (3, 7): "right line only, steering not ready"}
CAM_LDW = {0: "normal (both sides watched)", 1: "demo vibration", 2: "warns left", 3: "left suppressed", 4: "warns right", 5: "right suppressed", 7: "both suppressed"}
CAM_LKA = {0: "no intervention", 1: "rising intervention left", 2: "intervention left", 3: "left suppressed", 4: "intervention right", 5: "right suppressed", 6: "rising intervention right", 7: "not used"}
SIDE = ("none", "available", "suppressed", "warns", "intervenes")


def lane(Q):
    """page 12: Q = [(km/h, dict)]"""
    if not Q: return []
    n = len(Q); c = lambda f: pct(sum(1 for _v, o in Q if f(o)), n); cnt = lambda f: collections.Counter(f(o) for _v, o in Q).most_common()
    L = ["", "LANE ASSIST STATE (page 12, %d frames)" % n,
         "Switches: lane keeping (LKA) on %s, lane centering (LCA) on %s" % (c(lambda o: o["lka_on"]), c(lambda o: o["lca_on"])),
         "Speed gate open (above about 35 km/h): %s" % c(lambda o: o["gate"]),
         "Line rated good: left %s, right %s (shown after the debounce: %s and %s)" % (c(lambda o: o["raw_l"]), c(lambda o: o["raw_r"]), c(lambda o: o["vis_l"]), c(lambda o: o["vis_r"])),
         "", "What the shim sends to the car (0x0A5):"]
    L += ["   %s: %s" % ("lane keeping switched off" if not k[2] else SENT.get(k[:2], "code %d,%d" % k[:2]), pct(v, n)) for k, v in cnt(lambda o: (o["ldw"], o["lka"], 1) if o["lka_on"] else (7, 7, 0))]
    L += ["Hands-on request to the cluster (0x1B5): " + ", ".join("%s: %s" % (("none", "level 1", "level 2", "?")[k], pct(v, n)) for k, v in cnt(lambda o: o["hands"]))]
    A = [(v, o) for v, o in Q if o["have3ca"]]; D = [(v, o) for v, o in Q if o["have3d8"]]
    L += ["", "What the camera itself would ask for (the shim does NOT forward this to the steering, it is only shown here):"]
    if not A: L.append("   The camera's lane keeping frame (0x3CA) did not arrive.")
    else:
        L += ["   Lane departure warning state: " + ", ".join("%s: %s" % (CAM_LDW.get(k, "code %d" % k), pct(v, len(A))) for k, v in collections.Counter(o["cam_ldw"] for _v, o in A).most_common())]
        L += ["   Lane keeping intervention: " + ", ".join("%s: %s" % (CAM_LKA.get(k, "code %d" % k), pct(v, len(A))) for k, v in collections.Counter(o["cam_lka"] for _v, o in A).most_common())]
        act = [abs(o["ref"]) for _v, o in A if o["cam_lka"] in (1, 2, 4, 6)]
        L += ["   Requested angle during an intervention: at most %s (raw unit x 0.05), %d frames" % (("%.2f" % max(act)), len(act)) if act else "   The camera never asked for an intervention."]
    if not D: L.append("   The camera's status frame (0x3D8) did not arrive.")
    else:
        L += ["   Displayed side state (left / right): " + ", ".join("%s: %s" % ("lane keeping off" if k == 30 else "%s / %s" % (SIDE[k % 5], SIDE[k // 5]) if k < 25 else "code %d" % k, pct(v, len(D))) for k, v in collections.Counter(o["dsply"] for _v, o in D).most_common(6))]
        L += ["   Hands-on request from the camera: " + ", ".join("%s: %s" % (("hands on", "level 1", "level 2", "suppressed")[k], pct(v, len(D))) for k, v in collections.Counter(o["cam_hands"] for _v, o in D).most_common())]
    return L


MODE = {10: "0x20", 11: "0x22", 15: "other"}
MODE.update({i: str(i) for i in range(10)})


HEAD, WIDE = "%-9s%5s%8s%8s%5s%5s%8s%8s%3s%11s%14s", "%-9s%14s%10s%11s%12s%12s"


def report(frames):
    G = collections.defaultdict(list); v = 0.; B = collections.defaultdict(collections.Counter); P = collections.defaultdict(list); last = {}; moved = collections.Counter(); n = collections.Counter(); vis = collections.Counter(); W = []; Z = []; Q = []; can = False
    for t, i, d in frames:
        if i == 0x160 and len(d) > 3 and (d[2] & 0x7F) << 8 | d[3] < 0x7FFF: v = ((d[2] & 0x7F) << 8 | d[3]) / 100; can = True
        if i != 0x6CB or len(d) != 8: continue
        o = dec(d); p = o["page"]; n[p] += 1
        if p == 1 and not can: v = float(d[7])                          # log without 0x160: the camera's own copy of the speed
        if p == 8: W.append((v, o))
        if p == 10: Z.append((v, o))
        if p == 12: Q.append((v, o))
        if p not in (2, 4, 6): continue
        b = B[int(min(v, 199) // 10 * 10)]
        if p in last and last[p] != o["seq"]: moved[p] += 1
        last[p] = o["seq"]
        if p == 2:
            b["n"] += 1; b["d1"] += o["d1"] >= 1; b["lca"] += o["d1"] in (2, 3, 4) and o["d2"] == 4; b["rng"] += bool(o["range"]); vis[o["vision"]] += 1
            if o["range"]: [G[int(min(v, 199) // 10 * 10), x].append(o[x]) for x in ("width", "range") if o[x] is not None]
            if o["range"] and o["c0"] is not None: G[int(min(v, 199) // 10 * 10), "c0"].append(-o["c0"])
        else:
            s = "b" if p == 4 else "j"
            if o["q"] != 3: b[s] += 1; b[s + str(o["q"])] += 1             # 3 = no data yet
            if o["q"] in (1, 2) and o["c0"] is not None: G[int(min(v, 199) // 10 * 10), s].append(-o["c0"])
            if o["prob"] is not None and o["q"] != 3: P[s].append(o["prob"]); P[s + str(o["q"])].append(o["prob"])
    L = ["RAW LANE DATA FROM FRAME 0x6CB", ""]
    if not n: return L + ["There is no 0x6CB frame in the log."]
    if not (n[2] or n[4] or n[6]): return L + ["There are 0x6CB frames but no lane pages: the camera runs a firmware older than V2Z."]
    L += ["Frames: planner %d, left line %d, right line %d" % (n[2], n[4], n[6]),
          "New data from the vision processor: planner %s, lines %s" % ("yes" if moved[2] else "NO", "yes" if moved[4] or moved[6] else "NO"),
          "Vision processor mode (2 = normal): " + ", ".join("%s: %d frames" % (MODE.get(m, "?"), c) for m, c in vis.most_common()), "",
          "%-9s%21s%5s%21s" % ("", "LEFT LINE", "", "RIGHT LINE"), HEAD % ("km/h", "good", "medium", "reject", "", "good", "medium", "reject", "", "has path", "ok for LCA")]
    for b in sorted(B):
        c = B[b]; l, r = ([pct(c[s + q], c[s]) for q in "210"] for s in "bj"); L.append(HEAD % (("%3d-%d" % (b, b + 9),) + tuple(l) + ("",) + tuple(r) + ("", pct(c["rng"], c["n"]), pct(c["lca"], c["n"]))))
    if G:
        L += ["", "MEASURED VALUES (median; lane data only where a path exists, lines only where not rejected; distance from the camera, + = left, - = right)",
              WIDE % ("km/h", "lane width", "range", "centre", "left line", "right line")]
        L += [WIDE % ("%3d-%d" % (b, b + 9), med(G[b, "width"], "%.2f m"), med(G[b, "range"], "%.0f m"), med(G[b, "c0"], "%+.2f m"), med(G[b, "b"], "%+.2f m"), med(G[b, "j"], "%+.2f m")) for b in sorted({b for b, _x in G})]
    L.append("")
    for s, m in (("b", "Left"), ("j", "Right")):
        if P[s]: a = sorted(P[s]); L.append("%s line probability: median %.0f%%, best %.0f%%" % (m, statistics.median(a), a[-1]))
        r, g = (sorted(P[s + q]) for q in "02")   # blocked: the line is rejected but its probability stays high
        if r: L.append("   of these rejected: median %.0f%% (%d frames)" % (statistics.median(r), len(r)) + (", rated good: median %.0f%% (%d frames)" % (statistics.median(g), len(g)) if g else ""))
    if P["b0"] or P["j0"]: L += ["", "If the probability of a rejected line is high too, the camera sees the line but blocks it (snow, jumping line, road works, contradiction).", "If it is low, the line itself is not recognised well."]
    return L + lane(Q) + why(W) + state(Z)


if __name__ == "__main__":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2: sys.exit(__doc__)
    if not files(sys.argv[1]): sys.exit("No log file found here: %s\nIn a folder only .csv files with HS in the name are used; for other names pass the file itself." % sys.argv[1])
    txt = "\r\n".join(report(read(sys.argv[1]))) + "\r\n"
    if len(sys.argv) > 2: open(sys.argv[2], "w", encoding="utf-8-sig", newline="").write(txt)
    else: sys.stdout.reconfigure(encoding="utf-8"); print(txt.replace("\r\n", "\n"))
