# MulDiv + PipelinedMultiplier —— rocket-chip v1.6 Multiplier.scala 逐行移植（pyCircuit DSL）
# 端口契约：docs/contracts/INSTANCE-CONTRACTS.md「muldiv」节（core.py 联调唯一依据）：
#   muldiv(m, clk, rst, req_valid, req_kill, req_fn(4), req_dw(1), req_waddr(5),
#          req_in1(64), req_in2(64), resp_ready)
#     → named outputs: req_ready, resp_valid, resp_waddr(5), resp_data(64)
#   PipelinedMultiplier(xLen, 2)：Multiplier.scala:200-209 原样移植（非流水线配置下 core 不例化；
#     端口沿用 req_*/resp_* 命名，req_waddr ↔ Scala req.bits.tag）。
# 行为权威：docs/contracts/chisel-src/Multiplier.scala（注释内标注 Scala 行号）。
# 配置：v1.6 非流水线默认（RocketCore.scala:51 MulDivParams() 默认 + :425 不 copy）——
#   mulUnroll=1, divUnroll=1, mulEarlyOut=false, divEarlyOut=false；w=64 → fastMulW=true
#   （Multiplier.scala:45：w/2 > mulUnroll 且 w%(2*mulUnroll)==0）。
# 契约偏离声明：
# 1. MulDiv.ports.txt 末行 "output out : UInt<32>" 为机械提取伪影（fir 第 179095 行 MulDiv 只有
#    clock/reset/io 端口；该行实际属于 extmodule plusarg_reader，fir 第 260 行）——不设该端口。
# 2. dw 极性与 Consts.scala:44-47 相反：本线 req_dw=1 → 32 位运算（core 传 dw32 位段）；内部取反。
# 3. io bundle 展平名（io_req_ready/...）按 INSTANCE-CONTRACTS.md 改用 core 侧短名（req_*/resp_*）。
# 4. SCOPE-CUT：mulEarlyOut/divEarlyOut 两条 early-out 路径未实现（v1.6 DefaultConfig 参数恒 false，
#    FIRRTL 中即死逻辑）；迭代拍数取上界：mul 65 拍、div 66~67 拍（先保正确再谈性能）。
from pycircuit import Circuit, module, u, sext, zext
from pycircuit.hw import cat

# Multiplier.scala:47 Enum(8) 状态编码
S_READY, S_NEG_INPUTS, S_MUL, S_DIV = 0, 1, 2, 3
S_DUMMY, S_NEG_OUTPUT, S_DONE_MUL, S_DONE_DIV = 4, 5, 6, 7

_M64 = (1 << 64) - 1
_M32 = (1 << 32) - 1
_W = 64                 # xLen
_MULW = 64              # mulw = w（mulUnroll=1，Multiplier.scala:46）
_CNT_W = 7              # log2Ceil(65)（Multiplier.scala:51）


