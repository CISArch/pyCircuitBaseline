// Generic soc_vn benchmark driver: RV64 bench images terminate in fixed
// halt loops whose addresses encode the verdict (0x80007F00 = pass,
// 0x80007E00 = fail); the runner polls the committed PC.
#include <cstdio>
#include <cstdlib>
#include <chrono>
#include "tick_compat.hpp"
#include "SocVn__p3a6a7e77.hpp"
using pyc::gen::SocVn__p3a6a7e77;

static constexpr unsigned long long HALT_OK = 0x80007F00ull;
static constexpr unsigned long long HALT_FAIL = 0x80007E00ull;

int main(int argc, char** argv) {
    const char* img = argc > 1 ? argv[1] : "bench.img";
    long max_cycles = argc > 2 ? atol(argv[2]) : 100000000L;
    const char* case_name = argc > 3 ? argv[3] : "bench";
    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image\n"); return 2; }
    static unsigned char bytes[65536];
    size_t n = fread(bytes, 1, sizeof(bytes), f);
    fclose(f);
    printf("image %zu bytes\n", n);
    SocVn__p3a6a7e77 dut;
    dut.clk = pyc::cpp::Wire<1>(0);
    dut.rst = pyc::cpp::Wire<1>(1);
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    dut.eval();
    auto cycle = [&]() {
        dut.eval();
        dut.clk = pyc::cpp::Wire<1>(1);
        rocket_tools::tick_edge(dut);
        dut.eval();
        dut.clk = pyc::cpp::Wire<1>(0);
        rocket_tools::tick_edge(dut);
        dut.eval();
    };
    for (int i = 0; i < 4; i++) cycle();
    dut.rst = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    for (size_t off = 0; off + 8 <= n; off += 8) {
        unsigned long long w = 0;
        for (int i = 7; i >= 0; i--) { w = (w << 8) | bytes[off + i]; }
        unsigned a16 = (unsigned)(off & 0xFFFF);
        dut.dbg_ld_valid = pyc::cpp::Wire<1>(1);
        dut.dbg_ld_addr = pyc::cpp::Wire<16>(a16);
        dut.dbg_ld_data = pyc::cpp::Wire<64>(w);
        dut.dbg_ld_strb = pyc::cpp::Wire<8>(0xFF);
        cycle();
    }
    dut.dbg_ld_valid = pyc::cpp::Wire<1>(0);
    cycle();
    printf("load done\n");
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    dut.eval();
    printf("[pre-release] pc=0x%010llx\n", dut.dbg_commit_pc.value());
    dut.dbg_mode = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    printf("[post-release] pc=0x%010llx\n", dut.dbg_commit_pc.value());
    bool done = false;
    bool pass = false;
    long hc = -1;
    const auto begin = std::chrono::steady_clock::now();
    for (long c = 0; c < max_cycles; c++) {
        cycle();
        unsigned long long pc = dut.dbg_commit_pc.value();
        if (pc == HALT_OK) { done = true; pass = true; hc = c; break; }
        if (pc == HALT_FAIL) { done = true; pass = false; hc = c; break; }
    }
    const auto end = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(end - begin).count();
    printf("%s at cycle %ld\n", done ? (pass ? "BENCHMARK PASS" : "BENCHMARK FAIL") : "NOT COMPLETED", hc);
    printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"cpp\",\"status\":\"%s\",\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\"}\n",
        case_name, (done && pass) ? "pass" : "fail", done ? hc : -1, seconds,
        done ? (double)hc / (seconds > 0 ? seconds : 1e-9) : 0.0,
        done ? (pass ? "halt_ok" : "halt_fail") : "timeout");
    return (done && pass) ? 0 : 1;
}
