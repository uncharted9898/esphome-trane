# Development context

Current handoff for `dev`. Start with [operations and control boundaries](OPERATIONS.md) and [December validation](evidence/2026-12-23/replay.md). Earlier checkpoints below retain their original time windows.

For navigation and document authority, start at [README.md](README.md). For semantic mappings use [TELEMETRY.md](TELEMETRY.md); for CANopen transport use [CANOPEN-LINK-TRANSPORT.md](CANOPEN-LINK-TRANSPORT.md).

## Architecture

The project does **not** replace the UX360 or SC360.

Production intent:

- keep UX360 stock and usable;
- keep SC360 authoritative;
- attach the ESP bridge as a parallel CAN node;
- bridge removal/failure must not interrupt OEM HVAC operation;
- expose local monitoring to Home Assistant;
- add local control only after the stock write protocol is captured and qualified.

## Reference installation

- outdoor: `5TWV0X24A1000B`
- indoor: `5TAMXC03AV31DB`
- controls: UX360 + SC360
- refrigerant: R-454B / A2L
- bridge: Waveshare ESP32-S3-RS485-CAN
- CAN: 50 kbit/s classic CAN
- Waveshare TWAI pins: GPIO15 TX / GPIO16 RX
- bridge termination: open/no added 120-ohm resistor

## Firmware profiles

### `waveshare-trane-listenonly.yaml`

Safest first-connect image.

- TWAI listen-only;
- no CAN ACK participation;
- application TX disabled;
- bounded raw capture/census;
- discovery of unknown standard IDs.

### `waveshare-trane-commissioning.yaml`

Commissioning/correlation profile for census and known-state tests.

### `waveshare-trane-homeassistant.yaml`

Primary monitoring integration.

- normal CAN participation/ACK;
- application TX disabled;
- structured JSON receive;
- target telemetry packages;
- environmental signals sourced continuously from live binary frames;
- freshness diagnostics for retained structured profiles.

### `waveshare-trane-control.yaml`

Guarded control-development profile.

The maintained nonblocking CANopen SDO client now supports two captured write families only:

- stock UX360 zone-1 `SpOverride.Put` setpoints;
- Technician `IndoorSettings.Put` fan enable/disable and captured 50/100% requests.

Global TX plus the matching per-family qualification gate must both be explicitly armed. Mode, profile and arbitrary JSON writes remain fail-closed.

### `waveshare-trane-full.yaml`

Full decoder/integration compile target.

### `esphome-trane.yaml`

Legacy decoder retained for compatibility and regression coverage. It is not the documentation source of truth.

## Transport state

Passive captures prove that Trane structured JSON is transported through standard CANopen SDO download transactions to manufacturer object **`0x300A:00`**.

Observed pairs:

- `0x601 / 0x581`
- `0x621 / 0x5A1`
- `0x641 / 0x5C1`
- `0x649 / 0x5C9`

Observed standard CANopen behavior also includes:

- NMT on `0x000`;
- heartbeat/error-control nodes `0x701..0x705`;
- LSS manager/server on `0x7E5/0x7E4`.

A complete Fastscan capture reconstructs identity:

- vendor ID `0x00000001`
- product code `0x00000004`
- revision `0x00000000`
- serial `0xC345985F`

and is followed by successful assignment/startup of CANopen node ID 3.

Do not map CANopen node IDs 1-5 to physical Trane products without a topology/disconnect capture.

## Control safety contract

Application TX is **fail-closed**.

Current rules:

- `tx_enabled: false` by default;
- raw JSON TX disabled by default;
- climate state is non-optimistic;
- typed actions remain validated;
- one response-driven SDO client targets `0x300A:00` over `0x641/0x5C1`;
- stock-qualified zone-1 setpoints additionally require `qualified_setpoint_tx_enabled: true`;
- Technician-qualified indoor-fan writes independently require `qualified_indoor_fan_tx_enabled: true`;
- fan percentage is intentionally limited to the captured 50% and 100% values;
- mode, profile and arbitrary JSON writers remain blocked;
- passive receive/capture remains available regardless of write arming.

