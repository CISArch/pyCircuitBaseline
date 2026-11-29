# 极简寄存器测试：验证 tb harness + 寄存器 + probe 通路
from __future__ import annotations

from pycircuit import Circuit, module, u


@module
def soc_min(m: Circuit, dbg_probe_addr):
    clk = m.clock("clk")
    rst = m.reset("rst")

    # 4 个数据寄存器（comb 赋值，恒定值——验证寄存器+probe 通路）
    r1 = m.out("r1", clk=clk, rst=rst, width=64, init=u(64, 5))
    r2 = m.out("r2", clk=clk, rst=rst, width=64, init=u(64, 7))
    r3 = m.out("r3", clk=clk, rst=rst, width=64, init=u(64, 12))
    r4 = m.out("r4", clk=clk, rst=rst, width=64, init=u(64, 0x80000000))

    # probe mux
    pv = u(64, 0)
    pv = r1.out() if (dbg_probe_addr == u(5, 1)) else pv
    pv = r2.out() if (dbg_probe_addr == u(5, 2)) else pv
    pv = r3.out() if (dbg_probe_addr == u(5, 3)) else pv
    pv = r4.out() if (dbg_probe_addr == u(5, 4)) else pv
    m.output("dbg_probe_val", pv)
