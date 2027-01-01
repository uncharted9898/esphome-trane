"""Generate the maintained HA inventory from the profile's flat entity declarations."""
from pathlib import Path
import csv
import re
import io

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ("homeassistant", "known-telemetry-v2", "known-telemetry-extra-base", "target-discovery", "target-raw")
FIELDS = ("name", "device_id", "id", "unit_of_measurement", "device_class", "state_class", "accuracy_decimals",
          "entity_category", "disabled_by_default", "update_interval")


def entities():
    for profile in PROFILES:
        file = ROOT / f"waveshare-trane-{profile}.yaml"
        section = None
        row = {}
        for line in file.read_text().splitlines() + ["end:"]:
            if re.match(r"^[a-z_]+:", line) or line.startswith("  - platform:") or re.fullmatch(r"    (free|block|reset_reason):", line):
                if "name" in row:
                    yield dict(profile="debug only" if profile == "target-raw" else "normal", source=file.name,
                               domain="sensor" if section == "text_sensor" else section, **row)
                row = {}
                if not line.startswith(" "):
                    section = line.split(":")[0]
            if section in ("binary_sensor", "sensor", "text_sensor", "button"):
                match = re.fullmatch(r"    (?:  )?(\w+): (.+)", line)
                if match and match[1] in FIELDS:
                    row[match[1]] = match[2].split(" #")[0].strip().strip("'\"")


def render():
    result = io.StringIO()
    writer = csv.DictWriter(result, ["profile", "source", "domain", *FIELDS], lineterminator="\n")
    writer.writeheader()
    writer.writerows(entities())
    return result.getvalue()


if __name__ == "__main__":
    (ROOT / "docs/entities.csv").write_text(render())


PREFIX = {"": "trane_link_bridge", "dev_thermostat": "trane_ux360_thermostat", "dev_sc360": "trane_sc360_controller",
          "dev_air_handler": "trane_5tamx_air_handler", "dev_heat_pump": "trane_5twv0x_heat_pump",
          "dev_discovery": "trane_link_diagnostics", "dev_mitigation": "trane_mitigation_control_board"}


def entity_id(row):
    slug = re.sub("[^a-z0-9]+", "_", row["name"].lower()).strip("_")
    return f'{row["domain"]}.{PREFIX[row.get("device_id", "")]}_{slug}'