The first seven of 18 historical examples were independent stock UX360 `SpOverride.Put` writes across October 3, 5, 10 and 11, plus the October 6 Technician `IndoorSettings.Put` fan sequence. Both families use the captured block-SDO request/response path and require application `{"Ack":"200"}` after transport completion.

Still required before widening writes:

1. capture the originating stock request transaction for each new command family;
2. preserve exact payload shape/policy rather than extrapolating uncaptured values;
3. require the same response-driven SDO handshake, abort/timeout handling, SC360-presence guard, serialization and quiet-bus guard;
4. add an independent default-off qualification gate for any newly admitted family;
5. validate on-device coexistence with the stock UX360 before considering a path production-ready.


## Current telemetry highlights

Maintained details live in [TELEMETRY.md](TELEMETRY.md). High-value qualified/candidate relationships include:

### Environment

- room temperature: `0x490.float[0]`;
- indoor humidity: `0x490.byte4`, user-facing values restricted to 0..100;
- outdoor ambient: `0x380.float[1]`;
- return/supply air: `0x308.float[0..1]`.

### Blower

- blower speed request candidate: `0x200.u16@2`;
- blower motor speed feedback: `0x318.u16@4`;
- airflow target/command candidate: `0x281.u16@0`;
- compressor demand: `0x281.byte6` (binary mirror of structured `OdStatus.CompDemandPercent`);
- unresolved operating-state candidate: `0x281.byte7`;
- unresolved trailing word: `0x318.u16@6`;
- power: `0x320.float[0]`.

### Compressor/outdoor

- compressor speed request: `0x280.float[0]`;
- actual compressor speed: `0x384.float[0]`;
- speed ceiling candidate: `0x385.float[1]`;
- speed reference/limit candidate: `0x387.float[0]`;
- minimum speed family: `0x3D0/0x3E0`;
- line voltage: `0x38F.float[0]`;
- input power: `0x38C.float[1]`;
- suction line temperature: `0x382.float[0]`;
- liquid line temperature: `0x382.float[1]`;
- compressor discharge-temperature candidate: `0x381.float[1]`;
- suction-pressure raw/confirmed semantic: `0x383.float[0]`;
- liquid/high-side pressure raw candidate: `0x383.float[1]`;
- stator-heat enable: `0x282.byte1`;
- stator-heat power/level candidate: `0x390.byte0`;
- compressor phase-current candidates: `0x388.float[0..1]` + `0x389.float[0]`;
- drive IPM/PFC temperature candidates: `0x410.float[0..1]`;
- outdoor-fan IPM temperature candidate: `0x430.float[0]`;
- fan speed: `0x384.u16@6`;
- drive DC bus: `0x384.u16@4`.

## Structured-profile freshness

Structured profile values are cached by design and may be much older than the current binary telemetry.

The integration exposes:

- Last Structured JSON Age;
- SystemOpStatus Snapshot Age;
- IndoorStatus Snapshot Age;
- SpOverride Snapshot Age.

Do not interpret a retained structured string/value as a live event without checking its age.

## Documentation organization

Maintained docs stay at `docs/`.

Dated reverse-engineering notes live at:

```text
docs/evidence/YYYY-MM-DD/
```

The evidence archive preserves old hypotheses, including mappings later disproved. Current truth belongs in `TELEMETRY.md`, source, and tests.

## Historical capture checkpoints

The 2026-10-07 archive is mechanically idle and closes the 10/06 stator carry-out. The 2026-10-08 archive adds eight cooling runs and 13 stator cycles; October 9 adds twelve Stage 1 cooling runs and four fully observed stator cycles, taking the corpus to **156 completed isolated stator-heat cycles**. All 1,304 October 9 structured JSON messages reassemble exactly from the raw CAN stream, and `0x460.f0` further tracks the electronics-thermal family (exact sensor still unresolved). Its sixth exact-length/no-NUL JSON example is received correctly by the installed bridge. It also strengthens `0x2D0.u16@4` as an airflow limit/configuration field rather than actual airflow, and strengthens `0x53E.byte5` as an active/available node-count candidate while proving `0x53D.byte0=1` is not required for a healthy five-node operational network.

