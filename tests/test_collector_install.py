import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import install_trane_collector as installer


class CollectorInstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        paths = patch.multiple(installer, APP=root / "app", DATA=root / "data")
        paths.start()
        self.addCleanup(paths.stop)
        self.address = "192.0.2.10"

    @patch.object(installer, "run")
    @patch.object(installer, "output", return_value="")
    def test_fresh(self, output, run):
        installer.install(self.address)
        self.assertTrue((installer.APP / installer.SCRIPT).is_file())
        self.assertEqual(run.call_args_list[0].args[:2], ("docker", "build"))
        self.assertIn("unless-stopped", run.call_args.args)
        self.assertEqual(list(run.call_args.args[-5:]), installer.command(self.address))

    @patch.object(installer, "run")
    @patch.object(installer, "output")
    def test_repeat_resume_and_conflict(self, output, run):
        item = {"Name": "/trane-collector", "State": {"Running": True},
                "Config": {"Cmd": installer.command(self.address)},
                "HostConfig": {"NetworkMode": "host", "RestartPolicy": {"Name": "unless-stopped"}},
                "Mounts": [{"Destination": "/app", "Source": str(installer.APP), "RW": False},
                           {"Destination": "/data/trane", "Source": str(installer.DATA), "RW": True}]}
        output.side_effect = lambda *args: "id" if args[1] == "ps" else json.dumps([item])
        installer.install(self.address)
        run.assert_not_called()
        with self.assertRaises(RuntimeError):
            installer.install("192.0.2.11")
        item["State"]["Running"] = False
        installer.install(self.address)
        run.assert_called_once_with("docker", "start", installer.NAME)

    @patch.object(installer, "output", return_value="true")
    def test_only_new_frames_pass(self, output):
        installer.DATA.mkdir()
        path = installer.DATA / "trane-2026-12-29-05.jsonl"
        rows = "".join(json.dumps(dict(source=self.address, type="can", device_tick_ms=t)) + "\n"
                       for t in range(3))
        path.write_text(rows)
        with self.assertRaises(RuntimeError):
            installer.verify(self.address, timeout=0.005, interval=0.001)
        new = installer.DATA / "trane-2026-12-29-06.jsonl"
        with patch.object(installer.time, "sleep", side_effect=lambda _: new.write_text(rows)):
            installer.verify(self.address, timeout=1)

    @patch.object(installer, "inspect_existing")
    def test_local_edits_preserved(self, inspect):
        inspect.return_value = {"Config": {}}
        installer.APP.mkdir()
        target = installer.APP / installer.SCRIPT
        target.write_bytes(b"custom")
        with self.assertRaisesRegex(RuntimeError, "Unrecognized"):
            installer.upgrade(self.address)
        self.assertEqual(target.read_bytes(), b"custom")

    @patch.object(installer, "verify")
    @patch.object(installer, "install")
    @patch.object(installer, "run")
    @patch.object(installer, "inspect_existing")
    def test_operator_pin_and_build_drift(self, inspect, run, install, verify):
        inspect.return_value = {"Id": "old", "Config": {"Env": []}, "State": {"Running": True}}
        installer.APP.mkdir()
        target = installer.APP / installer.SCRIPT
        target.write_bytes(b"custom")
        pin = installer.hashlib.sha256(b"custom").hexdigest()
        with self.assertRaisesRegex(RuntimeError, "checksum mismatch"):
            installer.upgrade(self.address, "0" * 64)
        run.assert_not_called()
        run.side_effect = lambda *a, **kw: target.write_bytes(b"changed")
        with self.assertRaisesRegex(RuntimeError, "changed during build"):
            installer.upgrade(self.address, pin)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[:2], ("docker", "build"))
        run.side_effect = None
        target.write_bytes(b"custom")
        installer.upgrade(self.address, pin)
        self.assertEqual(installer.hashlib.sha256(target.read_bytes()).hexdigest(), installer.SHA)
        self.assertEqual(next(installer.APP.glob(installer.SCRIPT + ".*")).read_bytes(), b"custom")
        verify.assert_called_once_with(self.address)

    @patch.object(installer, "verify", side_effect=RuntimeError("no traffic"))
    @patch.object(installer, "install")
    @patch.object(installer, "output", return_value="trane-collector")
    @patch.object(installer, "run")
    @patch.object(installer, "inspect_existing")
    def test_upgrade_no_traffic_restores_script_and_service(self, inspect, run, output, install, verify):
        inspect.return_value = {"Id": "old", "Config": {"Env": []}, "State": {"Running": True}}
        installer.APP.mkdir()
        target = installer.APP / installer.SCRIPT
        target.write_bytes(b"previous")
        real = installer.hashlib.sha256
        def digest(data):
            if data == b"previous":
                class Previous:
                    def hexdigest(self):
                        return "da49eeadfc2dede9facaf50096fd7e67af9d19a6c15cdf6647ecb5aef2189fbb"
                return Previous()
            return real(data)
        with patch.object(installer.hashlib, "sha256", digest):
            with self.assertRaisesRegex(RuntimeError, "no traffic"):
                installer.upgrade(self.address)
        self.assertEqual(target.read_bytes(), b"previous")
        self.assertEqual(run.call_args.args, ("docker", "start", installer.NAME))
