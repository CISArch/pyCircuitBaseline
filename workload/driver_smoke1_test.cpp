// smoke1 程序级测试（断言式 driver）：与 driver_trace3 相同的自由运行时序（已验证），
// 程序换用 SD/LD 镜像并加入体系结构状态断言。通过 = exit 0。
#include <cstdint>
#include <cstdio>
#include <cstdlib>

#include "TestSocFlat.hpp"

using pyc::gen::TestSocFlat;

// smoke1 (SD/LD): addi x1,5; addi x2,7; add x3,x1,x2; lui x4,0x80000;
//                 sd x3,128(x4); ld x10,128(x4); jal done; self
static const uint64_t IMG[] = {
    0x0070011300500093ULL, 0x80000237002081b3ULL,
    0x0884350308683023ULL, 0x0000006f00c0006fULL,
};
static const int NQ = 4;

static int failures = 0;
static void check(uint64_t got, uint64_t want, const char *msg) {
  if (got != want) {
    printf("FAIL: %s (got=%llu want=%llu)\n", msg,
           (unsigned long long)got, (unsigned long long)want);
    ++failures;
  }
}

int main(int argc, char **argv) {
  int runCycles = (argc > 1) ? atoi(argv[1]) : 40;
  TestSocFlat dut;

  dut.clk = pyc::cpp::Wire<1>(0);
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

  auto cycle = [&]() {
    dut.eval();
    dut.clk = pyc::cpp::Wire<1>(1);
    dut.tick_sample();
    dut.tick_commit();
    dut.eval();
    dut.clk = pyc::cpp::Wire<1>(0);
    dut.tick_sample();
    dut.tick_commit();
    dut.eval();
  };

  // 装载镜像（imem + dmem 同镜像；地址单位 = 字节，k*8）
  for (int k = 0; k < NQ; ++k) {
    dut.dbg_i_wvalid = pyc::cpp::Wire<1>(1);
    dut.dbg_i_waddr = pyc::cpp::Wire<24>(k * 8);
    dut.dbg_i_wdata = pyc::cpp::Wire<64>(IMG[k]);
    dut.dbg_i_wstrb = pyc::cpp::Wire<8>(0xFF);
    dut.dbg_d_wvalid = pyc::cpp::Wire<1>(1);
    dut.dbg_d_waddr = pyc::cpp::Wire<24>(k * 8);
    dut.dbg_d_wdata = pyc::cpp::Wire<64>(IMG[k]);
    dut.dbg_d_wstrb = pyc::cpp::Wire<8>(0xFF);
    dut.eval();
    cycle();
  }
  dut.dbg_i_wvalid = pyc::cpp::Wire<1>(0);
  dut.dbg_i_wstrb = pyc::cpp::Wire<8>(0);
  dut.dbg_d_wvalid = pyc::cpp::Wire<1>(0);
  dut.dbg_d_wstrb = pyc::cpp::Wire<8>(0);
  dut.eval();
  cycle();

  // 复位释放，自由运行
  dut.rst_dbg = pyc::cpp::Wire<1>(0);
  dut.dbg_mode = pyc::cpp::Wire<1>(0);
  dut.eval();
  cycle();
  for (int c = 0; c < runCycles; ++c) cycle();

  // 体系结构状态断言
  auto probe = [&](unsigned idx) -> uint64_t {
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(idx);
    dut.eval();
    cycle();
    dut.eval();
    return dut.dbg_probe_val.value();
  };
  check(probe(1), 5, "x1 == 5 (addi)");
  check(probe(2), 7, "x2 == 7 (addi)");
  check(probe(3), 12, "x3 == 12 (add)");
  check(probe(4), 0x80000000ULL, "x4 == 0x80000000 (lui)");
  check(probe(10), 12, "x10 == 12 (ld round-trip)");

  // dbg 读回 [0x80]
  dut.dbg_mode = pyc::cpp::Wire<1>(1);
  dut.dbg_d_raddr = pyc::cpp::Wire<24>(128);
  dut.eval();
  cycle();
  dut.eval();
  check(dut.dbg_d_rdata.value(), 12, "mem[0x80] == 12 (sd round-trip)");

  if (failures == 0) {
    printf("SMOKE1 PASS\n");
    return 0;
  }
  printf("SMOKE1 FAIL (%d)\n", failures);
  return 1;
}
