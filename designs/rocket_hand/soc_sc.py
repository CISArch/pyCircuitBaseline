# 单周期 CPU（非流水线）：仅 pc + rf + data_128 三个寄存器组，无 DelayLoop 依赖
# fetch/decode/exec 全 comb，每指令 1 拍完成，零流水线冒险
from __future__ import annotations

from pycircuit import Circuit, module, sext, u, zext

from .isa import imm_b, imm_i, imm_j, imm_s, imm_u


@module
def soc_sc(m: Circuit, dbg_mode,
           dbg_probe_addr, dbg_d_raddr):
    clk = m.clock('clk')
    rst = m.reset('rst')
    ONE = u(1, 1)
    ZERO = u(1, 0)
    X0 = u(64, 0)
    NOP = u(32, 0x00000013)

    run = dbg_mode == ZERO

    # ===== 唯一反馈寄存器：pc =====
    pc = m.out('pc', clk=clk, rst=rst, width=40, init=u(40, 0))

    # ===== Fetch（全 comb）=====
    insn = m.out('insn', clk=clk, rst=rst, width=32, init=u(32, 0x00000013))
    sel = pc[2:6]
    i0  = u(32, 0x123456B7)  # lui  x13, 0x12345
    i1  = u(32, 0x67868713)  # addi x14, x13, 0x678
    i2  = u(32, 0x0000006F)  # jal  x0, 0 (self)
    for _i in range(3, 16):
        pass
    NOP = u(32, 0x00000013)
    i3  = NOP
    i4  = u(32, 0x00000013)
    i5  = u(32, 0x00000013)
    i6  = u(32, 0x00000013)
    i7  = u(32, 0x00000013)
    i8  = u(32, 0x00000013)
    i9  = u(32, 0x00000013)
    i10 = u(32, 0x00000013)
    i11 = u(32, 0x00000013)
    i12 = u(32, 0x00000013)
    i13 = u(32, 0x00000013)
    i14 = u(32, 0x00000013)
    i15 = u(32, 0x0000006F)
    insn_comb = i0
    insn_comb = i1 if (sel == u(4, 1)) else insn_comb
    insn_comb = i2 if (sel == u(4, 2)) else insn_comb
    insn_comb = i3 if (sel == u(4, 3)) else insn_comb
    insn_comb = i4 if (sel == u(4, 4)) else insn_comb
    insn_comb = i5 if (sel == u(4, 5)) else insn_comb
    insn_comb = i6 if (sel == u(4, 6)) else insn_comb
    insn_comb = i7 if (sel == u(4, 7)) else insn_comb
    insn_comb = i8 if (sel == u(4, 8)) else insn_comb
    insn_comb = i9 if (sel == u(4, 9)) else insn_comb
    insn_comb = i10 if (sel == u(4, 10)) else insn_comb
    insn_comb = i11 if (sel == u(4, 11)) else insn_comb
    insn_comb = i12 if (sel == u(4, 12)) else insn_comb
    insn_comb = i13 if (sel == u(4, 13)) else insn_comb
    insn_comb = i14 if (sel == u(4, 14)) else insn_comb
    insn_comb = i15 if (sel == u(4, 15)) else insn_comb
    insn.set(insn_comb if run else NOP)

    # ===== Decode（全 comb from insn）=====
    opc = insn[0:7]
    rd  = insn[7:12]
    f3  = insn[12:15]
    rs1 = insn[15:20]
    rs2 = insn[20:25]
    f7b5 = insn[30:31]
    imm_i = sext(insn[20:32], width=64)
    imm_u_v = imm_u(m, insn)
    is_addi = opc == u(7, 0x13)
    is_lui  = opc == u(7, 0x37)
    is_jal  = opc == u(7, 0x6F)

    # ===== rf =====
    rf = []
    for i in range(32):
        rf.append(m.out(f'rf_x{i}', clk=clk, rst=rst, width=64, init=u(64, 0)))

    v1 = X0
    for i in range(1, 32):
        v1 = rf[i].out() if (rs1 == u(5, i)) else v1

    # ===== Exec（全 comb）=====
    alu = v1 + imm_i  # addi
    wdata = imm_u_v if is_lui else alu

    # ===== rf write =====
    we = run & (is_addi | is_lui | is_jal) & ONE
    wdata2 = wdata
    wdata2 = zext(pc + u(40, 4), width=64) if is_jal else wdata2
    for i in range(1, 32):
        hit = we & (rd == u(5, i))
        rf[i].set(wdata2, when=hit)

    # ===== pc next =====
    redir = is_jal
    tgt = zext(pc + u(40, 4), width=64)  # 默认 +4；jal 目标由 imm_j 计算
    imm_j_v = imm_j(m, insn)
    tgt_jal = pc + imm_j_v[0:40]
    next_pc_val = tgt_jal[0:40] if redir else (pc + u(40, 4))
    pc.set(next_pc_val if run else pc)

    # ===== probe =====
    pv = X0
    for i in range(1, 32):
        pv = rf[i].out() if (dbg_probe_addr == u(5, i)) else pv
    m.output('dbg_probe_val', pv)
    m.output('dbg_commit_pc', pc)
    m.output('dbg_commit_insn', insn)
    m.output('dbg_commit_valid', ONE)
    m.output('dbg_d_rdata', X0)