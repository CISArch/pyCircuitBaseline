// smoke1 程序级测试：使用 pyc_tb.hpp 的 Testbench 类（与 pyc_tb 完全相同的步进机制）+ C++ 断言。
#include <cstdint>
#include <cstdio>
#include <cstdlib>

#include <cpp/pyc_tb.hpp>

#include "TestSocFlat.hpp"

using pyc::cpp::Testbench;
using pyc::gen::TestSocFlat;

static const uint64_t IMG[] = {
    0x0070011300500093ULL, 0x80000237002081b3ULL,
    0x0884350308683023ULL, 0x0000006f00c0006fULL,
};
static const int NQ = 4;

static int failures = 0;
#define CHECK(cond, msg)                                                  \
    do {                                                                  \
      if (!(cond)) {                                                      \
        printf("FAIL: %s\n", msg);                                        \
        ++failures;                                                       \
      }                                                                   \
    } while (0)

int main() {
  TestSocFlat dut;
  Testbench<TestSocFlat> tb(dut);
  tb.addClock(dut.clk);

  dut.rst_dbg = pyc::cpp::Wire<1>(1);
  dut.dbg_mode = pyc::cpp::Wire<1>(1);
  dut.dbg_d_wvalid = pyc::cpp::Wire<1>(0);
  dut.dbg_d_waddr = pyc::cpp::Wire<24>(0);
  dut.dbg_d_wdata = pyc::cpp::Wire<64>(0);
  dut.dbg_d_wstrb = pyc::cpp::Wire<8>(0);
  dut.dbg_d_raddr = pyc::cpp::Wire<24>(0);
  dut.dbg_i_wvalid = pyc::cpp::Wire<1>(0);
  dut.dbg_i_waddr = pyc::cpp::Wire<24>(0);
  dut.dbg_i_wdata = pyc::cpp::Wire<64>(0);
  dut.dbg_i_wstrb = pyc::cpp::Wire<8>(0);
  dut.dbg_i_raddr = pyc::cpp::Wire<24>(0);
  dut.dbg_probe_addr = pyc::cpp::Wire<5>(0);
  dut.eval();

  // 装载镜像（地址单位 = 字节，k*8）
  for (int k = 0; k < NQ; ++k) {
    dut.dbg_i_wvalid = pyc::cpp::Wire<1>(1);
    dut.dbg_i_waddr = pyc::cpp::Wire<24>(k * 8);
    dut.dbg_i_wdata = pyc::cpp::Wire<64>(IMG[k]);
    dut.dbg_i_wstrb = pyc::cpp::Wire<8>(0xFF);
    dut.dbg_d_wvalid = pyc::cpp::Wire<1>(1);
    dut.dbg_d_waddr = pyc::cpp::Wire<24>(k * 8);
    dut.dbg_d_wdata = pyc::cpp::Wire<64>(IMG[k]);
    dut.dbg_d_wstrb = pyc::cpp::Wire<8>(0xFF);
    tb.runSteps(1);
  }
  dut.dbg_i_wvalid = pyc::cpp::Wire<1>(0);
  dut.dbg_i_wstrb = pyc::cpp::Wire<8>(0);
  dut.dbg_d_wvalid = pyc::cpp::Wire<1>(0);
  dut.dbg_d_wstrb = pyc::cpp::Wire<8>(0);
  dut.dbg_mode = pyc::cpp::Wire<1>(0);
  dut.rst_dbg = pyc::cpp::Wire<1>(0);
  tb.runSteps(2);

  // 自由运行
  tb.runSteps(40);

  // 探针
  auto probe = [&](unsigned idx) -> uint64_t {
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(idx);
    tb.runSteps(2);
    return dut.dbg_probe_val.value();
  };
  uint64_t x1 = probe(1);
  uint64_t x2 = probe(2);
  uint64_t x3 = probe(3);
  uint64_t x4 = probe(4);
  uint64_t x10 = probe(10);

  CHECK(x1 == 5, "x1 == 5");
  CHECK(x2 == 7, "x2 == 7");
  CHECK(x3 == 12, "x3 == 12 (add)");
  CHECK(x4 == 0x80000000ULL, "x4 == 0x80000000 (lui)");
  CHECK(x10 == 12, "x10 == 12 (ld round-trip)");

  dut.dbg_mode = pyc::cpp::Wire<1>(1);
  dut.dbg_d_raddr = pyc::cpp::Wire<24>(128);
  tb.runSteps(3);
  uint64_t mem80 = dut.dbg_d_rdata.value();
  CHECK(mem80 == 12, "mem[0x80] == 12 (sd round-trip)");

  printf("x1=%llu x2=%llu x3=%llu x4=%llx x10=%llu mem[0x80]=%llx\n",
         (unsigned long long)x1, (unsigned long long)x2,
         (unsigned long long)x3, (unsigned long long)x4,
         (unsigned long long)x10, (unsigned long long)mem80);
  if (failures == 0) {
    printf("SMOKE1-TB PASS\n");
    return 0;
  }
  printf("SMOKE1-TB FAIL (%d)\n", failures);
  return 1;
}
