# ALU 单元测试（tests/test_alu.py）
# 用例期望值由测试内 Python 参考模型 alu_ref 计算（逐位同构 ALU.scala，见 designs/rocket_hand/alu.py）。
# 每个用例标注对应 Scala 行号；验证口径：pycircuit.cli build --target cpp → cpp_executable 退出码 0。
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_dsg = os.path.abspath(os.path.join(_here, "..", "designs"))
if _dsg not in sys.path:
    sys.path.insert(0, _dsg)

from pycircuit import Circuit, module, testbench, Tb, u
from rocket_hand.alu import alu, alu_ref, FN_ADD, FN_SL, FN_SEQ, FN_SNE, FN_XOR, FN_SR, FN_OR, \
    FN_AND, FN_SUB, FN_SRA, FN_SLT, FN_SGE, FN_SLTU, FN_SGEU

M64 = (1 << 64) - 1
BIG0 = 0x8000000000000000          # 符号回绕边界（min64）
BIG1 = 0x7FFFFFFFFFFFFFFF          # max64
ONES = M64

# (dw, fn, in1, in2, 标注)——覆盖全部 14 个 FN 与边界（全 0/全 1/0x8000..0000/shamt=0/63/dw 切换）
CASES = [
    (0, FN_ADD,  200, 56,                       "ADD 基本回绕 ALU.scala:139/165"),
    (0, FN_ADD,  0, 0,                          "ADD 全 0 ALU.scala:139"),
    (0, FN_ADD,  ONES, 1,                       "ADD 全 1+1 回绕 ALU.scala:139"),
    (1, FN_ADD,  BIG1, 1,                       "ADDW 32 位回绕+符号扩展 ALU.scala:168-170"),
    (0, FN_SUB,  250, 10,                       "SUB 基本 ALU.scala:137-139"),
    (0, FN_SUB,  10, 250,                       "SUB 借位回绕 ALU.scala:139"),
    (0, FN_SUB,  BIG0, 1,                       "SUB min64-1 符号回绕 ALU.scala:139"),
    (1, FN_SUB,  5, 7,                          "SUBW 负结果符号扩展 ALU.scala:168-170"),
    (0, FN_SL,   0x1234, 5,                     "SLL shamt=5 ALU.scala:153-155"),
    (0, FN_SL,   1, 0,                          "SLL shamt=0 ALU.scala:153"),
    (0, FN_SL,   1, 63,                         "SLL shamt=63 ALU.scala:153"),
    (0, FN_SL,   ONES, 4,                       "SLL 全 1 移位丢弃 ALU.scala:155"),
    (1, FN_SL,   BIG0, 1,                       "SLLW 32 位（shamt 高位被 dw 屏蔽）ALU.scala:151-153"),
    (0, FN_SR,   BIG0, 63,                      "SRL shamt=63 ALU.scala:157"),
    (0, FN_SR,   ONES, 0,                       "SRL shamt=0 全 1 ALU.scala:157"),
    (1, FN_SR,   BIG0, 4,                       "SRLW 32 位零填充（isSub=0 → shin_hi=0）ALU.scala:151-157"),
    (0, FN_SRA,  BIG0, 63,                      "SRA 负数 shamt=63 全 1 ALU.scala:151/157"),
    (0, FN_SRA,  BIG1, 4,                       "SRA 正数 ALU.scala:157"),
    (1, FN_SRA,  BIG0, 4,                       "SRAW shin_hi=Fill(32,in1(31)) 符号填充 ALU.scala:151-152"),
    (0, FN_SEQ,  12345, 12345,                  "SEQ 相等（=eq 路径）ALU.scala:145"),
    (0, FN_SEQ,  12345, 12346,                  "SEQ 不等 ALU.scala:145"),
    (0, FN_SNE,  7, 9,                          "SNE 不等（=ne 路径）ALU.scala:145"),
    (0, FN_SNE,  7, 7,                          "SNE 相等 ALU.scala:145"),
    (0, FN_XOR,  0x0F0F0F0F0F0F0F0F, 0x00FF00FF00FF00FF, "XOR ALU.scala:162-163"),
    (0, FN_OR,   0x0F0F0F0F0F0F0F0F, 0xF000000000000000, "OR ALU.scala:162-163"),
    (0, FN_AND,  0xDEADBEEFDEADBEEF, 0xFFFF0000FFFF0000, "AND ALU.scala:162-163"),
    (0, FN_SLT,  BIG0, 1,                       "SLT 负<正（异号取 in1 符号）ALU.scala:141-143"),
    (0, FN_SLT,  1, BIG0,                       "SLT 正>负 ALU.scala:141-143"),
    (0, FN_SLT,  3, 3,                          "SLT 相等（adder_out 符号位）ALU.scala:141-143"),
    (0, FN_SGE,  BIG0, 1,                       "SGE 取反（cmpInverted）ALU.scala:145"),
    (0, FN_SGE,  5, 5,                          "SGE 相等 ≥ ALU.scala:145"),
    (0, FN_SLTU, 1, BIG0,                       "SLTU 无符号 1 < min64 ALU.scala:143"),
    (0, FN_SLTU, ONES, 0,                       "SLTU 全 1 最大 ALU.scala:143"),
    (0, FN_SGEU, 0, 0,                          "SGEU 0>=0 ALU.scala:145"),
    (0, FN_SGEU, 0, 1,                          "SGEU 0>=1 假 ALU.scala:145"),
]


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    in1 = m.input("in1", width=64)
    in2 = m.input("in2", width=64)
    alu_fn = m.input("alu_fn", width=4)
    dw = m.input("dw", width=1)
    h = m.instance(alu, name="alu", clk=clk, rst=rst, in1=in1, in2=in2, alu_fn=alu_fn, dw=dw)
    m.output("out", h["out"].read())
    m.output("adder_out", h["adder_out"].read())
    m.output("cmp_out", h["cmp_out"].read())
    m.output("eq", h["eq"].read())
    m.output("ne", h["ne"].read())


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    for i, (dw, fn, a, b, _tag) in enumerate(CASES):
        s = 8 + i * 4
        out, adder, cmp_, eq, ne = alu_ref(dw, fn, a, b)
        t.drive("dw", dw, at=s)
        t.drive("alu_fn", fn, at=s)
        t.drive("in1", a, at=s)
        t.drive("in2", b, at=s)
        t.expect("out", out, at=s + 2)
        t.expect("adder_out", adder, at=s + 2)
        t.expect("cmp_out", cmp_, at=s + 2)
        t.expect("eq", eq, at=s + 2)
        t.expect("ne", ne, at=s + 2)
    t.timeout(600)
    t.finish(at=8 + len(CASES) * 4 + 8)