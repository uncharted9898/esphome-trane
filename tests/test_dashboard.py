import csv
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from trane_inventory import entities, entity_id, render


class DashboardTests(unittest.TestCase):
    def test_inventory_and_visible_cards(self):
        self.assertEqual((ROOT / "docs/entities.csv").read_text(), render())
        rows = list(entities())
        self.assertEqual(sum(r["profile"] == "normal" for r in rows), 333)
        self.assertEqual(len({entity_id(row) for row in rows}), len(rows))
        allowed = {entity_id(row) for row in rows if row["profile"] == "normal"
                   and row.get("disabled_by_default") != "true"}
        dashboard = (ROOT / "docs/dashboard.yaml").read_text()
        used = set(re.findall(r"- entity: (\S+)", dashboard))
        self.assertGreater(len(used), 50)
        self.assertFalse(used - allowed)

    def test_structured_reports_are_grouped(self):
        dashboard = (ROOT / "docs/dashboard.yaml").read_text()
        current, reports = dashboard.split("title: Last structured reports")
        reports = reports.split("title: Equipment health")[0]
        for field in ("system_mode", "system_demand_stage", "heat_setpoint", "cool_setpoint", "profile_coverage"):
            self.assertIn("_" + field + "\n", reports)
            self.assertNotIn("_" + field + "\n", current)

    def test_inventory_reconciles_daily_census(self):
        with (ROOT / "docs/can-coverage.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len({r["ID"] for r in rows}), 105)
        self.assertEqual(sum(int(r["Dec15–23 frames"]) for r in rows), 23561202)
        self.assertEqual(sum(int(r["Dec15–23 frames"]) > 0 for r in rows), 82)
