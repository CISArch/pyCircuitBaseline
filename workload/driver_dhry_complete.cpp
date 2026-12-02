// Dhrystone completion detection driver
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

    // Run until ebreak (pc=8) or 100K cycles
    bool completed = false;
    for (long c = 0; c < 60000000; c++) {
        cycle();
        unsigned long long pc = dut.dbg_commit_pc.value();
        unsigned ins = (unsigned)dut.dbg_commit_insn.value();
        if (pc == 8 && ins == 0x00100073) {
            printf("EBREAK DETECTED at cycle %ld! Dhrystone COMPLETE!\n", c);
            completed = true;
            break;
        }
        if (c % 1000000 == 0 && c > 0) {
            printf("progress: cycle %ld pc=0x%llx\n", c, pc);
        }
    }

    if (completed) {
        printf("\n=== DHRYSTONE PASS ===\n");
        // Dump registers
        for (int i = 1; i < 16; i++) {
            dut.dbg_probe_addr = pyc::cpp::Wire<5>(i);
            dut.eval();
            printf("x%d = 0x%llx\n", i, (unsigned long long)dut.dbg_probe_val.value());
        }
    } else {
        printf("\n=== NOT COMPLETED within 60M cycles ===\n");
        unsigned long long pc = dut.dbg_commit_pc.value();
        printf("final pc = 0x%llx\n", pc);
    }
    return completed ? 0 : 1;
}