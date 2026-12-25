#!/usr/bin/env python3
"""Lean S+ PCBA gate for KiCad projects (standard library only).

Checks what standard ERC/DRC misses:
- Anti-silencing guard on ERC/DRC JSON reports (unexpected ignored/excluded rules fail)
- 1:1 Schematic XML <-> CPL parity, DNP exclusion, MPN/supplier-SKU hygiene, copper-feature separation
- Gerber X2 solder-paste attribution (%TO.C,<ref>*%) so only fitted SMT parts receive paste
- Offline supplier DFM screen (track width, via drill/dia/annular ring, PTH drill) on .kicad_pcb
- Copper trace resistance (IR drop) and regulator junction temperature sanity checks

Run `python3 pcba_gate.py --selftest` to verify with synthetic positive/negative fixtures.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DFM = SKILL_DIR / "assets" / "dfm_jlcpcb.json"
DEFAULT_COPPER_PREFIXES = ("TP", "NT", "FID", "H", "MH")


def _res(name: str, ok: bool, detail: str = "", **extra) -> dict:
    return {"name": name, "status": "PASS" if ok else "FAIL", "detail": detail, **extra}


def check_report_anti_silencing(report_path: Path, allowed_exclusions: tuple[str, ...] = ()) -> dict:
    """Fail if an ERC/DRC JSON report has active violations or unapproved exclusions/ignored rules."""
    doc = json.loads(Path(report_path).read_text(encoding="utf-8"))
    violations = list(doc.get("violations", []))
    violations.extend(doc.get("unconnected_items", []) + doc.get("schematic_parity", []))
    for sheet in doc.get("sheets", []):
        violations.extend(sheet.get("violations", []))
    active = [v for v in violations if v.get("severity") in ("error", "warning")]
    excluded = [v.get("type", "unknown") for v in violations if v.get("severity") == "exclusion"]
    ignored = [
        i.get("key", "unknown") if isinstance(i, dict) else i  # KiCad 10 writes {"key", "description"}
        for i in list(doc.get("ignored_tests", [])) + list(doc.get("ignored_checks", []))
    ]
    unapproved = sorted(set(excluded + ignored) - set(allowed_exclusions))
    ok = not active and not unapproved
    detail = f"{len(active)} violations, {len(unapproved)} unapproved exclusions/ignored"
    return _res("anti-silencing", ok, detail, active_count=len(active), unapproved=unapproved)


def parse_xml_components(xml_path: Path) -> list[dict]:
    """Extract components, DNP/BOM flags, and fields from a KiCad XML netlist."""
    root = ET.parse(xml_path).getroot()
    comps = []
    for comp in root.findall("./components/comp"):
        ref = comp.get("ref", "").strip()
        fields = {f.get("name", ""): (f.text or "").strip() for f in comp.findall("./fields/field")}
        props = {p.get("name", ""): (p.get("value") or "").strip() for p in comp.findall("./property")}
        # KiCad 10 writes flags as <property name="dnp"/> without a value
        flags = {p.get("name") for p in comp.findall("./property") if p.get("value") is None}
        merged = {**props, **fields}
        dnp = comp.find("dnp") is not None or "dnp" in flags or merged.get("dnp", "").lower() in ("1", "true", "yes")
        excl_bom = comp.find("exclude_from_bom") is not None or "exclude_from_bom" in flags
        excl_board = comp.find("exclude_from_board") is not None or "exclude_from_board" in flags
        comps.append({
            "ref": ref,
            "value": (comp.findtext("value") or "").strip(),
            "footprint": (comp.findtext("footprint") or "").strip(),
            "dnp": dnp,
            "exclude_from_bom": excl_bom,
            "exclude_from_board": excl_board,
            "fields": merged,
        })
    return comps


def parse_cpl_refs(cpl_csv: Path) -> set[str]:
    """Read placed component designators from a JLCPCB/KiCad POS CSV."""
    with Path(cpl_csv).open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return set()
        key = next((c for c in reader.fieldnames if c.strip().lower() in ("designator", "ref", "reference")), None)
        if not key:
            raise ValueError(f"No Designator/Ref column in {cpl_csv}: {reader.fieldnames}")
        return {row[key].strip() for row in reader if row.get(key, "").strip()}


def _is_copper_feature(ref: str, prefixes: tuple[str, ...]) -> bool:
    return any(re.fullmatch(rf"{re.escape(p)}\d+", ref) for p in prefixes)


def check_bom_cpl_parity(
    xml_path: Path,
    cpl_csv: Path,
    required_fields: tuple[str, ...] = ("MPN", "LCSC"),
    copper_prefixes: tuple[str, ...] = DEFAULT_COPPER_PREFIXES,
    tht_refs: set[str] | None = None,
) -> dict:
    """Verify fitted SMT parts <-> CPL 1:1 parity, DNP exclusion, and MPN/SKU hygiene."""
    tht_refs = tht_refs or set()
    comps = parse_xml_components(xml_path)
    cpl_refs = parse_cpl_refs(cpl_csv)

    fitted_smt, dnp_refs, missing_fields, bad_copper = set(), set(), [], []
    for c in comps:
        ref = c["ref"]
        if _is_copper_feature(ref, copper_prefixes):
            if any(c["fields"].get(k) for k in required_fields):
                bad_copper.append(ref)
            continue
        if c["dnp"] or c["exclude_from_bom"] or c["exclude_from_board"]:
            dnp_refs.add(ref)
            continue
        missing = [k for k in required_fields if not c["fields"].get(k)]
        if missing:
            missing_fields.append(f"{ref} missing {','.join(missing)}")
        if ref not in tht_refs:
            fitted_smt.add(ref)

    dnp_in_cpl = sorted(dnp_refs & cpl_refs)
    missing_in_cpl = sorted(fitted_smt - cpl_refs)
    extra_in_cpl = sorted(cpl_refs - fitted_smt)
    ok = not (dnp_in_cpl or missing_in_cpl or extra_in_cpl or missing_fields or bad_copper)
    detail = (
        f"smt={len(fitted_smt)}, cpl={len(cpl_refs)}, dnp_in_cpl={len(dnp_in_cpl)}, "
        f"missing_in_cpl={len(missing_in_cpl)}, extra_in_cpl={len(extra_in_cpl)}, "
        f"missing_fields={len(missing_fields)}, bad_copper={len(bad_copper)}"
    )
    return _res(
        "bom-cpl-parity",
        ok,
        detail,
        dnp_in_cpl=dnp_in_cpl,
        missing_in_cpl=missing_in_cpl,
        extra_in_cpl=extra_in_cpl,
        missing_fields=missing_fields,
        bad_copper=bad_copper,
    )


def check_paste_x2(paste_gerbers: list[Path], expected_smt_refs: set[str]) -> dict:
    """Verify Gerber X2 %TO.C,<ref>*% solder-paste flashes match expected fitted SMT refs."""
    flashed_refs: set[str] = set()
    unattributed_flashes = 0
    for path in paste_gerbers:
        cur_ref: str | None = None
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("%TO.C,"):
                m = re.match(r"%TO\.C,([^%*]+)\*%", line)
                cur_ref = m.group(1).strip() if m else None
            elif line.startswith("%TD"):
                cur_ref = None
            elif re.search(r"D03\*$", line):
                if cur_ref:
                    flashed_refs.add(cur_ref)
                else:
                    unattributed_flashes += 1

    unexpected = sorted(flashed_refs - expected_smt_refs)
    missing = sorted(expected_smt_refs - flashed_refs)
    ok = not unexpected and not missing and unattributed_flashes == 0
    detail = f"flashed={len(flashed_refs)}, unexpected={len(unexpected)}, missing={len(missing)}, anon={unattributed_flashes}"
    return _res("paste-x2", ok, detail, unexpected=unexpected, missing=missing, unattributed=unattributed_flashes)


def check_pcb_dfm(pcb_path: Path, profile_name: str = "4layer_1oz", catalog_path: Path = DEFAULT_DFM) -> dict:
    """Screen .kicad_pcb tracks, vias, annular rings, and PTH drills against a fab JSON profile."""
    prof = json.loads(Path(catalog_path).read_text(encoding="utf-8"))["profiles"][profile_name]
    text = Path(pcb_path).read_text(encoding="utf-8", errors="replace")

    text = re.sub(r"\s+", " ", text)  # KiCad 8+ writes one token per line
    copper_layers = re.findall(r'\(\d+\s+"(?:F\.Cu|B\.Cu|In\d+\.Cu)"\s+signal', text)
    widths = [float(m) for m in re.findall(r"\(segment\b(?:(?!\(segment\b).)*?\(width\s+([0-9.]+)\)", text)]
    vias = [(float(s), float(d)) for s, d in re.findall(r"\(via (?:(?!\(via ).)*?\(size\s+([0-9.]+)\)\s*\(drill\s+([0-9.]+)\)", text)]
    pth_drills = [
        float(m) for m in re.findall(r"\(pad\b[^()]*?thru_hole(?:(?!\(pad\b).)*?\(drill\s+(?:oval\s+)?([0-9.]+)", text)
    ]

    issues = []
    if not widths:
        issues.append("no tracks found: unrouted board or unreadable format")
    if copper_layers and len(copper_layers) > prof["max_layers"]:
        issues.append(f"layers {len(copper_layers)} > {prof['max_layers']}")
    if widths and min(widths) < prof["min_track_mm"] - 1e-6:
        issues.append(f"min track {min(widths):.4f} < {prof['min_track_mm']} mm")
    for dia, drill in vias:
        ring = (dia - drill) / 2.0
        if drill < prof["min_via_drill_mm"] - 1e-6:
            issues.append(f"via drill {drill:.3f} < {prof['min_via_drill_mm']} mm")
        if dia < prof["min_via_dia_mm"] - 1e-6:
            issues.append(f"via dia {dia:.3f} < {prof['min_via_dia_mm']} mm")
        if ring < prof["min_annular_ring_mm"] - 1e-6:
            issues.append(f"via annular ring {ring:.4f} < {prof['min_annular_ring_mm']} mm")
    if pth_drills and min(pth_drills) < prof["min_pth_drill_mm"] - 1e-6:
        issues.append(f"pth drill {min(pth_drills):.3f} < {prof['min_pth_drill_mm']} mm")

    ok = not issues
    detail = f"profile={profile_name}, tracks={len(widths)}, vias={len(vias)}, pth={len(pth_drills)}, issues={len(issues)}"
    return _res("pcb-dfm", ok, detail, issues=issues[:20])


def copper_ohm(length_mm: float, width_mm: float, oz: float = 1.0, temp_c: float = 25.0) -> float:
    """Temperature-compensated rectangular copper trace resistance in ohms."""
    thickness_m = oz * 34.798e-6
    rho = 1.68e-8 * (1.0 + 0.00393 * (temp_c - 20.0))
    return rho * (length_mm * 1e-3) / ((width_mm * 1e-3) * thickness_m)


def check_thermal(name: str, power_w: float, r_theta_ja_c_per_w: float, max_tj_c: float = 105.0, t_amb_c: float = 25.0) -> dict:
    """Simple steady-state junction temperature sanity check."""
    tj = t_amb_c + power_w * r_theta_ja_c_per_w
    ok = tj <= max_tj_c
    return _res(f"thermal:{name}", ok, f"Tj={tj:.1f} C (max {max_tj_c:.1f} C)", tj_c=round(tj, 2))


class _Selftest(unittest.TestCase):
    def test_anti_silencing_catches_unexpected_exclusion(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "drc.json"
            p.write_text(json.dumps({"violations": [{"type": "clearance", "severity": "exclusion"}]}), encoding="utf-8")
            self.assertEqual(check_report_anti_silencing(p)["status"], "FAIL")
            self.assertEqual(check_report_anti_silencing(p, allowed_exclusions=("clearance",))["status"], "PASS")
            p.write_text(json.dumps({"ignored_checks": [{"key": "missing_courtyard"}]}), encoding="utf-8")
            self.assertEqual(check_report_anti_silencing(p)["unapproved"], ["missing_courtyard"])
            p.write_text(json.dumps({"unconnected_items": [{"severity": "error"}]}), encoding="utf-8")
            self.assertEqual(check_report_anti_silencing(p)["status"], "FAIL")

    def test_bom_cpl_and_paste_catch_dnp_and_missing_fields(self):
        xml = """<export><components>
          <comp ref="R1"><value>10k</value><footprint>R_0603</footprint>
            <fields><field name="MPN">RC0603</field><field name="LCSC">C25804</field></fields></comp>
          <comp ref="R2"><value>10k</value><footprint>R_0603</footprint><dnp/>
            <fields><field name="MPN">RC0603</field><field name="LCSC">C25804</field></fields></comp>
          <comp ref="R3"><value>0R</value><footprint>R_0603</footprint><property name="dnp"/></comp>
          <comp ref="TP1"><value>GND</value><footprint>TestPoint</footprint></comp>
        </components></export>"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            xp = td / "net.xml"
            xp.write_text(xml, encoding="utf-8")
            cpl_ok = td / "cpl_ok.csv"
            cpl_ok.write_text("Designator,Mid X,Mid Y,Layer,Rotation\nR1,10,10,top,0\n", encoding="utf-8")
            self.assertEqual(check_bom_cpl_parity(xp, cpl_ok)["status"], "PASS")

            cpl_bad = td / "cpl_bad.csv"
            cpl_bad.write_text("Designator,Mid X,Mid Y,Layer,Rotation\nR1,10,10,top,0\nR2,12,10,top,0\n", encoding="utf-8")
            res = check_bom_cpl_parity(xp, cpl_bad)
            self.assertEqual(res["status"], "FAIL")
            self.assertEqual(res["dnp_in_cpl"], ["R2"])

            paste_ok = td / "F_Paste.gtp"
            paste_ok.write_text("%TO.C,R1*%\nX10Y10D03*\n%TD*%\n", encoding="utf-8")
            self.assertEqual(check_paste_x2([paste_ok], {"R1"})["status"], "PASS")

            paste_bad = td / "F_Paste_bad.gtp"
            paste_bad.write_text("%TO.C,R1*%\nX10Y10D03*\n%TO.C,R2*%\nX12Y10D03*\n", encoding="utf-8")
            self.assertEqual(check_paste_x2([paste_bad], {"R1"})["status"], "FAIL")

    def test_dfm_and_thermal(self):
        with tempfile.TemporaryDirectory() as td:
            pcb = Path(td) / "b.kicad_pcb"
            pcb.write_text(
                '(kicad_pcb (layers (0 "F.Cu" signal) (31 "B.Cu" signal)) '
                '(segment (start 0 0) (end 1 0) (width 0.15)) '
                '(via (at 1 1) (size 0.5) (drill 0.3)))',
                encoding="utf-8",
            )
            self.assertEqual(check_pcb_dfm(pcb, "2layer_1oz")["status"], "PASS")

            pcb.write_text(
                '(kicad_pcb (segment (start 0 0) (end 1 0) (width 0.08)) '
                '(via (at 1 1) (size 0.30) (drill 0.25)))',
                encoding="utf-8",
            )
            self.assertEqual(check_pcb_dfm(pcb, "2layer_1oz")["status"], "FAIL")

            multiline = (
                '(kicad_pcb\n\t(segment\n\t\t(start 0 0)\n\t\t(end 1 0)\n\t\t(width %s)\n\t)\n'
                '\t(via\n\t\t(at 1 1)\n\t\t(size 0.5)\n\t\t(drill 0.3)\n\t)\n'
                '\t(pad "1" thru_hole circle\n\t\t(at 0 0)\n\t\t(size 1 1)\n\t\t(drill %s)\n\t)\n)'
            )
            for width, drill, status in (("0.15", "1", "PASS"), ("0.08", "1", "FAIL"), ("0.15", "0.2", "FAIL")):
                pcb.write_text(multiline % (width, drill), encoding="utf-8")
                self.assertEqual(check_pcb_dfm(pcb, "2layer_1oz")["status"], status)
            pcb.write_text("(kicad_pcb)", encoding="utf-8")
            self.assertEqual(check_pcb_dfm(pcb, "2layer_1oz")["status"], "FAIL")

        self.assertGreater(copper_ohm(50.0, 0.5, oz=1.0, temp_c=60.0), 0.04)
        self.assertEqual(check_thermal("LDO", 0.5, 60.0, max_tj_c=105.0)["status"], "PASS")
        self.assertEqual(check_thermal("LDO", 2.0, 60.0, max_tj_c=105.0)["status"], "FAIL")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Lean S+ PCBA verification gate for KiCad projects.")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--report", type=Path, help="ERC/DRC JSON report for anti-silencing check")
    ap.add_argument("--allow", nargs="*", default=[], help="Approved ignored/excluded rule keys for --report")
    ap.add_argument("--xml", type=Path, help="KiCad XML netlist")
    ap.add_argument("--required-fields", nargs="*", default=["MPN", "LCSC"], help="Fields every fitted part needs")
    ap.add_argument("--tht", nargs="*", default=[], help="Hand-soldered refs that are absent from the CPL")
    ap.add_argument("--cpl", type=Path, help="JLCPCB/KiCad POS CSV")
    ap.add_argument("--paste", type=Path, nargs="*", default=[], help="F.Paste / B.Paste Gerber X2 files")
    ap.add_argument("--pcb", type=Path, help=".kicad_pcb for offline DFM screen")
    ap.add_argument("--profile", default="4layer_1oz", help="DFM profile name in dfm_jlcpcb.json")
    ap.add_argument("--dfm-catalog", type=Path, default=DEFAULT_DFM)
    args = ap.parse_args(argv)

    if args.selftest:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(_Selftest)
        ok = unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()
        print("pcba_gate selftest:", "PASS" if ok else "FAIL")
        return 0 if ok else 1

    results = []
    if args.report:
        results.append(check_report_anti_silencing(args.report, tuple(args.allow)))
    if args.xml and args.cpl:
        results.append(check_bom_cpl_parity(args.xml, args.cpl, tuple(args.required_fields), tht_refs=set(args.tht)))
    if args.paste and args.cpl:
        results.append(check_paste_x2(args.paste, parse_cpl_refs(args.cpl)))
    if args.pcb:
        results.append(check_pcb_dfm(args.pcb, args.profile, args.dfm_catalog))
    if not results:
        ap.print_help()
        return 2

    print(json.dumps({"results": results}, indent=2))
    return 0 if all(r["status"] == "PASS" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
