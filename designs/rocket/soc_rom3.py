# 扁平核 comb ROM 版 v2（3 级流水 + 完整 ALU + 分支/jal 重定向 + flush）
from __future__ import annotations

from pycircuit import Circuit, module, sext, u, zext

from .isa import imm_b, imm_i, imm_j, imm_s, imm_u


@module
def soc_rom3(m: Circuit, dbg_mode,
            dbg_probe_addr, dbg_d_raddr):
    clk = m.clock('clk')
    rst = m.reset('rst')
    ONE = u(1, 1)
    ZERO = u(1, 0)
    X0 = u(64, 0)
    NOP = u(32, 0x00000013)

    # ============ Stage 1: Fetch ============
    pc = m.out('pc', clk=clk, rst=rst, width=40, init=u(40, 0))
    insn_reg = m.out('insn_reg', clk=clk, rst=rst, width=32, init=u(32, 0x00000013))
    redir_en = m.out('redir_en', clk=clk, rst=rst, width=1, init=u(1, 0))
    redir_cnt = m.out('redir_cnt', clk=clk, rst=rst, width=3, init=u(3, 0))
    cnt_m1 = redir_cnt - u(3, 1)
    cnt_nz = redir_cnt != u(3, 0)
    cnt_nz_d1 = m.out('cnt_nz_d1', clk=clk, rst=rst, width=1, init=u(1, 0))
    cnt_nz_d1.set(cnt_nz)
    redir_tgt = m.out('redir_tgt', clk=clk, rst=rst, width=40, init=u(40, 0))

    i0  = u(32, 0x0F000093)  # addi x1, x0, 240
    i1  = u(32, 0x00F00113)  # addi x2, x0, 15
    i2  = u(32, 0x402081B3)  # sub  x3, x1, x2
    i3  = u(32, 0x0020F233)  # and  x4, x1, x2
    i4  = u(32, 0x0020E2B3)  # or   x5, x1, x2
    i5  = u(32, 0x0020C333)  # xor  x6, x1, x2
    i6  = u(32, 0x00200493)  # addi x9, x0, 2
    i7  = u(32, 0x009093B3)  # sll  x7, x1, x9
    i8  = u(32, 0x0090D433)  # srl  x8, x1, x9
    i9  = u(32, 0x001125B3)  # add  x5, x2, x1
    i10 = u(32, 0x00113633)  # add  x6, x2, x1
    i11 = u(32, 0x123456B7)  # lui  x13, 0x12345
    i12 = u(32, 0x67868713)  # addi x14, x13, 0x678
    i13 = u(32, 0x08303023)  # sw   x3, 128(x0)
    i14 = u(32, 0x00000013)  # nop
    i15 = u(32, 0x0000006F)  # jal  x0, 0 (self)

    sel = pc[2:6]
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

    # flush 窗口：redir_en 置位后 cnt=3,2,1 三拍内 fetch 注 NOP
    fl_all = (redir_en == ONE) | cnt_nz
    insn_reg.set(NOP if fl_all else insn_comb)
    pc.set(redir_tgt if (redir_en == ONE) else (pc if (fl_all | cnt_nz_d1) else (pc + u(40, 4))))
    redir_cnt.set(u(3, 4) if (redir_en == ONE) else (cnt_m1 if cnt_nz else u(3, 0)))
    # decode 级 flush 同窗口（+1 拍流水延迟，由 cnt=4 覆盖）
    fl_dec = fl_all
    # ============ Stage 2: Decode ============
    dec_rs1 = m.out('dec_rs1', clk=clk, rst=rst, width=5, init=u(5, 0))
    dec_rs2 = m.out('dec_rs2', clk=clk, rst=rst, width=5, init=u(5, 0))
    dec_rd = m.out('dec_rd', clk=clk, rst=rst, width=5, init=u(5, 0))
    dec_is_addi = m.out('dec_is_addi', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_is_add = m.out('dec_is_add', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_is_lui = m.out('dec_is_lui', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_is_load = m.out('dec_is_load', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_is_store = m.out('dec_is_store', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_is_branch = m.out('dec_is_branch', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_is_jal = m.out('dec_is_jal', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_is_jalr = m.out('dec_is_jalr', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_f3 = m.out('dec_f3', clk=clk, rst=rst, width=3, init=u(3, 0))
    dec_f7b5 = m.out('dec_f7b5', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_imm_i = m.out('dec_imm_i', clk=clk, rst=rst, width=64, init=u(64, 0))
    dec_imm_u = m.out('dec_imm_u', clk=clk, rst=rst, width=64, init=u(64, 0))
    dec_imm_s = m.out('dec_imm_s', clk=clk, rst=rst, width=64, init=u(64, 0))
    dec_imm_b = m.out('dec_imm_b', clk=clk, rst=rst, width=64, init=u(64, 0))
    dec_imm_j = m.out('dec_imm_j', clk=clk, rst=rst, width=64, init=u(64, 0))

    dec_rs1.set(u(5, 0) if fl_dec else insn_reg[15:20])
    dec_rs2.set(u(5, 0) if fl_dec else insn_reg[20:25])
    dec_rd.set(u(5, 0) if fl_dec else insn_reg[7:12])
    opc = insn_reg[0:7]
    dec_is_addi.set(ZERO if fl_dec else (opc == u(7, 0x13)))
    dec_is_add.set(ZERO if fl_dec else (opc == u(7, 0x33)))
    dec_is_lui.set(ZERO if fl_dec else (opc == u(7, 0x37)))
    dec_is_load.set(ZERO if fl_dec else (opc == u(7, 0x03)))
    dec_is_store.set(ZERO if fl_dec else (opc == u(7, 0x23)))
    dec_is_branch.set(ZERO if fl_dec else (opc == u(7, 0x63)))
    dec_is_jal.set(ZERO if fl_dec else (opc == u(7, 0x6F)))
    dec_is_jalr.set(ZERO if fl_dec else ((opc == u(7, 0x67)) & (insn_reg[14:15] == ZERO)))
    dec_f3.set(u(3, 0) if fl_dec else insn_reg[12:15])
    dec_f7b5.set(ZERO if fl_dec else insn_reg[30:31])
    dec_imm_i.set(X0 if fl_dec else sext(insn_reg[20:32], width=64))
    dec_imm_u.set(X0 if fl_dec else imm_u(m, insn_reg))
    dec_imm_s.set(X0 if fl_dec else imm_s(m, insn_reg))
    dec_imm_b.set(X0 if fl_dec else imm_b(m, insn_reg))
    dec_imm_j.set(X0 if fl_dec else imm_j(m, insn_reg))

    # ============ rf ============
    rf = []
    for i in range(32):
        rf.append(m.out(f"rf_x{i}", clk=clk, rst=rst, width=64, init=u(64, 0)))
    # ============ Stage 3: Execute ============
    # x_* 寄存器移除——改用 dec_stage 寄存器（reg_loop，避免 DelayLoop lane 合并 bug）
    dec_stage_pc = m.out('dec_stage_pc', clk=clk, rst=rst, width=40, init=u(40, 0))
    dec_stage_insn = m.out('dec_stage_insn', clk=clk, rst=rst, width=32, init=u(32, 0x00000013))
    dec_stage_valid = m.out('dec_stage_valid', clk=clk, rst=rst, width=1, init=u(1, 0))
    dec_stage_pc.set(pc if ONE else u(40, 0))
    dec_stage_insn.set(insn_reg if ONE else NOP)
    dec_stage_valid.set(ONE if ONE else ZERO)

    v1 = X0
    v2 = X0
    for i in range(1, 32):
        v1 = rf[i].out() if (dec_rs1 == u(5, i)) else v1
        v2 = rf[i].out() if (dec_rs2 == u(5, i)) else v2

    f3_0 = dec_f3 == u(3, 0)
    f3_1 = dec_f3 == u(3, 1)
    f3_2 = dec_f3 == u(3, 2)
    f3_3 = dec_f3 == u(3, 3)
    f3_4 = dec_f3 == u(3, 4)
    f3_5 = dec_f3 == u(3, 5)
    f3_6 = dec_f3 == u(3, 6)
    f3_7 = dec_f3 == u(3, 7)

    # barrel shifter（6 级常量移位；SRL 逻辑右移）
    shamt = v2[0:6]
    srl_v = v1
    sll_v = v1
    for bi in range(6):
        amt = u(64, 1 << bi)
        sbit = shamt[bi:bi + 1]
        srl_v = (srl_v >> amt) if (sbit == ONE) else srl_v
        sll_v = (sll_v << amt) if (sbit == ONE) else sll_v

    sub_r = v1 - v2
    slt_s = (v1[63:64] & ~v2[63:64] & ONE) | (~(v1[63:64] ^ v2[63:64]) & ONE & (v1 < v2))
    slt_r = u(64, 1) if slt_s else u(64, 0)
    sltu_r = u(64, 1) if v1 < v2 else u(64, 0)

    in2 = v2
    in2 = dec_imm_i if dec_is_addi else in2
    alu = v1 + in2
    alu = sub_r if (f3_0 & (dec_f7b5 == ONE)) else alu
    alu = sll_v if f3_1 else alu
    alu = slt_r if f3_2 else alu
    alu = sltu_r if f3_3 else alu
    alu = (v1 ^ v2) if f3_4 else alu
    alu = srl_v if (f3_5 & (dec_f7b5 == ZERO)) else alu
    alu = (v1 | v2) if f3_6 else alu
    alu = (v1 & v2) if f3_7 else alu

    wdata = alu
    # addi/add 的写回 = ALU 结果（alu 已按 addi/add 选择 v1+imm_i 或 v1+v2）
    wdata = dec_imm_u if dec_is_lui else wdata

    st_addr = v1 + dec_imm_s
    st_wdata = v2
    addr_match_128 = st_addr[0:16] == u(16, 128)
    run = dbg_mode == ZERO
    exec_gate = ~((redir_en == ONE) | cnt_nz) & ONE
    fire_st = dec_stage_valid & dec_is_store & run & exec_gate
    data_128 = m.out('data_128', clk=clk, rst=rst, width=64, init=u(64, 0))
    data_128.set(st_wdata, when=(fire_st & addr_match_128))

    ld_addr = v1 + dec_imm_i
    ld_match_128 = ld_addr[0:16] == u(16, 128)
    ld_val = data_128.out() if ld_match_128 else X0

    eq = v1 == v2
    ne = ~eq & ONE
    lt_s = (v1[63:64] & ~v2[63:64] & ONE) | (~(v1[63:64] ^ v2[63:64]) & ONE & (v1 < v2))
    ltu = v1 < v2
    b_taken = ZERO
    b_taken = eq if f3_0 else b_taken
    b_taken = ne if f3_1 else b_taken
    b_taken = ONE if (f3_4 & slt_s) else b_taken
    b_taken = ONE if (f3_5 & ~slt_s & ONE) else b_taken
    b_taken = ONE if (f3_6 & ltu) else b_taken
    b_taken = ONE if (f3_7 & ~ltu & ONE) else b_taken

    redir_now = (dec_is_branch & b_taken) | dec_is_jal | dec_is_jalr
    tgt64 = dec_imm_i
    tgt64 = dec_stage_pc + dec_imm_b if dec_is_branch else tgt64
    tgt64 = dec_stage_pc + dec_imm_j if dec_is_jal else tgt64
    tgt64 = v1 + dec_imm_i if dec_is_jalr else tgt64

    redir_en.set(redir_now & run & dec_stage_valid & exec_gate)
    redir_tgt.set(tgt64[0:40])

    wdata2 = wdata
    wdata2 = zext(dec_stage_pc + u(40, 4), width=64) if (dec_is_jal | dec_is_jalr) else wdata2

    we = dec_stage_valid & (dec_is_addi | dec_is_add | dec_is_lui | dec_is_load | dec_is_jal | dec_is_jalr) & run & exec_gate
    for i in range(1, 32):
        hit = we & (dec_rd == u(5, i))
        wv = wdata2
        wv = ld_val if dec_is_load else wv
        rf[i].set(wv, when=hit)

    pv = X0
    for i in range(1, 32):
        pv = rf[i].out() if (dbg_probe_addr == u(5, i)) else pv
    m.output('dbg_probe_val', pv)
    m.output('dbg_commit_pc', dec_stage_pc)
    m.output('dbg_commit_insn', dec_stage_insn)
    m.output('dbg_commit_valid', dec_stage_valid)
    m.output('dbg_d_rdata', data_128)
