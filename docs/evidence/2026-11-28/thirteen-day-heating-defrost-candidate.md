# November 16–28, 2026 — heating, stator continuity and defrost candidate

Source: `download-2026.11.29_12.50.15-root-(iotmain).tar.gz`, containing thirteen daily archives. Read-only analysis; no equipment, device firmware, or TX permission was changed. Previous committed evidence ends November 11 at 687 isolated stator cycles, 24 no-NUL captures and 18 stock zone-1 setpoint writes. November 12–15 are outside this upload and remain an explicit accounting gap.

## Daily observations

| UTC day | CAN frames | Collector JSON / matched | Compressor windows | Nominal elapsed runtime (min) | Stator completions | Strict isolated |
|---|---:|---:|---:|---:|---:|---:|
| Nov 16 | 2,630,554 | 2138/2138 | 2 | 264.14 | 16 | 16 |
| Nov 17 | 2,609,078 | 1802/1802 | 4 | 201.47 | 17 | 16 |
| Nov 18 | 2,640,425 | 2371/2371 | 2 | 266.12 | 18 | 18 |
| Nov 19 | 2,632,052 | 2263/2263 | 2 | 249.54 | 16 | 15 |
| Nov 20 | 2,597,155 | 966/966 | 2 | 146.93 | 15 | 15 |
| Nov 21 | 2,600,446 | 293/293 | 5 | 34.03 | 19 | 19 |
| Nov 22 | 2,589,653 | 144/144 | 0 | 0 | 22 | 22 |
| Nov 23 | 2,589,336 | 19/19 | 0 | 0 | 22 | 22 |
| Nov 24 | 2,589,976 | 22/22 | 0 | 0 | 22 | 22 |
| Nov 25 | 2,619,707 | 1555/1555 | 2 | 188.90 | 17 | 17 |
| Nov 26 | 2,601,674 | 928/928 | 2 | 163.60 | 16 | 16 |
| Nov 27 | 2,621,758 | 1373/1373 | 2 | 187.28 | 16 | 15 |
| Nov 28 | 2,626,392 | 1399/1399 | 3 | 208.11 | 16 | 16 |
| Total | 33,948,206 | 15273/15273 | 26 | 1910.12 | 232 | 229 |

Each archive has 24 hourly members. The streaming CAN field scan found no invalid ID/tick/DLC/hex-length records or backward device ticks; this is not an exhaustive JSON syntax validation of every CAN line. All five observed CANopen heartbeat nodes remain operational (05), no NMT/EMCY observed. 0x53D is all zero; 0x53E retains 000000000105. November 16–17 have 81 IDs and the other days 82. Sixteen collector lifecycle records and fourteen device-tick gaps over 10 seconds occur; combined missing interval ~1401.3 seconds. Two gaps totaling 312.879 seconds occur inside the nominal Nov 20 compressor operating window, so the operating-window runtime is not guaranteed continuous. Time differences use device ticks, with host UTC labels.

Maximum observed actual compressor speed 81.2 RPS, requested 81.26 RPS, compressor power candidate 2058 W, outdoor fan feedback candidate 1068, indoor blower feedback candidate 1060, and blower power candidate 160.043 W. These are observed channels, not complete system or electric heater power. Median pressure-pair separation while observed compressor speed is below 1 RPS ranges ~0.196–1.196 raw units by day; active medians ~173.97–264.27. Neither is a pressure-unit calibration or guaranteed equilibrium.

## Stator cycles

232 completed enable intervals have actual compressor, outdoor fan and indoor blower stationary, and phase-current evidence. 229 also keep the compressor request zero throughout, the conservative strict-isolation subset. The remaining three (Nov 17, 19 and 27) overlap a compressor request at the transition, without recorded actual mechanical movement. Strict median duration 8.554 minutes, median 0x282 enable to 0x390 nonzero onset 9.308 seconds. The longest strictly isolated event, Nov 19 16:30:29–16:45:58 UTC, lasts 15.478 minutes; do not invent a maximum duration. Recorded nonzero 0x390 values are 44/45/46. The Nov 22 23:57:50 carry-out closes Nov 23 00:05:51 (8.028 min), and Nov 26 23:54:11 closes Nov 27 00:02:23 (8.192 min), each counted once. No pending cycle at end of Nov 28.

The new interval counts are separate from the existing cumulative corpus: 687 + 232 = 919 known completed mechanically stationary intervals across the two documented coverage sets, not a continuous total through Nov 28. Do not erase the November 12–15 gap or conflate the 229 strict subset with the previous accounting method.

