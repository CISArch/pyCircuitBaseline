#include <cstdio>
#include <cstring>
#include "tick_compat.hpp"
#include "SocVn__p3a6a7e77.hpp"
using pyc::gen::SocVn__p3a6a7e77;

// riscv-tests compliance runner: load flat image, run until tohost settles,
// verdict = tohost word (CPU 0x80008000, dmem raw word sel 0): 1 = PASS.
int main(int argc, char** argv) {
    const char* img = argc > 1 ? argv[1] : "";
    long max_cycles = argc > 2 ? atol(argv[2]) : 20000;
    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image %s\n", img); return 2; }
    static unsigned char bytes[1 << 20];
    size_t n = fread(bytes, 1, sizeof(bytes), f);
    fclose(f);
    SocVn__p3a6a7e77 dut;
    dut.clk = pyc::cpp::Wire<1>(0);
    dut.rst = pyc::cpp::Wire<1>(1);
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    dut.dbg_ld_valid = pyc::cpp::Wire<1>(0);
    dut.dbg_ld_addr = pyc::cpp::Wire<16>(0);
    dut.dbg_ld_data = pyc::cpp::Wire<64>(0);
    dut.dbg_ld_strb = pyc::cpp::Wire<8>(0);
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(0);
    dut.dbg_dmem_sel = pyc::cpp::Wire<4>(0);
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
    for (int i = 0; i < 4; i++) cycle();
    dut.rst = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    for (size_t off = 0; off < n; off += 8) {
        unsigned long long w = 0;
        for (int i = 7; i >= 0; i--) {
            unsigned char byte = (off + (size_t)i < n) ? bytes[off + i] : 0u;
            w = (w << 8) | byte;
        }
        dut.dbg_ld_valid = pyc::cpp::Wire<1>(1);
        dut.dbg_ld_addr = pyc::cpp::Wire<16>((unsigned)(off & 0xFFFF));
        dut.dbg_ld_data = pyc::cpp::Wire<64>(w);
        dut.dbg_ld_strb = pyc::cpp::Wire<8>(0xFF);
        cycle();
    }
    dut.dbg_ld_valid = pyc::cpp::Wire<1>(0);
    cycle();
    dut.dbg_mode = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    long settled = 0, last = -1;
    for (long c = 0; c < max_cycles; c++) {
        cycle();
        dut.dbg_mode = pyc::cpp::Wire<1>(1);
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(0);
        dut.eval();
        unsigned long long th = dut.dbg_dmem_rdata.value();
        dut.dbg_mode = pyc::cpp::Wire<1>(0);
        dut.eval();
        if (th == 1) { printf("%s PASS (%ld cycles)\n", img, c); return 0; }
        if (th != 0) { printf("%s FAIL tohost=0x%llx at c=%ld pc=%llx\n", img, th, c, dut.dbg_commit_pc.value()); return 1; }
        // settle detection: pc self-trapped loops keep tohost 0 forever -> rely on max_cycles
        (void)last; (void)settled;
    }
    printf("%s TIMEOUT pc=0x%010llx insn=%08x\n", img, dut.dbg_commit_pc.value(), dut.dbg_commit_insn.value());
    return 3;
}
