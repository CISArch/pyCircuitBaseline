# ibuf 取指缓冲（frontend-fe）——契约 v2：docs/contracts/INSTANCE-CONTRACTS.md
# 签名：(m, clk, rst, redirect_valid, redirect_pc, reset_vector, enq_ready,
#        fetch_resp_valid, fetch_resp_pc, fetch_resp_data)
# named outputs：fetch_req_valid / fetch_req_pc(40) / enq_valid / enq_pc(40) / enq_insn(32)
# 语义（契约 v2）：ibuf 主动发 fetch 请求（单在途，pc 顺序 +4；lead 批准降级，双在途 phase-2）；
#   fetch_resp 带 pc 回传；redirect_valid=1 当拍清全部状态并从 redirect_pc 重发请求；
#   redirect 前旧路径响应按 pc 不匹配丢弃；RVC 展开在队列注入侧完成（2 个 rvc_expander；
#   16b 残留寄存器跨窗拼接 RVI——v1.6 IBuf buf/nIC 对齐逻辑在字流协议下的等价实现，
#   SCOPE-CUT 注记）；4 项 {pc,insn} 队列，enq_ready=0 不弹出（D 级停顿）。
# 行为权威：docs/contracts/chisel-src/IBuf.scala（队列/展开/redirect 清队语义）。
# 实现注意（JIT 实测）：cat 用 from pycircuit.hw import cat（顶层 cat 被 v5 遮蔽）；
#   i1 参数是 bool：进 when=/分支/instance 前必须 &u(1,1) 升格 wire；i32/i40 参数用
#   +u(W,0) 升格；IfExp 分支不能放 u() 字面量（as_wire width=None 会炸）；
#   reset 类型只支持 m.out(rst=)/m.wire(rst)，禁止 ==/not/extract 比较。
#   exp_pc 复位值=0（取指自 pc0 起）：工具链 wire-init 静默失效，reset_vector 端口按
#   契约保留；tile 集成需 reset_vector=0 或待工具链修复后改回 wire init。
# SCOPE-CUT: 与 ARCHITECTURE.md —— 单在途取指（lead 批准降级；双在途 phase-2）。
from __future__ import annotations

from pycircuit import Circuit, module, u
from pycircuit.hw import cat

from .rvc import rvc_expander


