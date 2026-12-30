"""Compare the two indoor CAN codes with independently reassembled demand."""
from collections import Counter
from bisect import bisect_right


EXPECTED = {"--": 0, "HP Stage 1": 0, "HP Stage 2": 0, "AC Stage 1": 0, "AC Stage 2": 0,
            "HP1+ID1": 1, "HP2+ID1": 1, "ID Stage 1": 1,
            "HP1+ID2": 4, "HP2+ID2": 4, "ID Stage 2": 4}


def compare(replay, codes):
    """Use a settled sample and account separately for superseded and missing reports.

    Frame line numbers and code positions are the same monotonic capture ordinal.
    Device timestamps may wrap. Never use wall time or extend a demand past the
    next report. Unknown demand strings remain outside the comparison.
    """
    calls = []
    for msg in replay:
        if msg["can_id"] != "0x649" or not isinstance(msg["json"], dict):
            continue
        status = msg["json"].get("SystemOpStatus")
        if isinstance(status, dict) and isinstance(status.get("Update"), dict) and "C" in status["Update"]:
            calls.append((msg["line"], msg["tick_ms"], status["Update"]["C"]))
    result = {}
    for key, samples in codes.items():
        positions = [item[0] for item in samples]
        outcomes = Counter()
        for i, (pos, tick, stage) in enumerate(calls):
            if stage not in EXPECTED:
                outcomes["unknown"] += 1
                continue
            outcome = "missing"
            for j in range(bisect_right(positions, pos), len(samples)):
                line, now, value = samples[j]
                if i+1 < len(calls) and line >= calls[i+1][0]:
                    outcome = "superseded"
                    break
                age = (now - tick) & 0xffffffff
                if age > 6000:
                    break
                if age >= 3000:
                    outcome = f"{stage} -> {value}"
                    break
            outcomes[outcome] += 1
        result[f"0x{key:03X}"] = dict(sorted(outcomes.items()))
    return result
