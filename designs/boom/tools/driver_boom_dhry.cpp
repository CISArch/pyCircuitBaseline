// BoomTrimHarness v2p (verilog2pyc) pyCircuit C++ model — dhrystone runner
// Image flat at 0x80000000 in 4 bank byte_mems; poll tohost@+0x1000.
#ifndef BOOM_GEN_INCLUDE
#define BOOM_GEN_INCLUDE "gen_boom_v2p.cpp"
#endif
#include BOOM_GEN_INCLUDE

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

#ifndef BOOM_DUT_TYPE
#define BOOM_DUT_TYPE pyc::gen::BoomTrimHarness
#endif
// Per out/v2p/MEMMAP.md + fill_probe.py: main memory = 4 banks x (shadow, read)
// byte_mem pair; poke writes both, peek reads the read cell.
#ifndef BOOM_BANK0_S
#define BOOM_BANK0_S(dut) (dut).m240
#endif
#ifndef BOOM_BANK0_R
#define BOOM_BANK0_R(dut) (dut).m241
#endif
#ifndef BOOM_BANK1_S
#define BOOM_BANK1_S(dut) (dut).m242
#endif
#ifndef BOOM_BANK1_R
#define BOOM_BANK1_R(dut) (dut).m243
#endif
#ifndef BOOM_BANK2_S
#define BOOM_BANK2_S(dut) (dut).m244
#endif
#ifndef BOOM_BANK2_R
#define BOOM_BANK2_R(dut) (dut).m245
#endif
#ifndef BOOM_BANK3_S
#define BOOM_BANK3_S(dut) (dut).m246
#endif
#ifndef BOOM_BANK3_R
#define BOOM_BANK3_R(dut) (dut).m247
#endif

namespace {

// Physical address P -> 28-bit window; bank = offset>>26, byte addr = offset&0x3FFFFFF.
template <typename DutT>
void pokePhys(DutT &dut, std::uint64_t p, std::uint8_t v) {
  const std::uint64_t off = p & 0x0FFFFFFFull;
  const std::size_t a = std::size_t(off & 0x3FFFFFFFull);
  switch (unsigned(off >> 26)) {
    case 0u: BOOM_BANK0_S(dut).pokeByte(a, v); BOOM_BANK0_R(dut).pokeByte(a, v); break;
    case 1u: BOOM_BANK1_S(dut).pokeByte(a, v); BOOM_BANK1_R(dut).pokeByte(a, v); break;
    case 2u: BOOM_BANK2_S(dut).pokeByte(a, v); BOOM_BANK2_R(dut).pokeByte(a, v); break;
    default: BOOM_BANK3_S(dut).pokeByte(a, v); BOOM_BANK3_R(dut).pokeByte(a, v); break;
  }
}

template <typename DutT>
std::uint8_t peekPhys(DutT &dut, std::uint64_t p) {
  const std::uint64_t off = p & 0x0FFFFFFFull;
  const std::size_t a = std::size_t(off & 0x3FFFFFFFull);
  switch (unsigned(off >> 26)) {
    case 0u: return BOOM_BANK0_R(dut).peekByte(a);
    case 1u: return BOOM_BANK1_R(dut).peekByte(a);
    case 2u: return BOOM_BANK2_R(dut).peekByte(a);
    default: return BOOM_BANK3_R(dut).peekByte(a);
  }
}

std::vector<std::uint8_t> loadImage(const char *path) {
  FILE *f = std::fopen(path, "rb");
  if (!f) { std::perror(path); std::exit(1); }
  std::fseek(f, 0, SEEK_END);
  long n = std::ftell(f);
  std::fseek(f, 0, SEEK_SET);
  std::vector<std::uint8_t> buf((std::size_t)n);
  if (n > 0 && std::fread(buf.data(), 1, (std::size_t)n, f) != (std::size_t)n) {
    std::fprintf(stderr, "short read: %s\n", path);
    std::exit(1);
  }
  std::fclose(f);
  return buf;
}

} // namespace

