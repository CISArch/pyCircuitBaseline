# 单周期真内存 CPU 测试（dbg 写读回 + 程序执行）
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb

from designs.rocket_hand.soc_sc_mem import soc_sc_mem


@module
def build(m: Circuit) -> None:
    clk = m.clock('clk')
    rst = m.reset('rst')
    dbg_mode = m.input('dbg_mode', width=1)
    dbg_d_wvalid = m.input('dbg_d_wvalid', width=1)
    dbg_d_waddr = m.input('dbg_d_waddr', width=24)
    dbg_d_wdata = m.input('dbg_d_wdata', width=64)
    dbg_d_wstrb = m.input('dbg_d_wstrb', width=8)
    dbg_d_raddr = m.input('dbg_d_raddr', width=24)
    dbg_i_wvalid = m.input('dbg_i_wvalid', width=1)
    dbg_i_waddr = m.input('dbg_i_waddr', width=24)
    dbg_i_wdata = m.input('dbg_i_wdata', width=64)
    dbg_i_wstrb = m.input('dbg_i_wstrb', width=8)
    dbg_i_raddr = m.input('dbg_i_raddr', width=24)
    dbg_probe_addr = m.input('dbg_probe_addr', width=5)

    h = m.instance(soc_sc_mem, name='u_soc', clk=clk, rst=rst,
                   dbg_mode=dbg_mode,
                   dbg_d_wvalid=dbg_d_wvalid, dbg_d_waddr=dbg_d_waddr,
                   dbg_d_wdata=dbg_d_wdata, dbg_d_wstrb=dbg_d_wstrb,
                   dbg_d_raddr=dbg_d_raddr,
                   dbg_i_wvalid=dbg_i_wvalid, dbg_i_waddr=dbg_i_waddr,
                   dbg_i_wdata=dbg_i_wdata, dbg_i_wstrb=dbg_i_wstrb,
                   dbg_i_raddr=dbg_i_raddr,
                   dbg_probe_addr=dbg_probe_addr)

    m.output('dbg_probe_val', h['dbg_probe_val'].read())
    m.output('dbg_commit_pc', h['dbg_commit_pc'].read())
    m.output('dbg_commit_insn', h['dbg_commit_insn'].read())
    m.output('dbg_commit_valid', h['dbg_commit_valid'].read())
    m.output('dbg_d_rdata', h['dbg_d_rdata'].read())


# smoke2 程序（4 字镜像，编码器生成）
IMG = [
    0x0000011300500093,  # addi x1,5 | addi x2,0
    0xFE114CE300110113,  # addi x2,1 | blt x2,x1,-8
    0x0800350308203023,  # sd x2,128(x0) | ld x10,128(x0)
    0x000000130000006F,  # jal 0 | nop
]


@testbench
def tb(t: Tb) -> None:
    t.clock('clk')
    t.reset('rst', cycles_asserted=8, cycles_deasserted=0)

    t.drive('dbg_mode', 1, at=0)
    for k in range(4):
        t.drive('dbg_i_wvalid', 1, at=1 + k)
        t.drive('dbg_i_waddr', k * 8, at=1 + k)
        t.drive('dbg_i_wdata', IMG[k], at=1 + k)
        t.drive('dbg_i_wstrb', 0xFF, at=1 + k)

    t.drive('dbg_mode', 2, at=16)

    t.drive('dbg_probe_addr', 1, at=200)
    t.expect('dbg_probe_val', 5, at=220)
    t.drive('dbg_probe_addr', 2, at=240)
    t.expect('dbg_probe_val', 5, at=260)
    t.drive('dbg_probe_addr', 10, at=280)
    t.expect('dbg_probe_val', 5, at=300)

    t.finish(at=400)