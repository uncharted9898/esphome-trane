"""Aggregate daily collector archives without printing application payloads.

python tools/audit_trane_days.py trane-YYYY-MM-DD.tar.gz ... > audit.json
"""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
import json
import struct
from pathlib import Path
import tarfile

from indoor_stage_audit import compare
from trane_capture_analyzer import Frame, reassemble_json, SEGMENTED_JSON_IDS, SDO_RESPONSE_TO_REQUEST

CHANNELS = set(SEGMENTED_JSON_IDS) | set(SDO_RESPONSE_TO_REQUEST) | {0, *range(0x701, 0x706)}


def audit(paths, output=None):
    counts, changes, masks, previous = Counter(), Counter(), defaultdict(int), {}
    dlcs = defaultdict(set)
    frames, collected = [], []
    gaps = []
    last = None
    seen = set()
    codes = {0x200: [], 0x201: []}
    ordinal = 0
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
                        ordinal += 1
                        key = row["can_id_int"]
                        tick = row["device_tick_ms"]
                        data = bytes.fromhex(row["data"])
                        if len(data) != row["dlc"] or len(data) > 8:
                            raise ValueError("invalid DLC in " + item.name)
                        if output is not None:
                            output.write(struct.pack("<IHB8s", tick, key, len(data), data))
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
                        if key in codes:
                            offset = 4 if key == 0x200 else 0
                            if len(data) > offset:
                                codes[key].append((ordinal, tick, data[offset]))
                        if key in CHANNELS and (key < 0x700 or data == bytes(1)):
                            frames.append(Frame(ordinal, "S", tick, key, len(data), data))
    replay = reassemble_json(frames)
    return dict(indoor=compare(replay, codes), hours=len(seen), frames=sum(counts.values()), gaps_ms=gaps,
                collector=len(collected), replay=len(replay),
                ordered_match=collected == [(m["can_id"], m["json"]) for m in replay],
                ids={f"0x{k:03X}": dict(count=counts[k], dlc=sorted(dlcs[k]), changes=changes[k],
                                        mask=masks[k].to_bytes(8, "little").hex()) for k in sorted(counts)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("days", nargs="+", type=Path)
    parser.add_argument("--frames", type=Path, help="private binary replay stream, new file only")
    args = parser.parse_args()
    with args.frames.open("xb") if args.frames else nullcontext() as output:
        print(json.dumps(audit(args.days, output), indent=2))
