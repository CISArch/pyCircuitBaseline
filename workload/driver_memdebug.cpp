#include <cstdio>
#include "MemProbe__p6cd61487.hpp"
using pyc::gen::MemProbe__p6cd61487;
int main() {
    MemProbe__p6cd61487 dut;
    dut.clk = pyc::cpp::Wire<1>(0);
    dut.rst = pyc::cpp::Wire<1>(1);
    dut.b_wvalid = pyc::cpp::Wire<1>(0);
    dut.b_waddr = pyc::cpp::Wire<8>(0);
    dut.b_wdata = pyc::cpp::Wire<64>(0);
    dut.b_wstrb = pyc::cpp::Wire<8>(0);
    dut.b_inc = pyc::cpp::Wire<1>(0);
    dut.s_ren = pyc::cpp::Wire<1>(0);
    dut.s_raddr = pyc::cpp::Wire<3>(0);
    dut.s_wvalid = pyc::cpp::Wire<1>(0);
    dut.s_waddr = pyc::cpp::Wire<3>(0);
    dut.s_wdata = pyc::cpp::Wire<64>(0);
    dut.s_wstrb = pyc::cpp::Wire<8>(0);
    dut.f_raddr = pyc::cpp::Wire<8>(0);
    dut.f_inc = pyc::cpp::Wire<1>(0);
    dut.f_wvalid = pyc::cpp::Wire<1>(0);
    dut.f_waddr = pyc::cpp::Wire<8>(0);
    dut.f_wdata = pyc::cpp::Wire<64>(0);
    dut.f_wstrb = pyc::cpp::Wire<8>(0);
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
    auto bw = [&](unsigned addr, unsigned long long data) {
        dut.b_wvalid = pyc::cpp::Wire<1>(1);
        dut.b_waddr = pyc::cpp::Wire<8>(addr);
        dut.b_wdata = pyc::cpp::Wire<64>(data);
        dut.b_wstrb = pyc::cpp::Wire<8>(0xFF);
        cycle();
        dut.b_wvalid = pyc::cpp::Wire<1>(0);
        cycle();
    };
    auto rd = [&](unsigned addr) {
        dut.b_inc = pyc::cpp::Wire<1>(0);
        // address is internal: only rd(0x00) valid after reset; rd steps by 8 via b_inc pulses
        dut.eval();
        unsigned long long v = dut.b_rdata.value();
        printf("read[0x%02x] = 0x%016llx\n", addr, v);
        return v;
    };
    bw(0x00, 0x1111111111111111);
    rd(0x00);
    rd(0x00);
    bw(0x08, 0x2222222222222222);
    rd(0x00);
    rd(0x08);
    rd(0x08);
    return 0;
}