# Operating the upstairs bridge

The installed 2-ton 5TWV0X, 5TAMX, UX360, SC360 and CNT09525 remain under stock control. Use the Home Assistant build for monitoring. NORMAL CAN participates in link acknowledgement. Application TX and both qualified writers stay disabled. The original DevKit profile has a different pinout and legacy boot behavior. Keep it off this installation.

## Upgrade and rollback

1. Save your installed factory and OTA images, substitutions and secrets privately. Record the device name, last successful revision and entity IDs. Preserve the [parallel wiring](WIRING.md).
2. Keep the existing [local loader](../device-builder-dev.example.yaml) and its name and friendly name. The root and nested packages all need current Git contents. Check the checkout in the build log. The moving branch can change between fetches. Pin **all** nested package and external component refs for a reproducible rebuild, or retain the working binaries.
3. Validate and compile the loader with ESPHome 2026.12.3. A missing relation indicates an old checkout. A missing esp_gap_ble_api.h in a BLE-enabled profile can follow a non-BLE build with a cached IDF component list lacking bt. Recompile the affected profile to regenerate the component list from the configured project. If necessary use an isolated fresh ESPHome cache for that profile. Keep BLE enabled.
4. After an authorized OTA, check changing CAN ticks, zero application TX, normal thermostat operation, live feedback and all five heartbeat states. Check collector progress across an hour boundary. Capture ring overwrites are expected when the bounded ring rolls. They do not count dropped CAN frames.
5. For rollback use the saved OTA image or recover by USB with the matching factory image. Keep the same device identity. Rolling back only the outer loader cannot roll back nested dev packages. No existing entity was renamed for the operating counters. Code 3 now displays a candidate label. Update automations that compared the old text literally.

## Dashboard and accounting

The [three-view dashboard](dashboard.yaml) uses example IDs derived from ESPHome subdevice names. Compare each entity with your Home Assistant registry before importing. Older names and new names can coexist on the same device. Match domain, device and full measurement name individually. Avoid global prefix replacements. Keep installation-specific IDs and state exports private.

In a dedicated dashboard, back up the current raw configuration. Open Edit dashboard, then Raw configuration editor, replace the full YAML and save. Restore the backup to undo. No firmware update or entity renaming is needed.

A missing entity indicates a registry mismatch. An unknown state can mean a structured report or cycle has yet to arrive. Compare Profile Coverage and Structured Data Status before interpreting setpoints, mode or alarms. A fresh report for one root does not guarantee a complete profile. Zone airflow is a percentage.

The [inventory](entities.csv) maps source names, domains, device IDs, units, visibility and statistics. Empty device IDs refer to bridge buttons. Regenerate with `python tools/trane_inventory.py`. There are 333 normal declarations plus 39 raw debug additions. No custom cards are needed.

Read Observed Operation alongside System Demand Stage. The latter is the last structured report and may predate a transition. The independent indoor candidate follows byte 4 of 0x200. Code 3 preparation, fan-stop candidate, recovery and interrupted shutdown are inferred sequences. The instantaneous Defrost Phase Candidate can also identify a stop already underway at boot. Completed counts require observation of running fan, stop and restart with continuing motion. No fixed duration cap is applied. Lost continuity is recorded separately. Blower-only motion can include overrun or a heating transition.

| Quantity | Inclusion rule |
|---|---|
| Compressor starts and cycles | Fresh below-to-at-least-1 RPS edge. A carry-in contributes running samples but cannot create a complete cycle. Last and current durations omit unobserved edges. Time since completion becomes unknown across a gap. |
| Runtime | Both consecutive samples must qualify and be at most 5 s apart. Unsigned tick deltas cover normal rollover. The seven 0x384 intervals above this limit need not all be bus outages. |
| Heating and cooling | Both endpoints have running compressor and matching request code 2 or 1. Code 3 and transitions remain separate. Mean speed weights running samples by elapsed time. |
| Indoor heat | Separate 0x200 code 1 and 4 demand time. Includes overlap with heat pump. A blower by itself cannot establish electric heating. |
| Stage diagnostics | Ten optional counters require running blower with the same recent structured stage, expiring 60 s after C. Sparse change-only reports make these partial coverage metrics. |
| Stator | Enable time and starts use 0x282. Completed enable cycles also require a nonzero 0x390 level. These counts do not enforce the stricter historical phase-current and stationary criteria. |
| Energy | Trapezoids between valid 0x38C.f1 outdoor input or 0x320.f0 blower samples only. Each has its own coverage seconds. Gaps over 5 s, invalid readings and observed network resets split integration. Compressor and stator loads overlap outdoor input. Never add them again. No strip-heater energy is estimated. |

Totals use RAM and restart with ESP boot. Use HA Recorder and total_increasing statistics for long-term deltas. For daily reporting use a daily utility meter per observed-energy source, with HA local time. Compare coverage against the actual day length. HA disconnection across a bridge reboot can lose unpublished increments. These are partial operational estimates. No flash checkpoint or synchronized equipment clock is assumed.

## Alerts and service checks

