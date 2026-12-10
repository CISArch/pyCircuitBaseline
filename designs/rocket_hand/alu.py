# ALU —— rocket-chip v1.6 ALU.scala 逐行移植（pyCircuit DSL）
# 端口契约：docs/contracts/INSTANCE-CONTRACTS.md「alu」节（core.py 联调唯一依据）：
#   alu(m, clk, rst, in1(64), in2(64), alu_fn(4), dw(1))
#     → named outputs: out(64), eq(1), ne(1), cmp_out(1), adder_out(64)
# 行为权威：docs/contracts/chisel-src/ALU.scala（注释内标注 Scala 行号）。
#
# 契约偏离声明（INSTANCE-CONTRACTS.md 覆盖 ports.txt）：
# 1. ALU.ports.txt 的 bundle 展平名（io_dw/io_fn/...）在本线改用 core 侧短名（in1/in2/alu_fn/dw）；
#    端口 fn→alu_fn：pyc m.instance 的形参 fn 与端口 kwarg 同名冲突（PYC520），Instance 端口名必须避开；
#    输出在 ports.txt 的 out/adder_out/cmp_out 之外增加 eq/ne（core 分支判定直读，Lead 契约声明）。
# 2. dw 极性与 Consts.scala:44-47 相反：本线 dw=1 → 32 位运算（core 传 dw32 位段），
#    rocket 原语义为 DW_64=true.B；硬件内部已按本契约显式取反（dw64 = dw==0）。
# 3. 任务提到的 COPY_1/COPY_2 在 v1.6 ALU.scala / ALU.ports.txt 中不存在，不实现（SEQ/SNE 即 eq/ne 路径）。
from pycircuit import Circuit, module, u
from pycircuit.hw import cat

# ALU.scala:25-44 FN 编码（v1.6；DIV/MUL 系复用低值编码，由 muldiv 判型）
FN_ADD, FN_SL, FN_SEQ, FN_SNE = 0, 1, 2, 3
FN_XOR, FN_SR, FN_OR, FN_AND = 4, 5, 6, 7
FN_SUB, FN_SRA, FN_SLT, FN_SGE = 10, 11, 12, 13
FN_SLTU, FN_SGEU = 14, 15

_M64 = (1 << 64) - 1
_M32 = (1 << 32) - 1


def alu_ref(dw, fn, in1, in2):
    """Python 参考模型（与下方硬件逐位同构，测试期望值用）。
    dw: 1 → 32 位运算（与 INSTANCE-CONTRACTS.md 一致）；fn/in1/in2 见模块注释。"""
    is_sub = (fn >> 3) & 1                                  # ALU.scala:107 isSub = cmd(3)
    in2_inv = (~in2) & _M64 if is_sub else in2              # ALU.scala:137
    x = in1 ^ in2_inv                                       # ALU.scala:138
    adder_out = (in1 + in2_inv + is_sub) & _M64             # ALU.scala:139（64b 回绕）
    m1, m2 = (in1 >> 63) & 1, (in2 >> 63) & 1               # ALU.scala:141-143 slt
    adder_msb = (adder_out >> 63) & 1
    slt = adder_msb if m1 == m2 else (m2 if (fn >> 1) & 1 else m1)
    cmp_eq = ((fn >> 3) & 1) == 0                           # ALU.scala:110 cmpEq = !cmd(3)
    cmp_out = (fn & 1) ^ ((1 if x == 0 else 0) if cmp_eq else slt)   # ALU.scala:145
    dw64 = (dw == 0)                                        # 本线 dw=1 → 32 位
    sh_hi = ((in2 >> 5) & 1) if dw64 else 0                 # ALU.scala:153 shamt 高位 = in2(5)&(dw===DW_64)
    shamt = (sh_hi << 5) | (in2 & 0x1F)
    shin_hi = (in1 >> 32) if dw64 else ((_M32 if (is_sub & ((in1 >> 31) & 1)) else 0))  # ALU.scala:151-152
    shin_r = (shin_hi << 32) | (in1 & _M32)                 # ALU.scala:154
    if fn in (FN_SR, FN_SRA):
        sx = shin_r - (1 << 64) if (shin_r >> 63) & 1 else shin_r
        shout = (sx >> shamt) & _M64                        # ALU.scala:157（65b 符号右移取低 64 等价 64b 算术右移）
    elif fn == FN_SL:
        shout = (shin_r << shamt) & _M64                    # ALU.scala:155/158（Reverse 对偶 = 直接左移）
    else:
        shout = 0                                           # ALU.scala:159-160
    logic = (x if fn in (FN_XOR, FN_OR) else 0) | ((in1 & in2) if fn in (FN_OR, FN_AND) else 0)  # ALU.scala:162-163
    is_cmp = fn >= FN_SLT                                   # ALU.scala:109
    shift_logic = ((_M64 if (is_cmp & slt) else 0) | logic | shout) & _M64           # ALU.scala:164
    out = adder_out if fn in (FN_ADD, FN_SUB) else shift_logic                        # ALU.scala:165
    if not dw64:                                            # ALU.scala:168-170 32 位符号扩展
        out = ((_M32 if (out >> 31) & 1 else 0) << 32) | (out & _M32)
    eq = 1 if in1 == in2 else 0
    return out, adder_out, cmp_out, eq, 1 - eq


