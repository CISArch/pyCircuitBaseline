// lb value tracing driver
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

    // Run to cycle 50 (inside the loop), then sample x14, x15, x13
    for (int c = 0; c < 99990; c++) cycle();
    for (int r = 1; r <= 16; r++) {
        dut.dbg_probe_addr = pyc::cpp::Wire<5>(r);
        dut.eval();
        printf("x%-2d = 0x%016llx\n", r, (unsigned long long)dut.dbg_probe_val.value());
    }
    return 0;
}