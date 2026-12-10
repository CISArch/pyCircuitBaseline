// Verilator top for the soc_vn bench protocol (RV64 flat-image, fixed halt
// addresses encode the verdict: 0x80007F00 = pass, 0x80007E00 = fail).
#include <cstdio>
#include <cstdlib>
#include <chrono>
#include <cstring>
#include <verilated.h>
#include "VTestSocVn.h"

static constexpr unsigned long long HALT_OK = 0x80007F00ull;
static constexpr unsigned long long HALT_FAIL = 0x80007E00ull;

static VTestSocVn* top = nullptr;

static void set_inputs(unsigned rst, unsigned dbg_mode, unsigned ld_valid,
                       unsigned a16, unsigned long long w, unsigned selw) {
    top->clk = 0;
    top->rst = rst;
    top->dbg_mode = dbg_mode;
    top->dbg_ld_valid = ld_valid;
    top->dbg_ld_addr = static_cast<unsigned short>(a16);
    top->dbg_ld_data = w;
    top->dbg_ld_strb = 0xFF;
    top->dbg_probe_addr = 0;
    top->dbg_dmem_sel = selw;
}

static void cycle() {
    set_inputs(0, top->dbg_mode, top->dbg_ld_valid, top->dbg_ld_addr,
               top->dbg_ld_data, top->dbg_dmem_sel);
    top->clk = 0; top->eval();
    top->clk = 1; top->eval();
    top->clk = 0; top->eval();
}

static unsigned long long pc() { return static_cast<unsigned long long>(top->dbg_commit_pc); }

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    const char* img = argc > 1 ? argv[1] : "bench.img";
    long max_cycles = argc > 2 ? atol(argv[2]) : 100000000L;
    const char* case_name = argc > 3 ? argv[3] : "bench";

    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image\n"); return 2; }
    static unsigned char bytes[65536];
    size_t n = fread(bytes, 1, sizeof(bytes), f);
    fclose(f);
    printf("image %zu bytes\n", n);

    top = new VTestSocVn;
    set_inputs(1, 1, 0, 0, 0, 0);
    top->eval();
    for (int i = 0; i < 4; i++) cycle();
    top->rst = 0;
    top->eval();
    cycle();

    for (size_t off = 0; off + 8 <= n; off += 8) {
        unsigned long long w = 0;
        for (int i = 7; i >= 0; i--) { w = (w << 8) | bytes[off + i]; }
        set_inputs(0, 1, 1, static_cast<unsigned>(off & 0xFFFF), w, 0);
        top->eval();
        cycle();
    }
    set_inputs(0, 1, 0, 0, 0, 0);
    top->eval();
    cycle();
    printf("load done\n");

    set_inputs(0, 1, 0, 0, 0, 0);
    top->eval();
    printf("[pre-release] pc=0x%010llx\n", pc());
    set_inputs(0, 0, 0, 0, 0, 0);
    top->eval();
    cycle();
    printf("[post-release] pc=0x%010llx\n", pc());

    bool done = false;
    bool pass = false;
    long hc = -1;
    const auto begin = std::chrono::steady_clock::now();
    long c = 0;
    for (; c < max_cycles; c++) {
        cycle();
        unsigned long long p = pc();
        if (p == HALT_OK) { done = true; pass = true; hc = c; break; }
        if (p == HALT_FAIL) { done = true; pass = false; hc = c; break; }
    }
    const auto end = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(end - begin).count();
    printf("%s at cycle %ld\n", done ? (pass ? "BENCHMARK PASS" : "BENCHMARK FAIL") : "NOT COMPLETED", hc);
    printf("AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"verilator\",\"status\":\"%s\",\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\"}\n",
        case_name, (done && pass) ? "pass" : "fail", done ? hc : -1, seconds,
        done ? (double)hc / (seconds > 0 ? seconds : 1e-9) : 0.0,
        done ? (pass ? "halt_ok" : "halt_fail") : "timeout");
    return (done && pass) ? 0 : 1;
}