The 2026-10-10 archive adds three cooling runs (73.2 min actual compressor runtime), ten complete isolated stator cycles (**166 total**), the sixth exact stock setpoint transaction and the seventh valid 42-byte no-NUL DebugUI transfer. All 528 CAN-reassembled JSON messages match the collector. Mode/profile/other raw application writes remain unqualified.

The 2026-10-11 archive adds four cooling runs (~167.36 minutes physical compressor runtime), including 118.29 minutes uninterrupted Stage 2; 13 new isolated stator cycles (**179 total**); the seventh stock zone-1 setpoint write; and the eighth complete exact-length/no-NUL DebugUI transfer. All 976 collector JSON messages match raw CAN reassembly. Stator heat at ~75.24 and ~77.03 F disproves a fixed 75 F inhibit threshold. Write scope remains unchanged.

The 2026-10-12 archive adds nine compressor runs (279.77 minutes total actual-speed runtime), including 176.26 minutes continuous Stage 2. Eight complete isolated stator cycles advance the corpus to **187**, including a start at 77.35 F. All 1,582 CANopen JSON messages reassemble exactly, with no new stock Put family or no-NUL event. The default-off TX safety boundary remains unchanged.

The 2026-10-13 archive includes 12 compressor starts (11 complete and one carry-out), **at least 272.66 minutes observed runtime**, one 124.61-minute uninterrupted Stage 2 interval, and seven completed isolated stator cycles (**194 cumulative**). All **1,605** structured messages reassemble exactly from raw CAN. A ninth exact-length/no-NUL `DebugUI.HiHeapRemaining=28835840` block-SDO is correctly emitted by the deployed bridge; no new stock `Put` or alarm family appears. Application TX remains independently gated and fail-closed. The declining heap value remains diagnostic only, not a proven leak.

The 2026-10-14 capture closes the October 13 compressor carry-out and ends with a new compressor carry-out, includes a 276.06-minute run with 247.20 minutes continuous Stage 2, and adds six complete stator-heat cycles (**200 cumulative**). All 1,480 JSON messages reassemble correctly. An independently captured `0x385.f0=65535 W` startup sentinel justified a narrowly scoped filter on the friendly compressor-power entity plus a regression test; existing write boundaries are untouched. No tenth exact-length/no-NUL or new stock Put family appeared.

October 15–16 added a verified Technician profile sweep, intact >512-byte logger messages, split WifiList JSON requiring bounded receive-only reassembly, and a **real node-3 NMT reset/start** shortly after an ESP reset (with a transient 5→4→5 node-count indicator and EMCY). Both days contribute five complete stator cycles (**205 cumulative**). All 4,979 emitted JSON objects match offline CANopen reconstruction; the two WifiList fragments are individually invalid but combine into a complete 2353-byte application document. Three additional compressor-power 65535 W sentinels confirm the recent filter. **11 exact-length/no-NUL samples** are now captured. Global and per-family TX gates remain disabled by default; mode/network/profile/raw writes remain blocked.

The 2026-10-17 archive is a clean 24-hour 81-ID capture with all **2,010** JSON messages reconstructed exactly from raw CAN, eight completed compressor runs (~200.46 min), nine completed stator cycles (**214 cumulative**), and six new stock zone-1 setpoint writes (**13 cumulative**, now including Csp 80 F). No new command family is qualified. The previous validation failed only two test fixtures (malformed Python tuple and missing closing brace in the synthetic WifiList JSON); both have been repaired without changing runtime TX or decoder behavior.

The 2026-10-18 capture is mechanically idle for the entire 24 hours and adds **23 complete isolated stator cycles (237 cumulative)**. All 98 CANopen JSON messages reconstruct exactly, and the 0x383 pressure pair tracks outdoor ambient across 42.44–65.65 F while nearly equalized. An ESP bridge clock reset/reconnect near 15:07:31 UTC does not reset the five operational OEM heartbeat nodes and produces no NMT/EMCY. Native ESP uptime, reset-reason and heap diagnostics were added in the Home Assistant profile; no application TX or CAN decoder permissions were changed.

