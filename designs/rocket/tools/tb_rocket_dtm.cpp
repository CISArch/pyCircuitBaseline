// Verilator testbench for the fir2pyc-generated TestHarness (dtm variant).
// fesvr's dtm_t loads the ELF over DMI through the SimDTM DPI shim; the run
// ends when the HTIF reports success, exactly like the C++ driver.
#include "VTestHarness.h"
#include "case_budget.hpp"
#include "verilated.h"

#include <cstdio>
#include <cstdlib>

extern "C" int simdtm_done(void);
extern "C" int simdtm_exit_code(void);

int main(int argc, char **argv) {
  Verilated::commandArgs(argc, argv);
  const char *elf = argc > 1 ? argv[1] : "dhrystone64.elf";
  long max_cycles = argc > 2 ? std::atol(argv[2]) : 4000000L;
  const char *case_name = argc > 3 ? argv[3] : "dhrystone";
  setenv("SIMDTM_ELF", elf, 1);

  VTestHarness top;
  top.clock = 0; top.pyc_clk = 0; top.reset = 1; top.pyc_rst = 1;
  for (int i = 0; i < 16; ++i) {
    top.clock = 1; top.pyc_clk = 1; top.eval();
    top.clock = 0; top.pyc_clk = 0; top.eval();
  }
  top.reset = 0; top.pyc_rst = 0;

  CaseBudget budget;
  budget.init();
  long cycles = 16;
  bool budget_exhausted = false;
  for (; cycles < max_cycles; ++cycles) {
    top.clock = 1; top.pyc_clk = 1; top.eval();
    top.clock = 0; top.pyc_clk = 0; top.eval();
    if (top.iosuccess) break;
    if ((cycles & 255) == 0 && budget.tick(cycles)) {
      budget_exhausted = true;
      break;
    }
  }
  const double seconds = budget.elapsed_s();
  const bool completed = top.iosuccess != 0;
  const bool pass = completed && simdtm_exit_code() == 0;
  const char *status = pass ? "pass" : completed ? "fail" : "timeout";
  const char *verdict = pass ? "htif_exit" : completed ? "htif_fail"
                      : budget_exhausted ? "budget_exhausted" : "max_cycles";

  std::printf("end c=%ld iosuccess=%u exit_code=%d done=%d wall=%.0fs\n",
              cycles, (unsigned)top.iosuccess, simdtm_exit_code(), simdtm_done(), seconds);
  std::printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"verilator\",\"status\":\"%s\","
              "\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\","
              "\"elapsed_s\":%.3f,\"completed\":%s,\"warmup_s\":%.3f}\n",
              case_name, status, cycles, seconds, budget.cps(cycles), verdict,
              seconds, completed ? "true" : "false", budget.warmup_used_s());
  return pass ? 0 : completed ? 1 : 0;
}
