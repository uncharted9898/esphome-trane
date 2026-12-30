"""Aggregate daily collector archives without printing application payloads.

python tools/audit_trane_days.py trane-YYYY-MM-DD.tar.gz ... > audit.json
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import tarfile

from trane_capture_analyzer import Frame, reassemble_json, SEGMENTED_JSON_IDS, SDO_RESPONSE_TO_REQUEST

CHANNELS = set(SEGMENTED_JSON_IDS) | set(SDO_RESPONSE_TO_REQUEST) | {0, *range(0x701, 0x706)}


def audit(paths):
    counts, changes, masks, previous = Counter(), Counter(), defaultdict(int), {}
    dlcs = defaultdict(set)
    frames, collected = [], []
    gaps = []
    last = None
    seen = set()
    for path in sorted(paths, key=lambda p: p.name):
        with tarfile.open(path, "r:gz") as archive:
            for item in sorted(archive.getmembers(), key=lambda m: m.name):
                if not item.isfile() or not item.name.endswith(".jsonl"):
                    continue
                if item.name in seen:
                    raise ValueError("overlapping archives: " + item.name)
                seen.add(item.name)
                with archive.extractfile(item) as stream:
                    for line in stream:
                        row = json.loads(line)
                        if row["type"] == "trane_json":
                            collected.append((row.get("can_id"), row.get("json")))
                            continue
                        if row["type"] != "can" or row["frame_kind"] != "S":
                            continue
                        key = row["can_id_int"]
                        tick = row["device_tick_ms"]
                        data = bytes.fromhex(row["data"])
                        if len(data) != row["dlc"] or len(data) > 8:
                            raise ValueError("invalid DLC in " + item.name)
                        if last is not None and (tick-last) % (1 << 32) > 10000:
                            gaps.append((tick-last) % (1 << 32))
                        last = tick
                        counts[key] += 1
                        dlcs[key].add(len(data))
                        word = int.from_bytes(data, "little")
                        if key in previous and word != previous[key]:
                            changes[key] += 1
                            masks[key] |= word ^ previous[key]
                        previous[key] = word
                        if key in CHANNELS and (key < 0x700 or data == bytes(1)):
                            frames.append(Frame(len(frames), "S", tick, key, len(data), data))
    replay = reassemble_json(frames)
    return dict(hours=len(seen), frames=sum(counts.values()), gaps_ms=gaps,
                collector=len(collected), replay=len(replay),
                ordered_match=collected == [(m["can_id"], m["json"]) for m in replay],
                ids={f"0x{k:03X}": dict(count=counts[k], dlc=sorted(dlcs[k]), changes=changes[k],
                                        mask=masks[k].to_bytes(8, "little").hex()) for k in sorted(counts)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("days", nargs="+", type=Path)
    print(json.dumps(audit(parser.parse_args().days), indent=2))
