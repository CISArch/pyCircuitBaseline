// Dhrystone 闭环驱动（tile 生成模型）。
// 装载：dmem 阵列成员 pokeByte 平铺 dhrystone.img（基址 0x80000000，字节偏移 0 起）。
// htif：轮询 tohost（+0x1000）→ magic 0x02000000 → sys_write/sys_exit 处理 → fromhost=1 ack（poke +0x1040）。
// PASS 判据：sys_exit(code) → tohost=(code<<1)|1 且 code==0；同时打印完成拍数与 cycles/s。
// TODO(integration)：dmem 阵列成员名（u_dcache→内部 mem_model→async_mem "array"）以生成头文件为准；
//                    周期驱动 API 名（comb/tick/tick_commit 或 step）以生成代码为准（参照 essent r18 driver.cpp）。
#include <chrono>
#include <cstdio>
#include <cstring>
#include <vector>

#include "tile.hpp"   // 生成的顶层头（联调时修正路径/名）

static constexpr std::uint64_t BASE = 0x80000000ULL;
static constexpr std::uint64_t TOHOST_OFF = 0x1000;
static constexpr std::uint64_t FROMHOST_OFF = 0x1040;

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
  auto img = loadFile(argc > 1 ? argv[1] : "dhrystone.img");
  pyc::gen::RocketTile dut;

  // ---- 装载镜像（TODO(integration): 换成实际 dmem 阵列成员访问路径）----
  // for (size_t i = 0; i < img.size(); ++i) dut.<dmem_array>.pokeByte(i, img[i]);

  // ---- 周期驱动（TODO(integration): 与生成代码的周期 API 对齐）----
  const auto cycle = [&]() {
    dut.comb();
    dut.clock = pyc::cpp::Wire<1>(1);
    dut.tick_sample(); dut.tick_commit();
    dut.comb();
    dut.clock = pyc::cpp::Wire<1>(0);
    dut.tick_sample(); dut.tick_commit();
  };

  // 复位：rst_dbg=1 保持 4 拍（装载走构造期 poke，无需 dbg 端口时序）
  dut.rst_dbg = pyc::cpp::Wire<1>(1);
  for (int i = 0; i < 4; ++i) cycle();
  dut.rst_dbg = pyc::cpp::Wire<1>(0);

  std::uint64_t cyc = 0;
  auto t0 = std::chrono::steady_clock::now();
  const std::uint64_t pollEvery = 50;   // htif 轮询周期（campaign 4.15 建议 50-100）
  const std::uint64_t maxCycles = 200ull * 1000 * 1000;

  auto peek64 = [&](std::uint64_t off) {
    std::uint64_t v = 0;
    for (int b = 7; b >= 0; --b) v = (v << 8) | 0 /* TODO: dut.<dmem_array>.peekByte(off + b) */;
    return v;
  };
  auto poke64 = [&](std::uint64_t off, std::uint64_t v) {
    for (int b = 0; b < 8; ++b) { /* TODO: dut.<dmem_array>.pokeByte(off + b, (v >> (8 * b)) & 0xFF); */ }
  };

  int done = -1;
  for (; cyc < maxCycles; cyc += pollEvery) {
    for (std::uint64_t k = 0; k < pollEvery; ++k) cycle();
    std::uint64_t tohost = peek64(TOHOST_OFF);
    if (tohost == 0) continue;
    if (tohost & 1) {   // 退出码直写形态（riscv-tests 风格）
      std::uint64_t code = (tohost >> 1);
      std::printf("tohost=0x%llx code=%llu (%s)\n", (unsigned long long)tohost,
                  (unsigned long long)code, code == 0 ? "PASS" : "FAIL");
      done = code == 0 ? 0 : 1;
      break;
    }
    // htif syscall：mem[8B] 命令块 = {magic(0x02000000) | (dev<<24)|(cmd<<48)}
    if (((tohost >> 48) & 0xFFFF) == 0) {
      std::uint64_t magic = tohost & 0xFFFFFFFFULL;
      std::uint64_t cmd = (tohost >> 48) & 0x0ULL; // 结构见下方展开
      // riscv-pk htif：tohost 指向 {magic:32, syscall:16(高 48 位含 dev:24,cmd:16)}，实际数据在 tohost 值低位 32b？ 
      // 以 p-riscv 约定：*(uint64*)tohost_addr 为 syscall 描述：bit[63:48]=cmd(1=exit? 2=... ) 视镜像而定；
      // TODO(integration): 按 4.15 的实测镜像（tohost=缓冲指针 0x80024cc0）核对块布局后补全：
      //   sys_write(fd,buf,n): 打印 + fromhost ack；sys_exit(code): tohost=(code<<1)|1 后 PASS。
      (void)magic; (void)cmd;
    }
    // fallback：无法识别 → 报告现场并退出
    std::printf("UNKNOWN tohost=0x%llx @cyc=%llu\n", (unsigned long long)tohost, (unsigned long long)cyc);
    done = 2;
    break;
  }

  double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
  std::printf("cycles=%llu wall=%.2fs %.0f cycles/s\n", (unsigned long long)cyc, s, cyc / s);
  return done;
}
