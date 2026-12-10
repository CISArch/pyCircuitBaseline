// Direct-load bench driver for the fir2pyc-generated TestHarness.
//
// The bench variant stubs SimDTM, so there is no debug transport: the image is
// poked straight into the SimAXIMem byte lanes and the reset vector points at
// the RAM base. The run ends on a bench halt PC, a Dhrystone result block, or
// an HTIF exit command (HTIF=1 for printf/tests images).
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <chrono>
#include <string>
#include <vector>

#include "TestHarness.hpp"

namespace {

using pyc::gen::TestHarness;
using Lane = pyc::cpp::pycSyncMemNM<25, 8, 33554432, 1, 1, true>;

constexpr unsigned long long kBase = 0x80000000ull;
constexpr unsigned long long kToHost = 0x80001000ull;
constexpr unsigned long long kFromHost = 0x80001040ull;
constexpr unsigned long long kHaltOk = 0x80007F00ull;
constexpr unsigned long long kHaltFail = 0x80007E00ull;
constexpr unsigned long long kResults = 0x80007F00ull;
constexpr unsigned kResultsMagic = 0xD09E2011u;

Lane *g_lanes[8] = {};

Lane *lane_of(unsigned long long off) { return g_lanes[7 - (off & 7u)]; }
unsigned char peek8(unsigned long long off) {
  return static_cast<unsigned char>(lane_of(off)->peekEntry(off >> 3));
}
void poke8(unsigned long long off, unsigned char v) {
  lane_of(off)->pokeEntry(off >> 3, v);
}
unsigned long long read64(unsigned long long addr) {
  unsigned long long off = addr - kBase, v = 0;
  for (int i = 7; i >= 0; --i) v = (v << 8) | peek8(off + i);
  return v;
}
void write64(unsigned long long addr, unsigned long long v) {
  unsigned long long off = addr - kBase;
  for (int i = 0; i < 8; ++i) poke8(off + i, static_cast<unsigned char>(v >> (8 * i)));
}

bool load_image(const char *path, std::vector<unsigned char> &bytes) {
  FILE *f = std::fopen(path, "rb");
  if (!f) return false;
  std::fseek(f, 0, SEEK_END);
  long n = std::ftell(f);
  std::fseek(f, 0, SEEK_SET);
  if (n <= 0) { std::fclose(f); return false; }
  bytes.resize(static_cast<size_t>(n));
  size_t got = std::fread(bytes.data(), 1, bytes.size(), f);
  std::fclose(f);
  return got == bytes.size();
}

// Minimal HTIF proxy for printf/test images: the guest writes a syscall
// request to tohost and spins on fromhost, so the driver answers write/exit
// the way fesvr would.
bool service_htif(int &exit_code, bool &done) {
  unsigned long long tohost = read64(kToHost);
  if (!tohost) return false;
  write64(kToHost, 0);
  unsigned cmd = static_cast<unsigned>((tohost >> 48) & 0xff);
  unsigned long long payload = tohost & 0x0000ffffffffffffull;
  if (payload & 1) {
    exit_code = static_cast<int>(payload >> 1);
    done = true;
    write64(kFromHost, (static_cast<unsigned long long>(cmd) << 48) | 1ull);
    return true;
  }
  unsigned long long resp = 0;
  unsigned long long n = read64(payload);
  if (n == 64) {  // SYS_write(fd, buf, len)
    unsigned long long fd = read64(payload + 8);
    unsigned long long buf = read64(payload + 16);
    unsigned long long len = read64(payload + 24);
    if (fd <= 2) {
      for (unsigned long long i = 0; i < len; ++i)
        std::fputc(peek8(buf - kBase + i), fd == 2 ? stderr : stdout);
      std::fflush(stdout);
    }
    resp = len;
  } else if (n == 93) {  // SYS_exit(code)
    exit_code = static_cast<int>(read64(payload + 8));
    done = true;
  }
  write64(payload, resp);
  write64(kFromHost, (static_cast<unsigned long long>(cmd) << 48) | 1ull);
  return true;
}

}  // namespace

