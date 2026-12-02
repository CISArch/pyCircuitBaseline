#include <cstdio>
#include <cstring>
#include "SocVn__p3a6a7e77.hpp"
using pyc::gen::SocVn__p3a6a7e77;
int main(int argc, char** argv) {
    const char* img = argc > 1 ? argv[1] : "";
    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image\n"); return 2; }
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
    for (long c = 0; c < 20000; c++) {
        cycle();
        dut.dbg_mode = pyc::cpp::Wire<1>(1);
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(0);
        dut.eval();
        unsigned long long th = dut.dbg_dmem_rdata.value();
        dut.dbg_mode = pyc::cpp::Wire<1>(0);
        dut.eval();
        if (th != 0) { printf("first nonzero at c=%ld th=0x%llx pc=%llx\n", c, th, dut.dbg_commit_pc.value()); break; }
    }
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    dut.eval();
    static const char* names[32] = {"zero","ra","sp","gp","tp","t0","t1","t2","s0","s1","a0","a1","a2","a3","a4","a5","a6","a7","s2","s3","s4","s5","s6","s7","s8","s9","s10","s11","t3","t4","t5","t6"};
    for (unsigned r = 1; r < 32; r++) {
        dut.dbg_probe_addr = pyc::cpp::Wire<5>(r);
        dut.eval();
        printf("x%-2u %-3s = 0x%016llx\n", r, names[r], dut.dbg_probe_val.value());
    }
    printf("pc = 0x%010llx insn = %08x\n", dut.dbg_commit_pc.value(), dut.dbg_commit_insn.value());
    return 0;
}
