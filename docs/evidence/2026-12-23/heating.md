# Trane Link heating observations through December 23, 2026

Dates and receipt labels are UTC. The December 15 export covers November 16–December 14. Its overlap reproduced the November 16–28 totals. The December 28 export contains December 15–23 only. November 12–15 comes from the previously saved analysis. Count each day once.

| Dates | CAN frames | JSON collected | Compressor windows | Nominal minutes | Stator completions | Full fan-stop signatures / code 3 |
|---|---:|---:|---:|---:|---:|---:|
| Nov 12–15 | 10,426,131 | 3,936 | 5 | 460.17 | 70 | 3/3 |
| Nov 16–28 | 33,948,206 | 15,273 | 26 | 1,910.12 | 232 | 11/12 |
| Nov 29–Dec 14 | 41,770,237 | 15,192 | 23 | 2,065.92 | 287 | 9/9 |
| Dec 15–23 | 23,561,202 | 12,007 | 23 | 1,270.85 | 156 | 7/8 |
| Total | 109,705,776 | 46,408 | 77 | 5,707.06 | 745 | 30/32 |

Runs use 0x384 float 0 at least 1 RPS. Elapsed windows include 331.983 seconds of gaps on Nov 15 and 20. Peak feedback reached 82.7 RPS Dec 12 then 85.5 Dec 17. Minimum ambient reached 25.63 F Dec 20.

## Defrost candidate and shutdown

In the Nov 16–Dec 14 replay all 20 low intervals of 0x281 byte 4 started inside byte 7 code 3. They preceded zero outdoor fan feedback by 1.7–17.5 seconds and ended 12.3–15.4 seconds after restart. The brief Nov 17 10:09:59 transition lacked the stop. Nov 20 code 11 remains unqualified. The earlier Nov 12–15 byte 4 transitions were not independently rechecked.

Dec 11 12:01:32 code 3 lasted 536.057 s, including 405 consecutive zero fan samples spanning a 485.478 s stop, versus a 39.666 s median through Dec 14. Compressor minimum 40.6 RPS, blower minimum 569, supply 90.6–110.1 F. Coil candidate went from 15.38 to 33.33 F and indoor refrigerant from 93.71 to 45.69 F. Avoid fixed event timeouts.

All eight subsequent code 3 intervals had the low transition. Seven had continued compressor and blower feedback, fan stop and restart, coil warming and indoor refrigerant cooling. Dec 17 included a 206.848 s stop. On Dec 19 07:54:16 the fan stopped, HP1+ID2 cleared at 07:55:10 and compressor feedback stopped at 07:55:42. The flag stayed low for 766.847 s until the next call. All 327 mode-zero low frames belong to that tail. Never infer active defrost from the flag alone. No valve or heater relay was directly observed.

## Stages and stator

Nov 29–Dec 14 had seven HP2+ID2 and two HP1+ID2 events. Fifteen HP2+ID1 updates on Dec 2 and 12 showed 57.3 F median supply rise versus 29.7 F on HP Stage 2, matching code 2 and byte 6 equal to 100 after 60 s. In the next nine days there were 13 HP2+ID1, five HP1+ID2 and three HP2+ID2 reports. Dec 17 and 20 added 25 ID Stage 1 and 15 ID Stage 2 updates. After 60 s all 5,495 and 6,035 respective air samples had zero last compressor speed. Median rises were 42.5 and 64.4 F. These observations support separate indoor stages. Fuel, relay assignments and power remain unverified.

Through Dec 14, 585 of 589 stationary completions also had no compressor request. All 287 added after Nov 28 met that stricter test, median 8.69 min. Raw level 18 preceded 45 on Nov 29, Dec 5 and Dec 14 and recurred twice in this export. Preserve raw units. The Dec 14 23:56:41 carry closed Dec 15 00:04:30. Of 156 completions, all had phase evidence and stationary outdoor equipment. Five had blower overlap (Dec 17 and 20) and one other overlapped a request. Thus 151 meet the prior all-motion-stopped criterion and 150 the stricter one. Historical all-motion-stopped total is 989 + 287 + 151 = 1,427.

## Transport and clocks

Nov 14 node 3 reset included raw-only WWDTReset. Nov 18 two stale segmented transfers were superseded. A separate WifiList required joining 2,048 and 686 content bytes on 0x649 for ordered equality. No network contents are published. All 27,199 collector messages after Nov 28 replayed directly in order. No new stock setpoint write identified. Historical exact-length no-NUL count rose from 33 to 43 then 50. DebugUI.HiHeapRemaining decreased from 39,579,648 Nov 28 to 34,418,688 Dec 13 and 30,806,016 Dec 23 in 17 steps of 516,096. Irregular reports cannot establish a leak or exhaustion date.

Fifteen gaps over ten seconds through Dec 14 totaled 1,420.421 s. None occurred Nov 29–Dec 14. Dec 16 gaps were 335.214 and 12.951 s, Dec 19 had 14.268 s around collector restart. Dec 21 23:18:41 tick 4294967125 to 26 is a 197 ms unsigned rollover. No subsequent node reset inferred.

## December 15–23 data

[daily.csv](daily.csv), [runs.csv](runs.csv), [cycles.csv](cycles.csv), [events.csv](events.csv), [stages.csv](stages.csv), [stage_summary.csv](stage_summary.csv), [heap.csv](heap.csv). Times use day of month and UTC. Event tick fields are unwrapped milliseconds. Temperatures are F. Event medians compare the prior 30 s with fan stop using 0x381 float 0 and 0x300 float 1. Empty cells indicate no complete stop/restart. Stage summaries use samples over 60 seconds after the latest C update, holding last feedback. Cycle motion includes the indoor blower. Only derived observations are included.
