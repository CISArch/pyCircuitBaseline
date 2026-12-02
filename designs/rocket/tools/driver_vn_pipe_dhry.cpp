#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include "SocVnPipe__p3a6a7e77.hpp"
using pyc::gen::SocVnPipe__p3a6a7e77;
int main(int argc, char** argv) {
    const char* img = argc > 1 ? argv[1] : "workload/dhrystone64.img";
    long max_cycles = argc > 2 ? atol(argv[2]) : 3000000;
    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image\n"); return 2; }
    static unsigned char bytes[65536];
    size_t n = fread(bytes, 1, 65536, f);
    fclose(f);
    printf("image %zu bytes\n", n);
    SocVnPipe__p3a6a7e77 dut;
    dut.clk = pyc::cpp::Wire<1>(0);
    dut.rst = pyc::cpp::Wire<1>(1);
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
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
    // ---- load: flat 64KB space; <0x8000 -> imem, >=0x8000 -> dmem(+8) ----
    for (size_t off = 0; off < n; off += 8) {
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
    // ---- run ----
    dut.dbg_mode = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    printf("[post-release] pc=0x%010llx\n", dut.dbg_commit_pc.value());
    bool done = false;
    long hc = -1;
    const auto begin = std::chrono::steady_clock::now();
    for (long c = 0; c < max_cycles; c++) {
        cycle();
        unsigned long long pc = dut.dbg_commit_pc.value();
        if (pc == 0x80000250) { done = true; hc = c; break; }
        if (pc == 8) { done = true; hc = c; break; }
    }
    const auto end = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(end - begin).count();
    printf("%s at cycle %ld\n", done ? "BENCHMARK COMPLETE" : "NOT COMPLETED", hc);
    // ---- final diagnostics ----
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    cycle();
    auto rdw = [&](unsigned word) {
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(word & 0xF);
        dut.eval();
        unsigned long long v = dut.dbg_dmem_rdata.value();
        return v;
    };
    unsigned long long w_38 = rdw(7), w_30 = rdw(6), w_20 = rdw(4), w_28 = rdw(5);
    printf("Int_Glob  @0x8038 = %lld (expect 5)\n", (long long)(int)(w_38 & 0xFFFFFFFF));
    printf("Enum      @0x8030 = %lld\n", (long long)(int)(w_30 & 0xFFFFFFFF));
    printf("Ch_2@0x34=%02llx Ch_1@0x35=%02llx Bool@0x36=%llu  (expect 42 41 1)\n",
        (w_30 >> 32) & 0xFF, (w_30 >> 40) & 0xFF, (w_30 >> 48) & 0xFF);
    printf("Next_Ptr_Glob @0x8020 = %llx (expect 80008040)\n", w_20);
    printf("Ptr_Glob      @0x8028 = %llx (expect 80008070)\n", w_28);
    int ok = ((w_38 & 0xFFFFFFFF) == 5) && (((w_30 >> 48) & 0xFF) == 1) &&
             (((w_30 >> 40) & 0xFF) == 0x41) && (((w_30 >> 32) & 0xFF) == 0x42);
    printf("%s\n", ok ? "=== DHRYSTONE GLOBALS PASS ===" : "=== GLOBALS MISMATCH ===");
    printf("RESULT backend=cpp cycles=%ld seconds=%.3f cycles_per_second=%.1f\n",
        done ? hc : -1, seconds, (done ? hc : 0) / (seconds > 0 ? seconds : 1e-9));
    return ok ? 0 : 1;
}
