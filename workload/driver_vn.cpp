#include <cstdio>
#include "SocVn__p3a6a7e77.hpp"
using pyc::gen::SocVn__p3a6a7e77;
int main(int argc, char** argv) {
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
    auto ld = [&](unsigned addr, unsigned word) {
        dut.dbg_ld_valid = pyc::cpp::Wire<1>(1);
        dut.dbg_ld_addr = pyc::cpp::Wire<16>(addr);
        dut.dbg_ld_data = pyc::cpp::Wire<64>(word);
        dut.dbg_ld_strb = pyc::cpp::Wire<8>(0xFF);
        cycle();
        dut.dbg_ld_valid = pyc::cpp::Wire<1>(0);
        cycle();
    };
    ld(0x00, 0x00700513);
    ld(0x04, 0x00B00593);
    ld(0x08, 0x00B50633);
    ld(0x0C, 0x00C02423);
    ld(0x10, 0x0000006F);
    dut.dbg_mode = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    for (int c = 0; c < 20; c++) {
        cycle();
        unsigned long long pc = dut.dbg_commit_pc.value();
        unsigned ins = (unsigned)dut.dbg_commit_insn.value();
        dut.dbg_probe_addr = pyc::cpp::Wire<5>(10);
        dut.eval();
        unsigned long long x10 = dut.dbg_probe_val.value();
        dut.dbg_probe_addr = pyc::cpp::Wire<5>(0);
        dut.eval();
        printf("c=%03d pc=0x%010llx insn=0x%08x x10=%llx\n", c, pc, ins, x10);
        if (pc == 0x80000250) break;
    }
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    cycle();
    for (unsigned selw = 0; selw < 4; selw++) {
        dut.dbg_dmem_sel = pyc::cpp::Wire<4>(selw);
        dut.eval();
        unsigned long long w = dut.dbg_dmem_rdata.value();
        printf("dmem word[%u] = %llu\n", selw, w);
    }
    dut.dbg_dmem_sel = pyc::cpp::Wire<4>(1);
    dut.eval();
    unsigned long long w1 = dut.dbg_dmem_rdata.value();
    return (w1 == 18) ? 0 : 1;
}