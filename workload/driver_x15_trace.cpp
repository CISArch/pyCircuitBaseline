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
    for (int c = 0; c < 80; c++) {
        cycle();
        if (c % 5 == 0 && c >= 30) {
            dut.dbg_probe_addr = pyc::cpp::Wire<5>(15);
            dut.eval();
            unsigned long long x15 = dut.dbg_probe_val.value();
            unsigned long long pcfull = dut.dbg_commit_pc.value();
            unsigned pc = (unsigned)dut.dbg_commit_pc.value();
            printf("c=%03d pc=0x%010llx x15=0x%04llx\n", c, pcfull, x15);
            dut.dbg_probe_addr = pyc::cpp::Wire<5>(0);
            dut.eval();
        }
    }
    return 0;
}