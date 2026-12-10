// comb ROM soc_rom3 driver（smoke3 全 ALU 验证）
#include <cstdint>
#include <cstdio>

#include "TestSocRom3.hpp"

using pyc::gen::TestSocRom3;

int main() {
  TestSocRom3 dut;

  dut.clk = pyc::cpp::Wire<1>(0);
  dut.rst = pyc::cpp::Wire<1>(1);
  dut.dbg_mode = pyc::cpp::Wire<1>(0);
  dut.dbg_probe_addr = pyc::cpp::Wire<5>(0);
  dut.dbg_d_raddr = pyc::cpp::Wire<24>(0);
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

  for (int i = 0; i < 3; ++i) cycle();
  dut.rst = pyc::cpp::Wire<1>(0);
  dut.eval();
  cycle();
  for (int c = 0; c < 40; ++c) {
    cycle();
    unsigned cv = (unsigned)dut.dbg_commit_valid.value();
    unsigned pc = (unsigned)dut.dbg_commit_pc.value();
    unsigned xi = (unsigned)dut.dbg_commit_insn.value();
    printf("c=%03d cv=%u pc=%02x insn=%08x\n", c, cv, pc, xi);
  }

  auto probe = [&](unsigned idx) -> uint64_t {
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(idx);
    dut.eval();
    cycle();
    dut.eval();
    return dut.dbg_probe_val.value();
  };
  printf("x1=%llu x2=%llu x3=%llu x4=%llu x5=%llu x7=%llu x8=%llu x9=%llu x11=%llu x12=%llu x13=%llx x14=%llx\n",
    (unsigned long long)probe(1), (unsigned long long)probe(2), (unsigned long long)probe(3),
    (unsigned long long)probe(4), (unsigned long long)probe(5), (unsigned long long)probe(7),
    (unsigned long long)probe(8), (unsigned long long)probe(9), (unsigned long long)probe(11),
    (unsigned long long)probe(12), (unsigned long long)probe(13), (unsigned long long)probe(14));
  return 0;
}