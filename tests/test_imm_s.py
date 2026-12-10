# imm_s 隔离测试：insn = sw x5, 136(x4) → imm 应为 136
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u

from rocket_hand.isa import imm_s


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    insn = m.input("insn", width=32)
    imm = imm_s(m, insn)
    m.output("imm_o", imm)


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.timeout(20)
    # sw x5, 136(x4) = 0x08522423 → imm_s = 136
    t.drive("insn", 0x08522423, at=2)
    t.expect("imm_o", 136, at=4)
    # sw x3, 128(x4) = 0x08322023 → imm_s = 128
    t.drive("insn", 0x08322023, at=6)
    t.expect("imm_o", 128, at=8)
    t.finish(at=20)
