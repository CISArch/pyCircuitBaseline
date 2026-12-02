// 逐拍 trace v2：tile 解耦寄存器 + frontend 内部 + imem 阵列
#include <cstdint>
#include <cstdio>

#include "TestTileSmoke.hpp"

int main(int argc, char **argv) {
  long runCycles = argc > 1 ? std::atol(argv[1]) : 40;
  pyc::gen::TestTileSmoke dut;
  auto &arr = dut.u_tile->u_dcache->u_dmem->array;
  auto &iarr = dut.u_tile->u_front->u_imem->array;

  FILE *f = std::fopen("workload/programs/smoke1.img", "rb");
  if (!f) { std::perror("img"); return 1; }
  int c; long off = 0;
  while ((c = std::fgetc(f)) != EOF) {
    arr.pokeByte((std::size_t)off, (std::uint8_t)c);
    iarr.pokeByte((std::size_t)off, (std::uint8_t)c);
    ++off;
  }
  std::fclose(f);

  const auto cycle = [&]() {
    dut.eval();
    dut.clk = pyc::cpp::Wire<1>(1);
    dut.tick_sample();
    dut.clk = pyc::cpp::Wire<1>(0);
    dut.eval();
  };

  dut.rst_dbg = pyc::cpp::Wire<1>(1);
  for (int i = 0; i < 4; ++i) cycle();
  dut.rst_dbg = pyc::cpp::Wire<1>(0);

  auto *tile = dut.u_tile.get();
  auto *fr = tile->u_front.get();
  auto *co = tile->u_core.get();
  for (long c = 0; c < runCycles; ++c) {
    cycle();
    std::printf("c=%03ld tile:freq_v=%d freq_pc=%llx | core:req_v=%d req_pc=%llx resp_v=%d resp_pc=%llx | front:resp_v=%d resp_pc=%llx resp_d=%08x imem_rv=%d imem_rd=%016llx | ibuf:enqv=%d insn=%08x | cmv=%d cpc=%llx\n",
                c,
                (int)tile->pyc_reg_10.value(), (unsigned long long)tile->pyc_reg_11.value(),
                (int)co->fetch_req_valid.value(), (unsigned long long)co->fetch_req_pc.value(),
                (int)co->fetch_resp_valid.value(), (unsigned long long)co->fetch_resp_pc.value(),
                (int)fr->fetch_resp_valid.value(), (unsigned long long)fr->fetch_resp_pc.value(),
                (unsigned)fr->fetch_resp_data.value(),
                (int)fr->u_imem->resp_valid.value(), (unsigned long long)fr->u_imem->resp_data.value(),
                (int)co->ibuf->enq_valid.value(), (unsigned)co->ibuf->enq_insn.value(),
                (int)tile->dbg_commit_valid.value(), (unsigned long long)tile->dbg_commit_pc.value());
  }
  return 0;
}
