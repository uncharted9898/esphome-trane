#pragma once

#include <cmath>
#include <cstdint>
#include <string>

namespace esphome {
namespace trane_bus {

// Each meter advances only between consecutive valid samples of its own ID.
// All totals reset with the bridge. No wall clock or flash writes required.
struct Operation {
  struct Clock {
    bool valid{};
    uint32_t tick{};
    bool fresh(uint32_t now, uint32_t limit = 5000) const {
      return valid && uint32_t(now - tick) <= limit;
    }
    uint32_t step(uint32_t now, bool ok) {
      const auto elapsed = ok && fresh(now) ? now - tick : 0U;
      tick = now;
      valid = ok;
      return elapsed;
    }
  };
  struct Motion {
    Clock sample;
    bool on{}, complete_start{}, has_last{};
    uint32_t starts{}, gaps{};
    uint64_t runtime{}, current{}, last{}, since{};
    uint32_t update(uint32_t now, bool valid, bool running) {
      const bool continuous = valid && sample.fresh(now);
      if (!continuous && sample.valid) gaps++;
      const auto dt = sample.step(now, valid);
      if (has_last) since += dt;
      if (!continuous) {
        complete_start = false;
        current = 0;
        has_last = false;
      } else if (!on && running) {
        starts++;
        complete_start = true;
        current = 0;
      } else if (on && running) {
        runtime += dt;
        current += dt;
      } else if (on && complete_start) {
        last = current;
        since = 0;
        has_last = true;
        complete_start = false;
      }
      on = valid && running;
      return dt;
    }
    float cycle(uint32_t now, int which) const {
      if (!sample.fresh(now)) return NAN;
      if (which == 0) return !on ? 0 : complete_start ? current / 1000.0f : NAN;
      return has_last ? (which == 1 ? last : since) / 1000.0f : NAN;
    }
  };
  struct Meter {
    Clock sample;
    float previous{};
    double watt_ms{};
    uint64_t covered{};
    void update(uint32_t now, float watts) {
      const auto dt = sample.step(now, std::isfinite(watts) && watts >= 0 && watts < 65535);
      if (dt) {
        watt_ms += (double(previous) + watts) * 0.5 * dt;
        covered += dt;
      }
      previous = watts;
    }
    float kwh() const { return watt_ms / 3.6e9; }
  };
  Motion compressor, fan, blower, stator;
  Meter outdoor_power, blower_power;
  Clock request, air, heartbeat[5], heap, stage, indoor_call;
  uint8_t indoor_code{};
  uint64_t indoor1{}, indoor2{};
  // Subsets of indoor2. Exclude ambiguous edges and stale request intervals.
  uint64_t indoor2_heat{}, indoor2_code3{};
  uint8_t indoor_mode{255};
  uint32_t stator_completions{};
  bool level_seen{};

  // 0x200 byte 4 mirrors the indoor portion of the structured demand.
  // No relay, heater current or compressor state is inferred from this field.
  void indoor(uint32_t now, float value) {
    const auto dt = indoor_call.step(now, value == 0 || value == 1 || value == 4);
    if (!indoor_call.valid) return;
    const uint8_t observed = request.fresh(now) ? mode : 255;
    if (indoor_code == value) {
      if (value == 1) indoor1 += dt;
      if (value == 4) {
        indoor2 += dt;
        if (indoor_mode == observed && observed == 2) indoor2_heat += dt;
        if (indoor_mode == observed && observed == 3) indoor2_code3 += dt;
      }
    }
    indoor_mode = observed;
    indoor_code = static_cast<uint8_t>(value);
  }

  std::string indoor_state(uint32_t now) const {
    if (!indoor_call.fresh(now)) return "Unavailable";
    return indoor_code == 1 ? "Indoor 1" : indoor_code == 4 ? "Indoor 2" : "No indoor heat demand";
  }

