from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AGGREGATOR = (ROOT / "waveshare-trane-known-telemetry-extra.yaml").read_text()
BASE = (ROOT / "waveshare-trane-known-telemetry-extra-base.yaml").read_text()
TARGET = (ROOT / "waveshare-trane-target-discovery.yaml").read_text()
RAW = (ROOT / "waveshare-trane-target-raw.yaml").read_text()


def test_extra_package_preserves_established_surface_and_adds_target_discovery():
    assert "waveshare-trane-known-telemetry-extra-base.yaml" in AGGREGATOR
    assert "waveshare-trane-target-discovery.yaml" in AGGREGATOR
    debug = (ROOT / "waveshare-trane-homeassistant-debug.yaml").read_text()
    assert "waveshare-trane-target-raw.yaml" not in AGGREGATOR
    assert "waveshare-trane-target-raw.yaml" in debug
    assert AGGREGATOR.count("refresh: always") >= 2
    assert debug.count("refresh: always") >= 2

    # Representative historical declarations prove that the original package
    # was preserved instead of being replaced by a reduced discovery-only file.
    for token in (
        'id: trane_system_status_d_numeric',
        'id: trane_heat_setpoint_z2',
        'id: trane_490_float1',
        'id: trane_indoor_settings_a',
    ):
        assert token in BASE


def test_target_discovery_exposes_qualified_blower_electrical_fields():
    # Active captures at 2.5 rule out a literal PF. Verify direct power.
    for name, source in (
        ("Blower Motor Current", "get_last_float_le_or_nan(0x318, 0)"),
        ("Blower Motor Speed", "get_last_u16_le_or_nan(0x318, 4)"),
        ("0x318 Word 3 Candidate", "get_last_u16_le_or_nan(0x318, 6)"),
        ("Blower Power", "get_last_float_le_or_nan(0x320, 0)"),
    ):
        declaration = (TARGET + BASE).split(f'name: "{name}"', 1)[1].split("- platform:", 1)[0]
        assert source in declaration
    assert "return volts * amps * pf;" not in TARGET + BASE
    assert "Blower Power Factor" not in TARGET + BASE


def test_target_discovery_surfaces_canopen_without_guessing_device_roles():
    for token in (
        'name: "CANopen Node 1 State"',
        'name: "CANopen Node 3 State"',
        'name: "Last CANopen NMT 0x000 Raw"',
        'name: "Last CANopen EMCY Node 1 0x081 Raw"',
        'name: "Last CANopen LSS Server 0x7E4 Raw"',
        'name: "Last CANopen LSS Manager 0x7E5 Raw"',
        'name: "0x53E Active Link Nodes Candidate"',
        'name: "Debug IDBLE State"',
    ):
        assert token in TARGET


def test_unresolved_target_families_stay_raw_and_disabled():
    for token in (
        'name: "Last 0x202 Cold Boot Raw"',
        'name: "Last 0x20E Cold Boot Raw"',
        'name: "Last 0x2D0 Raw"',
        'name: "Last 0x420 Raw"',
        'name: "Last 0x430 Raw"',
        'name: "Last 0x450 Raw"',
        'name: "Last 0x4C0 Raw"',
        'name: "Last 0x4C5 Raw"',
        'name: "Last 0x540 Cold Boot Raw"',
        'name: "Last CANopen SDO Response 0x5A1 Raw"',
        'name: "Last CANopen SDO Request 0x621 Raw"',
    ):
        assert token in RAW
    assert RAW.count("disabled_by_default: true") >= 30


def test_all_target_packages_are_observation_only():
    # Hardware and TX ownership remain in the main HA wrapper / trane_bus
    # component; discovery packages can only read the observation cache.
    for package in (TARGET, RAW):
        for forbidden in ("canbus:", "trane_bus:", "send_data(", "tx_enabled:"):
            assert forbidden not in package