## Code 3 and defrost-related thermal sequence

Twelve distinct 0x281.byte7=3 intervals are observed: nine overlap HP2+ID2, two HP1+ID2, and one brief shutdown transition (Nov 17 10:09:59–10:10:13). Two additional HP2+ID2 status transitions on Nov 17 occur with code 2, so code 3 is not an exclusive mirror of ID2.

In eleven of twelve code-3 intervals, compressor and indoor blower remain running while outdoor fan feedback 0x384.u16@6 drops to zero and then resumes. Median fan-stop length 39.666 seconds (34.072–139.17 seconds). In all eleven, median outdoor-coil candidate 0x381.f0 during the fan-off window rises relative to the pre-event median (+24.078 F median across events; +9.613 to +38.140 F), while indoor refrigerant temperature candidate 0x300.f1 falls (-17.380 F median; -39.671 to -12.790 F). Median high-side raw pressure falls in all eleven (-108.418 raw units across events). Suction raw pressure rises in ten of eleven. These signatures strongly support a defrost-related sequence candidate, not physical reversing-valve or electric-heater relay confirmation.

Representative Nov 18 at 09:17:59.126 UTC: code 3 lasts 91.407 seconds; fan stops ~37.7 seconds after request and resumes ~77.2 seconds after request. Outdoor coil pre/fan-off medians 13.236/36.696 F, indoor refrigerant candidate 95.649/77.184 F, outdoor fan stationary while actual compressor remains running near 58 RPS. Structured HP2+ID2 arrives ~33.8 seconds after code 3. The existing friendly diagnostic label is historical and incomplete; retain numeric code and treat code 3 as a receive-only defrost-related heating request variant pending independent valve/Technician confirmation.

One previously unseen code 11 occurs exactly once on Nov 20 at 13:07:43.715 UTC (0x281 payload 000000000100000B), during repeated collector reconnects with gaps. The next observed code is 0. Do not infer the intervening state duration, assign an HVAC meaning or expose a TX path.

## Transport

Independent request sequence/toggle/length and block-ack replay matches all 15,273 collector JSON messages in original per-day order. Nov 18 has two incomplete segmented ACK transfers (0x641, at 06:39:11 and 09:39:08 UTC); a later valid mailbox initiation supersedes each stale state, and the subsequent transfers replay successfully. The standalone maintained analyzer should be regression-tested for resynchronization on a proven mailbox header while in invalid segmented state, without weakening block sequence discrimination. No cause of the missing raw segment is established.

Nov 18 WifiList arrives on 0x649 as 2048 + 687 advertised bytes, within ~0.58 seconds, and matches the emitted JSON after bounded same-channel fragment reconstruction. This independently exercises the already implemented receive-only WifiList behavior. Do not publish Wi-Fi contents. Eight new 42-byte exact-length/no-NUL DebugUI payloads contain HiHeapRemaining values 43446272, 42676224, 42160128, 41644032, 41127936, 40611840, 40095744 and 39579648. Together with the committed 24 this is at least 32 known examples, with Nov 12–15 outstanding. Counter ownership and leak semantics remain unqualified.

Three Nov 18 stock observed Put messages: two NetworkProperties updates with field K and one empty SystemSettings.Put. No new SpOverride.Put, no qualified system-mode write and no new control permission. An empty Put is not evidence of a mode command. SC360 remains master. Global/per-family TX gates stay default-off; arbitrary JSON, network, system mode, auxiliary heat, defrost/reversing valve, EEV and CNT09525/A2L TX remain blocked.

## Next steps

1. Recover Nov 12–15 before closing chronological counters.
2. Add regression fixtures for the two superseded segmented transfers and eight exact-length bodies; verify against current firmware and offline analyzer without changing default-off TX.
3. Requalify the receive-only code-3 diagnostic label using fan/coil evidence, then confirm reversing valve and heater relay against synchronized Technician telemetry. No firmware changes made in this evidence-only commit.
4. Continue pressure conversion and CNT09525 mitigation telemetry qualification.

## Accounting follow-up

The missing November 12–15 source archive was subsequently recovered and analyzed: [four-day node-3 reset and defrost evidence](../2026-11-15/four-day-heating-node3-reset-defrost.md). All prior numbers in this document remain specific to the November 16–28 archive or the then-known baseline; the reconciled cumulative totals are 989 completed stationary stator intervals, 33 exact-length/no-NUL examples and 18 stock setpoint writes through November 28. The gap is closed.
