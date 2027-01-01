from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import trane_capture_analyzer as analyzer


class HeatingTests(unittest.TestCase):
    def test_december_rollover(self):
        def period(a, b):
            frames = [analyzer.Frame(i, "S", t, 0x281, 8, bytes(8)) for i, t in enumerate((a, b))]
            return analyzer.id_summary(frames)[0]["median_period_s"]
        self.assertEqual(period(4294967125, 26), 0.197)
        self.assertIsNone(period(550000, 10))

    @unittest.skipUnless(shutil.which("g++"), "needs a C++ compiler")
    def test_passive_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "observer"
            subprocess.run(["g++", "-std=c++17", "-Wall", "-Werror", "-I",
                            str(ROOT / "components/trane_bus"), "-x", "c++", "-", "-o", str(binary)],
                           input=FIXTURE, text=True, check=True)
            subprocess.run([binary], check=True)


FIXTURE = r"""
#include "heating_observer.h"
#include <cassert>
using esphome::trane_bus::HeatingObserver;
struct Bus {
  float flag=0, mode=3, speed=40, fan=0, blower=600;
  float get_last_byte_or_nan(int id, int offset) const {
    return id == 0x282 ? 1 : offset == 4 ? flag : mode;
  }
  float get_last_float_le_or_nan(int, int) const { return speed; }
  float get_last_u16_le_or_nan(int id, int) const { return id == 0x318 ? blower : fan; }
};
int main() {
  HeatingObserver o;
  Bus b;
  assert(o.phase(b,0) == "Unavailable");
  for (int id : {0x281,0x282,0x318,0x384}) o.observe(id,4294967125U);
  assert(o.phase(b,26) == "Defrost candidate");
  assert(o.phase(b,10000) == "Unavailable");
  // Continued feedback throughout the long December 11 stop.
  for (unsigned t=0; t<486000; t+=2000) {
    for (int id : {0x281,0x282,0x318,0x384}) o.observe(id,t);
    assert(o.phase(b,t) == "Defrost candidate");
  }
  b.blower=0;
  assert(o.phase(b,485000) == "Motion unconfirmed");
  b.mode=0;
  assert(o.phase(b,485000) == "Low flag during idle request");
  b.speed=0; b.blower=610;
  assert(o.stator_state(b,485000) == "Stationary outdoor with blower");
  b.mode=11;
  assert(o.phase(b,485000) == "Unknown request");
  b.speed=NAN;
  assert(o.phase(b,485000) == "Unavailable");
  assert(o.demand("ID Stage 2") == "Indoor only 2");
  assert(o.demand("HP2+ID1") == "Heat pump 2 + indoor 1");
  assert(o.demand("HP2+ID9") == "Unknown");
}
"""
