#include <cstdio>
#include <cstring>
#include "SocVn__p3a6a7e77.hpp"
using pyc::gen::SocVn__p3a6a7e77;
static long hist_pc[4096], hist_c[4096];
static unsigned hist_in[4096];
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
    long hlen = 0, hc = 0;
    for (long c = 0; c < 20000; c++) {
        cycle();
        hc = c;
        dut.dbg_mode = pyc::cpp::Wire<1>(1);
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(0);
        dut.eval();
        unsigned long long th = dut.dbg_dmem_rdata.value();
        unsigned long long pc = dut.dbg_commit_pc.value();
        unsigned in = dut.dbg_commit_insn.value();
        dut.dbg_mode = pyc::cpp::Wire<1>(0);
        dut.eval();
        hist_pc[hlen & 4095] = pc; hist_in[hlen & 4095] = in; hist_c[hlen & 4095] = c; hlen++;
        if (th != 0) {
            printf("STOP c=%ld th=0x%llx\n", c, th);
            long start = hlen >= 60 ? hlen - 60 : 0;
            for (long k = start; k < hlen; k++)
                printf("c=%04ld pc=%010llx insn=%08x\n", hist_c[k & 4095], hist_pc[k & 4095], hist_in[k & 4095]);
            dut.dbg_mode = pyc::cpp::Wire<1>(1);
            dut.eval();
            static const unsigned probes[] = {3, 7, 11, 12, 14, 15, 16};
            for (unsigned rr : probes) {
                dut.dbg_probe_addr = pyc::cpp::Wire<5>(rr);
                dut.eval();
                printf("x%-2u = 0x%016llx\n", rr, dut.dbg_probe_val.value());
            }
            return 1;
        }
    }
    printf("timeout\n");
    return 3;
}
