# test_ibuf：契约 v2 请求-响应协议（单在途）定向测试（frontend-fe）
# 覆盖：复位期/释放后的 issue 门控、响应 pc 匹配入队、RVC 展开与跨窗残留拼接、
#       enq_ready 弹出、redirect 当拍清队+当拍重发+exp_pc 装载、旧路径响应按 pc 不匹配丢弃、
#       新路径重新取指出队。采样点（step=cycle*2，奇数 step=posedge 后的稳定窗口）由
#       PYC_TRACE_DIR VCD + STEP dump 实测校准（frontend-fe）。
# 注意：exp_pc 复位值=0（工具链 wire-init 静默失效），取指基址取 pc0；redirect 后 exp_pc=RB。
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u

from rocket_hand.ibuf import ibuf

RV = 0x0        # 复位取指基址（exp_pc 复位值=0；reset_vector 端口按契约保留）
RB = 0x2000
W0 = 0xA50312FD   # hw0=C.ADDI x5,-1(0x12FD rvc→addi x5,x5,-1) + hw1=RVIlo(0xA503 非 rvc→残留)
W1 = 0x45350044   # hw0=RVIhi(0x0044 非 rvc) + hw1=C.LI a0,13(0x4535 rvc→addi a0,x0,13)
W2 = 0x0084B507   # 整字 RVI fld x10,8(x9) 非 rvc（吸收 hw0+hw1 拼全字）
W3 = 0xD00595B2   # hw0=C.BNEZ x8(0xD005→bne x8,x0,imm) + hw1=C.ADD a1,a2(0x95B2→add a1,a1,a2)

@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    redirect_valid = m.input("redirect_valid", width=1)
    redirect_pc = m.input("redirect_pc", width=40)
    reset_vector = m.input("reset_vector", width=40)
    enq_ready = m.input("enq_ready", width=1)
    fetch_resp_valid = m.input("fetch_resp_valid", width=1)
    fetch_resp_pc = m.input("fetch_resp_pc", width=40)
    fetch_resp_data = m.input("fetch_resp_data", width=32)
    h = m.instance(ibuf, name="u_ibuf", clk=clk, rst=rst,
                   redirect_valid=redirect_valid, redirect_pc=redirect_pc,
                   reset_vector=reset_vector, enq_ready=enq_ready,
                   fetch_resp_valid=fetch_resp_valid, fetch_resp_pc=fetch_resp_pc,
                   fetch_resp_data=fetch_resp_data)
    m.output("fetch_req_valid", h["fetch_req_valid"].read())
    m.output("fetch_req_pc", h["fetch_req_pc"].read())
    m.output("enq_valid", h["enq_valid"].read())
    m.output("enq_pc", h["enq_pc"].read())
    m.output("enq_insn", h["enq_insn"].read())

