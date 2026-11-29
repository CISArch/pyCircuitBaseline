# 最小测试：扁平模块内 m.out reg.set() 能否正常提交（隔离发射器 bug）
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    cnt = m.out("cnt", clk=clk, rst=rst, width=8, init=u(8, 0))
    cnt.set(cnt + u(8, 1))
    m.output("cnt_o", cnt)


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    t.timeout(100)
    for step in range(3, 10):
        t.expect("cnt_o", step - 2, at=step)
    t.finish(at=30)
