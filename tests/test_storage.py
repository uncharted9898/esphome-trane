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


class WatchdogTests(unittest.IsolatedAsyncioTestCase):
    async def test_stuck_tick_stops_subscription(self):
        from types import ModuleType, SimpleNamespace
        from unittest.mock import AsyncMock, patch
        import trane_log_collector as collector

        api = ModuleType("aioesphomeapi")
        api.APIClient = lambda *a, **kw: object()
        api.LogLevel = SimpleNamespace(LOG_LEVEL_VERY_VERBOSE=7)
        runner = ModuleType("aioesphomeapi.log_runner")
        stop = AsyncMock()
        clock = SimpleNamespace(now=0)
        clock.monotonic = lambda: clock.now

        async def subscribe(client, callback, **kwargs):
            row = SimpleNamespace(level=3, message=b"TRANE_CAN_LIVE,S,12,318,1,00")
            callback(row)
            clock.now = 119
            callback(row)
            return stop

        async def timeout(awaitable, timeout):
            if timeout == 10:
                return await awaitable
            awaitable.close()
            clock.now = 121
            raise collector.asyncio.TimeoutError

        runner.async_run = subscribe
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {
            "aioesphomeapi": api, "aioesphomeapi.log_runner": runner
        }), patch.object(collector, "time", clock), patch.object(collector, "install_stop_handlers", return_value=[]), \
                patch.object(collector.asyncio, "wait_for", timeout):
            args = collector.build_parser().parse_args(["example", "-o", str(Path(tmp)/"trane.jsonl")])
            self.assertEqual(await collector.collect(args), 1)
            stop.assert_awaited_once()

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux collector lock")
    async def test_startup_failure_releases_lock_for_retry(self):
        from unittest.mock import patch
        import trane_log_collector as collector

        with tempfile.TemporaryDirectory() as tmp:
            args = collector.build_parser().parse_args(["example", "-o", str(Path(tmp)/"trane.jsonl")])

            async def failed_subscription(args, writer, base):
                writer.write({"type": "collector", "event": "start"})
                with self.assertRaises(BlockingIOError):
                    await collector.collect(args)
                raise RuntimeError("startup failed")

            with patch.object(collector, "run_subscription", failed_subscription):
                for _ in range(2):
                    with self.assertRaisesRegex(RuntimeError, "startup failed"):
                        await collector.collect(args)
