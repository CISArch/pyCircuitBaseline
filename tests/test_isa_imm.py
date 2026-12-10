# isa 立即数构造单元测试（lead）：验证函数式 sext/zext + cat MSB-first 位序（PYC415 排雷）
# 用例指令：0x00C68093 手工构造？直接用已知指令：
#   addi x1, x3, 12  = imm_i=12；insn = 0x00C08193（imm=0x00C, rs1=x3, rd=x1）
#   sw x2, -8(x4)：imm_s=-8；insn = 0xFE222E23？以算出的期望为准（避免先入为主——用编码器正向算）
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "designs"))

from pycircuit import Circuit, module, testbench, Tb, u

from rocket_hand.isa import imm_b, imm_i, imm_j, imm_s, imm_u, imm_z


@module
def build(m: Circuit) -> None:
    m.clock("clk")
    insn = m.input("insn", width=32)
    sel = m.input("sel", width=3)
    m.output("imm", imm_i(m, insn) if (sel == u(3, 4)) else (
        imm_s(m, insn) if (sel == u(3, 0)) else (
            imm_b(m, insn) if (sel == u(3, 1)) else (
                imm_u(m, insn) if (sel == u(3, 2)) else (
                    imm_j(m, insn) if (sel == u(3, 3)) else imm_z(m, insn))))))


# 正向编码器（python 侧独立实现，期望值权威）
def enc_i(op, rd, f3, rs1, im): return ((im & 0xFFF) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op
def enc_s(op, f3, rs1, rs2, im): return (((im >> 5) & 0x7F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((im & 0x1F) << 7) | op
def enc_b(op, f3, rs1, rs2, im):
    return (((im >> 12) & 1) << 31) | (((im >> 5) & 0x3F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) |            (((im >> 1) & 0xF) << 8) | (((im >> 11) & 1) << 7) | op
def enc_u(op, rd, im): return ((im & 0xFFFFF) << 12) | (rd << 7) | op
def enc_j(op, rd, im):
    return (((im >> 20) & 1) << 31) | (((im >> 1) & 0x3FF) << 21) | (((im >> 11) & 1) << 20) |            (((im >> 12) & 0xFF) << 12) | (rd << 7) | op

def s64(v): return v - (1 << 64) if v >= (1 << 63) else v

CASES = [
    # (sel, insn, expected_imm)
    (4, enc_i(0x13, 1, 0, 3, 12), 12),                       # addi x1,x3,12 → I
    (4, enc_i(0x13, 1, 0, 3, -12), -12),                     # 负立即数符号扩展
    (4, enc_i(0x03, 5, 3, 2, 24), 24),                       # ld
    (0, enc_s(0x23, 2, 4, 2, -8), -8),                       # sw x2,-8(x4)
    (0, enc_s(0x23, 2, 4, 2, 2047), 2047),
    (1, enc_b(0x63, 0, 1, 2, 4094), 4094),                   # beq 分支立即数
    (1, enc_b(0x63, 1, 1, 2, -4096), -4096),
    (2, enc_u(0x37, 4, 0x55AA5), (0x55AA5 << 12)),           # lui
    (3, enc_j(0x6F, 1, 1048574), 1048574),                   # jal 正偏移
    (3, enc_j(0x6F, 1, -1048576), -1048576),                 # jal 负偏移
    (5, enc_i(0x13, 1, 5, 3, 19), 3)  # zimm=rs1 字段=3,                       # zimm（rs1 字段）
]


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.timeout(4000)
    # 组合 mux：驱动 sel+insn → 下一 even step 读 imm
    at = 4
    for sel, insn, exp in CASES:
        t.drive("sel", sel, at=at)
        t.drive("insn", insn, at=at)
        t.expect("imm", s64(exp) & ((1 << 64) - 1), at=at + 2)
        at += 4
    t.finish(at=at + 10)
