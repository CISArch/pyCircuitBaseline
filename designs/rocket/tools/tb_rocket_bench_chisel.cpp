// Verilator bench testbench for the Chisel/firtool-generated TestHarness.
// Same protocol as tb_rocket_bench.cpp, with the Chisel 64-bit memory arrays
// exposed through --public-flat-rw XMRs.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "VTestHarness.h"
#include "VTestHarness___024root.h"
#include "case_budget.hpp"
#include "verilated.h"

namespace {

using DataMem = VlUnpacked<QData, 33554432>;
using MmioMem = VlUnpacked<QData, 512>;

constexpr unsigned long long kBase = 0x80000000ull;
constexpr unsigned long long kHaltOk = 0x80007F00ull;
constexpr unsigned long long kHaltFail = 0x80007E00ull;
constexpr unsigned long long kVerdictOff = 0x100ull;  // MMIO 0x60000100

DataMem *g_mem = nullptr;
MmioMem *g_mmio = nullptr;

void poke8(unsigned long long off, unsigned char v) {
  const unsigned sh = 8 * static_cast<unsigned>(off & 7ull);
  QData w = (*g_mem)[off >> 3];
  w = (w & ~(0xffull << sh)) | (static_cast<QData>(v) << sh);
  (*g_mem)[off >> 3] = w;
}

void poke32(unsigned long long off, unsigned v) {
  for (int i = 0; i < 4; ++i) poke8(off + i, (v >> (8 * i)) & 0xffu);
}

unsigned read_mmio_word(unsigned long long off) {
  unsigned v = 0;
  for (int i = 3; i >= 0; --i) {
    const unsigned long long o = off + i;
    const unsigned char b =
        static_cast<unsigned char>(((*g_mmio)[o >> 3] >> (8 * (o & 7ull))) & 0xffull);
    v = (v << 8) | b;
  }
  return v;
}

// lui t0,0x60000 ; addi t0,t0,0x100 ; li t1,<1|2> ; sw t1,0(t0) ; j .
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
  if (!f) {
    std::printf("no image: %s\n", img);
    return 2;
  }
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
  g_mem = &root->TestHarness__DOT__mem__DOT__srams__DOT__mem_ext__DOT__Memory;
  g_mmio = &root->TestHarness__DOT__mmio_mem__DOT__srams__DOT__mem_ext__DOT__Memory;

  // Verilator runs initial blocks on the first eval(); preload afterwards.
  top.clock = 0;
  top.reset = 1;
  top.eval();
  for (long i = 0; i < n; ++i) poke8(static_cast<unsigned long long>(i), bytes[i]);
  install_verdict_stub(kHaltOk, 1);
  install_verdict_stub(kHaltFail, 2);

  for (int i = 0; i < 16; ++i) {
    top.clock = 1;
    top.eval();
    top.clock = 0;
    top.eval();
  }
  top.reset = 0;

  CaseBudget budget;
  budget.init();
  long cycles = 0;
  unsigned verdict_word = 0;
  bool budget_exhausted = false;
  for (; cycles < max_cycles; ++cycles) {
    top.clock = 1;
    top.eval();
    verdict_word = read_mmio_word(kVerdictOff);
    if (verdict_word == 1 || verdict_word == 2) break;
    top.clock = 0;
    top.eval();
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

  std::printf("image %ld bytes, cycles=%ld verdict=%s sentinel=%u\n", n, cycles, verdict,
              verdict_word);
  std::printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"verilator_chisel\","
              "\"status\":\"%s\",\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,"
              "\"verdict\":\"%s\",\"elapsed_s\":%.3f,\"completed\":%s,\"warmup_s\":%.3f}\n",
              case_name, status, cycles, seconds, budget.cps(cycles), verdict, seconds,
              completed ? "true" : "false", budget.warmup_used_s());
  return pass ? 0 : completed ? 1 : 0;
}
