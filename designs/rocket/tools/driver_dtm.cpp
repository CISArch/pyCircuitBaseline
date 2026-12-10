// DTM driver for the fir2pyc-generated TestHarness (dtm variant).
//
// SimDTM stays a pyc.ext_module backed by fesvr's dtm_t: the image is loaded
// over DMI (no preload hooks) and the run ends when the HTIF reports success.
#include <cstdio>
#include <cstdlib>
#include <chrono>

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

  const auto t0 = std::chrono::steady_clock::now();
  long c = 16;
  for (; c < max_cycles; ++c) {
    cycle();
    if (dut.iosuccess.toBool()) break;
  }
  const auto t1 = std::chrono::steady_clock::now();
  const double seconds = std::chrono::duration<double>(t1 - t0).count();
  const bool pass = dut.iosuccess.toBool() && simdtm_exit_code() == 0;

  std::printf("end c=%ld iosuccess=%u exit_code=%d done_c=%llu wall=%.0fs\n",
              c, (unsigned)dut.iosuccess.toBool(), simdtm_exit_code(), simdtm_done_cycle(), seconds);
  std::printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"cpp\",\"status\":\"%s\","
              "\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\"}\n",
              case_name, pass ? "pass" : "fail", c, seconds,
              c / (seconds > 0 ? seconds : 1e-9), pass ? "htif_exit" : "timeout");
  return pass ? 0 : 1;
}
