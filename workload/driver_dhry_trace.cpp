// Dhrystone pc trace driver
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

    // Trace pc for 200 cycles
    for (int c = 0; c < 1000; c++) {
        cycle();
        unsigned pc = (unsigned)dut.dbg_commit_pc.value();
        unsigned ins = (unsigned)dut.dbg_commit_insn.value();
        printf("c=%03d pc=0x%06x insn=0x%08x\n", c+5, pc, ins);
    }
    return 0;
}