@module(name="MulDiv")
def muldiv(m: Circuit, clk, rst, req_valid, req_kill, req_fn, req_dw, req_waddr,
           req_in1, req_in2, resp_ready):
    fn = req_fn
    # mulDecode/divDecode（Multiplier.scala:98-109）；未命中 fn → 全 0（DecodeLogic 默认）
    cmd_mul = (fn == u(4, 0)) | (fn == u(4, 1)) | (fn == u(4, 2)) | (fn == u(4, 3))
    cmd_hi = (fn == u(4, 1)) | (fn == u(4, 2)) | (fn == u(4, 3)) | (fn == u(4, 6)) | (fn == u(4, 7))
    lhs_signed = (fn == u(4, 1)) | (fn == u(4, 2)) | (fn == u(4, 4)) | (fn == u(4, 6))
    rhs_signed = (fn == u(4, 1)) | (fn == u(4, 4)) | (fn == u(4, 6))

    half_req = req_dw == u(1, 1)                            # 本线 dw=1 → 32 位（契约偏离 2）

    # sext（Multiplier.scala:88-92）：sign = signed && Mux(halfW, x(w/2-1), x(w-1))
    lhs_bit = req_in1[31:32] if half_req else req_in1[63:64]
    lhs_sign = lhs_signed & lhs_bit
    lhs_hi = req_in1[32:64] if ~half_req else (u(32, _M32) if lhs_sign else u(32, 0))
    lhs_in = cat(lhs_hi, req_in1[0:32]) if half_req else req_in1
    rhs_bit = req_in2[31:32] if half_req else req_in2[63:64]
    rhs_sign = rhs_signed & rhs_bit
    rhs_hi = req_in2[32:64] if ~half_req else (u(32, _M32) if rhs_sign else u(32, 0))
    rhs_in = cat(rhs_hi, req_in2[0:32]) if half_req else req_in2

    # 状态寄存器（Multiplier.scala:48-58；w=64 → remainder 130b、divisor 65b、count 7b）
    r_state = m.out("state", clk=clk, rst=rst, width=3, init=u(3, S_READY))
    r_req_dw = m.out("req_dw_q", clk=clk, rst=rst, width=1, init=u(1, 0))
    r_req_waddr = m.out("req_waddr_q", clk=clk, rst=rst, width=5, init=u(5, 0))
    r_count = m.out("count", clk=clk, rst=rst, width=_CNT_W, init=u(_CNT_W, 0))
    r_neg_out = m.out("neg_out", clk=clk, rst=rst, width=1, init=u(1, 0))
    r_is_hi = m.out("is_hi", clk=clk, rst=rst, width=1, init=u(1, 0))
    r_res_hi = m.out("res_hi", clk=clk, rst=rst, width=1, init=u(1, 0))
    r_divisor = m.out("divisor", clk=clk, rst=rst, width=_W + 1, init=u(_W + 1, 0))
    r_remainder = m.out("remainder", clk=clk, rst=rst, width=2 * _MULW + 2, init=u(2 * _MULW + 2, 0))
    state_q = r_state.out()
    req_dw_q = r_req_dw.out()
    req_waddr_q = r_req_waddr.out()
    count_q = r_count.out()
    neg_out_q = r_neg_out.out()
    is_hi_q = r_is_hi.out()
    res_hi_q = r_res_hi.out()
    div_q = r_divisor.out()
    rem_q = r_remainder.out()

    # 握手（Multiplier.scala:193-174）
    resp_valid_c = (state_q == u(3, S_DONE_MUL)) | (state_q == u(3, S_DONE_DIV))
    resp_fire = resp_ready & resp_valid_c
    req_ready_c = state_q == u(3, S_READY)
    req_fire = req_valid & req_ready_c

    # 组合中间值（Multiplier.scala:95-97、143-156）
    subtractor = rem_q[64:129] - div_q                      # 65b 回绕；bit64=借位（subtractor(w)）
    less_bit = subtractor[64:65]
    result = rem_q[65:129] if res_hi_q else rem_q[0:64]     # Mux(resHi, rem(2w,w+1), rem(w-1,0))
    negated = u(64, 0) - result                             # negated_remainder
    divby0 = (count_q == u(7, 0)) & ~less_bit               # Multiplier.scala:160
    unroll_hi = rem_q[64:128] if less_bit else subtractor[0:64]   # Mux(less, rem(2w-1,w), diff(w-1,0))
    unroll1 = cat(unroll_hi, rem_q[0:64], ~less_bit)        # Multiplier.scala:156（divUnroll=1）129b

    # s_mul 单步（Multiplier.scala:116-133；mulEarlyOut=false → eOut 恒 0，eOutRes/eOutMask 为死逻辑）
    mul_reg = cat(rem_q[65:130], rem_q[0:64])               # Cat(remainder(2*mulw+1,w+1), remainder(w-1,0))
    mplier_sign = rem_q[64:65]                              # Multiplier.scala:118
    mplier = mul_reg[0:64]                                  # Multiplier.scala:119
    accum = sext(mul_reg[64:129], width=67)                 # Multiplier.scala:120 asSInt
    mpcand = sext(div_q, width=67)                          # Multiplier.scala:121 divisor.asSInt
    prod = sext(cat(mplier_sign, mplier[0:1]), width=67) * mpcand + accum   # Multiplier.scala:121
    next_mul_reg = cat(prod, mplier[1:64])                  # Multiplier.scala:122 Cat(prod, mplier(mulw-1,unroll))
    next_mplier_sign = (count_q == u(7, _MULW - 2)) & neg_out_q             # Multiplier.scala:124
    next_mul_reg1 = cat(next_mul_reg[64:129], next_mul_reg[0:64])           # Multiplier.scala:132
    rem_next_mul = cat(next_mul_reg1[64:129], next_mplier_sign, next_mul_reg1[0:64])        # 65+1+64=130b

    # 各寄存器 next（嵌套三元＝Chisel when 优先级：req.fire > resp.fire/kill > s_div/s_mul > s_neg_* > 保持）
    n_state = ((u(3, S_MUL) if cmd_mul else (u(3, S_NEG_INPUTS) if (lhs_sign | rhs_sign) else u(3, S_DIV)))
               if req_fire else
               (u(3, S_READY) if (resp_fire | req_kill) else
                ((u(3, S_NEG_OUTPUT) if neg_out_q else u(3, S_DONE_DIV))
                 if ((state_q == u(3, S_DIV)) & (count_q == u(7, _W)))
                 else (u(3, S_DONE_MUL)
                       if ((state_q == u(3, S_MUL)) & (count_q == u(7, _MULW - 1)))
                       else (u(3, S_DONE_DIV)
                             if (state_q == u(3, S_NEG_OUTPUT))
                             else (u(3, S_DIV)
                                   if (state_q == u(3, S_NEG_INPUTS))
                                   else state_q))))))
    # fastMulW=true：半字 mul 跳过符号冗余的 32 拍（Multiplier.scala:177-178）
    n_count = ((u(_CNT_W, _W // 2) if (cmd_mul & half_req) else u(_CNT_W, 0))
               if req_fire
               else (count_q + u(_CNT_W, 1)
                     if ((state_q == u(3, S_MUL)) | (state_q == u(3, S_DIV)))
                     else count_q))
    n_neg_out = ((lhs_sign if cmd_hi else (lhs_sign != rhs_sign))
                 if req_fire
                 else (u(1, 0)
                       if ((state_q == u(3, S_DIV)) & divby0 & ~is_hi_q)
                       else neg_out_q))                     # Multiplier.scala:168-169/181
    n_is_hi = cmd_hi if req_fire else is_hi_q               # Multiplier.scala:176
    n_res_hi = (u(1, 0)
                if req_fire
                else (u(1, 0)
                      if (state_q == u(3, S_NEG_OUTPUT))
                      else (is_hi_q
                            if (((state_q == u(3, S_MUL)) & (count_q == u(7, _MULW - 1)))
                                 | ((state_q == u(3, S_DIV)) & (count_q == u(7, _W))))
                            else res_hi_q)))                # Multiplier.scala:111/139/147/178
    n_divisor = (cat(rhs_sign, rhs_in)
                 if req_fire
                 else (subtractor
                       if ((state_q == u(3, S_NEG_INPUTS)) & div_q[63:64])
                       else div_q))                         # Multiplier.scala:104-106/183
    n_remainder = (zext(lhs_in, width=2 * _MULW + 2)
                   if req_fire
                   else (zext(unroll1, width=2 * _MULW + 2)
                         if (state_q == u(3, S_DIV))
                         else (rem_next_mul
                               if (state_q == u(3, S_MUL))
                               else (zext(negated, width=2 * _MULW + 2)
                                     if ((state_q == u(3, S_NEG_OUTPUT))
                                         | ((state_q == u(3, S_NEG_INPUTS)) & rem_q[63:64]))
                                     else rem_q))))         # Multiplier.scala:103-104/109/135/184

    r_state.set(n_state)
    r_req_dw.set(req_dw if req_fire else req_dw_q)
    r_req_waddr.set(req_waddr if req_fire else req_waddr_q)
    r_count.set(n_count)
    r_neg_out.set(n_neg_out)
    r_is_hi.set(n_is_hi)
    r_res_hi.set(n_res_hi)
    r_divisor.set(n_divisor)
    r_remainder.set(n_remainder)

    # 输出（Multiplier.scala:192-198）
    out_mul = (state_q & u(3, 1)) == u(3, 0)                # state&1==0 ⇔ s_done_mul（s_done_div=7 奇）
    half_out = req_dw_q == u(1, 1)                          # halfWidth(req)（寄存后 req；本线 dw=1 → 32 位）
    lo_out = result[32:64] if (half_out & out_mul) else result[0:32]        # fastMulW 恒真（Multiplier.scala:195）
    hi_out = (u(32, _M32) if lo_out[31:32] else u(32, 0)) if half_out else result[32:64]    # Multiplier.scala:196
    resp_data = cat(hi_out, lo_out)                                         # Multiplier.scala:197 Cat(hiOut,loOut)
    m.output("req_ready", req_ready_c)
    m.output("resp_valid", resp_valid_c)
    m.output("resp_waddr", req_waddr_q)
    m.output("resp_data", resp_data)


@module(name="PipelinedMultiplier")
def pipelined_multiplier(m: Circuit, clk, rst, req_valid, req_fn, req_dw, req_waddr,
                         req_in1, req_in2):
    """Multiplier.scala:200-209 原样移植，latency=2（Valid 握手，无 ready）。"""
    s1_v = m.out("s1_v", clk=clk, rst=rst, width=1, init=u(1, 0))
    s1_fn = m.out("s1_fn", clk=clk, rst=rst, width=4, init=u(4, 0))
    s1_dw = m.out("s1_dw", clk=clk, rst=rst, width=1, init=u(1, 0))
    s1_waddr = m.out("s1_waddr", clk=clk, rst=rst, width=5, init=u(5, 0))
    s1_in1 = m.out("s1_in1", clk=clk, rst=rst, width=64, init=u(64, 0))
    s1_in2 = m.out("s1_in2", clk=clk, rst=rst, width=64, init=u(64, 0))
    s2_v = m.out("s2_v", clk=clk, rst=rst, width=1, init=u(1, 0))
    s2_data = m.out("s2_data", clk=clk, rst=rst, width=64, init=u(64, 0))
    s2_waddr = m.out("s2_waddr", clk=clk, rst=rst, width=5, init=u(5, 0))

    s1_v.set(req_valid)                                     # Multiplier.scala:203 Pipe(io.req)
    s1_fn.set(req_fn)
    s1_dw.set(req_dw)
    s1_waddr.set(req_waddr)
    s1_in1.set(req_in1)
    s1_in2.set(req_in2)

    # decode（Multiplier.scala:205-208；FN_MUL→(N,X,X)→全 0）
    f = s1_fn.out()
    cmd_hi = (f == u(4, 1)) | (f == u(4, 2)) | (f == u(4, 3))
    lhs_signed = (f == u(4, 1)) | (f == u(4, 2))
    rhs_signed = f == u(4, 1)
    cmd_half = s1_dw == u(1, 1)                             # 本线 dw=1 → 32 位（契约偏离 2）

    a = s1_in1.out()
    b = s1_in2.out()
    # Scala: Cat(sign, in).asSInt 的 65b 有符号乘法 —— 以 129b 零/符号扩展后的无符号乘法等价实现
    #（两操作数各 ≡ 原值 mod 2^129 → 积 mod 2^129 与 130b 有符号积在 [127:64]/[63:0]/[31:0] 逐位一致）
    lhs = sext(a, width=129) if lhs_signed else zext(a, width=129)
    rhs = sext(b, width=129) if rhs_signed else zext(b, width=129)
    prod = lhs * rhs                                        # 129b 回绕
    muxed = prod[64:128] if cmd_hi else (sext(prod[0:32], width=64) if cmd_half else prod[0:64])

    s2_v.set(s1_v.out())                                    # Multiplier.scala:208 Pipe(in, latency-1)
    s2_data.set(muxed)                                      # Multiplier.scala:210
    s2_waddr.set(s1_waddr.out())

    m.output("resp_valid", s2_v.out())
    m.output("resp_waddr", s2_waddr.out())
    m.output("resp_data", s2_data.out())