# 32 词单周期 smoke（LUI+addi 连续依赖 + ALU 验证）
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb

from designs.rocket_hand.soc_sc32 import soc_sc32


@module
def build(m: Circuit) -> None:
    clk = m.clock('clk')
    rst = m.reset('rst')
    dbg_mode = m.input('dbg_mode', width=1)
    dbg_probe_addr = m.input('dbg_probe_addr', width=5)
    dbg_d_raddr = m.input('dbg_d_raddr', width=24)

    h = m.instance(soc_sc32, name='u_soc', clk=clk, rst=rst,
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
    t.drive('dbg_probe_addr', 1, at=100)
    t.expect('dbg_probe_val', 0xF0, at=140)
    t.drive('dbg_probe_addr', 2, at=160)
    t.expect('dbg_probe_val', 0xF, at=180)
    t.drive('dbg_probe_addr', 3, at=200)
    t.expect('dbg_probe_val', 0xE1, at=220)
    t.drive('dbg_probe_addr', 13, at=240)
    t.expect('dbg_probe_val', 0x12345000, at=260)
    t.drive('dbg_probe_addr', 14, at=280)
    t.expect('dbg_probe_val', 0x12345678, at=300)
    t.drive('dbg_probe_addr', 7, at=320)
    t.expect('dbg_probe_val', 0x3C0, at=340)
    t.drive('dbg_probe_addr', 8, at=360)
    t.expect('dbg_probe_val', 0x3C, at=380)
    t.finish(at=400)