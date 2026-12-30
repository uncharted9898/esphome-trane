# Independent replay and indoor stage cross-check

The December 28 upload contained the same December 15–23 UTC interval as the [December analysis](heating.md). Replay contributes **zero additional days**. Across 216 hours, 23,561,202 frames and 12,007 structured messages matched the existing totals. Parsed application objects and channel order matched independently reassembled CAN exactly. A separate host run of the C++ receiver and fragment assembler matched all 12,007 original payload strings and channel IDs in order with zero RX transport errors. The three gaps over ten seconds were 335.214, 12.951 and 14.268 seconds. The December 21 wrap was continuous.

Across November 12–December 23 the four disjoint rows in heating.md sum to 109,705,776 CAN frames, 46,408 collected messages, 77 compressor windows, 745 stator completions and 30 full signatures in 32 code-3 sequences. Historical stationary completions are 989 + 287 + 151 = 1,427. The five other December completions include blower overlap. The cumulative exact-length count is 33 + 10 + 7 = 50. Stock setpoint examples remain 18. These earlier windows were reconciled from dated evidence, without an independent replay of their original archives.

## New indoor demand candidate

For each 0x649 SystemOpStatus.Update.C, take the first independent 0x200 frame 3–6 seconds later. Discard a report superseded before that sample. This avoids matching by nearest plausible value. One brief HP2+ID1 update was superseded.

| Report | Settled observations | 0x200 byte 4 | 0x201 byte 0 |
|---|---:|---:|---|
| Idle | 44 | 0 | 38 zero, 6 nonzero |
| HP only stages 1 and 2 | 52 | 0 | 24 zero, 28 nonzero |
| ID Stage 1 | 25 | 1 | 1 |
| HP2+ID1 | 12 | 1 | 1 |
| ID Stage 2 | 15 | 4 | 2 |
| HP1+ID2 or HP2+ID2 | 8 | 4 | 8 |

0x200 byte 4 matches **156/156** retained reports. It changed 97 times. 0x201 byte 0 changed 78 times and persisted into HP-only or idle calls. Keep it raw. Association is strong on this system. No independent relay, electric power, cooling-season or HP1+ID1 validation is claimed. Stage-specific thermal medians are in [stage_summary.csv](stage_summary.csv).

The December changing-bit mask for 0x200 was ff01ff0305000000. The [coverage table](../../can-coverage.csv) lists 82 December IDs and 23 additional historical classifier entries. Each byte mask is the OR of changes across frames, in wire order, zero padded to eight bytes. Constant bits are not necessarily unused. Equipment family describes the signal, not a verified producer node. Fields f0/f1 are little-endian float32 at offsets 0/4. Other offsets are zero-based. HA indicates a reference in the normal profile, including raw and hidden diagnostics. See [telemetry](../../TELEMETRY.md), [CANopen](../../CANOPEN-LINK-TRANSPORT.md) and [historical census](../2026-09-17/can-census-followup.md).

Exploratory last-observation sampling on a 3 s grid found correlations of 0.9988 for 0x420.u16@4 versus 0x490 RH, 0.9486 for 0x2D0.u16@2 versus RH, and 0.9993 for the two trailing 0x318 words. Shared idle periods and slowly varying conditions confound correlation. No unit promotion follows. 0x386.f1 reached 54 despite earlier frequent 50. 0x4B1 decoded to stepped epoch time several minutes behind collector UTC. It is unsuitable for integrating energy. Seven stock DebugUI reports had six equal drops over unequal intervals. The longer November 28–December 23 series dropped 17 × 516,096. The step is 126 × 4096 numerically. Neither allocation size nor leak mechanism follows from that arithmetic.

## Reproduce locally

Use private daily archives after unpacking the outer download. The binary stream contains raw messages. Keep it outside Git. Run on a little-endian host.

```bash
umask 077
python tools/audit_trane_days.py --frames /tmp/trane-private.bin /data/trane/trane-2026-12-{15..23}.tar.gz > /tmp/audit.json
g++ -std=c++17 -O2 -Icomponents/trane_bus tools/replay_operations.cpp -o /tmp/trane-replay
/tmp/trane-replay < /tmp/trane-private.bin
g++ -std=c++17 -O2 tools/bench_wire.cpp -o /tmp/trane-bench
/tmp/trane-bench
```

Native replay produced 23 starts, 1,270.330 running minutes versus 1,270.85 elapsed window minutes, 85.5 RPS peak, seven complete fan stops and one interruption. All seven stop durations match [events.csv](events.csv) to the millisecond. The December 11 536.057 s scenario with a 485.478 s stop is a synthetic regression based on dated evidence. December 19 also replays from the upload. Indoor code 1 and 4 coverage totals were 258.105 and 208.379 minutes. The observer saw 155 stator starts and 154 complete level-bearing intervals. Historical analysis has 156 closures including a carry-in and continuity across a gap. Outdoor input integrated to 37.06725 kWh over 188.210 h and blower to 1.15941 kWh over 215.878 h. Neither extrapolates gaps.

The formatter benchmark checked all lengths 0–8 and 256 input patterns. Median over three million-frame host runs was 272.78 ns/frame with snprintf and 6.67 ns/frame with nibble lookup. Each checksum was 55749724. ESPHome 2026.12.3 now passes the received frame by view, avoiding a temporary vector per callback. These results measure an isolated host formatting operation. No ESP32 throughput or loss-rate claim follows. The production ESP32-S3 build grew from 150,859 to 153,963 bytes of static RAM and 867,079 to 879,651 bytes of application flash.
