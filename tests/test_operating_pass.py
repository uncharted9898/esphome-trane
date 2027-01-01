from pathlib import Path
import csv
import json
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUS = ROOT / "components/trane_bus"
sys.path.insert(0, str(ROOT / "tools"))
from trane_capture_analyzer import Frame, reassemble_json


def segmented(payload, tick=0):
    yield Frame(0, "S", tick, 0x649, 8, b"\x21\x0a\x30\0" + len(payload).to_bytes(4, "little"))
    for i in range(0, len(payload), 7):
        chunk = payload[i:i+7]
        marker = ((i//7 % 2) << 4) | (i+7 >= len(payload)) | ((7-len(chunk)) << 1)
        yield Frame(i+1, "S", tick+i, 0x649, 8, bytes([marker]) + chunk.ljust(7, b"\0"))


class OperatingTests(unittest.TestCase):
    def test_split_and_timeout(self):
        for root in ("WifiList", "Schedule"):
            data = json.dumps({root: "x" * 2700}, separators=(",", ":")).encode()
            first = list(segmented(data[:2048]))
            result = reassemble_json(first + list(segmented(data[2048:], 2200)))
            self.assertEqual([x["json"] for x in result], [json.loads(data)])
            self.assertEqual(reassemble_json(first + list(segmented(data[2048:], 8000))), [])

    def test_fan_envelopes_match_technician(self):
        src = (BUS / "trane_bus.cpp").read_text()
        templates = [json.loads(x.strip().rstrip(",")) for x in src.splitlines()
                     if x.strip().startswith('"{') and "IndoorSettings" in x]
        self.assertEqual(len(templates), 2)
        for fmt, key, values in zip(templates, "AC", [(0, 1), (50, 100)]):
            for val in values:
                self.assertEqual(json.loads(fmt % val), {"IndoorSettings": {"Put": {"1": {key: str(val)}}}})

    def test_evidence(self):
        root = ROOT / "docs/evidence/2026-12-23"
        def rows(name):
            with (root / (name+".csv")).open() as stream:
                return list(csv.DictReader(stream))
        for column, expected in zip(("frames", "collector", "windows", "cycles", "code3", "no_nul"),
                                    (23561202, 12007, 23, 156, 8, 7)):
            self.assertEqual(sum(int(x[column]) for x in rows("daily")), expected)
        self.assertEqual(len(rows("runs")), 23)
        self.assertEqual(sum(x["motion"] == "False" for x in rows("cycles")), 151)
        self.assertEqual(sum(bool(x["back"]) for x in rows("events")), 7)
        self.assertEqual(sum(x["reported"] == "ID Stage 2" for x in rows("stages")), 15)
        self.assertEqual(len(rows("stage_summary")), 8)
        heap = [int(x["HiHeapRemaining"]) for x in rows("heap")]
        self.assertEqual([a-b for a,b in zip(heap, heap[1:])], [516096]*6)

    def test_native(self):
        # Compile the production receive and ACK handlers with only platform logging stubbed.
        header = (BUS / "trane_bus.h").read_text()
        cpp = (BUS / "trane_bus.cpp").read_text()
        def section(text, start, end):
            return text[text.index(start):text.index(end, text.index(start))]
        source = HARNESS.replace("/*state*/", section(header, "  struct SegmentedRxState", "  struct BlockSdoTxState"))
        source = source.replace("/*rx*/", section(cpp, "bool TraneBus::feed_segmented_json_", "void TraneBus::remember_json_snapshot_"))
        source = source.replace("/*ack*/", section(cpp, "void TraneBus::handle_641_message_", "void TraneBus::clear_pending_ack_"))
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "observer"
            subprocess.run(["g++", "-std=c++20", "-Wall", "-Werror", "-O2", "-I", str(BUS),
                            "-x", "c++", "-", "-o", str(exe)], input=source, text=True, check=True)
            subprocess.run([exe], check=True)


HARNESS = r"""
#include "operation.h"
#include <cassert>
#include <span>
#include <vector>
#define ESP_LOGI(...)
#define ESP_LOGW(...)
using namespace esphome::trane_bus;
using RxBytes = std::span<const uint8_t>;
constexpr size_t MAX_RX_JSON_PAYLOAD = 4096;
struct TraneBus {
  /*state*/
  int rx_transport_errors_{}, ack_ok_{}, ack_error_{};
  bool pending_ack_ = true;
  void clear_pending_ack_() {pending_ack_ = false;}
  void handle_641_message_(const std::string &);
  bool feed_segmented_json_(SegmentedRxState &, RxBytes, std::string &);
  void feed_sdo_json_response_(SegmentedRxState &, RxBytes);
};
/*rx*/
/*ack*/
int main() {
  Operation o;
  auto step = [&](uint32_t t, int mode, int flag, int rpm, int speed=41, bool blower=true) {
    o.request={true,t}; o.mode=mode; o.flag=flag;
    o.blower.update(t,true,blower);
    o.outdoor(t,speed,rpm);
  };
  step(0,2,1,800);
  step(1000,3,1,800);
  for(unsigned t=3000;t<30000;t+=2000) step(t,3,0,800);
  for(unsigned t=30000;t<515478;t+=2000) step(t,3,0,0);
  step(515478,3,0,800);
  assert(o.completed==1 && o.last_defrost==485478 && o.state(515478)=="Recovery");
  for(unsigned t=517000;t<537057;t+=2000) step(t,3,t>529000,800);
  step(537057,2,1,800);
  assert(o.state(537057)=="Heat pump heating");
  step(540000,3,1,800);
  step(542000,3,0,0);
  step(544000,0,0,0,0,false);
  for(unsigned t=546000;t<1308847;t+=2000) step(t,0,0,0,0,false);
  assert(o.interrupted==1 && o.completed==1 && o.state(1308846)=="Interrupted / shutdown");
  assert(o.state(1400000)=="Unavailable");
  o.indoor(0,1);
  o.indoor(2000,1);
  o.indoor(4000,4);
  o.indoor(6100,4);
  assert(o.indoor1==2000 && o.indoor2==2100 && o.indoor_state(6200)=="Indoor 2");
  o.indoor(6200,2);
  assert(o.indoor_state(6300)=="Unavailable");
  o.indoor(7000,4);
  o.indoor(13000,4);
  assert(o.indoor2==2100 && o.indoor_state(19000)=="Unavailable");
  // Dec 31: high-speed HP2+ID2 with uninterrupted outdoor fan, no code 3.
  Operation dual;
  dual.demand("HP2+ID2", 0);
  for (unsigned t=0; t<=240000; t+=2000) {
    dual.request={true,t}; dual.mode=2; dual.flag=1;
    dual.indoor(t,4);
    dual.blower.update(t,true,true);
    dual.outdoor(t,84,1068);
  }
  assert(dual.indoor2_heat==240000 && !dual.indoor2_code3 && !dual.completed);
  assert(dual.state(240000)=="Heat pump + indoor 2 demand");
  dual.request={true,242000}; dual.mode=3;
  dual.indoor(242000,4);
  dual.indoor(244000,4);
  assert(dual.indoor2_code3==2000 && dual.indoor2_heat==240000);
  dual.indoor(249000,4);  // request stale
  assert(dual.indoor2_code3==2000);
  struct Sample {
    float get_last_byte_or_nan(int,int offset) const { return offset==7 ? 3 : 0; }
    float get_last_float_le_or_nan(int,int) const { return 42; }
    float get_last_u16_le_or_nan(int,int) const { return 600; }
    int get_last_can_dlc(int) const { return 8; }
  } sample;
  dual.active=true;
  dual.receive(sample,0x281,249000);
  assert(!dual.active && dual.lost==1);
  dual.active=true;
  dual.receive(sample,0x318,249000);
  assert(!dual.active && dual.lost==2);
  dual.mode=0; dual.flag=1; dual.indoor(249000,4);
  dual.stator.update(249000,true,true);
  dual.outdoor(249000,0,0);
  assert(dual.state(249000)=="Indoor 2 demand + stator");
  Operation::Motion m;
  m.update(0xffffff00,true,false);
  m.update(0xfffffff0,true,true);
  m.update(16,true,true);
  m.update(200,true,false);
  assert(m.starts==1 && m.last==32 && m.runtime==32);
  m.update(8000,true,true);
  assert(m.starts==1 && m.gaps==1 && !m.has_last);
  Operation::Meter meter;
  for(unsigned t=0;t<=3600000;t+=3000) meter.update(t,1000);
  meter.update(3603000,65535);
  meter.update(3606000,1000);
  meter.update(3615000,1000);
  assert(meter.kwh()==1 && meter.covered==3600000);
  TraneBus bus;
  bus.handle_641_message_(R"({"Other":{"Ack":"200"}})");
  bus.handle_641_message_(R"({"Ack":"2000"})");
  assert(bus.pending_ack_);
  bus.handle_641_message_(R"({"Ack":"200"})");
  assert(!bus.pending_ack_ && bus.ack_ok_==1);
  TraneBus::SegmentedRxState rx;
  std::string out;
  auto feed = [&](std::vector<uint8_t> data){return bus.feed_segmented_json_(rx,data,out);};
  for(int i=0;i<10000;i++) {
    assert(!feed({0x21,10,48,0,20,0,0,0}));
    assert(!feed({0xC2,10,48,0,19,0,0,0}));
    assert(!feed({1,'{','"', 'R','C','"',':','"'}));
    assert(!feed({2,'W','W','D','T','R','e','s'}));
    assert(feed({0x83,'e','t','"','}',0,0,0}));
    assert(out==R"({"RC":"WWDTReset"})");
  }
  assert(bus.rx_transport_errors_==10000);
  feed({0xC2,10,48,0,42,0,0,0});
  feed({0x21,10,48,0,12,0,0,0});
  assert(!rx.expected_len);
}
"""
