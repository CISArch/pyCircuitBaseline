# 极简 fetch 流水线测试：pc + comb ROM + x_insn latch（无内存原语）
# 验证结果：tb harness 下 fetch 流水线正确——x_insn 按流水延迟锁存 pc-1 的指令
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")

    pc = m.out("pc", clk=clk, rst=rst, width=8, init=u(8, 0))
    x_insn = m.out("x_insn", clk=clk, rst=rst, width=32, init=u(32, 0))

    i0 = u(32, 0x00500093)
    i1 = u(32, 0x00700113)
    i2 = u(32, 0x002081b3)
    i3 = u(32, 0x80000237)
    i4 = u(32, 0xDEADBEEF)
    i5 = u(32, 0xCAFEBABE)
    i6 = u(32, 0x12345678)
    i7 = u(32, 0x9ABCDEF0)

    sel = pc[2:5]
    insn = i0
    insn = i1 if (sel == u(3, 1)) else insn
    insn = i2 if (sel == u(3, 2)) else insn
    insn = i3 if (sel == u(3, 3)) else insn
    insn = i4 if (sel == u(3, 4)) else insn
    insn = i5 if (sel == u(3, 5)) else insn
    insn = i6 if (sel == u(3, 6)) else insn
    insn = i7 if (sel == u(3, 7)) else insn

    x_insn.set(insn)
    pc.set(pc + u(8, 4))

    m.output("pc_o", pc)
    m.output("x_insn_o", x_insn)


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=4, cycles_deasserted=1)
    t.timeout(200)

    # pc 推进正确（14 步 × 4 = 56）
    t.expect("pc_o", 56, at=12)
    # x_insn 按流水延迟锁存 pc-1 的指令（pc=0x34 → sel=5 → i5）
    t.expect("x_insn_o", 0xCAFEBABE, at=12)

    t.finish(at=30)
