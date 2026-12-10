# 最小 dmem 写读回测试：dbg 写 0xDEAD 到 128，dbg 读回验证
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb

from designs.rocket_hand.soc_rom import soc_rom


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

    h = m.instance(soc_rom, name='u_soc', clk=clk, rst=rst,
                   dbg_mode=dbg_mode,
                   dbg_d_wvalid=dbg_d_wvalid, dbg_d_waddr=dbg_d_waddr,
                   dbg_d_wdata=dbg_d_wdata, dbg_d_wstrb=dbg_d_wstrb,
                   dbg_d_raddr=dbg_d_raddr,
                   dbg_i_wvalid=dbg_i_wvalid, dbg_i_waddr=dbg_i_waddr,
                   dbg_i_wdata=dbg_i_wdata, dbg_i_wstrb=dbg_i_wstrb,
                   dbg_i_raddr=dbg_i_raddr,
                   dbg_probe_addr=dbg_probe_addr)

    m.output('dbg_probe_val', h['dbg_probe_val'].read())
    m.output('dbg_d_rdata', h['dbg_d_rdata'].read())


@testbench
def tb(t: Tb) -> None:
    t.clock('clk')
    t.reset('rst', cycles_asserted=4, cycles_deasserted=1)

    # dbg 写 0xDEAD 到 128（保持多个拍确保采样）
    t.drive('dbg_mode', 1, at=0)
    t.drive('dbg_d_wvalid', 1, at=2)
    t.drive('dbg_d_waddr', 128, at=2)
    t.drive('dbg_d_wdata', 0xDEAD, at=2)
    t.drive('dbg_d_wstrb', 0xFF, at=2)
    t.drive('dbg_probe_addr', 1, at=2)  # polled 翻转：触发 comb_0 刷新 dmem mux

    # 停写，切读
    t.drive('dbg_d_wvalid', 0, at=20)
    t.drive('dbg_d_raddr', 128, at=22)
    t.expect('dbg_d_rdata', 0xDEAD, at=30)

    t.expect('dbg_d_rdata', 0xDEAD, at=60)

    t.finish(at=80)
