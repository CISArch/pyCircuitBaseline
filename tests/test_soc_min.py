# 寄存器 init 测试：验证 m.out(init=...) 在 tb harness 中是否正确保持
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")

    # 寄存器 with init（无 D 输入连接，应保持 init 值）
    r1 = m.out("r1", clk=clk, rst=rst, width=64, init=u(64, 5))
    r2 = m.out("r2", clk=clk, rst=rst, width=64, init=u(64, 7))

    m.output("r1_o", r1)
    m.output("r2_o", r2)


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=4, cycles_deasserted=1)
    t.timeout(200)

    # reset 后寄存器应保持 init 值
    t.expect("r1_o", 5, at=10)
    t.expect("r2_o", 7, at=10)

    t.finish(at=30)
