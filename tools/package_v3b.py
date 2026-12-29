#!/usr/bin/env python3
"""V3B (N1BT-14F397-AZ) packaging (guarded). Writes only dist/."""
import hashlib
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pathlib import Path  # noqa: E402

import vbf as PF  # noqa: E402

BUILD = Path(HERE).parent / "build"
PRIVATE = Path(HERE).parent / "private"
DST = Path(HERE).parent / "dist"
# camera height 1285 mm (only for a camera whose DID DE04 = 626C4C), built by build_cal.py
CAL = PRIVATE / "JX7T-14F398-AL_MK35_LCA_H1285.VBF"
CAL_SHA = "c660dba372f6f3eaa1390bbd5ae9069b3620355b986605b9fede379866822089"
STOCK_VBF = PRIVATE / "N1BT-14F397-AA.VBF"
SBL = PRIVATE / "H1BT-14F399-AB.VBF"
VBF_NAME = "N1BT-14F397-AZ.VBF"
SW_PART_OLD = b'sw_part_number = "N1BT-14F397-AA";'
SW_PART_NEW = b'sw_part_number = "N1BT-14F397-AZ";'


def main(flavour="unified"):
    if flavour != "unified":
        raise SystemExit("REFUSED: only the unified image is tested")
    if not (PRIVATE / "vin.h").exists():
        raise SystemExit("REFUSED: private/vin.h missing, the image carries a placeholder VIN")
    gate = BUILD / "v3b_all_tests_pass.json"
    if not gate.exists():
        raise SystemExit("REFUSED: build\\v3b_all_tests_pass.json missing (tests not all passed)")
    g = json.loads(gate.read_text())
    need = ["a_unit_v3b", "b_stock_closed_loop_acc", "c_ff4_cancel_u0401", "diff_constraint", "d_accenbl_edge", "e_frames_298_296"]
    bad = [k for k in need if g.get(flavour, {}).get(k) is not True]
    if bad:
        raise SystemExit("REFUSED: not passed for %s: %s" % (flavour, bad))
    if g.get("img_sha256") != hashlib.sha256((BUILD / "v3b_mk35_unified.bin").read_bytes()).hexdigest():
        raise SystemExit("REFUSED: parts a-e were run on another image")
    boot = BUILD / "v3b_test_b.json"
    if not boot.exists() or json.loads(boot.read_text()).get("status") != "PASS" or json.loads(boot.read_text()).get("img_sha256") != hashlib.sha256((BUILD / "v3b_mk35_unified.bin").read_bytes()).hexdigest():
        raise SystemExit("REFUSED: cold-boot test missing, for another image, or not PASS")
    lca = BUILD / "v3b_test_f.json"
    fj = json.loads(lca.read_text()) if lca.exists() else {}
    if fj.get("status") != "PASS" or fj.get("img_sha256") != hashlib.sha256((BUILD / "v3b_mk35_unified.bin").read_bytes()).hexdigest():
        raise SystemExit("REFUSED: closed-loop LCA test (part F) missing, for another image, or not PASS")
    dbg = BUILD / "v3b_test_g.json"
    gj = json.loads(dbg.read_text()) if dbg.exists() else {}
    if gj.get("status") != "PASS" or gj.get("img_sha256") != hashlib.sha256((BUILD / "v3b_mk35_unified.bin").read_bytes()).hexdigest():
        raise SystemExit("REFUSED: raw lane data test (part G) missing, for another image, or not PASS")
    cb = BUILD / "v3b_test_b_cal1285.json"
    cj = json.loads(cb.read_text()) if cb.exists() else {}
    if cj.get("status") != "PASS" or cj.get("img_sha256") != gj["img_sha256"] or cj.get("cal_sha256") != CAL_SHA or hashlib.sha256(CAL.read_bytes()).hexdigest() != CAL_SHA:
        raise SystemExit("REFUSED: cold-boot test with the 1285 mm calibration missing, for other files, or not PASS")
    st = BUILD / "v3b_test_h.json"
    sj = json.loads(st.read_text()) if st.exists() else {}
    if sj.get("status") != "PASS" or sj.get("img_sha256") != gj["img_sha256"] or sj.get("cal_sha256", {}).get("1285") != CAL_SHA:
        raise SystemExit("REFUSED: start angle test (part H) missing, for other files, or not PASS")
    ln = BUILD / "v3b_test_i.json"
    lj = json.loads(ln.read_text()) if ln.exists() else {}
    if lj.get("status") != "PASS" or lj.get("img_sha256") != gj["img_sha256"]:
        raise SystemExit("REFUSED: lane display / switch / hands-on test (part I) missing, for another image, or not PASS")
    rp = BUILD / "v3b_test_j.json"
    rj = json.loads(rp.read_text()) if rp.exists() else {}
    if rj.get("status") != "PASS" or rj.get("img_sha256") != gj["img_sha256"]:
        raise SystemExit("REFUSED: replay of the factory-camera drive (part J) missing, for another image, or not PASS")
    ev = BUILD / "v3b_test_eventmem.json"
    if not ev.exists() or json.loads(ev.read_text()).get("PASS") is not True or ev.stat().st_mtime < (BUILD / "v3b_mk35_unified.bin").stat().st_mtime:
        raise SystemExit("REFUSED: event memory test missing, older than the image, or not PASS")
    DST.mkdir(exist_ok=True)
    rom = (BUILD / ("v3b_mk35_%s.bin" % flavour)).read_bytes()
    tmpl = STOCK_VBF.read_bytes()
    assert SW_PART_OLD in tmpl[:1024], "Missing sw_part_number in stock VBF template"
    tmpl = tmpl.replace(SW_PART_OLD, SW_PART_NEW, 1)
    vbf, meta = PF.build_app_vbf_from_stock_template(tmpl, rom)
    out = DST / VBF_NAME
    tmp = BUILD / ("new_" + VBF_NAME)                                      # verified before it reaches the package folder
    tmp.write_bytes(vbf)
    PF.verify_any_vbf(tmp)
    shutil.move(str(tmp), str(out))
    shutil.copy2(SBL, DST / SBL.name)
    shutil.copy2(CAL, DST / CAL.name)
    print(json.dumps(meta, indent=1))
    lines = []
    for p in sorted(DST.iterdir()):
        if p.is_file() and p.name != "SHA256SUMS.txt":
            lines.append("%s  %s" % (hashlib.sha256(p.read_bytes()).hexdigest(), p.name))
    (DST / "SHA256SUMS.txt").write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))


if __name__ == "__main__":
    main(*(sys.argv[1:2] or ["unified"]))
