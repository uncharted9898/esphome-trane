import re
import unittest
from pathlib import Path


class DeviceRelations(unittest.TestCase):
    def test_bridge_subdevices(self):
        root = Path(__file__).resolve().parents[1]
        for profile, count in (
            ("esphome-trane.yaml", 4),
            ("waveshare-trane-homeassistant.yaml", 6),
            ("waveshare-trane-known-telemetry.yaml", 5),
        ):
            with self.subTest(profile=profile):
                text = (root / profile).read_text()
                devices = re.findall(r"^    - id: (dev_\w+)\n((?:      .*\n)+)", text, re.M)
                self.assertEqual(len(devices), count)
                for name, fields in devices:
                    expected = "child" if name == "dev_discovery" else "via"
                    self.assertIn("      relation: " + expected, fields.splitlines())
