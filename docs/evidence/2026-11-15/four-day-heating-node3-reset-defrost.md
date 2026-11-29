# November 12–15, 2026 — heating, node-3 reset and defrost-related evidence

Source: `download-2026.11.16_5.10.18-root-(iotmain).tar.gz`. All four daily archives contain 24 hourly members. This continuation closes the missing November 12–15 interval between the committed November 11 and November 16–28 evidence. Read-only capture analysis; no deployment or transmit permission changes.

| UTC day | Raw CAN frames | Collector JSON / matched | Compressor windows | Nominal runtime (min) | Completed stationary stator intervals | Strict request-idle subset |
|---|---:|---:|---:|---:|---:|---:|
| Nov 12 | 2,581,804 | 114/114 | 0 | 0 | 20 | 20 |
| Nov 13 | 2,585,437 | 124/124 | 0 | 0 | 21 | 21 |
| Nov 14 | 2,631,675 | 1974/1974 | 3 | 246.54 | 13 | 12 |
| Nov 15 | 2,627,215 | 1724/1724 | 2 | 213.63 | 16 | 16 |
| Total | 10,426,131 | 3936/3936 | 5 | 460.17 | 70 | 69 |

Independent wire replay recovers 3,937 complete JSON bodies, including all 3,936 collector records and one raw-only body (below). November 14 differs from the other days in CAN census (102 IDs, versus 82/82/81); all CAN field scans pass ID/DLC/hex-length checks without device-tick regression. One 19.104-second gap and collector reconnect occur Nov 15 at 09:05:46 UTC during an operating window; runtime is nominal elapsed time, not independently observed continuous speed throughout that gap. Device tick advances just 149 ms across the Nov 15→16 boundary.

Stator carry-outs Nov 12 23:59:48 and Nov 13 23:57:50 close the next days at 00:07:30 and 00:06:06, respectively, counted once. All 70 completed intervals have compressor, outdoor fan and indoor blower stationary, both phase-current observations and nonzero power-level onset; one Nov 14 interval overlaps the next compressor request. For the strict subset median duration 8.616 min, median onset delay 9.325 s. No pending stator or compressor interval at Nov 15 end. Max actual compressor speed 82.5 RPS and requested 82.45 RPS (Nov 15); these supersede the lower maxima in the later archive. The pressure-pair idle medians are 1.331/1.379/0.898/0.699 raw units; not PSI calibration.

## November 14: verified network reset, not an ESP clock reset

- 09:54:56–09:54:58 UTC: one incomplete 0x641 segmented initiation and three 0x649 block sequence mismatches.
- 09:55:03.614: actual compressor speed becomes nonzero.
- 09:55:07.589: standard CAN ID 0x000 payload 8103, NMT reset-node command to node 3.
- 09:55:07.606: 0x081 EMCY-shaped payload 3081000300000000.
- 09:55:13.356: actual compressor speed falls below 1 RPS.
- 09:55:36.278–.298: 0x703 boot-up (00), pre-operational (7F), then NMT start 0103 and operational (05); 0x083 zero EMCY-shaped payload follows.
- 09:55:36.428: 19-byte 0x641 mailbox transfer decodes to `{"RC":"WWDTReset"}`, including trailing NUL, with the observed block acknowledgement and end exchange. This is absent from collector JSON.
- 10:11:09.882: next actual compressor run starts; lasts 239.968 min.

The sequence confirms stock CANopen node-3 reset/recovery. The adjacent watchdog-reset text supports a reset-reason diagnostic but does not independently establish physical node ownership or which assembly caused the initial fault. Do not infer that the passive ESP caused this or that an HVAC protection command should be issued. Five heartbeat nodes otherwise operational in these days; no ESP device tick reset. The historical October 15 node-3 event remains separate.

The raw-only RC message follows an abandoned segmented header on the same request COB-ID. The offline analyzer now recognizes a valid bounded mailbox initiation in stale segmented state; it must not reinterpret a running block's sequence-33/66 data as an initiation. Regression uses captured RC bytes and a non-mailbox rejection case. Firmware receive resynchronization still needs independent implementation/validation; no runtime change in this commit.

## Repeated defrost-related thermal evidence

| Code 3 start UTC | Duration (s) | Fan-off (s) | Outdoor coil pre/fan-off median F | Indoor refrigerant pre/fan-off median F |
|---|---:|---:|---:|---:|
| Nov 14 13:46:56.884 | 85.318 | 33.47 | 17.734/37.828 | 94.303/80.281 |
| Nov 15 11:50:31.431 | 88.911 | 35.49 | 13.456/36.706 | 91.680/76.987 |
| Nov 15 12:35:44.177 | 88.028 | 34.73 | 9.051/36.192 | 90.177/77.924 |

All three have continuing compressor and indoor blower operation, outdoor fan stopping/restarting, outdoor coil warming, indoor refrigerant cooling, suction raw pressure rising and high-side raw pressure falling. November 14 and the later November 15 event explicitly transition to HP2+ID2; the earlier November 15 event occurs during an already reported HP2+ID2 interval. November 15 also has many HP2+ID1/HP2+ID2 changes during code 2. Together with November 16–28, 14 of 15 code-3 intervals show the repeated fan-stop thermal signature. Code 3 is a strong defrost-related heating request candidate, not a unique ID2 mirror, confirmed reversing-valve position or physical electric-heat relay state.

## Reconciled through November 28

- 687 historical completed isolated stator cycles through Nov 11 + 70 stationary completions Nov 12–15 + 232 Nov 16–28 = **989 known completed stationary stator intervals** (including four request-adjacent intervals among the new 302; strict new subset 298). No carry-out pending.
- 24 historical exact-length/no-NUL bodies + one Nov 14 42-byte `DebugUI.HiHeapRemaining=18399232` + eight Nov 16–28 = **33**. Stock setpoint writes unchanged at **18**. No new qualified TX family.
- Nov 12–28: **44,374,337** CAN frames, **19,209/19,209** collector JSON bodies matched plus the one raw-only RC body; 31 compressor windows, 2,370.292 min nominal elapsed runtime; 15 gaps over ten seconds (three gaps inside operating windows).
- This fills the chronological accounting gap referenced in the [Nov 16–28 evidence](../2026-11-28/thirteen-day-heating-defrost-candidate.md). Preserve historical numbers as-of their source dates.

Build gate: the preceding evidence-only commit c85a1b61 triggered validation run 46294118564. Safety contract tests and passive recorder passed, but firmware configuration fails under ESPHome 2026.11.1 (required device relation field). Address that compatibility issue separately before firmware deployment. This commit changes only offline analyzer/tests and documentation. SC360 master and all TX gates remain unchanged.
