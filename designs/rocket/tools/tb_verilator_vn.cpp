// Verilator top for the soc_vn Dhrystone run (RV64 flat-image protocol).
#include <cstdio>
#include <cstdlib>
#include <chrono>
#include <cstring>
#include <verilated.h>
#include "VTestSocVn.h"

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
static unsigned long long dmem_rdata() { return static_cast<unsigned long long>(top->dbg_dmem_rdata); }

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    const char* img = argc > 1 ? argv[1] : "dhrystone64.img";
    unsigned runs = argc > 2 ? static_cast<unsigned>(atoi(argv[2])) : 10;
    long max_cycles = argc > 3 ? atol(argv[3]) : 3000000;

    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image\n"); return 2; }
    static unsigned char bytes[65536];
    size_t n = fread(bytes, 1, 65536, f);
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
    long hc = -1;
    const auto begin = std::chrono::steady_clock::now();
    long c = 0;
    for (; c < max_cycles; c++) {
        cycle();
        unsigned long long p = pc();
        if (p == 0x80000250) { done = true; hc = c; break; }
        if (p == 8) { done = true; hc = c; break; }
    }
    const auto end = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(end - begin).count();
    printf("%s at cycle %ld\n", done ? "BENCHMARK COMPLETE" : "NOT COMPLETED", hc);

    set_inputs(0, 1, 0, 0, 0, 0);
    top->eval();
    unsigned long long w_38 = 0, w_30 = 0, w_20 = 0, w_28 = 0;
    for (unsigned sel = 0; sel < 16; sel++) {
        set_inputs(0, 1, 0, 0, 0, sel);
        top->eval();
        unsigned long long v = dmem_rdata();
        if (sel == 7) w_38 = v;
        if (sel == 6) w_30 = v;
        if (sel == 4) w_20 = v;
        if (sel == 5) w_28 = v;
    }
    int ok = ((w_38 & 0xFFFFFFFFULL) == 5) && (((w_30 >> 48) & 0xFF) == 1) &&
             (((w_30 >> 40) & 0xFF) == 0x41) && (((w_30 >> 32) & 0xFF) == 0x42);
    printf("Int_Glob  @0x8038 = %lld (expect 5)\n", (long long)(int)(w_38 & 0xFFFFFFFF));
    printf("Bool/Ch_1/Ch_2 = %llu %02llx %02llx (expect 1 41 42)\n",
        (w_30 >> 48) & 0xFF, (w_30 >> 40) & 0xFF, (w_30 >> 32) & 0xFF);
    printf("%s\n", ok ? "=== DHRYSTONE GLOBALS PASS ===" : "=== GLOBALS MISMATCH ===");
    printf("AUTO_PERF_RESULT {\"case\":\"dhrystone\",\"backend\":\"verilator\",\"status\":\"%s\",\"cycles\":%ld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\"}\n",
        (ok && done) ? "pass" : "fail", done ? hc : c, seconds,
        (done ? hc : c) / (seconds > 0 ? seconds : 1e-9),
        ok ? "GLOBALS PASS" : "GLOBALS MISMATCH");
    printf("runs=%u\n", runs);
    delete top;
    return ok ? 0 : 1;
}