int main(int argc, char **argv) {
  const char *img = argc > 1 ? argv[1] : "bench.img";
  long max_cycles = argc > 2 ? std::atol(argv[2]) : 4000000L;
  const char *case_name = argc > 3 ? argv[3] : "bench";
  const bool htif_enabled = std::getenv("HTIF") != nullptr;

  std::vector<unsigned char> bytes;
  if (!load_image(img, bytes)) {
    std::printf("no image: %s\n", img);
    return 2;
  }

  TestHarness dut;
  Lane *ls[8] = {
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_1,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_2,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_3,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_4,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_5,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_6,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_7,
      dut.mem__inst->srams__inst->AXI4RAM_rst_i1_mem_8,
  };
  for (int i = 0; i < 8; ++i) {
    if (!ls[i]) { std::fprintf(stderr, "null memory lane %d\n", i + 1); return 2; }
    g_lanes[i] = ls[i];
  }
  for (size_t i = 0; i < bytes.size(); ++i) poke8(i, bytes[i]);
  // The bench linker puts the halt loops in non-ALLOC sections, so a flat
  // objcopy image omits them; install a self-jump at both halt addresses.
  const unsigned kSelfJump = 0x0000006Fu;  // j .
  for (unsigned long long halt : {kHaltOk, kHaltFail})
    for (int i = 0; i < 4; ++i) poke8(halt - kBase + i, (kSelfJump >> (8 * i)) & 0xffu);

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

  dut.clock = pyc::cpp::Wire<1>(0);
  dut.pyc_clk = pyc::cpp::Wire<1>(0);
  dut.reset = pyc::cpp::Wire<1>(1);
  dut.pyc_rst = pyc::cpp::Wire<1>(1);
  for (int i = 0; i < 16; ++i) cycle();
  dut.reset = pyc::cpp::Wire<1>(0);
  dut.pyc_rst = pyc::cpp::Wire<1>(0);

  pyc::cpp::ProbeRegistry probes;
  dut.pyc_register_probes(probes, "top");
  const pyc::cpp::ProbeRegistry::Entry *retire = nullptr;
  const pyc::cpp::ProbeRegistry::Entry *pc = nullptr;
  for (auto kind : {pyc::cpp::ProbeKind::Wire, pyc::cpp::ProbeKind::Reg})
    for (auto *e : probes.findByKind(kind)) {
      const std::string &path = e->path;
      if (!retire && path.find("csr:ioretire") != std::string::npos) retire = e;
      if (!pc && path.find("csr:iopc") != std::string::npos) pc = e;
    }
  if (!retire || !pc) {
    std::fprintf(stderr, "missing retire/pc probes\n");
    return 2;
  }

  int exit_code = -1;
  bool htif_done = false;
  long retires = 0;
  long stop_cycle = -1;
  const char *verdict = "timeout";
  bool pass = false;

  const auto t0 = std::chrono::steady_clock::now();
  for (long c = 0; c < max_cycles; ++c) {
    cycle();
    if ((read64(kResults) & 0xffffffffull) == kResultsMagic) {
      stop_cycle = c;
      verdict = "results_magic";
      pass = true;
      break;
    }
    if (htif_enabled && service_htif(exit_code, htif_done) && htif_done) {
      stop_cycle = c;
      verdict = "htif_exit";
      pass = exit_code == 0;
      break;
    }
    if (retire->readU64()) {
      ++retires;
      unsigned long long p = pc->readU64();
      if (p == kHaltOk) { stop_cycle = c; verdict = "halt_ok"; pass = true; break; }
      if (p == kHaltFail) { stop_cycle = c; verdict = "halt_fail"; pass = false; break; }
    }
  }
  const auto t1 = std::chrono::steady_clock::now();
  const double seconds = std::chrono::duration<double>(t1 - t0).count();
  const long cycles = stop_cycle >= 0 ? stop_cycle + 1 : max_cycles;

  unsigned long long results[8] = {};
  for (int i = 0; i < 8; ++i) results[i] = read64(kResults + 4 * i) & 0xffffffffull;
  const bool globals_ok = results[0] == kResultsMagic && results[2] == 5u &&
                          results[3] == 1u && results[4] == 'A' && results[5] == 'B';
  if (std::strcmp(verdict, "results_magic") == 0 && !globals_ok) pass = false;

  std::printf("image %zu bytes, retired=%ld cycles=%ld verdict=%s exit_code=%d\n",
              bytes.size(), retires, cycles, verdict, exit_code);
  if (results[0] == kResultsMagic)
    std::printf("results: magic=%08x runs=%u Int_Glob=%d Bool=%d Ch1=%c Ch2=%c globals=%s\n",
                (unsigned)results[0], (unsigned)results[1], (int)results[2],
                (int)results[3], (char)results[4], (char)results[5],
                globals_ok ? "PASS" : "FAIL");
  std::printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"cpp\",\"status\":\"%s\","
              "\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\"}\n",
              case_name, pass ? "pass" : "fail", cycles, seconds,
              cycles / (seconds > 0 ? seconds : 1e-9), verdict);
  return pass ? 0 : 1;
}
