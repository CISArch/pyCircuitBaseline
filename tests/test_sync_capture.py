# 测试：同模块内 reg.set(sync_mem输出) 能否正确发射并提交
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
    # 关键：reg.set(sync_mem output) — soc_flat 中的模式
    capture = m.out("capture", clk=clk, rst=rst, width=64, init=u(64, 0))
    capture.set(mem, when=m.input("capture_en", width=1))
    m.output("capture_o", capture)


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
    # 读: cycle 5 → ren=1, raddr=16 → sync_mem 输出 = mem[16]
    t.drive("ren", 1, at=10)
    t.drive("raddr", 16, at=10)
    # 捕获: cycle 6 → capture_en=1 → capture = mem[16]
    t.drive("capture_en", 1, at=12)
    t.expect("capture_o", 0xDEADBEEF, at=14)
    t.drive("capture_en", 0, at=16)
    t.finish(at=30)
