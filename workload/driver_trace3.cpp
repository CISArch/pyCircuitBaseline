// per-cycle trace, exported ports only
#include <cstdint>
#include <cstdio>
#include <cstdlib>

#include "TestSocFlat.hpp"

using pyc::gen::TestSocFlat;

static const uint64_t IMG[] = {
    0x0070011300500093ULL, 0x80000237002081b3ULL,
    0x0884350308683023ULL, 0x0000006f00c0006fULL,
};
static const int NQ = 4;

int main(int argc, char **argv) {
  int runCycles = (argc > 1) ? atoi(argv[1]) : 14;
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

  dut.rst_dbg = pyc::cpp::Wire<1>(0);
  dut.dbg_mode = pyc::cpp::Wire<1>(0);
  dut.eval();
  cycle();

  for (int c = 0; c < runCycles; ++c) {
    cycle();
    unsigned cv = (unsigned)dut.dbg_commit_valid.value();
    unsigned pc = (unsigned)dut.dbg_commit_pc.value();
    unsigned xi = (unsigned)dut.dbg_commit_insn.value();
    unsigned fa = (unsigned)dut.dbg_fetch.value();
    unsigned long long qq = dut.dbg_i_rdata.value();
    printf("c=%03d cv=%u cpc=%02x xinsn=%08x fa=%03x q=%016llx\\n", c, cv, pc, xi, fa, qq);
  }

  auto probe = [&](unsigned idx) -> uint64_t {
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(idx);
    dut.eval();
    cycle();
    dut.eval();
    return dut.dbg_probe_val.value();
  };
  printf("x1=%llu x2=%llu x3=%llu x4=%llx x10=%llu\\n",
         (unsigned long long)probe(1), (unsigned long long)probe(2),
         (unsigned long long)probe(3), (unsigned long long)probe(4),
         (unsigned long long)probe(10));

  dut.dbg_mode = pyc::cpp::Wire<1>(1);
  dut.dbg_d_raddr = pyc::cpp::Wire<24>(128);
  dut.eval();
  cycle();
  dut.eval();
  printf("mem[0x80]=0x%016llx\\n", (unsigned long long)dut.dbg_d_rdata.value());
  {
    auto *mp = &dut.u_soc->dmem;
    for (int base = 0; base < 160; base += 16) {
      printf("mem[%03d]:", base);
      for (int b = 0; b < 16; ++b)
        printf(" %02x", (unsigned)mp->peekByte(base + b));
      printf("\n");
    }
  }
  return 0;
}