int main(int argc, char **argv) {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  const char *imgPath = argc > 1 ? argv[1] : "programs/dhrystone.img";
  std::uint64_t maxCycles = argc > 2 ? std::strtoull(argv[2], nullptr, 0) : 200000000ULL;

  auto img = loadImage(imgPath);
  std::printf("image %s: %zu bytes\n", imgPath, img.size());

  BOOM_DUT_TYPE dut;
  for (std::size_t i = 0; i < img.size(); ++i) pokePhys(dut, std::uint64_t(i), img[i]);
  std::printf("image loaded\n");
  {
    int bad = 0;
    for (std::size_t i = 0; i < img.size() && bad <= 4; ++i) {
      if (peekPhys(dut, std::uint64_t(i)) != img[i]) bad++;
    }
    std::printf("readback: %s (%d mismatches)\n", bad == 0 ? "OK" : "BAD", bad);
  }

  // Generated code detects clock edges; eval refreshes outputs after posedge commit.
  const auto cycle = [&]() {
    dut.eval();
    dut.clock = pyc::cpp::Wire<1>(1);
    dut.tick_sample();
    dut.commit();
    dut.eval();
    dut.clock = pyc::cpp::Wire<1>(0);
    dut.tick_sample();
    dut.commit();
  };

  dut.reset = pyc::cpp::Wire<1>(1);
  for (int i = 0; i < 20; ++i) cycle();
  dut.reset = pyc::cpp::Wire<1>(0);

  constexpr std::uint64_t pollEvery = 1000;
  const std::uint64_t progressEvery = std::getenv("BOOM_PROGRESS_EVERY")
      ? std::strtoull(std::getenv("BOOM_PROGRESS_EVERY"), nullptr, 0) : 10000000ULL;
  auto t0 = std::chrono::steady_clock::now();
  std::uint64_t cyc = 0;
  std::uint64_t tohost = 0;
  int status = 2;
  std::uint64_t ifetchChanges = 0;
  std::uint64_t lastIfetchCyc = 0;
  std::uint64_t lastIfetchAddr = 0;
  while (true) {
    for (std::uint64_t k = 0; k < pollEvery; ++k) cycle();
    cyc += pollEvery;
    tohost = 0;
    for (int b = 7; b >= 0; --b) tohost = (tohost << 8) | peekPhys(dut, 0x1000u + unsigned(b));
    if (tohost != 0) {
      status = ((tohost & 1) && (((tohost >> 1) & 0x3f) == 0)) ? 0 : 1;
      break;
    }
    if (cyc >= maxCycles) break;
    if (dut.io_mem_arvalid.value() != 0) {
      std::uint64_t ar = dut.io_mem_araddr.value();
      if (ar != lastIfetchAddr) {
        ifetchChanges++;
        lastIfetchCyc = cyc;
        lastIfetchAddr = ar;
      }
    }
    if (cyc % progressEvery == 0) {
      double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
      std::printf("progress cyc=%llu %.0f cycles/s ifetch=%llu last=0x%llx\n",
                  (unsigned long long)cyc, s > 0 ? double(cyc) / s : 0.0,
                  (unsigned long long)ifetchChanges, (unsigned long long)lastIfetchAddr);
      std::fflush(stdout);
    }
  }
  double wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
  if (status == 2) {
    std::printf("TIMEOUT @%llu cycles (tohost=0x%llx)\n",
                (unsigned long long)cyc, (unsigned long long)tohost);
    std::printf("ifetch alive-check: changes=%llu last_change@%llu last_addr=0x%llx\n",
                (unsigned long long)ifetchChanges,
                (unsigned long long)lastIfetchCyc, (unsigned long long)lastIfetchAddr);
  } else {
    std::printf("%s tohost=0x%llx code=%llu\n", status == 0 ? "PASS" : "FAIL",
                (unsigned long long)tohost, (unsigned long long)((tohost >> 1) & 0x3f));
  }
  std::printf("cycles=%llu wall=%.3fs %.0f cycles/s\n",
              (unsigned long long)cyc, wall, wall > 0 ? double(cyc) / wall : 0.0);
  return status;
}