The 2026-10-19 archive supplies the first three explicit **HP Stage 1** heat-pump compressor runs (~18.38 min total). `0x281.byte7` is now strongly constrained by actual operation: **0=no compressor request; 1=cooling request; 2=heating request**, with other codes unqualified. A separate diagnostic-only text sensor exposes these observed states without removing the raw byte. A stock `SpOverride.Put` at 13:33:59 UTC increases Hsp to **68 F** (Csp 78 F), raising independent stock setpoint writes to **14**. Eighteen complete stator cycles increase the corpus to **255**, and a twelfth no-NUL `HiHeapRemaining=25108480` transfer succeeds. All **362** structured messages match raw SDO replay. The Technician runtime-history sweep is passive evidence only; profile/mode/unqualified TX remains blocked.

The October 20–23 capture set advances the isolated stator corpus **255→328** (+14/+19/+19/+21), independent stock zone-1 setpoint writes **14→18** (including Hsp 69 and 70 F), and exact-length no-NUL transfers **12→14**. October 20 records three more HP Stage 1 runs; October 22 and 23 are mechanically idle with 19 and 21 complete stator cycles. The October 22 Technician sweep reveals a previously unseen valid `Schedule` document of **3673 JSON bytes** split across independent CANopen downloads (2048 bytes plus 1626 bytes including NUL). The receive-only bounded fragment assembler has been extended to recognize this qualified Schedule shape, preserving the existing WifiList behavior and all fail-closed transmitter gates. All 324 emitted collector JSON messages across October 22–23 match the raw CAN replay, with the additional split Schedule reconstructed independently.

October 24 is a complete mechanically idle 24-hour archive (2,591,720 CAN frames) with **88/88** valid SDO JSON messages, no ESP or OEM CANopen reset, and **20 complete isolated stator cycles (348 cumulative)**. Stator median duration is 8.19 min and median enable-to-power lag 9.21 s. Paired idle pressures remain within median 1.237 raw units, tracking ambient closely. A new native regression reproduces the actual October 22 Schedule first-block split immediately after the `"Start"` key; the existing receive-only assembler is correct and needs no further runtime change. Independent stock setpoint-write and no-NUL counts remain 18 and 14. No new TX family was qualified.

The October 25 capture is a complete idle 24-hour archive with **2,592,765 CAN frames**, all **139/139** CANopen JSON messages reconstructed exactly and **19** completed isolated stator cycles (**367 cumulative**). A fifteenth exact-length/no-NUL `DebugUI.HiHeapRemaining=23560192` passes the installed receiver. Idle pressures correlate with ambient and equalize closely; all five Link nodes stay operational. October 24 firmware builds passed, but a malformed C++ native test-fixture string caused the safety-test job to fail. That fixture is repaired and compiles/passes locally; exact-head GitHub validation remains required. Stock setpoint and no-NUL corpora are **18** and **15**. Default-off transmitter gates and unqualified command blocks are unchanged.

October 26 is mechanically idle for all 24 hours (2,590,463 CAN frames), with **60/60** structured messages reconstructed exactly and **19 complete isolated stator cycles (386 cumulative)**. Median stator duration is 8.341 min and onset lag 9.240 seconds; one validated cycle lasts 11.19 minutes. All five heartbeat nodes stay operational. A collector stop/reconnect near 23:10 UTC occurs **without ESP device-tick regression or OEM NMT/EMCY**, separating collector lifecycle from stock network control. Ambient/pressure equilibrium and humidity/room mirrors remain sound. Historical stock setpoint and no-NUL counts stay **18** and **15**. No new command family is qualified; TX safety gates remain unchanged.

