# MulDiv / PipelinedMultiplier 单元测试（tests/test_muldiv.py）
# 期望值由测试内 Python 参考 muldiv_ref 计算（RV64IM M 扩展语义，逐条对应 Multiplier.scala 行为）。
# 时序口径：req 驱动拍 s → resp 最迟 s+134 步（67 拍×2 步/拍：s_neg_inputs 1 + s_div 65 + done 1）
#   就绪；resp_ready=0 锁存 resp_valid，s+150（≥最坏拍数）统一 expect，s+154 脉冲 resp_ready 接受。
# 验证口径：pycircuit.cli build --target cpp → cpp_executable 退出码 0。
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_dsg = os.path.abspath(os.path.join(_here, "..", "designs"))
if _dsg not in sys.path:
    sys.path.insert(0, _dsg)

from pycircuit import Circuit, module, testbench, Tb, u
from rocket_hand.muldiv import muldiv, pipelined_multiplier

M64 = (1 << 64) - 1
M32 = (1 << 32) - 1
MIN = 0x8000000000000000
ONES = M64


def _sext(x, bits):
    return x - (1 << bits) if x & (1 << (bits - 1)) else x


def muldiv_ref(dw, fn, in1, in2):
    """Multiplier.scala 行为参考（M 扩展数学语义；dw=1 → 32 位运算）。
    fn：0=MUL 1=MULH 2=MULHSU 3=MULHU 4=DIV 5=DIVU 6=REM 7=REMU（Multiplier.scala:98-109）。"""
    half = dw == 1
    w = 32 if half else 64
    M = (1 << w) - 1
    a, b = in1 & M, in2 & M
    cmd_mul = fn in (0, 1, 2, 3)
    cmd_hi = fn in (1, 2, 3, 6, 7)
    ls_f = fn in (1, 2, 4, 6)
    rs_f = fn in (1, 4, 6)
    if cmd_mul:
        ls = _sext(a, w) if ls_f else a
        rs = _sext(b, w) if rs_f else b
        p = ls * rs                              # 精确积（Python 大整数）
        if fn == 0:
            r = p & M64
            if half:
                r = _sext(p & M32, 32) & M64     # Multiplier.scala:196 halfWidth loOut 符号扩展
        else:
            r = (p >> 64) & M64                  # Multiplier.scala:195 prod(2*width-1,width)
        return r
    ls = _sext(a, w) if ls_f else a
    rs = _sext(b, w) if rs_f else b
    if rs == 0:
        q, rr = M64, ls & M64                    # RISC-V：DIV/0=-1；REM/0=被除数
    else:
        q = abs(ls) // abs(rs)
        if (ls < 0) != (rs < 0):
            q = -q
        rr = abs(ls) % abs(rs)
        if ls < 0:
            rr = -rr
        q &= M64
        rr &= M64
    res = rr if cmd_hi else q
    if half:                                     # Multiplier.scala:196 hiOut=Fill(w/2, loOut(w/2-1))
        res = ((M32 if (res >> 31) & 1 else 0) << 32) | (res & M32)
    return res


# python 侧参考自检（已知答案，防止参考模型自身错标）
assert muldiv_ref(0, 4, 100, 7) == 14
assert muldiv_ref(0, 4, ONES, 5) == 0                      # -1/5 截断向零 = 0
assert muldiv_ref(0, 6, -100, 7) == M64 - 1                # -100%7 = -2
assert muldiv_ref(0, 3, ONES, ONES) == M64 - 1             # MULHU 高位 = 2^64-2
assert muldiv_ref(0, 4, MIN, M64) == MIN          # MIN / -1 = MIN（溢出特判=被除数）
assert muldiv_ref(0, 7, 5, 0) == 5                # REMU /0 = 被除数
assert muldiv_ref(1, 0, 0x10000, 0x10000) == 0    # mulw 回绕