  uint8_t mode{}, flag{}, stage_code{}, last_node{};
  uint32_t boots{}, resets{}, watchdog{}, heap_steps{}, heap_interval{}, heap_value{};
  uint32_t completed{}, interrupted{}, lost{};
  uint64_t heat{}, cool{}, defrost{}, active_ms{}, last_defrost{}, stage_ms[11]{};
  double speed_ms{};
  float peak{}, rise{NAN};
  bool active{}, recovered{}, cancelled{}, armed{};
  uint8_t prior_mode{255}, prior_stage{};

  void demand(const std::string &s, uint32_t now) {
    static const char *const names[] = {"", "AC Stage 1", "AC Stage 2", "HP Stage 1", "HP Stage 2",
                                        "ID Stage 1", "ID Stage 2", "HP1+ID1", "HP1+ID2", "HP2+ID1", "HP2+ID2"};
    const auto old = stage_code;
    stage_code = 0;
    for (uint8_t i = 1; i <= 10; ++i)
      if (s == names[i]) stage_code = i;
    if (old != stage_code || !stage.fresh(now, 60000)) prior_stage = 0;
    stage = {true, now};
  }

  void report_heap(uint32_t now, uint32_t value) {
    if (!heap.valid) heap_interval = 0;
    if (heap.valid) {
      heap_interval = now - heap.tick;
      if (heap_value >= value && heap_value - value == 516096) heap_steps++;
    }
    heap_value = value;
    heap = {true, now};
  }

  bool ready(uint32_t now) const {
    return request.fresh(now) && compressor.sample.fresh(now) && fan.sample.fresh(now) &&
           blower.sample.fresh(now);
  }
  std::string state(uint32_t now) const {
    if (!ready(now)) return "Unavailable";
    if (cancelled && !flag) return "Interrupted / shutdown";
    if (mode == 3) {
      if (recovered) return "Recovery";
      if (active && compressor.on && blower.on && !fan.on && !flag) return "Defrost candidate";
      return "Code 3 preparation";
    }
    if (mode > 3) return "Unknown request";
    if (compressor.on) {
      if (mode == 2 && indoor_call.fresh(now) && indoor_code)
        return indoor_code == 1 ? "Heat pump + indoor 1 demand" : "Heat pump + indoor 2 demand";
      return mode == 1 ? "Cooling" : mode == 2 ? "Heat pump heating" : "Coast / transition";
    }
    if (!mode && blower.on && indoor_call.fresh(now) && indoor_code && !fan.on &&
        stator.sample.fresh(now) && stator.on)
      return indoor_code == 1 ? "Indoor 1 demand + stator" : "Indoor 2 demand + stator";
    if (stator.sample.fresh(now) && stator.on && !fan.on)
      return blower.on ? "Stator with blower" : "Stator enabled";
    if (mode || fan.on) return "Transition";
    if (blower.on) {
      if (!indoor_call.fresh(now)) return "Blower observed / demand unknown";
      if (indoor_code == 1) return "Indoor stage 1 demand";
      if (indoor_code == 4) return "Indoor stage 2 demand";
      return "Blower only observed";
    }
    return stator.sample.fresh(now) ? "Idle" : "Unavailable";
  }

  void lose_sequence() {
    if (active) lost++;
    active = armed = recovered = cancelled = false;
  }

  void outdoor(uint32_t now, float speed, float rpm) {
    const bool running = compressor.on;
    const bool spinning = fan.on;
    const bool continuous = ready(now);
    const auto dt = compressor.update(now, std::isfinite(speed) && speed >= 0 && speed < 65535, speed >= 1);
    fan.update(now, std::isfinite(rpm) && rpm < 65535, rpm > 0);
    const auto current_mode = request.fresh(now) ? mode : 255;
    if (compressor.on) {
      if (speed > peak) peak = speed;
      if (running && dt) {
        speed_ms += speed * double(dt);
        if (prior_mode == 1 && current_mode == 1) cool += dt;
        if (prior_mode == 2 && current_mode == 2) heat += dt;
      }
    }
    prior_mode = current_mode;
    if (!continuous || !ready(now)) {
      lose_sequence();
      return;
    }
    if (active) {
      if (mode != 3 || flag || !compressor.on || !blower.on) {
        interrupted++;
        active = false;
        cancelled = true;
      } else {
        active_ms += dt;
        defrost += dt;
        if (fan.on) {
          last_defrost = active_ms;
          completed++;
          active = false;
          recovered = true;
        }
      }
    }
    if (mode != 3) recovered = armed = false;
    if (!compressor.on || !blower.on) armed = false;
    if (flag) cancelled = false;
    if (mode == 3 && compressor.on && blower.on && fan.on && !recovered) armed = true;
    if (armed && spinning && !fan.on && !flag && compressor.on && blower.on && !cancelled) {
      active_ms = 0;
      active = true;
      armed = false;
    }
  }

