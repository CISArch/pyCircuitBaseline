// Direct-load bench driver for the fir2pyc-generated TestHarness (bench variant).
//
// The image is poked straight into the SimAXIMem byte lanes and the reset vector
// points at the RAM base. The bench halt addresses are replaced by a stub that
// stores a sentinel word into RAM, so completion is observed by reading the same
// memory word the Verilator testbench reads (symmetric verdict, symmetric cycles).
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <chrono>
#include <string>
#include <vector>

#include "case_budget.hpp"
#include "TestHarness.hpp"

namespace {

using pyc::gen::TestHarness;
using Lane = pyc::cpp::pycSyncMemNM<25, 8, 33554432, 1, 1, true>;

constexpr unsigned long long kBase = 0x80000000ull;
constexpr unsigned long long kHaltOk = 0x80007F00ull;
constexpr unsigned long long kHaltFail = 0x80007E00ull;
// Uncached MMIO window: the verdict store bypasses the D-cache, so both the
// C++ model and the Verilator tb observe it at the same cycle.
constexpr unsigned long long kMmioBase = 0x60000000ull;
constexpr unsigned long long kVerdictOff = 0x100ull;

Lane *g_lanes[8] = {};
pyc::cpp::pycSyncMemNM<9, 8, 512, 1, 1, true> *g_mmio[8] = {};

Lane *lane_of(unsigned long long off) { return g_lanes[7 - (off & 7u)]; }
unsigned char peek8(unsigned long long off) {
  return static_cast<unsigned char>(lane_of(off)->peekEntry(off >> 3));
}
void poke8(unsigned long long off, unsigned char v) {
  lane_of(off)->pokeEntry(off >> 3, v);
}
void poke32(unsigned long long off, unsigned v) {
  for (int i = 0; i < 4; ++i) poke8(off + i, (v >> (8 * i)) & 0xffu);
}
unsigned peek32(unsigned long long off) {
  unsigned v = 0;
  for (int i = 3; i >= 0; --i) v = (v << 8) | peek8(off + i);
  return v;
}

bool load_image(const char *path, std::vector<unsigned char> &bytes) {
  FILE *f = std::fopen(path, "rb");
  if (!f) return false;
  std::fseek(f, 0, SEEK_END);
  long n = std::ftell(f);
  std::fseek(f, 0, SEEK_SET);
  if (n <= 0) { std::fclose(f); return false; }
  bytes.resize(static_cast<size_t>(n));
  size_t got = std::fread(bytes.data(), 1, bytes.size(), f);
  std::fclose(f);
  return got == bytes.size();
}

// lui t0,0x60000 ; addi t0,t0,0x100 ; addi t1,zero,S ; sw t1,0(t0) ; j .
void install_verdict_stub(unsigned long long addr, unsigned sentinel) {
  const unsigned code[5] = {0x600002b7u, 0x10028293u,
                            sentinel == 1 ? 0x00100313u : 0x00200313u,
                            0x0062a023u, 0x0000006fu};
  for (int i = 0; i < 5; ++i) poke32(addr - kBase + 4 * i, code[i]);
}

}  // namespace

