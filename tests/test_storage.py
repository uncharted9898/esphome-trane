import sys
import tarfile
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from trane_storage import export, status
from trane_log_collector import HourlyArchiveWriter, verify_archive


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.chunk = self.root / "trane-2025-01-01-03.jsonl"
        self.chunk.write_bytes(b"{}\n")
        self.daily = self.root / "trane-2025-01-01.tar.gz"
        with tarfile.open(self.daily, "w:gz") as bundle:
            bundle.add(self.chunk, arcname=self.chunk.name)

    def test_conflict_and_truncated_trailer_preserve_source(self):
        self.chunk.write_bytes(b"[]\n")
        with self.assertRaises(ValueError):
            verify_archive(self.daily, [self.chunk])
        HourlyArchiveWriter(self.root / "trane.jsonl", "example").close()
        self.assertTrue(self.chunk.exists())
        self.chunk.write_bytes(b"{}\n")
        self.daily.write_bytes(self.daily.read_bytes()[:-4])
        HourlyArchiveWriter(self.root / "trane.jsonl", "example").close()
        self.assertTrue(self.chunk.exists())

    def test_export_inclusive_and_atomic(self):
        path = self.root / "trane-2025-01-02-04.jsonl"
        path.write_bytes(b"{}\n{")
        out = self.root / "out.tar.gz"
        export(self.root, date(2025, 1, 1), out)
        with tarfile.open(out) as bundle:
            self.assertEqual(bundle.getnames(), [self.daily.name, path.name])
            self.assertEqual(bundle.extractfile(path.name).read(), b"{}\n")
        with self.assertRaises(FileExistsError):
            export(self.root, date(2025, 1, 2), out)
        self.assertFalse(status(self.root)["recent_can"])
        (self.root / "trane.live").touch()
        self.assertTrue(status(self.root)["recent_can"])
