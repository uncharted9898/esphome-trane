# December 24 and 29–31, 2026 | independent replay

The January 1 export adds four UTC dates and 71 hourly files. [Daily counts](daily.csv) and [replay and ID census](audit.json) exclude one 250-byte incomplete JSON record at the end of December 24 hour 03. No January capture was in this upload. Last complete frame before the outage was Dec 24 03:09:17.183, next Dec 29 05:18:11.990. The host gap was 122 h 08 min 54.807 s. Device ticks advanced only 253,089,438 ms. Do not extrapolate across the gap. Dec 30 13:10:34.939–13:10:46.833 shows a tick regression from 554470023 to 5642 with collector reconnection. This is consistent with a bridge restart. It cannot identify an OEM controller reset or firmware version.

All 5,510 collected JSON objects matched the Python mailbox replay in channel order. The 7,660,796 complete CAN records used the same 82 IDs as Dec 15–23. Through Dec 31 the disjoint captures since Nov 12 total 117,366,572 frames and 51,918 collector objects. No raw network contents are published.

## Held-out test of indoor demand

The [previous comparison](../2026-12-23/replay.md) predicted 0x200 byte 4. Using the same first sample 3–6 s after each C report, all 43 idle or HP-only samples were 0, all 15 HP2+ID1 samples were 1, and all eight combined ID2 samples were 4. The one-second Dec 31 08:32:30.620 HP2+ID2 report was superseded. Combined result is 222/222 settled reports, with two additional superseded reports. This establishes a strong candidate on this installation. It does not measure relay closure or strip power.

On Dec 31 four sustained HP2+ID2 reports started at 08:45:13, 08:57:50, 09:10:00 and 09:23:55. Minimum outdoor fan feedback was 1068 and minimum compressor feedback was 83.5 RPS. No code 3 occurred. Settled 0x201 byte 0 was 2 in all four, versus 8 for the four earlier ID2 calls with code 3. It also persisted into idle and ordinary HP calls. Retain 0x201 as raw.

## Native observer

Compiled operation.h replay gave 11 compressor starts and 729.536 observed minutes. Elapsed start-to-stop windows gave 729.810 minutes. Do not sum the two. The 39 level-bearing stator completions include the Dec 30 carry into Dec 31. All had no recorded mechanical motion or compressor request, bringing the historical stationary total to 1,466. Replay the days together to retain the carry.

| UTC code 3 onset | Fan stop seconds | Coil F before / during | Indoor line F before / during |
|---|---:|---:|---:|
| Dec 29 11:35:10 | 44.631 | 13.5 / 35.8 | 89.6 / 71.7 |
| Dec 29 12:22:21 | 42.840 | 11.9 / 36.7 | 95.2 / 76.0 |
| Dec 30 07:50:23 | 58.574 | 8.5 / 44.7 | 78.3 / 59.7 |
| Dec 30 15:20:16 | none | — | — |
| Dec 30 15:30:40 | 23.353 | 29.5 / 43.0 | 70.6 / 72.5 |

Temperatures are median 0x381 float 0 and 0x300 float 1 for the preceding 30 seconds and fan-off interval. Four motion candidates, three with the usual two-sided thermal response. The final short stop lacks indoor cooling. The 18.52 s preparation lacked a low flag. Neither ID2 nor a stop alone establishes valve position.

Indoor demand times were 115.480 min for stage 1 and 20.934 min for stage 2. Of the latter, 1028.999 s coincided with heating requests and 227.014 s with code 3. Outdoor input was 19.43388 kWh over 56.850 covered hours and blower 0.49928 kWh over 69.839 hours. Outdoor coverage is materially shorter. Retain the five-second limit, report coverage and avoid estimating whole-system cost.

HiHeapRemaining increased from 30,806,016 on Dec 23 to 42,414,080 on Dec 31 04:17 UTC then fell by 712,704 to 41,701,376 at 09:37. The earlier 516,096 step is not invariant. No cause can be attributed across the outage.

## Reproduction

Run from the checkout with the four inner daily archives in a private directory. The flag permits a malformed unterminated last line per member and records its byte count. Default parsing remains strict. Use a fresh binary destination and keep it private.

```bash
python3 tools/audit_trane_days.py --allow-partial-tail --frames private.bin /data/trane/trane-2026-12-{24,29,30,31}.tar.gz > audit.json
g++ -std=c++17 -O2 -Icomponents/trane_bus tools/replay_operations.cpp -o replay
./replay < private.bin
```
