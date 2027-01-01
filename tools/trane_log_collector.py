#!/usr/bin/env python3
"""Continuously archive Trane Link ESPHome API logs as hourly JSONL + daily tar.gz."""

from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
import gzip
import hashlib
import json
import shutil
import time
import os
from pathlib import Path
import re
import signal
import sys
import tarfile
from typing import Any, Callable, Sequence

ANSI_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
CAN_RE = re.compile(
    r"TRANE_CAN_LIVE,(?P<kind>[SE]),(?P<tick>\d+),(?P<canid>[0-9A-Fa-f]+),"
    r"(?P<dlc>\d+),(?P<data>[0-9A-Fa-f]*)"
)
JSON_MARKER = "TRANE_JSON,"
COLLECTOR_VERSION = 3


def local_now() -> datetime:
    """Return the host-local, offset-aware wall clock."""
    return datetime.now().astimezone()


def now_iso() -> str:
    """Return a local offset-aware timestamp with millisecond precision."""
    return local_now().isoformat(timespec="milliseconds")


def parse_trane_line(line: str) -> dict[str, Any] | None:
    """Parse one ESPHome log line while preserving the original line."""
    can_match = CAN_RE.search(line)
    if can_match:
        can_id = int(can_match.group("canid"), 16)
        dlc = int(can_match.group("dlc"))
        data = can_match.group("data").upper()
        record: dict[str, Any] = {
            "type": "can",
            "frame_kind": can_match.group("kind"),
            "device_tick_ms": int(can_match.group("tick")),
            "can_id": f"0x{can_id:03X}" if can_id <= 0x7FF else f"0x{can_id:08X}",
            "can_id_int": can_id,
            "dlc": dlc,
            "data": data,
            "raw": line,
        }
        if len(data) != dlc * 2:
            record["parse_warning"] = (
                f"reported DLC {dlc} but captured {len(data) // 2} data bytes"
            )
        return record

    marker = line.find(JSON_MARKER)
    if marker >= 0:
        tail = line[marker + len(JSON_MARKER) :]
        can_id_text, sep, payload = tail.partition(",")
        if not sep:
            return {
                "type": "trane_json",
                "raw": line,
                "parse_error": "missing JSON payload",
            }

        record = {
            "type": "trane_json",
            "raw": line,
            "json_raw": payload,
        }
        try:
            can_id = int(can_id_text, 16)
        except ValueError:
            record["can_id_raw"] = can_id_text
            record["parse_error"] = "invalid CAN ID"
        else:
            record["can_id"] = (
                f"0x{can_id:03X}" if can_id <= 0x7FF else f"0x{can_id:08X}"
            )
            record["can_id_int"] = can_id

        try:
            record["json"] = json.loads(payload)
        except json.JSONDecodeError as exc:
            prior = record.get("parse_error")
            detail = f"JSON decode error at column {exc.colno}: {exc.msg}"
            record["parse_error"] = f"{prior}; {detail}" if prior else detail
        return record

    if "TRANE_" in line:
        return {"type": "trane_log", "raw": line}
    return None


def digest(stream):
    result = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        result.update(block)
    return result.digest()


def verify_archive(path, chunks=()):
    """Read through the gzip trailer and compare any surviving sources."""
    expected = {chunk.name: chunk for chunk in chunks}
    seen = set()
    with gzip.open(path, "rb") as raw:
        with tarfile.open(fileobj=raw, mode="r|") as bundle:
            for member in bundle:
                if not member.isfile() or member.name in seen or Path(member.name).name != member.name:
                    raise ValueError("unexpected archive member")
                seen.add(member.name)
                with bundle.extractfile(member) as stream:
                    actual = digest(stream)
                if member.name in expected:
                    with expected[member.name].open("rb") as source:
                        if digest(source) != actual:
                            raise ValueError("archive differs from source")
        while raw.read(1024 * 1024):
            pass
    if not seen or expected.keys() - seen:
        raise ValueError("missing archive member")