@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    t.drive("enq_ready", 1, at=0)
    t.drive("redirect_valid", 0, at=0)
    t.drive("redirect_pc", 0, at=0)
    t.drive("fetch_resp_valid", 0, at=0)
    t.drive("fetch_resp_pc", 0, at=0)
    t.drive("fetch_resp_data", 0, at=0)
    # c0-c1（rst 期）：issue 置 pend=1，req pc=0（复位值）
    t.expect("fetch_req_valid", 0, at=6)        # pend=1（rst 期幻影 issue）
    t.expect("enq_valid", 0, at=6)
    # c3: resp(0)=w0 当拍收（wire_accept → sv=1, pend=0, exp_pc=4）
    t.drive("fetch_resp_valid", 1, at=6)
    t.drive("fetch_resp_pc", 0, at=6)
    t.drive("fetch_resp_data", W0, at=6)
    # step7: 同拍完成吸出（C.ADDI x5,-1 入队 @0）+ issue pc=4
    t.expect("fetch_req_valid", 1, at=7)
    t.expect("fetch_req_pc", 4, at=7)
    t.expect("enq_valid", 1, at=7)
    t.expect("enq_pc", 0, at=7)
    t.expect("enq_insn", 0xFFF28293, at=7)      # addi x5,x5,-1
    t.expect("fetch_req_valid", 0, at=8)
    t.expect("enq_valid", 0, at=8)
    t.drive("fetch_resp_valid", 0, at=8)
    # c6: resp(4)=w1 收（残留 0xA503 完成 LW@2；0x4535 → C.LI@6）
    t.drive("fetch_resp_valid", 1, at=12)
    t.drive("fetch_resp_pc", 4, at=12)
    t.drive("fetch_resp_data", W1, at=12)
    t.expect("fetch_req_valid", 0, at=12)
    t.expect("enq_valid", 0, at=12)
    t.expect("enq_valid", 1, at=13)
    t.expect("enq_pc", 2, at=13)
    t.expect("enq_insn", 0x0044A503, at=13)     # lw x10,4(x9)
    t.expect("fetch_req_valid", 1, at=13)
    t.expect("fetch_req_pc", 8, at=13)
    t.expect("enq_valid", 1, at=14)
    t.expect("enq_pc", 6, at=14)
    t.expect("enq_insn", 0x00D00513, at=14)     # c.li a0,13
    t.expect("enq_valid", 0, at=15)
    # c11: resp(8)=w2 收（整字 RVI → fld）
    t.drive("fetch_resp_valid", 1, at=22)
    t.drive("fetch_resp_pc", 8, at=22)
    t.drive("fetch_resp_data", W2, at=22)
    t.expect("fetch_req_valid", 0, at=22)
    t.expect("fetch_req_pc", 12, at=22)
    t.expect("fetch_req_valid", 1, at=23)
    t.expect("fetch_req_pc", 12, at=23)
    t.expect("enq_valid", 1, at=23)
    t.expect("enq_pc", 8, at=23)
    t.expect("enq_insn", 0x0084B507, at=23)     # fld x10,8(x9)
    t.expect("enq_valid", 0, at=24)
    t.expect("fetch_req_valid", 0, at=24)
    t.drive("fetch_resp_valid", 0, at=24)
    # c15: redirect(RB) 当拍重发 + 清队 + exp_pc=RB
    t.drive("redirect_valid", 1, at=30)
    t.drive("redirect_pc", RB, at=30)
    t.expect("fetch_req_valid", 1, at=30)
    t.expect("fetch_req_pc", RB, at=30)
    t.expect("fetch_req_valid", 1, at=31)
    t.expect("fetch_req_pc", RB, at=31)
    t.drive("redirect_valid", 0, at=32)
    # c16: 旧路径 resp(12) 按 pc 不匹配丢弃（pend 保持 1）
    t.drive("fetch_resp_valid", 1, at=32)
    t.drive("fetch_resp_pc", 12, at=32)
    t.expect("fetch_req_valid", 0, at=32)
    t.expect("enq_valid", 0, at=32)
    t.drive("fetch_resp_valid", 0, at=34)
    t.expect("fetch_req_valid", 0, at=34)
    t.expect("enq_valid", 0, at=34)
    # c18: 新路径 resp(RB)=w3 收（sv=1, pend=0, exp_pc=RB+4）
    t.drive("fetch_resp_valid", 1, at=36)
    t.drive("fetch_resp_pc", RB, at=36)
    t.drive("fetch_resp_data", W3, at=36)
    t.expect("fetch_req_valid", 0, at=36)
    # c19: issue RB+4 + 吸出 w3（C.ADD a1,a2 @RB；C.BNEZ 展开的 bne @RB+2）
    t.expect("fetch_req_valid", 1, at=37)
    t.expect("fetch_req_pc", RB + 4, at=37)
    t.expect("enq_valid", 1, at=37)
    t.expect("enq_pc", RB, at=37)
    t.expect("enq_insn", 0x00C585B3, at=37)     # add a1,a1,a2（w3 hw0=C.ADD a1,a2）
    t.expect("enq_valid", 1, at=38)
    t.expect("enq_pc", RB + 2, at=38)
    t.expect("enq_insn", 0xF20400E3, at=38)     # bne x8,x0,imm（w3 hw1=C.BNEZ x8 展开）
    t.expect("enq_valid", 0, at=39)
    t.expect("fetch_req_valid", 0, at=39)
    t.timeout(300)
    t.finish(at=120)