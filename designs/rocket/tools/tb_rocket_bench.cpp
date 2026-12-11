// Verilator bench testbench for the fir2pyc-generated TestHarness (bench variant).
//
// Memory is preloaded/read through --public-flat-rw hierarchy names (no design
// port changes). The verdict stub in RAM is polled at the same byte address and
// after the same posedge as the C++ driver, so cycles are directly comparable.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "VTestHarness.h"
#include "VTestHarness___024root.h"
#include "case_budget.hpp"
#include "verilated.h"

namespace {

using Lane = VlUnpacked<CData, 33554432>;
using MmioLane = VlUnpacked<CData, 512>;

constexpr unsigned long long kBase = 0x80000000ull;
constexpr unsigned long long kHaltOk = 0x80007F00ull;
constexpr unsigned long long kHaltFail = 0x80007E00ull;
constexpr unsigned long long kVerdictOff = 0x100ull;  // MMIO 0x60000100

Lane *g_lanes[8] = {};
MmioLane *g_mmio[8] = {};

unsigned char peek8(unsigned long long off) {
  return static_cast<unsigned char>((*g_lanes[7 - (off & 7u)])[off >> 3]);
}
void poke8(unsigned long long off, unsigned char v) {
  (*g_lanes[7 - (off & 7u)])[off >> 3] = v;
}
void poke32(unsigned long long off, unsigned v) {
  for (int i = 0; i < 4; ++i) poke8(off + i, (v >> (8 * i)) & 0xffu);
}
unsigned peek32(unsigned long long off) {
  unsigned v = 0;
  for (int i = 3; i >= 0; --i) v = (v << 8) | peek8(off + i);
  return v;
}

void install_verdict_stub(unsigned long long addr, unsigned sentinel) {
  const unsigned code[5] = {0x600002b7u, 0x10028293u,
                            sentinel == 1 ? 0x00100313u : 0x00200313u,
                            0x0062a023u, 0x0000006fu};
  for (int i = 0; i < 5; ++i) poke32(addr - kBase + 4 * i, code[i]);
}

}  // namespace

int main(int argc, char **argv) {
  Verilated::commandArgs(argc, argv);
  const char *img = argc > 1 ? argv[1] : "bench.img";
  long max_cycles = argc > 2 ? std::atol(argv[2]) : 4000000L;
  const char *case_name = argc > 3 ? argv[3] : "bench";

  FILE *f = std::fopen(img, "rb");
  if (!f) { std::printf("no image: %s\n", img); return 2; }
  std::fseek(f, 0, SEEK_END);
  long n = std::ftell(f);
  std::fseek(f, 0, SEEK_SET);
  std::vector<unsigned char> bytes(static_cast<size_t>(n));
  if (std::fread(bytes.data(), 1, bytes.size(), f) != bytes.size()) {
    std::fclose(f);
    std::printf("short image\n");
    return 2;
  }
  std::fclose(f);

  VTestHarness top;
  auto *root = top.rootp;
  g_lanes[0] = &root->TestHarness__DOT__AXI4RAM_rst_i1_mem_1__DOT__mem;
  g_lanes[1] = &root->TestHarness__DOT__AXI4RAM_rst_i1_mem_2__DOT__mem;
  g_lanes[2] = &root->TestHarness__DOT__AXI4RAM_rst_i1_mem_3__DOT__mem;
  g_lanes[3] = &root->TestHarness__DOT__AXI4RAM_rst_i1_mem_4__DOT__mem;
  g_lanes[4] = &root->TestHarness__DOT__AXI4RAM_rst_i1_mem_5__DOT__mem;
  g_lanes[5] = &root->TestHarness__DOT__AXI4RAM_rst_i1_mem_6__DOT__mem;
  g_lanes[6] = &root->TestHarness__DOT__AXI4RAM_rst_i1_mem_7__DOT__mem;
  g_lanes[7] = &root->TestHarness__DOT__AXI4RAM_rst_i1_mem_8__DOT__mem;
  g_mmio[0] = &root->TestHarness__DOT__AXI4RAM_1_rst_i1_mem_1__DOT__mem;
  g_mmio[1] = &root->TestHarness__DOT__AXI4RAM_1_rst_i1_mem_2__DOT__mem;
  g_mmio[2] = &root->TestHarness__DOT__AXI4RAM_1_rst_i1_mem_3__DOT__mem;
  g_mmio[3] = &root->TestHarness__DOT__AXI4RAM_1_rst_i1_mem_4__DOT__mem;
  g_mmio[4] = &root->TestHarness__DOT__AXI4RAM_1_rst_i1_mem_5__DOT__mem;
  g_mmio[5] = &root->TestHarness__DOT__AXI4RAM_1_rst_i1_mem_6__DOT__mem;
  g_mmio[6] = &root->TestHarness__DOT__AXI4RAM_1_rst_i1_mem_7__DOT__mem;
  g_mmio[7] = &root->TestHarness__DOT__AXI4RAM_1_rst_i1_mem_8__DOT__mem;

  // Verilator runs the initial blocks (memory zeroing) on the first eval, so
  // preload only after that point.
  top.clock = 0; top.pyc_clk = 0; top.reset = 1; top.pyc_rst = 1;
  top.eval();
  for (size_t i = 0; i < bytes.size(); ++i) poke8(i, bytes[i]);
  install_verdict_stub(kHaltOk, 1);
  install_verdict_stub(kHaltFail, 2);

  top.clock = 0;
  top.pyc_clk = 0;
  top.reset = 1;
  top.pyc_rst = 1;
  for (int i = 0; i < 16; ++i) {
    top.clock = 1; top.pyc_clk = 1; top.eval();
    top.clock = 0; top.pyc_clk = 0; top.eval();
  }
  top.reset = 0;
  top.pyc_rst = 0;

  CaseBudget budget;
  budget.init();
  long cycles = 0;
  unsigned verdict_word = 0;
  bool budget_exhausted = false;
  for (; cycles < max_cycles; ++cycles) {
    top.clock = 1; top.pyc_clk = 1; top.eval();
    unsigned w = 0;
    for (int i = 3; i >= 0; --i) {
      unsigned long long o = kVerdictOff + i;
      w = (w << 8) | static_cast<unsigned char>((*g_mmio[7 - (o & 7u)])[o >> 3]);
    }
    verdict_word = w;
    if (verdict_word == 1 || verdict_word == 2) break;
    top.clock = 0; top.pyc_clk = 0; top.eval();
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

  std::printf("image %ld bytes, cycles=%ld verdict=%s sentinel=%u\n", n, cycles, verdict, verdict_word);
  std::printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"verilator\",\"status\":\"%s\","
              "\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\","
              "\"elapsed_s\":%.3f,\"completed\":%s,\"warmup_s\":%.3f}\n",
              case_name, status, cycles, seconds, budget.cps(cycles), verdict,
              seconds, completed ? "true" : "false", budget.warmup_used_s());
  return pass ? 0 : completed ? 1 : 0;
}
