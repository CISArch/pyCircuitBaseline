// Verilator top for soc_vn_pipe riscv-tests compliance runs (tohost verdict).
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <verilated.h>
#include "VTestSocVnPipe.h"

static VTestSocVnPipe* top = nullptr;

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

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    const char* img = argc > 1 ? argv[1] : "";
    long max_cycles = argc > 2 ? atol(argv[2]) : 20000;
    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image %s\n", img); return 2; }
    static unsigned char bytes[1 << 20];
    size_t n = fread(bytes, 1, sizeof(bytes), f);
    fclose(f);
    top = new VTestSocVnPipe;
    set_inputs(1, 1, 0, 0, 0, 0);
    top->eval();
    for (int i = 0; i < 4; i++) cycle();
    top->rst = 0;
    top->eval();
    cycle();
    for (size_t off = 0; off + 8 <= n; off += 8) {
        unsigned long long w = 0;
        for (int i = 7; i >= 0; i--) {
            unsigned char byte = (off + (size_t)i < n) ? bytes[off + i] : 0u;
            w = (w << 8) | byte;
        }
        set_inputs(0, 1, 1, static_cast<unsigned>(off & 0xFFFF), w, 0);
        top->eval();
        cycle();
    }
    set_inputs(0, 1, 0, 0, 0, 0);
    top->eval();
    cycle();
    set_inputs(0, 0, 0, 0, 0, 0);
    top->eval();
    cycle();
    for (long c = 0; c < max_cycles; c++) {
        cycle();
        set_inputs(0, 1, 0, 0, 0, 0);
        top->eval();
        unsigned long long th = static_cast<unsigned long long>(top->dbg_dmem_rdata);
        set_inputs(0, 0, 0, 0, 0, 0);
        top->eval();
        if (th == 1) { printf("%s PASS (%ld cycles)\n", img, c); return 0; }
        if (th != 0) { printf("%s FAIL tohost=0x%llx at c=%ld pc=0x%llx\n", img, th, c,
                              static_cast<unsigned long long>(top->dbg_commit_pc)); return 1; }
    }
    printf("%s TIMEOUT pc=0x%010llx\n", img, static_cast<unsigned long long>(top->dbg_commit_pc));
    return 3;
}
