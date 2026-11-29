# 最小 sync_mem 写读测试：排除 pipeline 问题，验证原语本身
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    mem = m.sync_mem(clk,
                     ren=m.input("ren", width=1),
                     raddr=m.input("raddr", width=10),
                     wvalid=m.input("wv", width=1),
                     waddr=m.input("waddr", width=10),
                     wdata=m.input("wdata", width=64),
                     wstrb=m.input("wstrb", width=8),
                     depth=1024,
                     name="test_mem")
    m.output("rdata", mem)


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    t.timeout(100)
    # 写: cycle 3 → mem[16] = 0xDEADBEEF
    t.drive("wv", 1, at=6)
    t.drive("waddr", 16, at=6)
    t.drive("wdata", 0xDEADBEEF, at=6)
    t.drive("wstrb", 0xFF, at=6)
    t.drive("wv", 0, at=8)
    t.drive("wdata", 0, at=8)
    t.drive("wstrb", 0, at=8)
    # 读: cycle 5 → raddr=16 → ren=1 → output at cycle 6
    t.drive("ren", 1, at=10)
    t.drive("raddr", 16, at=10)
    t.expect("rdata", 0xDEADBEEF, at=12)
    # 读: 地址 20 (未写 → 0)
    t.drive("raddr", 20, at=14)
    t.expect("rdata", 0, at=16)
    t.finish(at=30)