int main(int argc, char **argv) {
  const char *img = argc > 1 ? argv[1] : "bench.img";
  long max_cycles = argc > 2 ? std::atol(argv[2]) : 4000000L;
  const char *case_name = argc > 3 ? argv[3] : "bench";

  std::vector<unsigned char> bytes;
  if (!load_image(img, bytes)) {
    std::printf("no image: %s\n", img);
    return 2;
  }

  TestHarness dut;
  Lane *ls[8] = {
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_1,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_2,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_3,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_4,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_5,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_6,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_7,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_8,
  };
  pyc::cpp::pycSyncMemNM<9, 8, 512, 1, 1, true> *ms[8] = {
      dut.mmio_mem__inst->srams__inst->AXI4RAM_1_rst_i1_mem_1,
      dut.mmio_mem__inst->srams__inst->AXI4RAM_1_rst_i1_mem_2,
      dut.mmio_mem__inst->srams__inst->AXI4RAM_1_rst_i1_mem_3,
      dut.mmio_mem__inst->srams__inst->AXI4RAM_1_rst_i1_mem_4,
      dut.mmio_mem__inst->srams__inst->AXI4RAM_1_rst_i1_mem_5,
      dut.mmio_mem__inst->srams__inst->AXI4RAM_1_rst_i1_mem_6,
      dut.mmio_mem__inst->srams__inst->AXI4RAM_1_rst_i1_mem_7,
      dut.mmio_mem__inst->srams__inst->AXI4RAM_1_rst_i1_mem_8,
  };
  for (int i = 0; i < 8; ++i) {
    if (!ls[i] || !ms[i]) { std::fprintf(stderr, "null memory lane %d\n", i + 1); return 2; }
    g_lanes[i] = ls[i];
    g_mmio[i] = ms[i];
  }
  for (size_t i = 0; i < bytes.size(); ++i) poke8(i, bytes[i]);
  install_verdict_stub(kHaltOk, 1);
  install_verdict_stub(kHaltFail, 2);

  auto posedge = [&] {
    dut.eval();
    dut.clock = pyc::cpp::Wire<1>(1);
    dut.pyc_clk = pyc::cpp::Wire<1>(1);
    dut.tick_sample();
    dut.tick_commit();
    dut.eval();
  };
  auto negedge = [&] {
    dut.clock = pyc::cpp::Wire<1>(0);
    dut.pyc_clk = pyc::cpp::Wire<1>(0);
    dut.tick_sample();
    dut.tick_commit();
    dut.eval();
  };

  dut.clock = pyc::cpp::Wire<1>(0);
  dut.pyc_clk = pyc::cpp::Wire<1>(0);
  dut.reset = pyc::cpp::Wire<1>(1);
  dut.pyc_rst = pyc::cpp::Wire<1>(1);
  for (int i = 0; i < 16; ++i) { posedge(); negedge(); }
  dut.reset = pyc::cpp::Wire<1>(0);
  dut.pyc_rst = pyc::cpp::Wire<1>(0);

  CaseBudget budget;
  budget.init();
  long cycles = 0;
  int verdict_word = 0;
  bool budget_exhausted = false;
  for (; cycles < max_cycles; ++cycles) {
    posedge();
    unsigned long long voff = kVerdictOff;
    unsigned w = 0;
    for (int i = 3; i >= 0; --i)
      w = (w << 8) | static_cast<unsigned char>(g_mmio[7 - ((voff + i) & 7u)]->peekEntry((voff + i) >> 3));
    verdict_word = static_cast<int>(w);
    if (verdict_word == 1 || verdict_word == 2) break;
    negedge();
    if ((cycles & 255) == 0 && budget.tick(cycles)) {
      budget_exhausted = true;
      break;
    }
  }
  const double seconds = budget.elapsed_s();
  const bool completed = verdict_word == 1 || verdict_word == 2;
  const bool pass = verdict_word == 1;
  const char *status = pass ? "pass" : completed ? "fail" : "timeout";
  const char *verdict = pass ? "halt_ok" : verdict_word == 2 ? "halt_fail"
                      : budget_exhausted ? "budget_exhausted" : "max_cycles";

  std::printf("image %zu bytes, cycles=%ld verdict=%s sentinel=%d\n", bytes.size(), cycles,
              verdict, verdict_word);
  std::printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"cpp\",\"status\":\"%s\","
              "\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\","
              "\"elapsed_s\":%.3f,\"completed\":%s,\"warmup_s\":%.3f}\n",
              case_name, status, cycles, seconds, budget.cps(cycles), verdict,
              seconds, completed ? "true" : "false", budget.warmup_used_s());
  return pass ? 0 : completed ? 1 : 0;
}
