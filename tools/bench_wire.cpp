// Host microbenchmark. Verify equivalence across lengths before timing either path.
#include <chrono>
#include <initializer_list>
#include <cstdio>
#include <cstring>
#include <cstdint>

static void original(const uint8_t *data, size_t size, char *out) {
  for (size_t i = 0; i < size; ++i) std::snprintf(out+2*i, 17-2*i, "%02X", data[i]);
}
static void direct(const uint8_t *data, size_t size, char *out) {
  static constexpr char digits[] = "0123456789ABCDEF";
  for (size_t i = 0; i < size; ++i) {
    out[2*i] = digits[data[i] >> 4];
    out[2*i+1] = digits[data[i] & 15];
  }
}
int main() {
  uint8_t data[8]{};
  for (unsigned i = 0; i < 256; ++i) {
    for (unsigned j = 0; j < 8; ++j) data[j] = i+j;
    for (unsigned n = 0; n <= 8; ++n) {
      char a[17]{}, b[17]{};
      original(data,n,a);
      direct(data,n,b);
      if (std::strcmp(a,b)) return 1;
    }
  }
  using Clock = std::chrono::steady_clock;
  for (auto encode : {original, direct}) {
    uint32_t sum = 0;
    auto start = Clock::now();
    for (unsigned i = 0; i < 1000000; ++i) {
      data[i%8] = i;
      char buffer[17]{};
      encode(data,8,buffer);
      sum += buffer[i%16];
    }
    std::printf("%s %.2f ns/frame checksum %u\n", encode == original ? "formatted" : "lookup",
                std::chrono::duration<double, std::nano>(Clock::now()-start).count()/1000000, sum);
  }
}