@module
def ibuf(m: Circuit, clk, rst, redirect_valid, redirect_pc, reset_vector, enq_ready,
         fetch_resp_valid, fetch_resp_pc, fetch_resp_data):
    Z0 = u(1, 0)
    O1 = u(1, 1)
    redir = redirect_valid & u(1, 1)          # i1 参数 stub 期是 bool：升格 wire
    enq_rdy = enq_ready & u(1, 1)
    frsp_v = fetch_resp_valid & u(1, 1)
    frsp_p = fetch_resp_pc + u(40, 0)
    frsp_d = fetch_resp_data + u(32, 0)
    req_pc_w = redirect_pc + u(40, 0)

    # ---- 单在途请求跟踪（pend=1 期间 issue 静默；resp 按 pc 匹配收）----
    resp_pend = m.out("resp_pend", clk=clk, rst=rst, width=1, init=Z0)
    exp_pc = m.out("exp_pc", clk=clk, rst=rst, width=40, init=u(40, 0))

    # ---- 响应槽（1 个）----
    sv = m.out("sv", clk=clk, rst=rst, width=1, init=Z0)
    spc = m.out("spc", clk=clk, rst=rst, width=40, init=u(40, 0))
    sdt = m.out("sdt", clk=clk, rst=rst, width=32, init=u(32, 0))

    # ---- 残留（跨窗 RVI 低半字）----
    rsv = m.out("rsv", clk=clk, rst=rst, width=1, init=Z0)
    rsv_hw = m.out("rsv_hw", clk=clk, rst=rst, width=16, init=u(16, 0))
    rsv_pc = m.out("rsv_pc", clk=clk, rst=rst, width=40, init=u(40, 0))

    # ---- 4 项指令队列 {pc, insn}（紧凑移位）----
    q0v = m.out("q0v", clk=clk, rst=rst, width=1, init=Z0)
    q1v = m.out("q1v", clk=clk, rst=rst, width=1, init=Z0)
    q2v = m.out("q2v", clk=clk, rst=rst, width=1, init=Z0)
    q3v = m.out("q3v", clk=clk, rst=rst, width=1, init=Z0)
    q0pc = m.out("q0pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    q1pc = m.out("q1pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    q2pc = m.out("q2pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    q3pc = m.out("q3pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    q0in = m.out("q0in", clk=clk, rst=rst, width=32, init=u(32, 0))
    q1in = m.out("q1in", clk=clk, rst=rst, width=32, init=u(32, 0))
    q2in = m.out("q2in", clk=clk, rst=rst, width=32, init=u(32, 0))
    q3in = m.out("q3in", clk=clk, rst=rst, width=32, init=u(32, 0))
    qv = m.out("qv", clk=clk, rst=rst, width=4, init=u(4, 0))

    q_pcs = [q0pc, q1pc, q2pc, q3pc]
    q_ins = [q0in, q1in, q2in, q3in]

    # ---- 队列计数/空位/弹出 ----
    cnt = (q0v == O1) * u(3, 1) + (q1v == O1) * u(3, 1) + (q2v == O1) * u(3, 1) + (q3v == O1) * u(3, 1)
    qv_nz = qv != u(4, 0)
    deq_fire = qv_nz & enq_rdy & (redir == Z0)
    free = u(3, 4) - cnt
    eff_free = free + cat(u(2, 0), deq_fire)

    # ---- 吸出头槽响应字 → RVC 展开/拼接 ----
    hw0 = sdt[0:16]
    hw1 = sdt[16:32]
    exp_a_in = cat(u(16, 0), hw0)   # 32b 容器：半字放低位，rs3d 等高位段读 0
    exp_b_in = cat(u(16, 0), hw1)
    h_a = m.instance(rvc_expander, name="exp_a", clk=clk, rst=rst, io_in=exp_a_in)
    h_b = m.instance(rvc_expander, name="exp_b", clk=clk, rst=rst, io_in=exp_b_in)
    exp_a_out = h_a["out"].read()
    exp_a_rvc = h_a["rvc"].read()
    exp_b_out = h_b["out"].read()
    exp_b_rvc = h_b["rvc"].read()

    hw0_rvc = hw0[0:2] != u(2, 3)
    no_rsv = rsv == Z0
    reach1 = (rsv != Z0) | (no_rsv & hw0_rvc)
    insn0 = cat(hw0, rsv_hw) if (rsv != Z0) else (exp_a_out if hw0_rvc else cat(hw1, hw0))
    push1 = reach1 & exp_b_rvc
    n_push = u(3, 1) + cat(u(2, 0), push1)
    accept = (sv != Z0) & (redir == Z0) & (eff_free >= n_push)

    # ---- wire 级响应接收（pc 匹配 = 新路径；不匹配 = redirect 前旧路径，丢弃）----
    wire_accept = (frsp_v != Z0) & (redir == Z0) & (resp_pend != Z0) & (fetch_resp_pc == exp_pc)

    # ---- fetch 请求发射（单在途；redirect 当拍重发）----
    issue = redir | ((resp_pend == Z0) & (sv == Z0))
    req_pc = req_pc_w if redir else exp_pc
    m.output("fetch_req_valid", issue)
    m.output("fetch_req_pc", req_pc)

    # ---- 队列弹出/注入 ----
    wr = cnt - cat(u(2, 0), deq_fire)
    push0_pc = rsv_pc if (rsv != Z0) else spc
    push0_in = insn0
    push1_pc = spc + u(40, 2)
    push1_in = exp_b_out
    n_push_eff = n_push if (accept != Z0) else u(3, 0)
    cnt_next = (cnt - cat(u(2, 0), deq_fire)) + n_push_eff
    qv_next = cat((cnt_next > u(3, 3)), (cnt_next > u(3, 2)), (cnt_next > u(3, 1)), (cnt_next > u(3, 0)))

    for i in range(4):
        shifted_pc = q_pcs[i + 1].out() if i < 3 else q_pcs[i].out()
        shifted_in = q_ins[i + 1].out() if i < 3 else q_ins[i].out()
        is0 = wr == u(3, i)
        is1 = (wr + u(3, 1)) == u(3, i)
        nxt_pc = (push0_pc if is0 else (push1_pc if (is1 & push1) else shifted_pc)) if (accept != Z0) else (shifted_pc if deq_fire else q_pcs[i].out())
        nxt_in = (push0_in if is0 else (push1_in if (is1 & push1) else shifted_in)) if (accept != Z0) else (shifted_in if deq_fire else q_ins[i].out())
        q_pcs[i].set(nxt_pc)
        q_pcs[i].set(u(40, 0), when=redir)
        q_ins[i].set(nxt_in)
        q_ins[i].set(u(32, 0), when=redir)
    qv.set(qv_next)
    qv.set(u(4, 0), when=redir)
    q0v.set(qv_next[0:1])
    q1v.set(qv_next[1:2])
    q2v.set(qv_next[2:3])
    q3v.set(qv_next[3:4])
    q0v.set(Z0, when=redir)
    q1v.set(Z0, when=redir)
    q2v.set(Z0, when=redir)
    q3v.set(Z0, when=redir)

    # ---- 响应槽更新（wire_accept 填充；accept 清；redirect 清）----
    sv.set(Z0, when=accept)
    sv.set(O1, when=wire_accept)
    sv.set(Z0, when=redir)
    spc.set(frsp_p, when=wire_accept)
    spc.set(u(40, 0), when=redir)
    sdt.set(frsp_d, when=wire_accept)
    sdt.set(u(32, 0), when=redir)

    # ---- 残留更新（吸出时；redirect 清并从新 pc 对齐）----
    rsv.set((reach1 & (exp_b_rvc == Z0)) if (accept != Z0) else rsv)
    rsv.set(Z0, when=redir)
    rsv_hw.set(hw1 if (accept != Z0) else rsv_hw)
    rsv_hw.set(u(16, 0), when=redir)
    rsv_pc.set((spc + u(40, 2)) if (accept != Z0) else rsv_pc)
    rsv_pc.set(req_pc_w, when=redir)

    # ---- 在途/pc 头 ----
    resp_pend.set(O1, when=issue)
    resp_pend.set(Z0, when=wire_accept)
    resp_pend.set(Z0, when=redir)
    exp_pc_next = req_pc_w if (redir != Z0) else ((exp_pc + u(40, 4)) if (wire_accept != Z0) else exp_pc)
    exp_pc.set(exp_pc_next)

    # ---- 输出 ----
    m.output("enq_valid", qv_nz)
    m.output("enq_pc", q0pc.out())
    m.output("enq_insn", q0in.out())