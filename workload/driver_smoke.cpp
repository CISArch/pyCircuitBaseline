// tile 冒烟驱动（lead）：直 poke dmem 阵列装载 smoke1 → 跑核 → 读提交流 + 判定字。
// 访问路径：dut.u_tile->u_dcache->u_dmem->array（pycAsyncMemNM<25,64,32Mi>，pokeByte/peekByte）。
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <vector>

#include "TestTileSmoke.hpp"

static std::vector<std::uint8_t> loadFile(const char *p) {
  FILE *f = std::fopen(p, "rb");
  if (!f) { std::perror(p); std::exit(1); }
  std::fseek(f, 0, SEEK_END); long n = std::ftell(f); std::fseek(f, 0, SEEK_SET);
  std::vector<std::uint8_t> b(n);
  if (std::fread(b.data(), 1, n, f) != (std::size_t)n) std::exit(1);
  std::fclose(f);
  return b;
}

int main(int argc, char **argv) {
  auto img = loadFile(argc > 1 ? argv[1] : "workload/programs/smoke1.img");
  long runCycles = argc > 2 ? std::atol(argv[2]) : 2000;

  pyc::gen::TestTileSmoke dut;
  auto &arr = dut.u_tile->u_dcache->u_dmem->array;

  for (std::size_t i = 0; i < img.size(); ++i) arr.pokeByte(i, img[i]);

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

  std::uint64_t commits = 0;
  const bool trace = std::getenv("TRACE") != nullptr;
  for (long c = 0; c < runCycles; ++c) {
    cycle();
    if (dut.u_tile->dbg_commit_valid.value() == 1) {
      ++commits;
      if (trace)
        std::printf("c=%ld pc=0x%llx insn=0x%08x\n", c,
                    (unsigned long long)dut.u_tile->dbg_commit_pc.value(),
                    (unsigned)dut.u_tile->dbg_commit_insn.value());
    }
  }

  std::uint64_t v80 = 0, v88 = 0;
  for (int b = 7; b >= 0; --b) v80 = (v80 << 8) | arr.peekByte(0x80 + b);
  for (int b = 7; b >= 0; --b) v88 = (v88 << 8) | arr.peekByte(0x88 + b);
  std::printf("commits=%llu mem[0x80]=0x%llx mem[0x88]=0x%llx\n",
              (unsigned long long)commits, (unsigned long long)v80, (unsigned long long)v88);
  bool pass = (v80 == 12) && (v88 == 0x55AA55AAull);
  std::printf("%s\n", pass ? "SMOKE PASS" : "SMOKE FAIL");
  return pass ? 0 : 1;
}