An unavailable operating state calls for checking feedback age, power coverage, CAN frames, collector health and the five optional node states. Heartbeats expire after 16 s. NMT resets, boot reports, last boot node and exact WWDTReset messages are separate observations. One boot report could be normal startup. See the [November 14 timeline](evidence/2026-11-15/four-day-heating-node3-reset-defrost.md). Keep Active Alarm 1 and 2, origin/level, outdoor code and HA history. These are the last observed slots. A complete OEM history, code descriptions and unambiguous attribution require additional evidence.

DebugUI raw counts, report interval and exact 516096 decreases belong to the stock message stream. ESP Bridge Free Heap, Max Free Heap Block and Reset Reason belong to the bridge. Raw messages and exports can include identifying information. Keep them private.

## Control qualification

| Path | Implemented boundary | Remaining proof |
|---|---|---|
| Zone 1 setpoint pair | 18 historical stock writes. HoldType 1, Source 1 only. Global and setpoint gates, range and deadband checks. | Simultaneous UX360 change, matching SpOverride readback, expiry and cancellation on the installed system. |
| Indoor fan | Independent opt-in gate. Enable 0/1 and percent 50/100. Corrected closing braces match the four Technician envelopes. | Matching IndoorSettings.Update and equipment response, coexistence and timeout recovery. |
| Mode, profile, raw JSON | Typed validation where present, generic writer always blocks. | Complete originating requests, responses and readbacks for each family. |
| Scheduling, other holds, stages, valve, defrost and mitigation | No qualified application writer. | Receive-only observation. Preserve all safety functions. |

The two guarded paths serialize block downloads, enforce quiet time and check server responses. A standalone three-digit Ack on 0x641 is considered only while pending. A 200 acknowledges processing. It has no transaction ID and cannot prove physical effect or exclude a concurrent identical stock acknowledgement. Observe readback independently. Missing ACK, abort or reset must not cause automatic reissue. Do not use the diagnostic counters to authorize writes.

## Matching Technician screenshots to passive data

The September 17 conversation retained these earlier upstairs screen readings. The original image time is unknown. Use them as reference values only. See [wire evidence](TELEMETRY.md) for field confidence.

| Technician reading | Passive comparison |
| --- | --- |
| 803 CFM | Compare with 0x281 target and 0x2D0 limit during a ramp. Neither establishes delivered airflow. |
| 529 RPM, 77 W, 0.124 inWC | Compare 0x318 u16 offset 4, 0x320 float 0 and 0x310 float 0 together. |
| Indoor EEV 181/500, outdoor EEV 378 | Test indoor 0x200 u16 offset 0. Outdoor position remains open. |
| Suction 121 psi, liquid 240 psi, suction line 69.5 °F | Compare both 0x383 floats and 0x382 float 0. Pressure reference remains open. |
| Subcooling 20.7–21 °F, A2L Sensor 1 NOT ALARMED | No independent subcooling validation or alarm bit assignment from this snapshot. |

For new observations, send overlapping Monitor screenshots with units and the phone clock visible. Keep the original filenames or supply date, local time and time zone once per set. Two ordinary operating points such as steady running and coast-down are useful. No service commands are needed. Redact identifiers. An HA entity list establishes labels only.

For analysis, convert each screenshot time to UTC and use host_ts from the corresponding hourly files. Include adjacent hours at boundaries. For minute-only times inspect the entire minute plus a margin for display lag. Compare joint ranges and transitions, split at reconnects or tick resets, and report ambiguous windows. Require repeated agreement under changing load before promoting a field. Keep private images and raw logs out of Git.

## Next physical evidence

1. Synchronize Technician Monitor and passive capture during ordinary ID1, ID2, combined and defrost recovery. Compare 0x200 byte 4 against independently displayed demand and separately metered strip consumption.
2. Pair Technician pressures with 0x383 at equalization and under load. Record units, gauge reference, line temperatures and timestamps. Until scaling and reference are independently verified, keep pressure values raw. Legacy psi metadata is provisional. R-454B vapor superheat requires dew temperature and liquid subcooling requires bubble temperature at the matching absolute pressure. Indoor Superheat currently means the 0x300 temperature difference only.
3. Pair delivered CFM, static, RPM, EEV position, current and fan request with changing load. Existing airflow target and limit values cannot establish actual CFM.
4. Record routine CNT09525 identity, firmware, health and sensor availability together with Technician monitor identifiers Y, AE and AF. Require independently labeled concentration and units, origin and an OEM diagnostic state before assigning any node or alarm. No simulated leaks, forced failures or mitigation commands.
5. Measure queue loss, API reconnects, free heap and largest block over a multi-day bridge run. Retain an independent capture for comparison. Qualify any future control on a separate supervised test installation.

## Year-end changes

The two Indoor Stage 2 With Request Time counters split observed code 4 time by 0x281 request mode 2 (heating) and 3 (defrost-related request). Each interval needs the same fresh mode and demand at both endpoints. Missing, changing and other modes are omitted. These are subsets of stage 2 time and must not be added to it. A code 3 request can include preparation and recovery. The [four-day replay](evidence/2026-12-31/replay.md) shows stage 2 with continuous outdoor fan operation.

Observed Operation now retains indoor demand when stator and blower overlap. Check text comparisons in automations for Indoor 1 demand + stator and Indoor 2 demand + stator. Existing IDs and write permissions are unchanged. Refresh the dashboard example separately from the OTA. Collector v3 is independent of firmware and requires an explicit [upgrade](collector.md#upgrade-status-and-export) on an existing v2 host.
