#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "tick_compat.hpp"
#include "SocVn__p3a6a7e77.hpp"
using pyc::gen::SocVn__p3a6a7e77;
int main(int argc, char** argv) {
    const char* img = argc > 1 ? argv[1] : "workload/dhrystone64.img";
    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image\n"); return 2; }
    static unsigned char bytes[65536];
    size_t n = fread(bytes, 1, 65536, f);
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
    for (unsigned selw = 0; selw < 16; selw++) {
        dut.dbg_mode = pyc::cpp::Wire<1>(1);
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(selw);
        dut.eval();
        printf("  pre-run dmem[w%u] = 0x%016llx\n", selw + 1, dut.dbg_dmem_rdata.value());
    }
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    dut.eval();
    printf("[pre-release] dbg_mode=%u pc=0x%010llx\n", (unsigned)dut.dbg_mode.value(), dut.dbg_commit_pc.value());
    // ---- run ----
    dut.dbg_mode = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    printf("[post-release] pc=0x%010llx\n", dut.dbg_commit_pc.value());
    auto snap = [&](unsigned word) {
        dut.dbg_mode = pyc::cpp::Wire<1>(1);
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(word - 1);
        dut.eval();
        unsigned long long v = dut.dbg_dmem_rdata.value();
        dut.eval();
        dut.dbg_mode = pyc::cpp::Wire<1>(0);
        dut.eval();
        return v;
    };
    bool done = false;
    long hc = -1;
    for (long c = 0; c < 3000000; c++) {
        if (c < 40) printf("trace c=%03ld pc=%010llx insn=%08x\n", c, dut.dbg_commit_pc.value(), dut.dbg_commit_insn.value());
        cycle();
        unsigned long long pc = dut.dbg_commit_pc.value();
        if (pc == 0x80000250) { done = true; hc = c; break; }
        if (pc == 8) { done = true; hc = c; break; }
        if (c % 25 == 0 && c < 3000) {
            unsigned long long w6 = snap(6), w7 = snap(7), w8 = snap(8);
            unsigned long long pcx = dut.dbg_commit_pc.value();
            printf("c=%05ld pc=%010llx w6=%016llx w7=%016llx w8=%016llx\n", c, pcx, w6, w7, w8);
        }
    }
        printf("%s at cycle %ld\n", done ? "BENCHMARK COMPLETE" : "NOT COMPLETED", hc);
    // ---- final diagnostics: full memory dump + dbg window + events ----
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    cycle();
    printf("\n=== RAW DMEM DUMP 0..192 (raw R = CPU 0x8000%04llx if +8 map) ===\n", (unsigned long long)0);
    dut.soc_dmem.mem_dump(std::cout, 0, 192);
    auto rdw = [&](unsigned word) {
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(word & 0xF);
        dut.eval();
        unsigned long long v = dut.dbg_dmem_rdata.value();
        return v;
    };
    printf("\n=== DBG WINDOW sel 0..15 ===\n");
    for (unsigned sel = 0; sel < 16; sel++) {
        printf("dbg sel=%02u raw=%02u..%02u CPU(+8map)=0x8000%04x val=0x%016llx\n", sel, sel * 8 + 8, sel * 8 + 15, sel * 8, rdw(sel));
    }
    unsigned long long g_enum = rdw(6), g_int_w = rdw(7), g_ptr_w = rdw(5);
    unsigned long long g_int = rdw(7);
    // Int_Glob @ CPU 0x80008038 -> dbg sel 7 (word [0x38,0x40))
    unsigned long long w_38 = rdw(7), w_30 = rdw(6), w_20 = rdw(4), w_28 = rdw(5);
    printf("Int_Glob  @0x8038 = %lld (expect 5)\n", (long long)(int)(w_38 & 0xFFFFFFFF));
    printf("Enum      @0x8030 = %lld\n", (long long)(int)(w_30 & 0xFFFFFFFF));
    printf("Ch_2@0x34=%02llx Ch_1@0x35=%02llx Bool@0x36=%llu  (expect 42 41 1)\n",
        (w_30 >> 32) & 0xFF, (w_30 >> 40) & 0xFF, (w_30 >> 48) & 0xFF);
    printf("Next_Ptr_Glob @0x8020 = %llx (expect 80008040)\n", w_20);
    printf("Ptr_Glob      @0x8028 = %llx (expect 80008070)\n", w_28);

    const auto& evs = dut.soc_dmem.mem_watch_events();
    printf("\n=== DMEM WRITE EVENTS (%zu total) ===\n", evs.size());
    {
        unsigned shown = 0;
        for (size_t ei = 0; ei < evs.size() && shown < 80; ei++) {
            unsigned sb = (unsigned)evs[ei].strb.value();
            if (sb == 0) continue;
            printf("evt[%zu] RAW=%u CPU(+8map)=0x%08x strb=%02x data=0x%016llx\n", (unsigned)ei,
                (unsigned)evs[ei].addr, (unsigned)(evs[ei].addr - 8 + 0x8000), sb, (unsigned long long)evs[ei].data.value());
            shown++;
        }
    }
    int ok = ((w_38 & 0xFFFFFFFF) == 5) && (((w_30 >> 48) & 0xFF) == 1) &&
             (((w_30 >> 40) & 0xFF) == 0x41) && (((w_30 >> 32) & 0xFF) == 0x42);
    printf("%s\n", ok ? "=== DHRYSTONE GLOBALS PASS ===" : "=== GLOBALS MISMATCH ===");
    return ok ? 0 : 1;
}
