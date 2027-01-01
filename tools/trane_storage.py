"""Inspect collector progress or export an inclusive range of UTC capture days."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
import time

from trane_log_collector import verify_archive


def status(root):
    live = root / "trane.live"
    age = time.time() - live.stat().st_mtime if live.exists() else None
    free = shutil.disk_usage(root).free
    return {"recent_can": age is not None and 0 <= age < 75, "progress_age_seconds": age,
            "free_bytes": free, "low_space": free < 2**30,
            "daily_archives": len(list(root.glob("trane-????-??-??.tar.gz"))),
            "hourly_chunks": len(list(root.glob("trane-????-??-??-??.jsonl")))}


def export(root, since, destination):
    # Keep daily bundles intact. Snapshot live chunks at a complete line boundary.
    files = {}
    for path in root.glob("trane-*"):
        match = re.fullmatch(r"trane-(\d{4}-\d{2}-\d{2})(?:-\d{2}\.jsonl|\.tar\.gz)", path.name)
        if match and date.fromisoformat(match[1]) >= since:
            if path.is_symlink() or not path.is_file():
                raise ValueError("unexpected capture file")
            files.setdefault(match[1], []).append(path)
    if not files:
        raise ValueError("no captures in range")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        output = Path(temp) / "export.tar.gz"
        with tarfile.open(output, "w:gz", compresslevel=1) as bundle:
            for day, paths in sorted(files.items()):
                daily = root / f"trane-{day}.tar.gz"
                if daily in paths:
                    verify_archive(daily, [x for x in paths if x != daily])
                    bundle.add(daily, arcname=daily.name)
                    continue
                for path in sorted(paths):
                    with path.open("rb") as source:
                        info = bundle.gettarinfo(fileobj=source, arcname=path.name)
                        # A write may be in progress. Never include half a JSON record.
                        end = info.size
                        while end:
                            start = max(0, end - 65536)
                            source.seek(start)
                            pos = source.read(end - start).rfind(b"\n")
                            if pos >= 0:
                                end = start + pos + 1
                                break
                            end = start
                        info.size = end
                        source.seek(0)
                        bundle.addfile(info, source)
        verify_archive(output)
        output.chmod(0o600)
        os.link(output, destination)  # atomic and refuses to overwrite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("/data/trane"))
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    backup = sub.add_parser("export")
    backup.add_argument("since", type=date.fromisoformat)
    backup.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.action == "export":
        export(args.root, args.since, args.destination)
    else:
        report = status(args.root)
        print(json.dumps(report, indent=2))
        return int(not report["recent_can"] or report["low_space"])


if __name__ == "__main__":
    raise SystemExit(main())
