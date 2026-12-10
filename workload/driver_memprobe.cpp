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
    for (long c = 0; c < 200000; c++) {
        cycle();
        if (c % 20000 == 0 && c > 0) {
            unsigned long long m8038 = rdmem(0x80008038);
            unsigned long long m8020 = rdmem(0x80008020);
            unsigned long long m8028 = rdmem(0x80008028);
            dut.dbg_probe_addr = pyc::cpp::Wire<5>(10);
            dut.eval();
            unsigned long long x10 = dut.dbg_probe_val.value();
            unsigned long long pc = dut.dbg_commit_pc.value();
            dut.dbg_probe_addr = pyc::cpp::Wire<5>(0);
            dut.eval();
            printf("c=%06ld pc=%llx x10=%llx [8038]=%llx [8020]=%llx [8028]=%llx\n", c, pc, x10, m8038, m8020, m8028);
        }
    }
    return 0;
}