# (fn, dw, in1, in2, tag, 标注)——div/rem 符号组合、除 0、MIN/-1 溢出、32 位脏高位、MUL 系走同一单元
DIV_CASES = [
    (4, 0, 100, 7, 1,                            "DIV 100/7（无符号正路径→s_div 直入）Multiplier.scala:143"),
    (4, 0, ONES - 99, 7, 2,                      "DIV 大正数（负数路径：s_neg_inputs 先行）Multiplier.scala:102"),
    (4, 0, ONES - 99, ONES - 6, 3,               "DIV 负/负（双取负）Multiplier.scala:102-107"),
    (4, 0, 100, ONES - 6, 4,                     "DIV 正/负（仅 rhs 取负）Multiplier.scala:104-106"),
    (4, 0, MIN, M64, 5,                          "DIV MIN/-1 溢出=被除数（RISC-V 特判）"),
    (4, 0, 12345, 0, 6,                          "DIV /0 = -1（divby0 → neg_out 清 0，商全 1）Multiplier.scala:160/168"),
    (5, 0, ONES, 2, 7,                           "DIVU 全 1/2（无符号直入）Multiplier.scala:143"),
    (5, 0, 42, 0, 8,                             "DIVU /0 = 全 1 Multiplier.scala:160/168"),
    (6, 0, 100, 7, 9,                            "REM 100%7（isHi=1 → 取高位余数）Multiplier.scala:96"),
    (6, 0, ONES - 99, 7, 10,                     "REM 负%正（s_neg_output 取负余数）Multiplier.scala:108-112"),
    (6, 0, 100, ONES - 6, 11,                    "REM 正%负（neg_out=lhs_sign）Multiplier.scala:181"),
    (6, 0, MIN, M64, 12,                         "REM MIN%-1 = 0"),
    (6, 0, ONES - 42, 0, 13,                     "REM 负/0 = 被除数（余数恒 0 取负=0 路径外：非 hi 保持）Multiplier.scala:160"),
    (7, 0, ONES, 0x10, 14,                       "REMU 全 1%16 Multiplier.scala:96"),
    (7, 0, 0xABCD, 0, 15,                        "REMU /0 = 被除数"),
    (4, 1, (0x12345678 << 32) | 0xFFFFFFF6, (0xDEAD << 32) | 3, 16,
                                                 "DIVW：脏高位被 halfWidth sext 屏蔽（-10/3）Multiplier.scala:88-92"),
    (6, 1, (0x12345678 << 32) | 0xFFFFFFF6, (0xDEAD << 32) | 3, 17,
                                                 "REMW：-10%3=-1（hiOut 符号扩展）Multiplier.scala:196"),
    (5, 1, (0xF << 32) | 0xFFFFFFF0, (1 << 32) | 7, 18,
                                                 "DIVUW：0xFFFFFFF0/7 无符号（脏高位屏蔽）"),
    (0, 0, 6, 7, 19,                             "MUL 走 MulDiv（非流水线配置）Multiplier.scala:115-141"),
    (0, 0, ONES - 4, 3, 20,                      "MUL -5*3（mplierSign/neg_out 尾段修正）Multiplier.scala:124"),
    (1, 0, ONES, ONES, 21,                       "MULH -1*-1 高位=0 Multiplier.scala:195"),
    (1, 0, MIN, M64, 22,                         "MULH MIN*-1 高位=0（精确积 2^63）"),
    (2, 0, ONES, ONES, 23,                       "MULHSU -1*(2^64-1) 高位=全 1"),
    (3, 0, ONES, ONES, 24,                       "MULHU (2^64-1)^2 高位=2^64-2"),
    (0, 1, (7 << 32) | 0x10000, (3 << 32) | 0x10000, 25,
                                                 "MULW 0x10000*0x10000 回绕=0（低 32 符号扩展）"),
]

# (fn, dw, in1, in2, tag)——PipelinedMultiplier（Multiplier.scala:200-210，latency=2）
MUL_CASES = [
    (0, 0, 6, 7, 1,                              "MUL lo"),
    (0, 0, ONES - 4, 3, 2,                       "MUL 负×正"),
    (1, 0, ONES, ONES, 3,                        "MULH -1*-1"),
    (1, 0, MIN, M64, 4,                          "MULH 溢出"),
    (1, 0, MIN, 2, 5,                            "MULH 负×正"),
    (2, 0, ONES, ONES, 6,                        "MULHSU 有符号×无符号"),
    (3, 0, ONES, ONES, 7,                        "MULHU 双无符号"),
    (0, 1, (9 << 32) | 0x30000, (1 << 32) | 4, 8, "MULW 0x30000*4 回绕（低 32 sext）"),
]

