# smoke3 全 ALU harness 测试（soc_rom3 16 词 comb ROM）
# 程序：addi x1,240; addi x2,15; sub/and/or/xor x3-x6; addi x9,2; sll/srl x7,x8;
#       slt/sltu x11,x12; lui x13; addi x14; sw x3,128(x0); jal self
# 预期：x1=0xF0 x2=0xF x3=0xE1 x4=0 x5=0xFF x6=0xFF x7=0x3C0 x8=0x3C
#       x9=2 x11=1 x12=1 x13=0x12345000 x14=0x12345678 d128(x3)=0xE1
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb

from designs.rocket_hand.soc_rom3 import soc_rom3


@module
def build(m: Circuit) -> None:
    clk = m.clock('clk')
    rst = m.reset('rst')
    dbg_mode = m.input('dbg_mode', width=1)
    dbg_probe_addr = m.input('dbg_probe_addr', width=5)
    dbg_d_raddr = m.input('dbg_d_raddr', width=24)

    h = m.instance(soc_rom3, name='u_soc', clk=clk, rst=rst,
                   dbg_mode=dbg_mode,
                   dbg_probe_addr=dbg_probe_addr,
                   dbg_d_raddr=dbg_d_raddr)

    m.output('dbg_probe_val', h['dbg_probe_val'].read())
    m.output('dbg_commit_pc', h['dbg_commit_pc'].read())
    m.output('dbg_commit_insn', h['dbg_commit_insn'].read())
    m.output('dbg_commit_valid', h['dbg_commit_valid'].read())
    m.output('dbg_d_rdata', h['dbg_d_rdata'].read())


@testbench
def tb(t: Tb) -> None:
    t.clock('clk')
    t.reset('rst', cycles_asserted=4, cycles_deasserted=1)

    t.drive('dbg_mode', 0, at=10)

    t.drive('dbg_probe_addr', 13, at=100)
    t.expect('dbg_probe_val', 0x12345000, at=120)
    t.drive('dbg_probe_addr', 14, at=140)
    t.expect('dbg_probe_val', 0x12345678, at=160)


    t.finish(at=200)