October 27–28 both remain mechanically idle for complete 24-hour archives, with **5,186,202 raw CAN frames and 133/133 CANopen JSON messages reassembled and matched**. There are **20 + 19 complete stator cycles**, taking the isolated-cycle corpus to **425**. The sixteenth exact-length/no-NUL sample is `DebugUI.HiHeapRemaining=23044096` (42 wire bytes, no trailing NUL) on October 27; stock setpoint writes remain at **18**. All five stock Link nodes remain operational, including through an October 28 ~05:09 UTC collector restart that does not reset ESP device ticks. No runtime decoder/TX change is warranted. The October 26 exact-head workflow was **cancelled**; the present head requires successful validation before production firmware replacement.

October 29 is another complete mechanical-idle 24-hour capture with **2,593,335 raw CAN frames**, exact **107/107** structured CANopen JSON replay, and **17 fully completed isolated stator cycles**, taking cumulative evidence to **442**. A distinct **18th start at 23:59:01 UTC carries out into October 30**, supported by `0x282`, `0x390` and three phase-current fields, but not counted as complete until the next capture closes it. The seventeenth exact-length/no-NUL `HiHeapRemaining=22528000` transfer is reassembled successfully. Stock setpoint corpus stays **18**; no new writer semantics, mode control, electric-heat/defrost/A2L telemetry, or transmit permissions were established. October 28 exact-head GitHub CI passed.

October 30 closes the October 29 stator carry-out at **00:06:27 UTC** (~7.44 minutes total) and adds 16 fresh complete cycles, advancing the project corpus **442→459 complete isolated stator cycles**. The full-day archive is mechanically idle with **2,593,248 raw CAN frames**, all **24/24** CANopen JSON bodies reconstructed correctly, equalized refrigerant pressures, 7/7 room and 5/5 humidity mirrors, and five operational CANopen nodes. Historical stock setpoint writes and exact-length/no-NUL transfers stay at **18/17**. The preceding October 29 firmware matrix compiled, but its safety test job failed on a malformed no-NUL fixture tuple; the Python syntax has been repaired without touching runtime firmware semantics.

October 31–November 1 adds 18 + 20 complete isolated stator cycles (**497 cumulative**), with **5,185,987 CAN frames and 83/83** independently matched CANopen JSON messages. The HVAC remains mechanically idle across both full days, all five Link nodes operational, and every stator cycle has the three phase-current candidates. October 31 adds the eighteenth exact-length/no-NUL `HiHeapRemaining=22011904`, and the previously undocumented October 21 value `24592384` was recovered and regression-fixtured. At **06:02:39 UTC Nov 1**, a stock `SystemSettings.Update.J="-0500"` follows the 06:00 UTC Eastern time transition; J is a current-offset candidate and K a standard-offset candidate based on the earlier October 15 profile. This is strictly received status, not a qualified Put. Stock setpoint writes remain **18**, no new TX paths enabled. The October 30 exact-head CI passed all six jobs.

The November 2–7 six-day `iotmain` export was independently replayed and verified against the prior November 1 baseline. **15,554,337 new raw CAN frames, 602/602 structured JSON matches and 112 new complete isolated stator cycles** advance the cumulative project count **497→609**. The November 2 cycle starting ~23:55:54 UTC closes ~00:03:38 November 3 (counted once); an additional November 7 cycle starting **23:54:39 UTC remains a carry-out**, excluded from completions pending November 8. All six days are mechanically idle and all five stock nodes remain operational. An ESP clock reset with collector reconnect occurs Nov 2 ~06:16:23 UTC, distinct from a collector-only restart Nov 5 ~11:11:44 UTC; neither shows an OEM NMT/EMCY reset. The November 3/5 42-byte no-NUL `HiHeapRemaining=21495808/20979712` values advance that corpus **18→20**. All 273 humidity and 27 room-temperature mirrors agree with `0x490` within two seconds. Stock setpoint-write captures remain **18**. No firmware receiver, decoder or transmitter behavior was changed, and unqualified commands remain blocked.

The November 8–11 `iotmain` export supplies **10,377,567 raw CAN frames** with **1,032/1,032** independent JSON matches. November 7's carry-out closes November 8 at **00:02:43 UTC** (~8.052 min). The 24/22/12/20 stator completions across the four days advance the cumulative corpus **609→687** with no pending November 11 cycle. November 9 includes a brief `0x390.byte0=18` at a stator power-onset, so nonzero values are *usually* 44/45/46, not exclusively. November 11 has a fully completed **12.302-minute** stator cycle.

