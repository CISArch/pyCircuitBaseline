// DTM driver for the fir2pyc-generated TestHarness (dtm variant).
//
// SimDTM stays a pyc.ext_module backed by fesvr's dtm_t: the image is loaded
// over DMI (no preload hooks) and the run ends when the HTIF reports success.
#include <cstdio>
#include <cstdlib>
#include <chrono>

#include "case_budget.hpp"
#include "TestHarness.hpp"
#include "SimDTM.hpp"

using namespace pyc::gen;

int main(int argc, char **argv) {
  long max_cycles = argc > 1 ? std::atol(argv[1]) : 2000000L;
  const char *elf = argc > 2 ? argv[2] : "dhrystone64.elf";
  const char *case_name = argc > 3 ? argv[3] : "dhrystone";
  char *host_argv[2] = {(char *)"simdtm", (char *)elf};

  TestHarness dut;
  auto cycle = [&] {
    dut.eval();
    dut.clock = pyc::cpp::Wire<1>(1);
    dut.pyc_clk = pyc::cpp::Wire<1>(1);
    dut.tick_sample();
    dut.tick_commit();
    dut.eval();
    dut.clock = pyc::cpp::Wire<1>(0);
    dut.pyc_clk = pyc::cpp::Wire<1>(0);
    dut.tick_sample();
    dut.tick_commit();
    dut.eval();
  };

  simdtm_start(2, host_argv, {nullptr, nullptr});

  dut.clock = pyc::cpp::Wire<1>(0);
  dut.pyc_clk = pyc::cpp::Wire<1>(0);
  dut.reset = pyc::cpp::Wire<1>(1);
  dut.pyc_rst = pyc::cpp::Wire<1>(1);
  for (int i = 0; i < 16; ++i) cycle();
  dut.reset = pyc::cpp::Wire<1>(0);
  dut.pyc_rst = pyc::cpp::Wire<1>(0);

  CaseBudget budget;
  budget.init();
  long c = 16;
  bool budget_exhausted = false;
  for (; c < max_cycles; ++c) {
    cycle();
    if (dut.iosuccess.toBool()) break;
    if ((c & 255) == 0 && budget.tick(c)) {
      budget_exhausted = true;
      break;
    }
  }
  const double seconds = budget.elapsed_s();
  const bool completed = dut.iosuccess.toBool();
  const bool pass = completed && simdtm_exit_code() == 0;
  const char *status = pass ? "pass" : completed ? "fail" : "timeout";
  const char *verdict = pass ? "htif_exit" : completed ? "htif_fail"
                      : budget_exhausted ? "budget_exhausted" : "max_cycles";

  std::printf("end c=%ld iosuccess=%u exit_code=%d done_c=%llu wall=%.0fs\n",
              c, (unsigned)dut.iosuccess.toBool(), simdtm_exit_code(), simdtm_done_cycle(), seconds);
  std::printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"cpp\",\"status\":\"%s\","
              "\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\","
              "\"elapsed_s\":%.3f,\"completed\":%s,\"warmup_s\":%.3f}\n",
              case_name, status, c, seconds, budget.cps(c), verdict,
              seconds, completed ? "true" : "false", budget.warmup_used_s());
  return pass ? 0 : completed ? 1 : 0;
}
