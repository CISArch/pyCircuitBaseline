#include <cstdio>
#include <cstring>
#include "SocVnPipe__p3a6a7e77.hpp"
using pyc::gen::SocVnPipe__p3a6a7e77;

int main(int argc, char** argv) {
    const char* img = argc > 1 ? argv[1] : "";
    long max_cycles = argc > 2 ? atol(argv[2]) : 20000;
    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image %s\n", img); return 2; }
    static unsigned char bytes[1 << 20];
    size_t n = fread(bytes, 1, sizeof(bytes), f);
    fclose(f);
    SocVnPipe__p3a6a7e77 dut;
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
        dut.tick();
        dut.transfer();
        dut.eval();
        dut.clk = pyc::cpp::Wire<1>(0);
        dut.tick();
        dut.transfer();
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
    for (long c = 0; c < max_cycles; c++) {
        cycle();
        dut.dbg_mode = pyc::cpp::Wire<1>(1);
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(0);
        dut.eval();
        unsigned long long th = dut.dbg_dmem_rdata.value();
        dut.dbg_mode = pyc::cpp::Wire<1>(0);
        dut.eval();
        printf("c=%04ld pc=%010llx insn=%08x tohost=%llx s2v=%u pend=%u pcreg=%010llx\n", c,
            dut.dbg_commit_pc.value(), dut.dbg_commit_insn.value(), th,
            (unsigned)dut.dbg_s2_valid.value(), (unsigned)dut.dbg_amo_pend.value(),
            dut.dbg_pc_reg.value());
        if (th == 1) { printf("PASS\n"); return 0; }
        if (th != 0) { printf("FAIL tohost=%llx\n", th); return 1; }
    }
    printf("TIMEOUT\n");
    return 3;
}