@module(name="ALU")
def alu(m: Circuit, clk, rst, in1, in2, alu_fn, dw):
    """组合 ALU；clk/rst 为契约端口（v1.6 FIRRTL 中 clock/reset 无行为，保持接口存在）。"""
    dw64 = dw == u(1, 0)                                    # 本线 dw=1 → 32 位（契约偏离 2）

    is_sub = alu_fn[3:4]                                        # ALU.scala:107
    in2_inv = ~in2 if is_sub else in2                       # ALU.scala:137
    x = in1 ^ in2_inv                                       # ALU.scala:138
    adder_out = (in1 + in2_inv) + is_sub                    # ALU.scala:139（64b 回绕）

    in1_msb = in1[63:64]
    in2_msb = in2[63:64]
    slt = adder_out[63:64] if (in1_msb == in2_msb) else (in2_msb if alu_fn[1:2] else in1_msb)  # ALU.scala:141-143
    cmp_eq = ~alu_fn[3:4]                                       # ALU.scala:110
    cmp_out = alu_fn[0:1] ^ ((x == u(64, 0)) if cmp_eq else slt)                               # ALU.scala:145

    shamt = cat(dw64 & in2[5:6], in2[0:5])             # ALU.scala:153 Cat(in2(5)&DW_64, in2(4,0)) 6b
    shin_hi = in1[32:64] if dw64 else (u(32, _M32) if (is_sub & in1[31:32]) else u(32, 0))  # ALU.scala:151-152
    shin_r = cat(shin_hi, in1[0:32])                   # ALU.scala:154
    # ALU.scala:155-160（IfExp=mux：ashr/shl 保持位宽；SR/SRA→算术右移，SL→左移，其余=0）
    shout = shin_r.ashr(amount=shamt) if ((alu_fn == u(4, FN_SR)) | (alu_fn == u(4, FN_SRA))) else \
            (shin_r.shl(amount=shamt) if (alu_fn == u(4, FN_SL)) else u(64, 0))

    logic = ((x if ((alu_fn == u(4, FN_XOR)) | (alu_fn == u(4, FN_OR))) else u(64, 0)) |
             ((in1 & in2) if ((alu_fn == u(4, FN_OR)) | (alu_fn == u(4, FN_AND))) else u(64, 0)))     # ALU.scala:162-163
    is_cmp = alu_fn.uge(u(4, FN_SLT))                           # ALU.scala:109 cmd >= FN_SLT
    shift_logic = (u(64, _M64) if (is_cmp & slt) else u(64, 0)) | logic | shout              # ALU.scala:164
    out = adder_out if ((alu_fn == u(4, FN_ADD)) | (alu_fn == u(4, FN_SUB))) else shift_logic        # ALU.scala:165
    # dw=1 → 32 位结果符号扩展（ALU.scala:168-170，本线极性）
    out = cat(u(32, _M32) if out[31:32] else u(32, 0), out[0:32]) if (dw == u(1, 1)) else out

    eq = in1 == in2
    ne = ~eq
    m.output("out", out)
    m.output("eq", eq)
    m.output("ne", ne)
    m.output("cmp_out", cmp_out)
    m.output("adder_out", adder_out)