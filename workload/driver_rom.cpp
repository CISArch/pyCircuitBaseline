// 真内存 soc_rom driver（镜像装载 + 逐拍 trace）
#include <cstdint>
#include <cstdio>

#include "TestSocRom.hpp"

using pyc::gen::TestSocRom;

static const uint64_t IMG[] = {
    0x0000011300500093ULL,
    0xFE114CE300110113ULL,
    0x0800350308203023ULL,
    0x000000130000006FULL,
};

int main() {
  TestSocRom dut;

  dut.clk = pyc::cpp::Wire<1>(0);
  dut.rst = pyc::cpp::Wire<1>(1);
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

  // reset 2 cycles
  for (int i = 0; i < 2; ++i) cycle();

  // 装载镜像（imem + dmem）
  for (int k = 0; k < 4; ++k) {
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
  dut.dbg_d_wvalid = pyc::cpp::Wire<1>(0);
  dut.eval();
  cycle();

  // 释放复位 + 运行
  dut.rst = pyc::cpp::Wire<1>(0);
  dut.dbg_mode = pyc::cpp::Wire<1>(0);
  dut.eval();
  cycle();
  for (int c = 0; c < 40; ++c) {
    cycle();
    unsigned cv = (unsigned)dut.dbg_commit_valid.value();
    unsigned pc = (unsigned)dut.dbg_commit_pc.value();
    unsigned xi = (unsigned)dut.dbg_commit_insn.value();
    unsigned long long dd = dut.dbg_d_rdata.value();
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(2); dut.eval();
    unsigned long long x2v = dut.dbg_probe_val.value();
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(1); dut.eval();
    unsigned long long x1v = dut.dbg_probe_val.value();
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(10); dut.eval();
    unsigned long long x10v = dut.dbg_probe_val.value();
    printf("c=%03d cv=%u pc=%02x insn=%08x x1=%llu x2=%llu x10=%llu d128=%016llx\n", c, cv, pc, xi, x1v, x2v, x10v, (unsigned long long)dd);
  }

  // 探针
  auto probe = [&](unsigned idx) -> uint64_t {
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(idx);
    dut.eval();
    cycle();
    dut.eval();
    return dut.dbg_probe_val.value();
  };
  printf("x1=%llu x2=%llu x10=%llu\n",
         (unsigned long long)probe(1), (unsigned long long)probe(2),
         (unsigned long long)probe(10));
  printf("data128=%llu\n", (unsigned long long)dut.dbg_d_rdata.value());

  // 原始内存 dump
  {
    auto *mp = &dut.u_soc->imem;
    printf("imem[0..31]:");
    for (int b = 0; b < 32; ++b)
      printf(" %02x", (unsigned)mp->peekByte(b));
    printf("\n");
    auto *dp = &dut.u_soc->dmem;
    printf("dmem[0..31]:");
    for (int b = 0; b < 32; ++b)
      printf(" %02x", (unsigned)dp->peekByte(b));
    printf("\n");
    printf("dmem[128..135]:");
    for (int b = 128; b < 136; ++b)
      printf(" %02x", (unsigned)dp->peekByte(b));
    printf("\n");
  }
  return 0;
}