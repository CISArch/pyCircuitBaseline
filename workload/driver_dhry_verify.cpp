#include <cstdio>
#include "TestSocDhryHier.hpp"
using pyc::gen::TestSocDhryHier;
int main() {
    TestSocDhryHier dut;
    dut.clk = pyc::cpp::Wire<1>(0);
    dut.rst = pyc::cpp::Wire<1>(1);
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(0);
    dut.dbg_d_raddr = pyc::cpp::Wire<24>(0);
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
    for (int i = 0; i < 3; i++) cycle();
    dut.rst = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    dut.dbg_mode = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    auto rdmem = [&](unsigned long long addr) {
        dut.dbg_d_raddr = pyc::cpp::Wire<24>((unsigned long long)((addr >> 3) & 0x7FF));
        dut.eval();
        unsigned long long v = dut.dbg_d_rdata.value();
        dut.dbg_d_raddr = pyc::cpp::Wire<24>(0);
        dut.eval();
        return v;
    };
    bool completed = false;
    for (long c = 0; c < 30000000; c++) {
        cycle();
        unsigned long long pc = dut.dbg_commit_pc.value();
        if (pc == 0x80000250) {  // post-main hang loop = benchmark done
            printf("\n*** BENCHMARK COMPLETE at cycle %ld (pc in post-main hang) ***\n\n", c);
            completed = true;
            break;
        }
        if (pc == 8) { printf("ebreak\n"); completed = true; break; }
    }
    unsigned long long s[16];
    for (int i = 0; i < 16; i++) s[i] = rdmem(0x80008000 + i * 8);
    printf("=== GLOBALS DUMP (slots 0-15, 0x80008000-0x80008080) ===\n");
    for (int i = 0; i < 16; i++) {
        printf("slot %2d @0x800080%02x = 0x%016llx\n", i, i * 8, s[i]);
    }
    printf("\n=== DHRYSTONE REFERENCE CHECK ===\n");
    printf("Int_Glob  (0x38) = %lld  (expect 5)\n", (long long)(int)(s[7] & 0xFFFFFFFF));
    printf("Bool_Glob (0x3c) = %lld  (expect 1)\n", (long long)((s[7] >> 32) & 0xFF));
    printf("Ch_1_Glob (0x40) = %c      (expect A)\n", (char)(s[8] & 0xFF));
    printf("Ch_2_Glob (0x41) = %c      (expect B)\n", (char)((s[8] >> 8) & 0xFF));
    printf("Next_Ptr_Glob = %llx (expect 80008040)\n", s[4]);
    printf("Ptr_Glob      = %llx (expect 80008070)\n", s[5]);
    printf("Enum_Glob (0x30) = %lld\n", (long long)(int)(s[6] & 0xFFFFFFFF));
    return completed ? 0 : 1;
}