import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from audit_trane_days import audit


def frame(tick):
    return json.dumps(dict(type="can", frame_kind="S", can_id_int=0x200,
                           device_tick_ms=tick, data="0000000004000000", dlc=8)).encode() + b"\n"


class ArchiveTests(unittest.TestCase):
    def archive(self, content):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "trane-2026-12-24.tar.gz"
        with tarfile.open(path, "w:gz") as bundle:
            member = tarfile.TarInfo("trane-2026-12-24-03.jsonl")
            member.size = len(content)
            bundle.addfile(member, io.BytesIO(content))
        return path

    def test_unterminated_tail_only_by_explicit_request(self):
        path = self.archive(frame(123) + b'{"type":"can"')
        with self.assertRaises(json.JSONDecodeError):
            audit([path])
        result = audit([path], allow_partial_tail=True)
        self.assertEqual(result["frames"], 1)
        self.assertEqual(result["partial_tails"][0]["bytes"], 13)
        with self.assertRaises(json.JSONDecodeError):
            audit([self.archive(b'{bad}\n' + frame(42))], allow_partial_tail=True)

    def test_regression_is_not_a_43_day_outage(self):
        path = self.archive(b"".join(map(frame, [4294967125, 26, 554470023, 5642])))
        result = audit([path])
        self.assertEqual(result["gaps_ms"], [554470023 - 26])
        self.assertEqual([x["kind"] for x in result["discontinuities"]], ["gap", "tick_regression"])