class HourlyArchiveWriter:
    """Append JSONL into hourly chunks and archive completed days safely."""

    def __init__(
        self,
        base_path: Path,
        source: str,
        *,
        now_fn: Callable[[], datetime] = local_now,
    ) -> None:
        self.base_path = base_path
        self.source = source
        self._now = now_fn
        self.directory = base_path.parent
        self.prefix = (
            base_path.name[: -len(".jsonl")]
            if base_path.name.endswith(".jsonl")
            else base_path.name
        )
        if not self.prefix:
            raise ValueError("output base must include a filename")
        self.directory.mkdir(parents=True, exist_ok=True)

        self._file: Any | None = None
        self._hour_key: str | None = None
        self.current_path: Path | None = None

        self.archive_worker = None
        self.archive_safely(self._now().date())

    def archive_safely(self, day):
        try:
            self.archive_completed_days(day)
        except (OSError, EOFError, ValueError, tarfile.TarError) as exc:
            print(f"Archive failed, retaining sources: {exc}", file=sys.stderr)

    def _hour_path(self, when: datetime) -> Path:
        return self.directory / f"{self.prefix}-{when.strftime('%Y-%m-%d-%H')}.jsonl"

    def _archive_path(self, day_text: str) -> Path:
        return self.directory / f"{self.prefix}-{day_text}.tar.gz"

    def _chunk_pattern(self) -> re.Pattern[str]:
        return re.compile(
            rf"^{re.escape(self.prefix)}-(?P<day>\d{{4}}-\d{{2}}-\d{{2}})-"
            rf"(?P<hour>\d{{2}})\.jsonl$"
        )

    def _close_current(self) -> None:
        if self._file is not None:
            self._file.flush()
            self._file.close()
            self._file = None

    def _ensure_hour(self, when: datetime) -> None:
        hour_key = when.strftime("%Y-%m-%d-%H")
        if self._hour_key == hour_key and self._file is not None:
            return

        self._close_current()
        if self._hour_key is None or self._hour_key[:10] != hour_key[:10]:
            if self.archive_worker is None:
                self.archive_completed_days(when.date())
            else:
                self.archive_worker.submit(self.archive_safely, when.date())

        self.current_path = self._hour_path(when)
        self._file = self.current_path.open("a", encoding="utf-8", buffering=1)
        self._hour_key = hour_key

    def write(self, record: dict[str, Any]) -> None:
        when = self._now()
        self._ensure_hour(when)
        envelope = {
            "host_ts": when.isoformat(timespec="milliseconds"),
            "source": self.source,
            **record,
        }
        assert self._file is not None
        self._file.write(json.dumps(envelope, separators=(",", ":"), ensure_ascii=False) + "\n")

    def archive_completed_days(self, current_day: date) -> list[Path]:
        """Archive hourly chunks older than current_day.

        Source chunks are removed only after the temporary archive is reopened
        successfully and atomically renamed into its final path.
        """
        pattern = self._chunk_pattern()
        grouped: dict[str, list[Path]] = {}

        for path in sorted(self.directory.glob(f"{self.prefix}-*.jsonl")):
            match = pattern.match(path.name)
            if match is None:
                continue
            day_text = match.group("day")
            try:
                chunk_day = date.fromisoformat(day_text)
            except ValueError:
                continue
            if chunk_day >= current_day:
                continue
            grouped.setdefault(day_text, []).append(path)

        archived: list[Path] = []
        for day_text, chunks in sorted(grouped.items()):
            archive = self._archive_path(day_text)

            if archive.exists():
                try:
                    verify_archive(archive, chunks)
                except (OSError, EOFError, ValueError, tarfile.TarError) as exc:
                    print(f"Keeping conflicting chunks for {day_text}: {exc}", file=sys.stderr)
                    continue
                for chunk in chunks:
                    chunk.unlink()
                archived.append(archive)
                continue

            temp = archive.with_name(f".{archive.name}.tmp-{os.getpid()}")
            try:
                with tarfile.open(temp, "w:gz") as bundle:
                    for chunk in chunks:
                        bundle.add(chunk, arcname=chunk.name, recursive=False)
                verify_archive(temp, chunks)
                with temp.open("rb") as stream:
                    os.fsync(stream.fileno())
                os.replace(temp, archive)
                if os.name == "posix":
                    fd = os.open(self.directory, os.O_RDONLY)
                    try:
                        os.fsync(fd)
                    finally:
                        os.close(fd)
                for chunk in chunks:
                    chunk.unlink()
                archived.append(archive)
            finally:
                if temp.exists():
                    temp.unlink()

        return archived

    def close(self) -> None:
        self._close_current()


def default_output_base() -> Path:
    return Path("trane-capture.jsonl")


def install_stop_handlers(stop_event: asyncio.Event) -> list[str]:
    """Map terminal stop signals to a clean collector shutdown."""
    loop = asyncio.get_running_loop()
    installed: list[str] = []

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except (NotImplementedError, RuntimeError):
            continue
        installed.append(sig.name)

    sigtstp = getattr(signal, "SIGTSTP", None)
    if sigtstp is not None:
        try:
            loop.add_signal_handler(sigtstp, stop_event.set)
        except (NotImplementedError, RuntimeError):
            pass
        else:
            installed.append(sigtstp.name)

    return installed


