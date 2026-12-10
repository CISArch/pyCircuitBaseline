# 扁平核真内存版 v3（3 级流水 + async_mem imem/dmem + 完整 ALU + 分支/jal/jalr + flush）
# pc → async_mem(pc) → insn_reg（async_mem 异步读=当拍指令，无半字选择）
from __future__ import annotations

from pycircuit import Circuit, module, sext, u, zext

from .isa import imm_b, imm_i, imm_j, imm_s, imm_u

AW_I = 20
AW_D = 22


@module
def soc_rom(m: Circuit, dbg_mode,
            dbg_d_wvalid, dbg_d_waddr, dbg_d_wdata, dbg_d_wstrb, dbg_d_raddr,
            dbg_i_wvalid, dbg_i_waddr, dbg_i_wdata, dbg_i_wstrb, dbg_i_raddr,
            dbg_probe_addr):
    clk = m.clock('clk')
    rst = m.reset('rst')
    ONE = u(1, 1)
    ZERO = u(1, 0)
    X0 = u(64, 0)
    NOP = u(32, 0x00000013)
    is_dbg = dbg_mode == ONE
    # ============ Stage 1: Fetch（async_mem 异步取指）============
    pc = m.out('pc', clk=clk, rst=rst, width=40, init=u(40, 0))
    insn_reg = m.out('insn_reg', clk=clk, rst=rst, width=32, init=u(32, 0x00000013))
    redir_en = m.out('redir_en', clk=clk, rst=rst, width=1, init=u(1, 0))
    redir_tgt = m.out('redir_tgt', clk=clk, rst=rst, width=40, init=u(40, 0))
    redir_cnt = m.out('redir_cnt', clk=clk, rst=rst, width=3, init=u(3, 0))
    cnt_m1 = redir_cnt - u(3, 1)
    cnt_nz = redir_cnt != u(3, 0)
    cnt_nz_d1 = m.out('cnt_nz_d1', clk=clk, rst=rst, width=1, init=u(1, 0))
    cnt_nz_d1.set(cnt_nz)

    # IfExp 不可作 kwarg 子表达式——分支放语句顶层局部变量（memarray 实测）
    iaddr_sel = dbg_i_raddr[0:AW_I] if is_dbg else pc[0:AW_I]
    iwaddr_sel = dbg_i_waddr[0:AW_I]
    iwv_sel = dbg_i_wvalid if is_dbg else ZERO
    imem = m.async_mem(clk,
                      raddr=iaddr_sel,
                      wvalid=iwv_sel,
                      waddr=iwaddr_sel,
                      wdata=dbg_i_wdata,
                      wstrb=dbg_i_wstrb,
                      depth=1 << AW_I,
                      name='imem')
    insn_comb = imem[0:32]  # 字节地址读 8B，指令恒在低 32 位

    # dbg_mode 下降沿：装载结束 → pc 归零（CPU 从 0 启动）；装载期 pc 自由推进（触发轮询）
    dbg_d1 = m.out('dbg_d1', clk=clk, rst=rst, width=1, init=u(1, 0))
    dbg_d1.set(dbg_mode)
    dbg_fall = (dbg_d1 == ONE) & (dbg_mode == ZERO)

    fl_all = (redir_en == ONE) | cnt_nz
    insn_reg.set(NOP if (fl_all | (is_dbg == ONE)) else insn_comb)
    pc.set(u(40, 0) if dbg_fall else (redir_tgt if (redir_en == ONE) else (pc + u(40, 4))))
    redir_cnt.set(u(3, 4) if (redir_en == ONE) else (cnt_m1 if cnt_nz else u(3, 0)))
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

    fl_dec = (redir_en == ONE) | cnt_nz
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
        rf.append(m.out(f'rf_x{i}', clk=clk, rst=rst, width=64, init=u(64, 0)))
    # ============ Stage 3: Execute ============
    x_valid = m.out('x_valid', clk=clk, rst=rst, width=1, init=u(1, 0))
    x_pc = m.out('x_pc', clk=clk, rst=rst, width=40, init=u(40, 0))
    x_insn = m.out('x_insn', clk=clk, rst=rst, width=32, init=u(32, 0x00000013))
    x_valid.set(ONE)
    x_pc.set(pc)
    x_insn.set(insn_reg)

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
    wdata = dec_imm_u if dec_is_lui else wdata

    # ---- store/load（async_mem dmem 异步）----
    st_addr = v1 + dec_imm_s
    st_wdata = v2
    exec_gate = ~((redir_en == ONE) | cnt_nz) & ONE
    run = (dbg_mode[0:1] == ZERO) & exec_gate  # dbg_mode=2 释放（LSB=0），发射器省略 0 值驱动
    daddr_sel = dbg_d_raddr[0:AW_D] if is_dbg else (v1 + dec_imm_i)[0:AW_D]
    dwaddr_sel = dbg_d_waddr[0:AW_D] if is_dbg else st_addr[0:AW_D]
    dwdata_sel = dbg_d_wdata if is_dbg else st_wdata
    dv_sel = dbg_d_wvalid if is_dbg else (x_valid & dec_is_store & run)
    wstrb_sel = dbg_d_wstrb if is_dbg else (v2[0:8] | ~v2[0:8] & ONE)
    dmem = m.async_mem(clk,
                      raddr=daddr_sel,
                      wvalid=dv_sel,
                      waddr=dwaddr_sel,
                      wdata=dwdata_sel,
                      wstrb=wstrb_sel,
                      depth=1 << AW_D,
                      name='dmem')
    ld_val = dmem

    # branch 判定
    eq = v1 == v2
    ne = ~eq & ONE
    ltu = v1 < v2
    b_taken = ZERO
    b_taken = eq if f3_0 else b_taken
    b_taken = ne if f3_1 else b_taken
    b_taken = ONE if (f3_4 & slt_s) else b_taken
    b_taken = ONE if (f3_5 & ~slt_s & ONE) else b_taken
    b_taken = ONE if (f3_6 & ltu) else b_taken
    b_taken = ONE if (f3_7 & ~ltu & ONE) else b_taken

    # redirect
    redir_now = (dec_is_branch & b_taken) | dec_is_jal | dec_is_jalr
    tgt64 = dec_imm_i
    tgt64 = x_pc + dec_imm_b if dec_is_branch else tgt64
    tgt64 = x_pc + dec_imm_j if dec_is_jal else tgt64
    tgt64 = v1 + dec_imm_i if dec_is_jalr else tgt64

    redir_en.set(redir_now & run)
    redir_tgt.set(tgt64[0:40])

    # link（jal/jalr rd = pc+4）
    wdata2 = zext(x_pc + u(40, 4), width=64) if (dec_is_jal | dec_is_jalr) else wdata

    # rf write
    we = x_valid & (dec_is_addi | dec_is_add | dec_is_lui | dec_is_load | dec_is_jal | dec_is_jalr) & run
    for i in range(1, 32):
        hit = we & (dec_rd == u(5, i))
        wv = wdata2
        wv = ld_val if dec_is_load else wv
        rf[i].set(wv, when=hit)

    # ============ probe ============
    pv = X0
    for i in range(1, 32):
        pv = rf[i].out() if (dbg_probe_addr == u(5, i)) else pv
    m.output('dbg_probe_val', pv)
    m.output('dbg_commit_pc', x_pc)
    m.output('dbg_commit_insn', x_insn)
    m.output('dbg_commit_valid', x_valid)
    m.output('dbg_d_rdata', dmem)
