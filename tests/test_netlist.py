"""Regression checks for the exported artifact checker, without KiCad installed."""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "kicad" / "_tools"))
from check_netlist import check

ARTIFACT = ROOT / "kicad/reports/2026-10-19/netlist.xml"
ERC_ARTIFACT = ROOT / "kicad/reports/2026-10-19/erc.json"
SCHEMATIC = ROOT / "kicad/cosmos-avionics/cosmos-avionics.kicad_sch"
CONNECTION_GRID = 1.27  # mm, KiCad 50 mil connection grid


def off_grid_points(text):
    """Return (kind, x, y) for wire ends and placed-object origins that are off the grid.

    Reads the top-level blocks of a .kicad_sch file: every (xy ...) of a wire, and the
    first (at ...) of a symbol, label or no_connect. Pin offsets inside lib_symbols are
    not read here.
    """
    bad = []
    kind = None
    origin_seen = False
    for line in text.splitlines():
        top = re.match(r"^\t\((\w+)", line)
        if top:
            kind = top.group(1)
            origin_seen = False
            continue
        points = []
        if kind == "wire":
            points = re.findall(r"\(xy (-?[\d.]+) (-?[\d.]+)\)", line)
        elif kind in ("symbol", "label", "global_label", "no_connect", "junction"):
            match = re.match(r"^\t\t\(at (-?[\d.]+) (-?[\d.]+)", line)
            if match and not origin_seen:
                origin_seen = True
                points = [match.groups()]
        for x, y in points:
            for value in (float(x), float(y)):
                if abs(value / CONNECTION_GRID - round(value / CONNECTION_GRID)) > 1e-6:
                    bad.append((kind, float(x), float(y)))
                    break
    return bad


class ExportedPins(unittest.TestCase):
    def run_artifact(self, tree):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            p = Path(tmp) / "net.xml"
            tree.write(p)
            return check(p)

    def test_verified_export_passes(self):
        self.assertTrue(self.run_artifact(ET.parse(ARTIFACT)))

    def test_verified_export_has_portable_source_path(self):
        self.assertEqual(ET.parse(ARTIFACT).findtext("./design/source"),
                         "cosmos-avionics.kicad_sch")

    def test_power_label_merge_fails(self):
        tree = ET.parse(ARTIFACT)
        for net in tree.findall("./nets/net"):
            if net.get("name") == "/+BATT":
                net.set("name", "/+5V")
        self.assertFalse(self.run_artifact(tree))

    def test_swapped_battery_polarity_fails(self):
        tree = ET.parse(ARTIFACT)
        for node in tree.findall("./nets/net/node"):
            if node.get("ref") == "BT1":
                node.set("pin", "2" if node.get("pin") == "1" else "1")
        self.assertFalse(self.run_artifact(tree))

    def test_unexpected_exported_pin_fails(self):
        tree = ET.parse(ARTIFACT)
        net = tree.find("./nets/net")
        ET.SubElement(net, "node", ref="UNEXPECTED", pin="99", pintype="passive")
        self.assertFalse(self.run_artifact(tree))

    def test_missing_imu_pin_fails(self):
        tree = ET.parse(ARTIFACT)
        for net in tree.findall("./nets/net"):
            for node in list(net):
                if node.get("ref") == "J6" and node.get("pin") == "10":
                    net.remove(node)
        self.assertFalse(self.run_artifact(tree))


class ElectricalRules(unittest.TestCase):
    def test_verified_export_has_no_errors_or_off_grid_endpoints(self):
        report = json.loads(ERC_ARTIFACT.read_text(encoding="utf-8"))
        violations = [item for sheet in report["sheets"]
                      for item in sheet["violations"]]
        self.assertFalse([item for item in violations if item["severity"] == "error"])
        self.assertFalse([item for item in violations
                          if item["type"] == "endpoint_off_grid"])

    def test_verified_export_reports_warnings_and_grid_check(self):
        # A report made with errors only, or with endpoint_off_grid ignored, has no
        # off-grid violations even when the schematic is off grid.
        report = json.loads(ERC_ARTIFACT.read_text(encoding="utf-8"))
        self.assertIn("error", report["included_severities"])
        self.assertIn("warning", report["included_severities"])
        self.assertNotIn("endpoint_off_grid",
                         [item["key"] for item in report["ignored_checks"]])

    def test_committed_schematic_is_on_connection_grid(self):
        # The ERC report can be stale. Read the schematic file itself.
        text = SCHEMATIC.read_text(encoding="utf-8")
        self.assertEqual(text.count("\n\t(wire"), 83)
        self.assertEqual(off_grid_points(text), [])

    def test_off_grid_wire_is_found(self):
        text = SCHEMATIC.read_text(encoding="utf-8")
        moved = text.replace("(xy 209.55 180.34)", "(xy 209.5 180.34)", 1)
        self.assertNotEqual(moved, text)
        self.assertEqual(off_grid_points(moved), [("wire", 209.5, 180.34)])


if __name__ == "__main__":
    unittest.main()