async def collect(args: argparse.Namespace) -> int:
    output_base = args.output or default_output_base()
    output_base.parent.mkdir(parents=True, exist_ok=True)
    with ExitStack() as resources:
        if sys.platform.startswith("linux"):
            import fcntl
            lock = resources.enter_context(output_base.with_suffix(".lock").open("a"))
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        writer = HourlyArchiveWriter(output_base, args.address)
        resources.callback(writer.close)
        writer.archive_worker = resources.enter_context(ThreadPoolExecutor(max_workers=1))
        return await run_subscription(args, writer, output_base)


async def run_subscription(args, writer, output_base):
    try:
        from aioesphomeapi import APIClient, LogLevel
        from aioesphomeapi.log_runner import async_run
    except ImportError:
        print(
            "aioesphomeapi is required: python -m pip install aioesphomeapi",
            file=sys.stderr,
        )
        return 2

    health = output_base.with_suffix(".live")
    health.unlink(missing_ok=True)
    last_progress = time.monotonic()
    last_tick = None
    last_touch = last_progress - 10
    stop_event = asyncio.Event()
    installed_signals = install_stop_handlers(stop_event)

    writer.write(
        {
            "type": "collector",
            "event": "start",
            "collector_version": COLLECTOR_VERSION,
            "port": args.port,
            "all_logs": args.all,
        }
    )

    api = APIClient(
        args.address,
        args.port,
        noise_psk=args.noise_psk,
        keepalive=10,
    )

    def on_log(message: Any) -> None:
        nonlocal last_progress, last_tick, last_touch
        text = message.message.decode("utf-8", "backslashreplace")
        for raw_line in text.splitlines() or [text]:
            line = ANSI_RE.sub("", raw_line).strip()
            record = parse_trane_line(line)
            if record is None:
                if not args.all:
                    continue
                record = {"type": "esphome_log", "raw": line}
            record["api_log_level"] = int(message.level)
            writer.write(record)
            if record["type"] == "can" and "parse_warning" not in record and record["device_tick_ms"] != last_tick:
                last_tick = record["device_tick_ms"]
                last_progress = time.monotonic()
                if last_progress - last_touch >= 5:
                    health.touch()
                    last_touch = last_progress

    def on_connect() -> None:
        writer.write({"type": "collector", "event": "connected"})

    stop_logs = await async_run(
        api,
        on_log,
        log_level=LogLevel.LOG_LEVEL_VERY_VERBOSE,
        dump_config=False,
        subscribe_states=False,
        on_connect=on_connect,
    )

    signal_hint = "Ctrl-C"
    if "SIGTSTP" in installed_signals:
        signal_hint += " or Ctrl-Z"
    print(f"Recording {args.address}:{args.port}")
    print(
        f"Hourly chunks: {writer.directory / (writer.prefix + '-YYYY-MM-DD-HH.jsonl')}"
    )
    print(
        f"Daily archives: {writer.directory / (writer.prefix + '-YYYY-MM-DD.tar.gz')}"
    )
    print(f"{signal_hint} to stop cleanly.")

    try:
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=30)
            except asyncio.TimeoutError:
                if time.monotonic() - last_progress >= 120:
                    print("CAN ticks stalled for 120 seconds, exiting for restart", file=sys.stderr)
                    return 1
                if shutil.disk_usage(writer.directory).free < 2**30:
                    print("Less than 1 GiB capture space remains", file=sys.stderr)
    finally:
        await asyncio.wait_for(stop_logs(), timeout=10)
        writer.write({"type": "collector", "event": "stop"})
        print("Capture stopped cleanly.")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", help="ESPHome IP, hostname, or .local name")
    parser.add_argument("--port", type=int, default=6053)
    parser.add_argument(
        "--noise-psk",
        default=os.environ.get("ESPHOME_NOISE_PSK"),
        help="ESPHome API encryption key; defaults to ESPHOME_NOISE_PSK",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help=(
            "output base (default: trane-capture.jsonl); e.g. "
            "/data/trane/trane.jsonl creates hourly trane-YYYY-MM-DD-HH.jsonl "
            "chunks and daily trane-YYYY-MM-DD.tar.gz archives"
        ),
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="also retain non-TRANE ESPHome log lines",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(collect(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
