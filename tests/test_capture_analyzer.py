import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import trane_capture_analyzer as analyzer


class CaptureAnalyzerTests(unittest.TestCase):
    def test_parse_and_typed_words(self):
        lines = [
            "[00:00:00.000][I][trane_wire]: TRANE_CAN_LIVE,S,1000,281,8,0603F40100006401",
            "[00:00:00.100][I][trane_wire]: TRANE_CAN_LIVE,S,1100,4B1,4,3E38AC6A",
        ]
        frames = analyzer.parse_frames(lines)
        self.assertEqual(len(frames), 2)
        self.assertEqual(analyzer.u16_le(frames[0].data, 0), 774)
        self.assertEqual(analyzer.u16_le(frames[0].data, 2), 500)
        self.assertEqual(analyzer.u16_le(frames[0].data, 6), 356)
        ranges = analyzer.typed_ranges(frames)
        self.assertEqual(ranges["0x281"]["byte_6"]["last"], 100)
        self.assertEqual(ranges["0x281"]["byte_7"]["last"], 1)
        self.assertEqual(analyzer.u32_le(frames[1].data, 0), 1789671486)

    def test_short_641_ack_reassembly(self):
        lines = [
            "TRANE_CAN_LIVE,S,1000,641,8,210A30000E000000",
            "TRANE_CAN_LIVE,S,1001,641,8,007B2241636B223A",
            "TRANE_CAN_LIVE,S,1002,641,8,1122323030227D00",
        ]
        frames = analyzer.parse_frames(lines)
        messages = analyzer.reassemble_json(frames)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["can_id"], "0x641")
        self.assertEqual(messages[0]["json"], {"Ack": "200"})

    def test_nov14_stale_segmented_mailbox_recovers_raw_reset_reason(self):
        # Captured Nov 14: abandoned segmented ACK followed by the complete
        # raw-only RC block download after the observed node-3 reset/start.
        lines = [
            "TRANE_CAN_LIVE,S,1049923855,641,8,210A30000E000000",
            "TRANE_CAN_LIVE,S,1049923857,5C1,8,600A300000000000",
            "TRANE_CAN_LIVE,S,1049964076,641,8,C20A300013000000",
            "TRANE_CAN_LIVE,S,1049964175,5C1,8,A00A300003000000",
            "TRANE_CAN_LIVE,S,1049964207,641,8,017B225243223A22",
            "TRANE_CAN_LIVE,S,1049964211,641,8,0257574454526573",
            "TRANE_CAN_LIVE,S,1049964213,641,8,836574227D006573",
            "TRANE_CAN_LIVE,S,1049964215,5C1,8,A203000000000000",
            "TRANE_CAN_LIVE,S,1049964221,641,8,C900000000000000",
            "TRANE_CAN_LIVE,S,1049964224,5C1,8,A100000000000000",
        ]
        frames = analyzer.parse_frames(lines)
        self.assertEqual(
            [row["json"] for row in analyzer.reassemble_json(frames)],
            [{"RC": "WWDTReset"}],
        )

        # A non-mailbox block header must not be accepted by recovery.
        wrong = list(lines)
        wrong[2] = wrong[2].replace("C20A3000", "C20B3000")
        self.assertEqual(analyzer.reassemble_json(analyzer.parse_frames(wrong)), [])

    def test_stale_segmented_mailbox_recovers_next_segmented_ack(self):
        lines = [
            "TRANE_CAN_LIVE,S,1000,641,8,210A30000E000000",
            "TRANE_CAN_LIVE,S,1001,641,8,007B2241636B223A",
            "TRANE_CAN_LIVE,S,2000,641,8,210A30000E000000",
            "TRANE_CAN_LIVE,S,2001,641,8,007B2241636B223A",
            "TRANE_CAN_LIVE,S,2002,641,8,1122323030227D00",
        ]
        self.assertEqual(
            [row["json"] for row in analyzer.reassemble_json(analyzer.parse_frames(lines))],
            [{"Ack": "200"}],
        )

    def test_zone_status_is_canopen_sdo_block_download(self):
        lines = [
            "TRANE_CAN_LIVE,S,1000,649,8,C20A30002E000000",
            "TRANE_CAN_LIVE,S,1002,5C9,8,A00A300007000000",
            "TRANE_CAN_LIVE,S,1005,649,8,017B225A6F6E6553",
            "TRANE_CAN_LIVE,S,1008,649,8,027461747573223A",
            "TRANE_CAN_LIVE,S,1011,649,8,037B225570646174",
            "TRANE_CAN_LIVE,S,1014,649,8,0465223A7B223122",
            "TRANE_CAN_LIVE,S,1017,649,8,053A7B2248223A22",
            "TRANE_CAN_LIVE,S,1020,649,8,0637362E3030227D",
            "TRANE_CAN_LIVE,S,1023,649,8,877D7D7D0030227D",
            "TRANE_CAN_LIVE,S,1026,5C9,8,A207000000000000",
            "TRANE_CAN_LIVE,S,1029,649,8,CD00000000000000",
            "TRANE_CAN_LIVE,S,1032,5C9,8,A100000000000000",
        ]
        frames = analyzer.parse_frames(lines)
        messages = analyzer.reassemble_json(frames)
        self.assertEqual(
            messages[0]["json"],
            {"ZoneStatus": {"Update": {"1": {"H": "76.00"}}}},
        )

        sdo = analyzer.decode_canopen_sdo_transport(frames)
        self.assertEqual(sdo[0]["phase"], "block_download_initiate_request")
        self.assertEqual(sdo[0]["index"], 0x300A)
        self.assertEqual(sdo[0]["subindex"], 0)
        self.assertEqual(sdo[0]["size"], 46)
        self.assertTrue(sdo[0]["trane_json_object"])

        init_rsp = next(row for row in sdo if row["phase"] == "block_download_initiate_response")
        self.assertEqual(init_rsp["block_size"], 7)
        self.assertTrue(init_rsp["trane_json_object"])

        segments = [row for row in sdo if row["phase"] == "block_download_segment"]
        self.assertEqual([row["sequence"] for row in segments], list(range(1, 8)))
        self.assertFalse(any(row["last"] for row in segments[:-1]))
        self.assertTrue(segments[-1]["last"])

        block_ack = next(row for row in sdo if row["phase"] == "block_download_subblock_response")
        self.assertEqual(block_ack["ack_sequence"], 7)

        end_req = next(row for row in sdo if row["phase"] == "block_download_end_request")
        self.assertEqual(end_req["unused_bytes"], 3)
        self.assertEqual(sdo[-1]["phase"], "block_download_end_response")

    def test_block_download_reassembly_resets_sequence_after_a2(self):
        payload = '{"Long":"abcdefghijklmnop"}'
        wire = payload.encode() + b"\x00"
        # Use exact hex records so the fixture mirrors a captured CAN log.
        lines = [
            "TRANE_CAN_LIVE,S,1000,649,8,"
            + (bytes([0xC2, 0x0A, 0x30, 0x00]) + len(wire).to_bytes(4, "little")).hex(),
            "TRANE_CAN_LIVE,S,1001,5C9,8,A00A300002000000",
        ]

        offset = 0
        tick = 1002
        # First negotiated sub-block: sequence 1,2, neither marked final.
        for seq in (1, 2):
            chunk = wire[offset : offset + 7]
            offset += len(chunk)
            lines.append(
                f"TRANE_CAN_LIVE,S,{tick},649,8,"
                + (bytes([seq]) + chunk.ljust(7, b"\x00")).hex()
            )
            tick += 1
        lines.append(
            f"TRANE_CAN_LIVE,S,{tick},5C9,8,A202020000000000"
        )
        tick += 1

        # Server ACK restarts the next sub-block sequence at 1.
        seq = 1
        while offset < len(wire):
            chunk = wire[offset : offset + 7]
            offset += len(chunk)
            last = offset >= len(wire)
            marker = seq | (0x80 if last else 0)
            lines.append(
                f"TRANE_CAN_LIVE,S,{tick},649,8,"
                + (bytes([marker]) + chunk.ljust(7, b"\x00")).hex()
            )
            tick += 1
            seq += 1

        frames = analyzer.parse_frames(lines)
        messages = analyzer.reassemble_json(frames)
        self.assertEqual([row["json"] for row in messages], [{"Long": "abcdefghijklmnop"}])

    def test_block_download_exact_length_without_trailing_nul(self):
        for heap_remaining in (
            "33054720", "32538624", "32022528", "31506432",
            "30900224", "30384128", "29868032", "29351936",
            "28835840", "28319744", "25624576", "25108480",
            "24592384", "24076288", "23560192", "23044096",
            "22528000", "22011904", "21495808", "20979712",
            "20463616", "19947520", "19431424", "18915328",
            "18399232", "43446272", "42676224", "42160128",
            "41644032", "41127936", "40611840", "40095744", "39579648",
        ):
            payload = (
                f'{{"DebugUI":{{"HiHeapRemaining":"{heap_remaining}"}}}}'
            ).encode()
            self.assertEqual(len(payload), 42)

            lines = [
                "TRANE_CAN_LIVE,S,1000,641,8,"
                + (
                    bytes([0xC2, 0x0A, 0x30, 0x00])
                    + len(payload).to_bytes(4, "little")
                ).hex(),
                "TRANE_CAN_LIVE,S,1001,5C1,8,A00A300006000000",
            ]

            offset = 0
            tick = 1002
            seq = 1
            while offset < len(payload):
                chunk = payload[offset : offset + 7]
                offset += len(chunk)
                last = offset >= len(payload)
                marker = seq | (0x80 if last else 0)
                lines.append(
                    f"TRANE_CAN_LIVE,S,{tick},641,8,"
                    + (bytes([marker]) + chunk.ljust(7, b"\x00")).hex()
                )
                tick += 1
                seq += 1

            lines.extend(
                [
                    f"TRANE_CAN_LIVE,S,{tick},5C1,8,A206000000000000",
                    f"TRANE_CAN_LIVE,S,{tick + 1},641,8,C100000000000000",
                    f"TRANE_CAN_LIVE,S,{tick + 2},5C1,8,A100000000000000",
                ]
            )

            messages = analyzer.reassemble_json(analyzer.parse_frames(lines))
            self.assertEqual(
                [row["json"] for row in messages],
                [{"DebugUI": {"HiHeapRemaining": heap_remaining}}],
            )

    def test_oct10_captured_stock_setpoint_block_sdo(self):
        # Byte-for-byte 0x641/0x5C1 October 10 UX360 SpOverride.Put transfer.
        # The final A2 acknowledges sequence 12 with byte2=0; a continuation
        # block size is not required when this is the final block.
        lines = [
            "TRANE_CAN_LIVE,S,1000,641,8,C20A300051000000",
            "TRANE_CAN_LIVE,S,1001,5C1,8,A00A30000C000000",
            "TRANE_CAN_LIVE,S,1002,641,8,017B2253704F7665",
            "TRANE_CAN_LIVE,S,1003,641,8,027272696465223A",
            "TRANE_CAN_LIVE,S,1004,641,8,037B22507574223A",
            "TRANE_CAN_LIVE,S,1005,641,8,047B2231223A7B22",
            "TRANE_CAN_LIVE,S,1006,641,8,05437370223A2237",
            "TRANE_CAN_LIVE,S,1007,641,8,0637222C22487370",
            "TRANE_CAN_LIVE,S,1008,641,8,07223A223632222C",
            "TRANE_CAN_LIVE,S,1009,641,8,0822486F6C645479",
            "TRANE_CAN_LIVE,S,1010,641,8,097065223A223122",
            "TRANE_CAN_LIVE,S,1011,641,8,0A2C22536F757263",
            "TRANE_CAN_LIVE,S,1012,641,8,0B65223A2231227D",
            "TRANE_CAN_LIVE,S,1013,641,8,8C7D7D7D0031227D",
            "TRANE_CAN_LIVE,S,1014,5C1,8,A20C000000000000",
            "TRANE_CAN_LIVE,S,1015,641,8,CD00000000000000",
            "TRANE_CAN_LIVE,S,1016,5C1,8,A100000000000000",
        ]
        frames = analyzer.parse_frames(lines)
        messages = analyzer.reassemble_json(frames)
        self.assertEqual(
            [message["json"] for message in messages],
            [
                {
                    "SpOverride": {
                        "Put": {
                            "1": {
                                "Csp": "77",
                                "Hsp": "62",
                                "HoldType": "1",
                                "Source": "1",
                            }
                        }
                    }
                }
            ],
        )
        self.assertEqual(
            list(messages[0]["json"]["SpOverride"]["Put"]["1"]),
            ["Csp", "Hsp", "HoldType", "Source"],
        )
        transport = analyzer.decode_canopen_sdo_transport(frames)
        initiate = next(
            row for row in transport if row["phase"] == "block_download_initiate_request"
        )
        self.assertEqual(initiate["size"], 81)
        ack = next(
            row for row in transport if row["phase"] == "block_download_subblock_response"
        )
        self.assertEqual(ack["ack_sequence"], 12)
        self.assertEqual(transport[-1]["phase"], "block_download_end_response")

    def test_oct11_captured_stock_setpoint_block_sdo(self):
        # October 11 UX360 wire bytes: seventh stock zone-1 override.
        # Final A2 sequence 12 has zero continuation size, which is valid
        # because this block fully completes the transfer.
        lines = [
            "TRANE_CAN_LIVE,S,1000,641,8,C20A300051000000",
            "TRANE_CAN_LIVE,S,1001,5C1,8,A00A30000C000000",
            "TRANE_CAN_LIVE,S,1002,641,8,017B2253704F7665",
            "TRANE_CAN_LIVE,S,1003,641,8,027272696465223A",
            "TRANE_CAN_LIVE,S,1004,641,8,037B22507574223A",
            "TRANE_CAN_LIVE,S,1005,641,8,047B2231223A7B22",
            "TRANE_CAN_LIVE,S,1006,641,8,05437370223A2237",
            "TRANE_CAN_LIVE,S,1007,641,8,0638222C22487370",
            "TRANE_CAN_LIVE,S,1008,641,8,07223A223632222C",
            "TRANE_CAN_LIVE,S,1009,641,8,0822486F6C645479",
            "TRANE_CAN_LIVE,S,1010,641,8,097065223A223122",
            "TRANE_CAN_LIVE,S,1011,641,8,0A2C22536F757263",
            "TRANE_CAN_LIVE,S,1012,641,8,0B65223A2231227D",
            "TRANE_CAN_LIVE,S,1013,641,8,8C7D7D7D0031227D",
            "TRANE_CAN_LIVE,S,1014,5C1,8,A20C000000000000",
            "TRANE_CAN_LIVE,S,1015,641,8,CD00000000000000",
            "TRANE_CAN_LIVE,S,1016,5C1,8,A100000000000000",
        ]
        frames = analyzer.parse_frames(lines)
        messages = analyzer.reassemble_json(frames)
        self.assertEqual(
            [message["json"] for message in messages],
            [{"SpOverride": {"Put": {"1": {
                "Csp": "78", "Hsp": "62", "HoldType": "1", "Source": "1",
            }}}}],
        )
        transport = analyzer.decode_canopen_sdo_transport(frames)
        initiate = next(
            row for row in transport
            if row["phase"] == "block_download_initiate_request"
        )
        self.assertEqual(initiate["size"], 81)
        ack = next(
            row for row in transport
            if row["phase"] == "block_download_subblock_response"
        )
        self.assertEqual(ack["ack_sequence"], 12)
        self.assertEqual(transport[-1]["phase"], "block_download_end_response")

    def test_oct19_stock_heat_setpoint_put_with_68_f(self):
        # Captured October 19 zone-1 stock Put, retaining the actual 68 F
        # heating setpoint and original CANopen block sequence.
        hex_frames = [
            ("641", "C20A300051000000"),
            ("5C1", "A00A30000C000000"),
            ("641", "017B2253704F7665"),
            ("641", "027272696465223A"),
            ("641", "037B22507574223A"),
            ("641", "047B2231223A7B22"),
            ("641", "05437370223A2237"),
            ("641", "0638222C22487370"),
            ("641", "07223A223638222C"),
            ("641", "0822486F6C645479"),
            ("641", "097065223A223122"),
            ("641", "0A2C22536F757263"),
            ("641", "0B65223A2231227D"),
            ("641", "8C7D7D7D0031227D"),
            ("5C1", "A20C000000000000"),
            ("641", "CD00000000000000"),
            ("5C1", "A100000000000000"),
        ]
        lines = [
            f"TRANE_CAN_LIVE,S,{1000+i},{canid},8,{payload}"
            for i, (canid, payload) in enumerate(hex_frames)
        ]
        frames = analyzer.parse_frames(lines)
        messages = analyzer.reassemble_json(frames)
        self.assertEqual(
            [m["json"] for m in messages],
            [{"SpOverride": {"Put": {"1": {
                "Csp": "78", "Hsp": "68", "HoldType": "1", "Source": "1",
            }}}}],
        )
        transport = analyzer.decode_canopen_sdo_transport(frames)
        self.assertEqual(
            next(e["size"] for e in transport if e["phase"] == "block_download_initiate_request"), 81
        )
        self.assertEqual(
            next(e["ack_sequence"] for e in transport if e["phase"] == "block_download_subblock_response"), 12
        )
        self.assertEqual(transport[-1]["phase"], "block_download_end_response")

    def test_nov1_stock_timezone_status_is_update_not_put(self):
        # Complete stock 2026-11-01 06:02:39 UTC 0x649/0x5C9 block,
        # followed by its 0x641/0x5C1 application ACK. The request is
        # a received SystemSettings.Update only, never a qualified writer.
        wire = [
            ("649", "C20A30002C000000"),
            ("5C9", "A00A300007000000"),
            ("649", "017B225379737465"),
            ("649", "026D53657474696E"),
            ("649", "036773223A7B2255"),
            ("649", "047064617465223A"),
            ("649", "057B224A223A222D"),
            ("649", "0630353030227D7D"),
            ("649", "877D003030227D7D"),
            ("5C9", "A207000000000000"),
            ("641", "210A30000E000000"),
            ("5C1", "600A300000000000"),
            ("649", "D500000000000000"),
            ("5C9", "A100000000000000"),
            ("641", "007B2241636B223A"),
            ("5C1", "2000000000000000"),
            ("641", "1122323030227D00"),
            ("5C1", "3000000000000000"),
        ]
        lines = [
            f"TRANE_CAN_LIVE,S,{1000+i},{can_id},8,{payload}"
            for i, (can_id, payload) in enumerate(wire)
        ]
        frames = analyzer.parse_frames(lines)
        messages = analyzer.reassemble_json(frames)
        self.assertEqual(
            [m["json"] for m in messages],
            [
                {"SystemSettings": {"Update": {"J": "-0500"}}},
                {"Ack": "200"},
            ],
        )
        self.assertEqual(
            [m["can_id"] for m in messages], ["0x649", "0x641"]
        )
        transport = analyzer.decode_canopen_sdo_transport(frames)
        block = next(
            row for row in transport
            if row["phase"] == "block_download_initiate_request"
        )
        self.assertEqual(block["size"], 44)
        self.assertTrue(any(
            row["phase"] == "block_download_end_response"
            for row in transport
        ))

    def test_segmented_reassembly_honors_unused_final_bytes(self):
        lines = [
            "TRANE_CAN_LIVE,S,1000,641,8,210A30000A000000",
            "TRANE_CAN_LIVE,S,1001,5C1,8,600A300000000000",
            "TRANE_CAN_LIVE,S,1002,641,8,007B2241223A2242",
            "TRANE_CAN_LIVE,S,1003,5C1,8,2000000000000000",
            "TRANE_CAN_LIVE,S,1004,641,8,19227D00AABBCCDD",
            "TRANE_CAN_LIVE,S,1005,5C1,8,3000000000000000",
        ]
        messages = analyzer.reassemble_json(analyzer.parse_frames(lines))
        self.assertEqual([row["json"] for row in messages], [{"A": "B"}])

    def test_non_300a_sdo_does_not_enter_json_reassembler(self):
        lines = [
            # Same SDO shape but object 0x300B:00 instead of Trane mailbox 0x300A:00.
            "TRANE_CAN_LIVE,S,1000,649,8,C20B30000A000000",
            "TRANE_CAN_LIVE,S,1001,5C9,8,A00B300002000000",
            "TRANE_CAN_LIVE,S,1002,649,8,817B2241223A2242",
        ]
        frames = analyzer.parse_frames(lines)
        self.assertEqual(analyzer.reassemble_json(frames), [])
        events = analyzer.decode_canopen_sdo_transport(frames)
        self.assertFalse(events[0]["trane_json_object"])

    def test_short_ack_is_canopen_sdo_segmented_download(self):
        lines = [
            "TRANE_CAN_LIVE,S,1000,641,8,210A30000E000000",
            "TRANE_CAN_LIVE,S,1002,5C1,8,600A300000000000",
            "TRANE_CAN_LIVE,S,1004,641,8,007B2241636B223A",
            "TRANE_CAN_LIVE,S,1006,5C1,8,2000000000000000",
            "TRANE_CAN_LIVE,S,1008,641,8,1122323030227D00",
            "TRANE_CAN_LIVE,S,1010,5C1,8,3000000000000000",
        ]
        sdo = analyzer.decode_canopen_sdo_transport(analyzer.parse_frames(lines))
        self.assertEqual(
            [row["phase"] for row in sdo],
            [
                "segmented_download_initiate_request",
                "segmented_download_initiate_response",
                "segmented_download_segment",
                "segmented_download_segment_response",
                "segmented_download_segment",
                "segmented_download_segment_response",
            ],
        )
        self.assertEqual(sdo[0]["index"], 0x300A)
        self.assertEqual(sdo[0]["subindex"], 0)
        self.assertEqual(sdo[0]["size"], 14)
        self.assertTrue(sdo[0]["trane_json_object"])
        self.assertFalse(sdo[2]["toggle"])
        self.assertFalse(sdo[2]["last"])
        self.assertTrue(sdo[4]["toggle"])
        self.assertTrue(sdo[4]["last"])

    def test_621_odble_reassembles_as_sdo_json(self):
        lines = [
            "TRANE_CAN_LIVE,S,1000,621,8,C20A300025000000",
            "TRANE_CAN_LIVE,S,1002,5A1,8,A00A300006000000",
            "TRANE_CAN_LIVE,S,1004,621,8,017B224465627567",
            "TRANE_CAN_LIVE,S,1006,621,8,02223A7B224F4442",
            "TRANE_CAN_LIVE,S,1008,621,8,034C45223A224E4F",
            "TRANE_CAN_LIVE,S,1010,621,8,0454414456455254",
            "TRANE_CAN_LIVE,S,1012,621,8,054953494E47227D",
            "TRANE_CAN_LIVE,S,1014,621,8,867D00494E47227D",
            "TRANE_CAN_LIVE,S,1016,5A1,8,A206000000000000",
            "TRANE_CAN_LIVE,S,1018,621,8,D500000000000000",
            "TRANE_CAN_LIVE,S,1020,5A1,8,A100000000000000",
        ]
        frames = analyzer.parse_frames(lines)
        messages = analyzer.reassemble_json(frames)
        self.assertEqual(
            messages[0]["json"],
            {"Debug": {"ODBLE": "NOTADVERTISING"}},
        )
        sdo = analyzer.decode_canopen_sdo_transport(frames)
        self.assertEqual(sdo[0]["index"], 0x300A)
        self.assertTrue(sdo[0]["trane_json_object"])
        self.assertEqual(
            next(row for row in sdo if row["phase"] == "block_download_end_request")["unused_bytes"],
            5,
        )


    def test_technician_auxiliary_sdo_channels_reassemble(self):
        cases = [
            (
                0x611,
                0x591,
                [
                    "C20A30001C000000",
                    "017B2231223A2243",
                    "02222C2233223A7B",
                    "032241636B223A22",
                    "84323030227D7D00",
                    "C100000000000000",
                ],
                ["A00A300004000000", "A204000000000000", "A100000000000000"],
                {"1": "C", "3": {"Ack": "200"}},
            ),
            (
                0x619,
                0x599,
                [
                    "C20A300033000000",
                    "017B2232223A2243",
                    "02222C2233223A7B",
                    "0322426C7565746F",
                    "046F7468436F6E6E",
                    "05656374696F6E52",
                    "0665717565737422",
                    "073A224F4646227D",
                    "887D004F4646227D",
                    "D500000000000000",
                ],
                ["A00A300008000000", "A208000000000000", "A100000000000000"],
                {"2": "C", "3": {"BluetoothConnectionRequest": "OFF"}},
            ),
        ]

        for request_id, response_id, request_data, response_data, expected in cases:
            lines = []
            tick = 1000
            # Interleave enough of the response handshake to mirror the real
            # block-download transaction shape seen in the 2026-09-23 capture.
            lines.append(
                f"TRANE_CAN_LIVE,S,{tick},{request_id:X},8,{request_data[0]}"
            )
            tick += 1
            lines.append(
                f"TRANE_CAN_LIVE,S,{tick},{response_id:X},8,{response_data[0]}"
            )
            tick += 1
            for payload in request_data[1:-1]:
                lines.append(
                    f"TRANE_CAN_LIVE,S,{tick},{request_id:X},8,{payload}"
                )
                tick += 1
            lines.append(
                f"TRANE_CAN_LIVE,S,{tick},{response_id:X},8,{response_data[1]}"
            )
            tick += 1
            lines.append(
                f"TRANE_CAN_LIVE,S,{tick},{request_id:X},8,{request_data[-1]}"
            )
            tick += 1
            lines.append(
                f"TRANE_CAN_LIVE,S,{tick},{response_id:X},8,{response_data[-1]}"
            )

            frames = analyzer.parse_frames(lines)
            messages = analyzer.reassemble_json(frames)
            self.assertEqual(len(messages), 1)
            self.assertEqual(messages[0]["can_id"], f"0x{request_id:03X}")
            self.assertEqual(messages[0]["json"], expected)

            transport = analyzer.decode_canopen_sdo_transport(frames)
            self.assertEqual(transport[0]["response_can_id"], f"0x{response_id:03X}")
            self.assertTrue(transport[0]["trane_json_object"])

        # The mirrored 0x631/0x5B1 and 0x639/0x5B9 pairs use the same standard
        # CANopen SDO spacing and are part of the maintained target map.
        self.assertEqual(analyzer.SDO_REQUEST_TO_RESPONSE[0x631], 0x5B1)
        self.assertEqual(analyzer.SDO_REQUEST_TO_RESPONSE[0x639], 0x5B9)

    def test_canopen_lss_fastscan_initialize_decode(self):
        frames = analyzer.parse_frames(
            ["TRANE_CAN_LIVE,S,1000,7E5,8,5100000000800000"]
        )
        management = analyzer.decode_canopen_management(frames)
        self.assertEqual(len(management["lss"]), 1)
        event = management["lss"][0]
        self.assertEqual(event["direction"], "manager_to_server")
        self.assertEqual(event["service"], "lss_fastscan")
        self.assertEqual(event["phase"], "initialize")
        self.assertEqual(event["id_number"], 0)
        self.assertEqual(event["bit_check"], 0x80)
        self.assertEqual(event["lss_sub"], 0)
        self.assertEqual(event["lss_next"], 0)

    def test_canopen_lss_fastscan_response_decode(self):
        frames = analyzer.parse_frames(
            ["TRANE_CAN_LIVE,S,1000,7E4,8,4F00000000000000"]
        )
        management = analyzer.decode_canopen_management(frames)
        self.assertEqual(len(management["lss"]), 1)
        event = management["lss"][0]
        self.assertEqual(event["direction"], "server_to_manager")
        self.assertEqual(event["service"], "lss_fastscan_response")

    def test_lss_fastscan_session_reconstructs_identity_and_node_assignment(self):
        lines = [
            # Fastscan initialize/reset followed by the final positive bit-0
            # probes for all four Identity Object words.
            "TRANE_CAN_LIVE,S,990,7E5,8,5100000000800000",
            "TRANE_CAN_LIVE,S,991,7E4,8,4F00000000000000",
            "TRANE_CAN_LIVE,S,1000,7E5,8,5101000000000001",
            "TRANE_CAN_LIVE,S,1001,7E4,8,4F00000000000000",
            "TRANE_CAN_LIVE,S,1010,7E5,8,5104000000000102",
            "TRANE_CAN_LIVE,S,1011,7E4,8,4F00000000000000",
            "TRANE_CAN_LIVE,S,1020,7E5,8,5100000000000203",
            "TRANE_CAN_LIVE,S,1021,7E4,8,4F00000000000000",
            "TRANE_CAN_LIVE,S,1030,7E5,8,515F9845C3000304",
            "TRANE_CAN_LIVE,S,1031,7E4,8,4F00000000000000",
            # Configure node ID 3, switch to waiting, then normal NMT startup.
            "TRANE_CAN_LIVE,S,1040,7E5,8,1103010000000000",
            "TRANE_CAN_LIVE,S,1041,7E4,8,1100000000000000",
            "TRANE_CAN_LIVE,S,1050,7E5,8,0400000000000000",
            "TRANE_CAN_LIVE,S,1051,703,1,00",
            "TRANE_CAN_LIVE,S,1052,703,1,7F",
            "TRANE_CAN_LIVE,S,1053,000,2,0103",
            "TRANE_CAN_LIVE,S,1054,703,1,05",
        ]
        frames = analyzer.parse_frames(lines)
        management = analyzer.decode_canopen_management(frames)
        sessions = management["lss_fastscan_sessions"]
        self.assertEqual(len(sessions), 1)
        session = sessions[0]
        self.assertEqual(
            session["identity_u32"],
            {
                "vendor_id": 1,
                "product_code": 4,
                "revision_number": 0,
                "serial_number": 0xC345985F,
            },
        )
        self.assertEqual(session["identity_hex"]["serial_number"], "0xC345985F")
        self.assertEqual(session["assigned_node_id"], 3)
        self.assertTrue(session["configure_success"])
        self.assertEqual(session["switch_state"], "waiting")
        self.assertEqual(session["nmt_command"], "start_remote_node")
        self.assertEqual(
            [row["state"] for row in session["node_state_sequence"]],
            ["boot-up", "pre-operational", "operational"],
        )

    def test_canopen_heartbeat_state_decode(self):
        frames = analyzer.parse_frames(
            [
                "TRANE_CAN_LIVE,S,1000,701,1,05",
                "TRANE_CAN_LIVE,S,1100,703,1,7F",
            ]
        )
        management = analyzer.decode_canopen_management(frames)
        self.assertEqual(
            [(row["node_id"], row["state"]) for row in management["heartbeats_latest"]],
            [(1, "operational"), (3, "pre-operational")],
        )

    def test_malformed_short_record_is_ignored(self):
        frames = analyzer.parse_frames(
            ["TRANE_CAN_LIVE,S,1000,281,8,0603F401"]
        )
        self.assertEqual(frames, [])

    def test_report_is_json_serializable(self):
        frames = analyzer.parse_frames(
            ["TRANE_CAN_LIVE,S,1000,490,5,00009C4236"]
        )
        report = analyzer.analyze(frames)
        encoded = json.dumps(report)
        self.assertIn('"0x490"', encoded)
        self.assertIn('"canopen_management"', encoded)
        self.assertIn('"canopen_sdo_transport"', encoded)
        self.assertEqual(report["unique_standard_ids"], 1)


if __name__ == "__main__":
    unittest.main()
