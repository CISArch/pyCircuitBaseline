# 关键语义测试：set(val, when=cond) 在 cond=0 时是保持还是清零？
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    en = m.input("en", width=1)
    din = m.input("din", width=64)

    # 条件写寄存器
    reg = m.out("reg", clk=clk, rst=rst, width=64, init=u(64, 0xABCD))
    reg.set(din, when=en)

    m.output("reg_o", reg)


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=4, cycles_deasserted=1)
    t.timeout(200)

    # Phase 1: en=1, din=0x1234 → reg = 0x1234
    t.drive("en", 1, at=8)
    t.drive("din", 0x1234, at=8)
    t.expect("reg_o", 0x1234, at=12)

    # Phase 2: en=0 → reg 应保持 0x1234（硬件正确行为）
    t.drive("en", 0, at=20)
    t.drive("din", 0xFFFF, at=20)
    t.expect("reg_o", 0x1234, at=26)

    # Phase 3: en=1, din=0x5678 → reg = 0x5678
    t.drive("en", 1, at=28)
    t.drive("din", 0x5678, at=28)
    t.expect("reg_o", 0x5678, at=34)

    t.finish(at=40)