SPACING = 170          # ≥ 最坏 67 拍×2 步 + 接受握手余量


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    req_valid = m.input("req_valid", width=1)
    req_kill = m.input("req_kill", width=1)
    req_fn = m.input("req_fn", width=4)
    req_dw = m.input("req_dw", width=1)
    req_waddr = m.input("req_waddr", width=5)
    req_in1 = m.input("req_in1", width=64)
    req_in2 = m.input("req_in2", width=64)
    resp_ready = m.input("resp_ready", width=1)
    h = m.instance(muldiv, name="muldiv", clk=clk, rst=rst,
                   req_valid=req_valid, req_kill=req_kill, req_fn=req_fn, req_dw=req_dw,
                   req_waddr=req_waddr, req_in1=req_in1, req_in2=req_in2, resp_ready=resp_ready)
    m.output("req_ready", h["req_ready"].read())
    m.output("resp_valid", h["resp_valid"].read())
    m.output("resp_waddr", h["resp_waddr"].read())
    m.output("resp_data", h["resp_data"].read())

    mrv = m.input("mul_req_valid", width=1)
    mrf = m.input("mul_req_fn", width=4)
    mrd = m.input("mul_req_dw", width=1)
    mrw = m.input("mul_req_waddr", width=5)
    mr1 = m.input("mul_req_in1", width=64)
    mr2 = m.input("mul_req_in2", width=64)
    mh = m.instance(pipelined_multiplier, name="mul_pipe", clk=clk, rst=rst,
                    req_valid=mrv, req_fn=mrf, req_dw=mrd, req_waddr=mrw, req_in1=mr1, req_in2=mr2)
    m.output("mul_resp_valid", mh["resp_valid"].read())
    m.output("mul_resp_waddr", mh["resp_waddr"].read())
    m.output("mul_resp_data", mh["resp_data"].read())


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    t.drive("resp_ready", 0, at=8)               # 默认 0：锁存 resp_valid 再统一 expect
    for (fn, dw, a, b, tag, _tag_s) in DIV_CASES:
        s = 8 + DIV_CASES.index((fn, dw, a, b, tag, _tag_s)) * SPACING
        exp = muldiv_ref(dw, fn, a, b)
        t.drive("req_fn", fn, at=s)
        t.drive("req_dw", dw, at=s)
        t.drive("req_waddr", tag, at=s)
        t.drive("req_in1", a, at=s)
        t.drive("req_in2", b, at=s)
        t.expect("req_ready", 1, at=s - 2)       # 发射前必须 ready（Multiplier.scala:194；drive 于边沿生效）
        t.drive("req_valid", 1, at=s)
        t.drive("req_valid", 0, at=s + 2)
        t.expect("resp_valid", 1, at=s + 150)    # ≥ 最坏拍数（含 s_neg_inputs 的 67 拍）
        t.expect("resp_data", exp, at=s + 150)
        t.expect("resp_waddr", tag, at=s + 150)
        t.drive("resp_ready", 1, at=s + 154)     # 一拍接受（resp.fire → s_ready）
        t.drive("resp_ready", 0, at=s + 156)
        t.expect("req_ready", 1, at=s + 156)     # Multiplier.scala:172-173

    # kill：负数 DIV 进 s_neg_inputs 后当拍 kill（Multiplier.scala:172-173 → s_ready，无 resp）
    k = 8 + len(DIV_CASES) * SPACING
    t.drive("req_fn", 4, at=k)
    t.drive("req_dw", 0, at=k)
    t.drive("req_waddr", 31, at=k)
    t.drive("req_in1", MIN + 1, at=k)
    t.drive("req_in2", 5, at=k)
    t.drive("req_valid", 1, at=k)
    t.drive("req_valid", 0, at=k + 2)
    t.drive("req_kill", 1, at=k + 2)
    t.drive("req_kill", 0, at=k + 4)
    t.expect("req_ready", 1, at=k + 4)           # kill 次拍即回 s_ready
    t.expect("resp_valid", 0, at=k + 40)
    t.expect("resp_valid", 0, at=k + 160)        # 越过最坏完成拍确认中止
    t.expect("req_ready", 1, at=k + 160)

    # PipelinedMultiplier：latency=2；tb 实测口径（print_every 校准）：驱动拍 s →
    # resp_valid 脉冲 [s, s+1]、resp_data 正确自 s+1（Multiplier.scala:203/208 两拍流水在
    # tb 步进采样下的可见窗口）
    mbase = k + SPACING
    for i, (fn, dw, a, b, tag, _s) in enumerate(MUL_CASES):
        s = mbase + i * 16
        exp = muldiv_ref(dw, fn, a, b)
        t.drive("mul_req_fn", fn, at=s)
        t.drive("mul_req_dw", dw, at=s)
        t.drive("mul_req_waddr", tag, at=s)
        t.drive("mul_req_in1", a, at=s)
        t.drive("mul_req_in2", b, at=s)
        t.drive("mul_req_valid", 1, at=s)
        t.drive("mul_req_valid", 0, at=s + 2)
        t.expect("mul_resp_valid", 1, at=s + 1)
        t.expect("mul_resp_data", exp, at=s + 1)
        t.expect("mul_resp_waddr", tag, at=s + 1)
    # 背靠背两条（间隔 1 拍）：2 级流水不吞泡（Multiplier.scala:203/208）
    s2 = mbase + len(MUL_CASES) * 16
    t.drive("mul_req_fn", 0, at=s2)
    t.drive("mul_req_dw", 0, at=s2)
    t.drive("mul_req_waddr", 21, at=s2)
    t.drive("mul_req_in1", 10, at=s2)
    t.drive("mul_req_in2", 20, at=s2)
    t.drive("mul_req_valid", 1, at=s2)
    t.drive("mul_req_fn", 3, at=s2 + 2)
    t.drive("mul_req_dw", 0, at=s2 + 2)
    t.drive("mul_req_waddr", 22, at=s2 + 2)
    t.drive("mul_req_in1", ONES, at=s2 + 2)
    t.drive("mul_req_in2", ONES, at=s2 + 2)
    t.drive("mul_req_valid", 0, at=s2 + 4)
    t.expect("mul_resp_data", 200, at=s2 + 1)
    t.expect("mul_resp_waddr", 21, at=s2 + 1)
    t.expect("mul_resp_data", muldiv_ref(0, 3, ONES, ONES), at=s2 + 3)
    t.expect("mul_resp_waddr", 22, at=s2 + 3)
    t.expect("mul_resp_valid", 0, at=s2 + 20)

    t.timeout(12000)
    t.finish(at=s2 + 32)