  template<typename Bus> void receive(const Bus &bus, uint16_t id, uint32_t now) {
    const auto byte = [&](int offset) { return bus.get_last_byte_or_nan(id, offset); };
    const auto field = [&](int offset) { return bus.get_last_float_le_or_nan(id, offset); };
    if (id >= 0x701 && id <= 0x705 && bus.get_last_can_dlc(id) == 1) {
      heartbeat[id - 0x701] = {true, now};
      if (byte(0) == 0) {
        boots++;
        last_node = id - 0x700;
        invalidate();
      }
    }
    switch (id) {
      case 0:
        if (bus.get_last_can_dlc(id) == 2 && (byte(0) == 129 || byte(0) == 130)) {
          resets++;
          invalidate();
        }
        break;
      case 0x200: indoor(now, byte(4)); break;
      case 0x281:
        // A fresh request can otherwise mask an outage between two 0x384 samples.
        if (!request.fresh(now) || !std::isfinite(byte(7)) || !(byte(4) <= 1)) {
          lose_sequence();
          prior_mode = indoor_mode = 255;
        } else if (byte(7) != mode) {
          prior_mode = indoor_mode = 255;
        }
        request = {std::isfinite(byte(7)) && byte(4) <= 1, now};
        if (request.valid) {
          mode = byte(7);
          flag = byte(4);
        }
        break;
      case 0x282:
        if (!stator.sample.fresh(now)) level_seen = false;
        if (stator.on && stator.complete_start && level_seen && byte(1) == 0) stator_completions++;
        stator.update(now, byte(1) <= 1, byte(1) == 1);
        if (!stator.on) level_seen = false;
        break;
      case 0x390:
        if (stator.sample.fresh(now) && stator.on && byte(0) > 0 && byte(0) < 255) level_seen = true;
        break;
      case 0x308: {
        const float a = field(0), b = field(4);
        air = {a > -99 && b > -99 && a < 250 && b < 250, now};
        rise = b - a;
        break;
      }
      case 0x318: {
        const float speed = bus.get_last_u16_le_or_nan(id, 4);
        if (!blower.sample.fresh(now) || !(speed < 65535)) lose_sequence();
        const bool was_on = blower.on;
        const auto dt = blower.update(now, speed < 65535, speed > 0);
        const uint8_t code = stage.fresh(now, 60000) ? stage_code : 0;
        if (code && code == prior_stage && was_on && blower.on) stage_ms[code] += dt;
        prior_stage = code;
        break;
      }
      case 0x320: blower_power.update(now, field(0)); break;
      case 0x384: outdoor(now, field(0), bus.get_last_u16_le_or_nan(id, 6)); break;
      case 0x38C: outdoor_power.update(now, field(4)); break;
    }
  }

  void invalidate() {
    indoor_call.valid = false;
    level_seen = false;
    request.valid = air.valid = stage.valid = heap.valid = false;
    outdoor_power.sample.valid = blower_power.sample.valid = false;
    compressor.sample.valid = fan.sample.valid = blower.sample.valid = stator.sample.valid = false;
    prior_stage = 0;
    prior_mode = 255;
    indoor_mode = 255;
    lose_sequence();
  }
};

}  // namespace trane_bus
}  // namespace esphome
