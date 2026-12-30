#pragma once

#include <cmath>
#include <cstdint>
#include <string>

namespace esphome {
namespace trane_bus {

// RX diagnostics only. Never use these candidates to authorize writes.
struct HeatingObserver {
  struct Stamp {
    uint32_t time{};
    bool seen{};
    bool fresh(uint32_t now) const { return seen && uint32_t(now - time) <= 10000U; }
  };
  Stamp request, outdoor, indoor, stator;

  void observe(uint16_t id, uint32_t now) {
    switch (id) {
      case 0x281: request = {now, true}; break;
      case 0x384: outdoor = {now, true}; break;
      case 0x318: indoor = {now, true}; break;
      case 0x282: stator = {now, true}; break;
    }
  }

  template<typename Bus> std::string phase(const Bus &bus, uint32_t now) const {
    const float mode = bus.get_last_byte_or_nan(0x281, 7);
    const float flag = bus.get_last_byte_or_nan(0x281, 4);
    const float rps = bus.get_last_float_le_or_nan(0x384, 0);
    const float fan = bus.get_last_u16_le_or_nan(0x384, 6);
    const float blower = bus.get_last_u16_le_or_nan(0x318, 4);
    if (!request.fresh(now) || !outdoor.fresh(now) || !indoor.fresh(now) ||
        !std::isfinite(mode) || !(flag == 0 || flag == 1) ||
        !std::isfinite(rps) || rps < 0 || !std::isfinite(fan) || !std::isfinite(blower))
      return "Unavailable";
    if (mode == 0 && flag == 0) return "Low flag during idle request";
    if (mode != 3) return mode <= 2 ? "Inactive" : "Unknown request";
    if (flag != 0) return "Code 3 request";
    if (rps < 1 || blower == 0) return "Motion unconfirmed";
    return fan == 0 ? "Defrost candidate" : "Code 3 fan running";
  }

  template<typename Bus> std::string stator_state(const Bus &bus, uint32_t now) const {
    const float enabled = bus.get_last_byte_or_nan(0x282, 1);
    if (!stator.fresh(now)) return "Unavailable";
    if (enabled == 0) return "Disabled";
    const float rps = bus.get_last_float_le_or_nan(0x384, 0);
    const float fan = bus.get_last_u16_le_or_nan(0x384, 6);
    const float blower = bus.get_last_u16_le_or_nan(0x318, 4);
    if (enabled != 1 || !outdoor.fresh(now) || !indoor.fresh(now) ||
        !std::isfinite(rps) || rps < 0 || !std::isfinite(fan) || !std::isfinite(blower))
      return "Unavailable";
    if (rps != 0 || fan != 0) return "Outdoor motion";
    return blower > 0 ? "Stationary outdoor with blower" : "Stationary";
  }

  static std::string demand(const std::string &value) {
    if (value == "AC Stage 1") return "Cooling 1";
    if (value == "AC Stage 2") return "Cooling 2";
    if (value == "--") return "Idle";
    if (value == "ID Stage 1") return "Indoor only 1";
    if (value == "ID Stage 2") return "Indoor only 2";
    if (value == "HP Stage 1") return "Heat pump 1";
    if (value == "HP Stage 2") return "Heat pump 2";
    if (value == "HP1+ID1") return "Heat pump 1 + indoor 1";
    if (value == "HP1+ID2") return "Heat pump 1 + indoor 2";
    if (value == "HP2+ID1") return "Heat pump 2 + indoor 1";
    if (value == "HP2+ID2") return "Heat pump 2 + indoor 2";
    return "Unknown";
  }
};

}  // namespace trane_bus
}  // namespace esphome