November 10 is the first recent non-idle day: two confirmed heat-pump runs totaling **~134.4 minutes** of actual compressor speed. During the longer run, `0x281.byte7=3` persists **~80 seconds** and correlates tightly with received `SystemOpStatus.C="HP1+ID2"`, plus outdoor status and indoor blower changes. Code 3 is now a separately disabled **diagnostic-only HP + Indoor Stage 2 Request (Observed)**, *not confirmed electric resistance heat or defrost*. Four new 42-byte no-NUL DebugUI samples advance the corpus **20→24**. No new `Put`, writer permissions, network changes or electric-heat/defrost/A2L command qualifications occurred.

## Immediate engineering work

Highest-value remaining work:

1. capture/qualify a stock UX360 system-mode write; setpoint TX is already stock-qualified and opt-in guarded;
2. validate the separately guarded Technician-qualified indoor-fan writer on-device through the control profile; it is implemented, exposed as typed services, and remains default-off behind both global TX and its dedicated qualification gate;
3. confirm the `0x383.float[0..1]` gauge-vs-absolute display conversion against synchronized Technician suction/liquid PSI and confirm `0x381.float[1]` against discharge temperature;
4. independently qualify `0x430.float[1]`, `0x450.float[0..1]`, and `0x460.float[0]`;
5. independently correlate the 30 complete defrost-like signatures with valve telemetry;
6. qualify live A2L concentration/status/alarm telemetry; the mitigation board itself is now identified as CNT09525;
7. separate the 0x200 byte 4 demand candidate from measured relay activity; `EquipSummary` now confirms a 10 kW single-phase 2-stage heater accessory;
8. continue hydrating any remaining profile fields not present in `EquipSummary`; October 15 already validated long structured JSON logging on-device after the buffer increase.

## November 16–28 evidence continuation

See [thirteen-day heating and defrost candidate evidence](evidence/2026-11-28/thirteen-day-heating-defrost-candidate.md). The new archive supplies 33,948,206 CAN frames, 15,273/15,273 ordered JSON matches, 232 completed stationary stator intervals (229 strictly request-idle), 26 nominal compressor windows and eight no-NUL DebugUI bodies. The previously missing November 12–15 interval is now restored; see the reconciliation below. Eleven code-3 intervals have fan stop/restart while compressor and blower continue plus outdoor-coil warming and indoor refrigerant cooling; code 3 is a stronger defrost-related candidate, but valve position and electric heat are not independently confirmed. One code 11 observation during collector loss is unqualified. Preserve all existing TX gates. Evidence-only update; current firmware diagnostic label needs a later tested correction.

## November 12–15 recovery and reconciliation

See [the recovered four-day node-3 reset and defrost evidence](evidence/2026-11-15/four-day-heating-node3-reset-defrost.md). All 3,936 collector messages match raw replay, plus one raw-only watchdog-reset diagnostic on Nov 14 after observed CANopen node-3 reset/start. A stale segmented mailbox initiation is superseded by the valid RC block transfer. The offline analyzer now recognizes that exact recovery shape without changing active block assembly. The recovered 70 stationary stator completions (69 strict) and one no-NUL body reconcile the totals through Nov 28 to **989 stationary stator intervals, 33 exact-length/no-NUL examples, 18 stock setpoint writes**. Across Nov 12–28, fourteen of fifteen code-3 intervals show defrost-like fan/thermal behavior; actual valve/relay states unqualified. Full firmware CI remains blocked by ESPHome 2026.11.1 device relation validation; no firmware change or TX expansion in this pass.

## Source hygiene

Project rules:

- no build-time source-rewrite scripts;
- no patch-wrapper chains or generated-source monkey-patching;
- behavior belongs in maintained source;
- preserve useful upstream comments/evidence;
- use Candidate/Raw names until evidence justifies promotion;
- keep passive capture usable even while active-control work is incomplete.
