"""RV64IMA+Zicsr 编码常量与硬件解码助手（共享，改前先在任务板声明）。
权威：docs/contracts/chisel-src/{Instructions.scala,IDecode.scala,Decode.scala}。
cat 位序：MSB-first（hw.py:2637）；sext/zext(value, width=) 函数式扩展（hw.py:2686-2697）。"""
from __future__ import annotations

from pycircuit import function, sext, u, zext

# ---- opcode ----
OP_LUI = 0x37
OP_AUIPC = 0x17
OP_JAL = 0x6F
OP_JALR = 0x67
OP_BRANCH = 0x63
OP_LOAD = 0x03
OP_STORE = 0x23
OP_OPIMM = 0x13
OP_OP = 0x33
OP_SYSTEM = 0x73
OP_AMO = 0x2F

# funct3
F3_CSRRW, F3_CSRRS, F3_CSRRC, F3_CSRRWI, F3_CSRRSI, F3_CSRRCI = 1, 2, 3, 5, 6, 7


# ---- 硬件字段提取（组合内联）----
@function
def f_opcode(m, insn):
    return insn[0:7]

@function
def f_rd(m, insn):
    return insn[7:12]

@function
def f_funct3(m, insn):
    return insn[12:15]

@function
def f_rs1(m, insn):
    return insn[15:20]

@function
def f_rs2(m, insn):
    return insn[20:25]

@function
def f_funct7(m, insn):
    return insn[25:32]

@function
def f_shamt(m, insn):
    return insn[20:26]


# ---- 立即数（全部返回 64b）----
@function
def imm_i(m, insn):
    return sext(insn[20:32], width=64)

@function
def imm_s(m, insn):
    return sext(m.cat(insn[25:32], insn[7:12]), width=64)

@function
def imm_b(m, insn):
    # {insn[31], insn[7], insn[25:31], insn[8:12], 1'b0} = imm[12:1|11|10:5|4:1|0]
    return sext(m.cat(insn[31:32], insn[7:8], insn[25:31], insn[8:12], u(1, 0)), width=64)

@function
def imm_u(m, insn):
    return zext(m.cat(insn[12:32], u(12, 0)), width=64)

@function
def imm_j(m, insn):
    # {insn[31], insn[12:20], insn[20], insn[21:31], 1'b0} = imm[20|19:12|11|10:1|0]
    return sext(m.cat(insn[31:32], insn[12:20], insn[20:21], insn[21:31], u(1, 0)), width=64)

@function
def imm_z(m, insn):
    return zext(insn[15:20], width=64)
