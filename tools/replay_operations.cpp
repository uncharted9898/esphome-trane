// g++ -std=c++17 -O2 -Icomponents/trane_bus tools/replay_operations.cpp -o /tmp/replay
// Reads little-endian <IHB8s records produced by audit_trane_days.py --frames.
#include "operation.h"
#include <cstdio>
#include <cstddef>
#include <cstring>

struct Frame {
  uint32_t tick;
  uint16_t id;
  uint8_t size, payload[8];

  int get_last_can_dlc(int) const { return size; }
  float get_last_float_le_or_nan(int, int offset) const {
    float result;
    std::memcpy(&result, payload + offset, sizeof(result));
    return offset + 4 <= size ? result : NAN;
  }
  float get_last_u16_le_or_nan(int, int offset) const {
    return offset + 2 <= size ? payload[offset] + 256 * payload[offset+1] : NAN;
  }
  float get_last_byte_or_nan(int, int offset) const { return offset < size ? payload[offset] : NAN; }
};

int main() {
  Frame frame{};
  static_assert(offsetof(Frame, payload) == 7);
  esphome::trane_bus::Operation op;
  size_t count;
  while ((count = std::fread(&frame, 1, 15, stdin)) != 0) {
    if (count != 15 || frame.size > 8) return 2;
    const auto completed = op.completed;
    op.receive(frame, frame.id, frame.tick);
    if (completed != op.completed)
      std::printf("fan stop %.3f s\n", op.last_defrost / 1000.);
  }
  std::printf("starts %u, runtime %.3f min, peak %.1f RPS, gaps %u\n", op.compressor.starts,
              op.compressor.runtime / 60000., op.peak, op.compressor.gaps);
  std::printf("defrost candidates %u completed, %u interrupted, %u lost\n",
              op.completed, op.interrupted, op.lost);
  std::printf("stator starts %u, complete with level %u, ID1 %.3f min, ID2 %.3f min\n",
              op.stator.starts, op.stator_completions, op.indoor1 / 60000., op.indoor2 / 60000.);
  std::printf("ID2 with heating request %.3f s, with code 3 %.3f s\n",
              op.indoor2_heat / 1000., op.indoor2_code3 / 1000.);
  for (const auto *meter : {&op.outdoor_power, &op.blower_power})
    std::printf("%s %.5f kWh over %.3f h\n", meter == &op.outdoor_power ? "outdoor" : "blower",
                meter->kwh(), meter->covered / 3600000.);
  return std::ferror(stdin) ? 1 : 0;
}
