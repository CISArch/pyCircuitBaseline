# 单周期 CPU smoke 测试（LUI + addi 依赖对）
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb

from designs.rocket_hand.soc_sc import soc_sc


@module
def build(m: Circuit) -> None:
    clk = m.clock('clk')
    rst = m.reset('rst')
    dbg_mode = m.input('dbg_mode', width=1)
    dbg_probe_addr = m.input('dbg_probe_addr', width=5)
    dbg_d_raddr = m.input('dbg_d_raddr', width=24)

    h = m.instance(soc_sc, name='u_soc', clk=clk, rst=rst,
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
    t.drive('dbg_probe_addr', 13, at=60)
    t.expect('dbg_probe_val', 0x12345000, at=80)
    t.drive('dbg_probe_addr', 14, at=100)
    t.expect('dbg_probe_val', 0x12345678, at=120)
    t.finish(at=160)