# 扁平 RV64IM 核 v2（lead）：核状态（pc/rf/EX 锁存）为本模块寄存器；I/D 存储为 mem_model 子实例
# （跨实例 kwarg 与 own-comb→子实例 kwarg 均为已验证可发射形态；同模块裸 async_mem async 读→comb→set 会被发射器丢）。
# 两级流水：F（pc→imem 读）+ X（锁存→译码/EX→rf 写/访存/重定向）。EX 读已提交 rf，无数据冒险。
# 范围 phase-flat-1：RV64I + jal/jalr；M 扩展/W 型/CSR 增量后补。
from __future__ import annotations

from pycircuit import Circuit, module, function, sext, zext, u

from .params import MEM_BASE, MEM_SIZE, IMEM_SIZE
from .isa import (f_opcode, f_funct3, f_funct7, f_rs1, f_rs2, f_rd,
                  imm_i, imm_s, imm_b, imm_u, imm_j, imm_z,
                  OP_LUI, OP_AUIPC, OP_JAL, OP_JALR, OP_BRANCH, OP_LOAD,
                  OP_STORE, OP_OPIMM, OP_OP)
F3_LB, F3_LH, F3_LW, F3_LD = 0, 1, 2, 3
F3_LBU, F3_LHU, F3_LWU = 4, 5, 6

AW_D = MEM_SIZE.bit_length() - 1
AW_I = IMEM_SIZE.bit_length() - 1


@function
def dyn_shl(m: Circuit, v: Wire, sh: Wire) -> Wire:
    r = v
    r = r << u(64, 1) if (sh[0:1] == u(1, 1)) else r
    r = r << u(64, 2) if (sh[1:2] == u(1, 1)) else r
    r = r << u(64, 4) if (sh[2:3] == u(1, 1)) else r
    r = r << u(64, 8) if (sh[3:4] == u(1, 1)) else r
    r = r << u(64, 16) if (sh[4:5] == u(1, 1)) else r
    r = r << u(64, 32) if (sh[5:6] == u(1, 1)) else r
    return r


@function
def dyn_shr(m: Circuit, v: Wire, sh: Wire) -> Wire:
    r = v
    r = r >> u(64, 1) if (sh[0:1] == u(1, 1)) else r
    r = r >> u(64, 2) if (sh[1:2] == u(1, 1)) else r
    r = r >> u(64, 4) if (sh[2:3] == u(1, 1)) else r
    r = r >> u(64, 8) if (sh[3:4] == u(1, 1)) else r
    r = r >> u(64, 16) if (sh[4:5] == u(1, 1)) else r
    r = r >> u(64, 32) if (sh[5:6] == u(1, 1)) else r
    return r


@function
def dyn_sra(m: Circuit, v: Wire, sh: Wire) -> Wire:
    sign = sext(v[63:64], width=64)
    r = v
    r = (r >> u(64, 1)) | (sign << u(64, 63)) if (sh[0:1] == u(1, 1)) else r
    r = (r >> u(64, 2)) | (sign << u(64, 62)) if (sh[1:2] == u(1, 1)) else r
    r = (r >> u(64, 4)) | (sign << u(64, 60)) if (sh[2:3] == u(1, 1)) else r
    r = (r >> u(64, 8)) | (sign << u(64, 56)) if (sh[3:4] == u(1, 1)) else r
    r = (r >> u(64, 16)) | (sign << u(64, 48)) if (sh[4:5] == u(1, 1)) else r
    r = (r >> u(64, 32)) | (sign << u(64, 32)) if (sh[5:6] == u(1, 1)) else r
    return r


@function
def lt_signed(m: Circuit, a: Wire, b: Wire) -> Wire:
    return (a - b)[63:64]


@module
def rocket_soc(m: Circuit, rst_dbg, dbg_mode,
               dbg_d_wvalid, dbg_d_waddr, dbg_d_wdata, dbg_d_wstrb, dbg_d_raddr,
               dbg_i_wvalid, dbg_i_waddr, dbg_i_wdata, dbg_i_wstrb, dbg_i_raddr,
               dbg_probe_addr):
    clk = m.clock("clk")
    rst = rst_dbg
    c = m.const
    ONE, ZERO = u(1, 1), u(1, 0)

    # ---------------- 寄存器堆 ----------------
    rf: list = []
    for i in range(32):
        rf.append(m.out(f"rf_x{i}", clk=clk, rst=rst, width=64, init=u(64, 0)))

    # ---------------- pc / EX 锁存 ----------------
    pc = m.out("pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    x_valid = m.out("x_valid", clk=clk, rst=rst, width=1, init=u(1, 0))
    x_pc = m.out("x_pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    x_insn = m.out("x_insn", clk=clk, rst=rst, width=32, init=u(32, 0))
    pc_d1 = m.out("pc_d1", clk=clk, rst=rst, width=40, init=u(40, 0))

    run = dbg_mode == ZERO
    # ---------------- imem 子实例（F 级取指）----------------
    # 2-cycle fetch: fetch_addr reg (stable during eval) feeds imem;
    # x_pc pairs with fetch_addr; redirect kills 2 latches
    fetch_addr = m.out("fetch_addr", clk=clk, rst=rst, width=40, init=u(40, 0))
    redirect_d1 = m.out("redirect_d1", clk=clk, rst=rst, width=1, init=u(1, 0))
    redirect_d2 = m.out("redirect_d2", clk=clk, rst=rst, width=1, init=u(1, 0))
    fetch_addr.set(pc, when=ONE)
    fetch_valid = (redirect_d1.out() | redirect_d2.out()) == ZERO
    # REAL imem: async_mem fetch (image loaded via dbg path)
    # REAL imem: dbg-muxed async_mem; fetch at pc (tap) every cycle
    is_dbg = dbg_mode == ONE
    dbg_ir = dbg_i_raddr[3:AW_I]
    dbg_iw = dbg_i_waddr[3:AW_I]
    iaddr_sel = dbg_ir if is_dbg else fetch_addr[3:AW_I]
    iren = dbg_mode | (dbg_mode == ZERO)  # always-true wire
    iwv = dbg_i_wvalid if is_dbg else ZERO
    imem = m.sync_mem(clk,
                      ren=iren,
                      raddr=iaddr_sel,
                      wvalid=iwv,
                      waddr=dbg_iw,
                      wdata=dbg_i_wdata,
                      wstrb=dbg_i_wstrb,
                      depth=IMEM_SIZE,
                      name="imem")
    imem_word = imem
    insn_lo = imem_word[0:32]
    insn_hi = imem_word[32:64]
    insn_word = insn_lo if (pc[2:3] == ZERO) else insn_hi


    # EX 锁存（每拍）
    pc_d1.set(pc, when=ONE)
    x_valid.set(fetch_valid, when=ONE)
    x_pc.set(fetch_addr, when=ONE)
    x_insn.set(insn_word, when=ONE)

    # ---------------- EX 级 ----------------
    x_opc = f_opcode(m, x_insn)
    x_f3 = f_funct3(m, x_insn)
    x_f7 = f_funct7(m, x_insn)
    x_rd = f_rd(m, x_insn)
    x_rs1 = f_rs1(m, x_insn)
    x_rs2 = f_rs2(m, x_insn)
    X_ZERO = u(64, 0)
    is_x_lui = x_opc == c(OP_LUI, width=7)
    is_x_auipc = x_opc == c(OP_AUIPC, width=7)
    is_x_jal = x_opc == c(OP_JAL, width=7)
    is_x_jalr = x_opc == c(OP_JALR, width=7)
    is_x_branch = x_opc == c(OP_BRANCH, width=7)
    is_x_load = x_opc == c(OP_LOAD, width=7)
    is_x_store = x_opc == c(OP_STORE, width=7)
    is_x_opimm = x_opc == c(OP_OPIMM, width=7)
    is_x_op = x_opc == c(OP_OP, width=7)

    # statement-level select wires (scheduler-fusion friendly — the same
    # trick that fixed the store imm comparison)
    sel1 = x_rs1
    sel2 = x_rs2
    v1 = X_ZERO
    v2 = X_ZERO
    for i in range(1, 32):
        s1i = sel1 == c(i, width=5)
        s2i = sel2 == c(i, width=5)
        v1 = rf[i].out() if s1i else v1
        v2 = rf[i].out() if s2i else v2

    x_imm_i = imm_i(m, x_insn)
    x_imm_s = imm_s(m, x_insn)
    x_imm_b = imm_b(m, x_insn)
    x_imm_u = imm_u(m, x_insn)
    x_imm_j = imm_j(m, x_insn)
    x_imm_z = imm_z(m, x_insn)
    x_imm = x_imm_i
    x_imm = x_imm_s if is_x_store else x_imm
    x_imm = x_imm_b if is_x_branch else x_imm
    x_imm = x_imm_u if (is_x_lui | is_x_auipc) else x_imm
    x_imm = x_imm_j if is_x_jal else x_imm
    x_imm = x_imm_z if (is_x_opimm & (x_f3[2:3] == ONE)) else x_imm

    in1 = v1
    in1 = x_pc if (is_x_auipc | is_x_branch | is_x_jal) else in1
    in1 = X_ZERO if is_x_lui else in1
    in2 = v2
    in2 = x_imm if (is_x_opimm | is_x_load | is_x_store | is_x_jalr | is_x_lui) else in2

    fn = u(4, 0)
    fn = u(4, 2) if ((is_x_opimm | is_x_op) & (x_f3 == c(2, width=5))) else fn
    fn = u(4, 3) if ((is_x_opimm | is_x_op) & (x_f3 == c(3, width=5))) else fn
    fn = u(4, 4) if ((is_x_opimm | is_x_op) & (x_f3 == c(4, width=5))) else fn
    fn = u(4, 6) if ((is_x_opimm | is_x_op) & (x_f3 == c(6, width=5))) else fn
    fn = u(4, 7) if ((is_x_opimm | is_x_op) & (x_f3 == c(7, width=5))) else fn
    fn = u(4, 1) if ((is_x_opimm | is_x_op) & (x_f3 == c(1, width=5))) else fn
    is_sr = (is_x_opimm | is_x_op) & (x_f3 == c(5, width=5))
    is_sra = is_sr & (x_insn[25:26] == ONE)
    fn = u(4, 11) if is_sra else fn
    fn = u(4, 5) if (is_sr & (x_insn[25:26] == ZERO)) else fn
    fn = u(4, 10) if (is_x_op & (x_f3 == c(0, width=3)) & (x_f7 == c(0b0100000, width=7))) else fn
    sh = v2[0:6] if is_x_op else x_insn[20:26]

    alu = dyn_shl(m, in1, zext(sh, width=6)) if (fn == u(4, 1)) else (in1 + in2)
    alu = alu | in2 if (fn == u(4, 6)) else alu
    alu = in1 & in2 if (fn == u(4, 7)) else alu
    alu = in1 ^ in2 if (fn == u(4, 4)) else alu
    alu = dyn_shr(m, in1, zext(sh, width=6)) if (fn == u(4, 5)) else alu
    alu = dyn_sra(m, in1, sh) if (fn == u(4, 11)) else alu
    alu = in1 - in2 if (fn == u(4, 10)) else alu
    sl = lt_signed(m, in1, in2)
    alu = sext(sl, width=64) if (fn == u(4, 2)) else alu
    alu = zext(sl == ZERO, width=64) if (fn == u(4, 3)) else alu
    alu = zext(in1.ult(in2), width=64) if (fn == u(4, 14)) else alu
    alu = zext(in1.ult(in2) == ZERO, width=64) if (fn == u(4, 15)) else alu
    alu = x_imm if is_x_lui else alu
    alu = x_pc + x_imm_u if is_x_auipc else alu

    taken_b = ZERO
    taken_b = ONE if ((x_f3 == c(0, width=3)) & (in1 == in2)) else taken_b
    taken_b = ONE if ((x_f3 == c(1, width=5)) & (in1 != in2)) else taken_b
    blt = lt_signed(m, in1, in2)
    bltu = zext(in1.ult(in2), width=1)
    taken_b = ONE if ((x_f3 == c(4, width=5)) & (blt == ONE)) else taken_b
    taken_b = ONE if ((x_f3 == c(5, width=5)) & (blt == ZERO)) else taken_b
    taken_b = ONE if ((x_f3 == c(6, width=5)) & (bltu == ONE)) else taken_b
    taken_b = ONE if ((x_f3 == c(7, width=5)) & (bltu == ZERO)) else taken_b
    taken = (is_x_branch & taken_b) | is_x_jal | is_x_jalr

    tgt_branch = x_pc + x_imm_b
    tgt_jal = x_pc + x_imm_j
    tgt_jalr = (v1 + x_imm_i) & u(64, 0xFFFFFFFFFFFFFFFE)
    tgt = tgt_branch
    tgt = tgt_jal if is_x_jal else tgt
    tgt = tgt_jalr if is_x_jalr else tgt

    nxt = pc + u(40, 4)
    redirect_d1.set(taken, when=ONE)
    redirect_d2.set(redirect_d1.out(), when=ONE)
    pc.set(tgt[0:40], when=(taken == ONE))
    pc.set(nxt, when=(taken == ZERO))

    # ---------------- dmem 子实例（EX 访存）----------------
    x_addr = alu + u(64, 0)
    x_off = (x_addr - u(64, MEM_BASE)) & u(64, (1 << AW_D) - 1)
    x_addr_lo = x_off[0:3]
    st_wdata = v2
    st_wdata = (v2 << u(64, 8)) if (x_addr_lo == c(1, width=5)) else st_wdata
    st_wdata = (v2 << u(64, 16)) if (x_addr_lo == c(2, width=5)) else st_wdata
    st_wdata = (v2 << u(64, 24)) if (x_addr_lo == c(3, width=5)) else st_wdata
    st_wdata = (v2 << u(64, 32)) if (x_addr_lo == c(4, width=5)) else st_wdata
    st_wdata = (v2 << u(64, 40)) if (x_addr_lo == c(5, width=5)) else st_wdata
    st_wdata = (v2 << u(64, 48)) if (x_addr_lo == c(6, width=5)) else st_wdata
    st_wdata = (v2 << u(64, 56)) if (x_addr_lo == c(7, width=5)) else st_wdata
    st_base = u(8, 0x01)
    st_base = u(8, 0x03) if (x_f3 == c(1, width=5)) else st_base
    st_base = u(8, 0x0F) if (x_f3 == c(2, width=5)) else st_base
    st_base = u(8, 0xFF) if (x_f3 == c(3, width=5)) else st_base
    st_mask_w = zext(st_base, width=8)
    st_mask = st_mask_w
    st_mask = (st_mask_w << u(8, 8)) if (x_addr_lo == c(1, width=5)) else st_mask
    st_mask = (st_mask_w << u(8, 16)) if (x_addr_lo == c(2, width=5)) else st_mask
    st_mask = (st_mask_w << u(8, 24)) if (x_addr_lo == c(3, width=5)) else st_mask
    st_mask = (st_mask_w << u(8, 32)) if (x_addr_lo == c(4, width=5)) else st_mask
    st_mask = (st_mask_w << u(8, 40)) if (x_addr_lo == c(5, width=5)) else st_mask
    st_mask = (st_mask_w << u(8, 48)) if (x_addr_lo == c(6, width=5)) else st_mask
    st_mask = (st_mask_w << u(8, 56)) if (x_addr_lo == c(7, width=5)) else st_mask
    x_ld_fire = x_valid & (is_x_load | is_x_store)

    fire_st = x_valid & is_x_store & (dbg_mode == ZERO)
    # REAL async_mem: single instance, dbg-mode port mux (statement-level wires for scheduling)
    is_dbg = dbg_mode == ONE
    st_addr24 = (x_addr - u(64, MEM_BASE))[3:AW_D]
    dbg_r = dbg_d_raddr[3:24]
    dbg_w = dbg_d_waddr[3:24]
    daddr_sel = dbg_r if is_dbg else st_addr24
    waddr_sel = dbg_w if is_dbg else st_addr24
    wv = dbg_d_wvalid if is_dbg else fire_st
    wdata_sel = dbg_d_wdata if is_dbg else st_wdata
    wstrb_sel = dbg_d_wstrb if is_dbg else st_mask
    dmem = m.async_mem(clk,
                      raddr=daddr_sel,
                      wvalid=wv,
                      waddr=waddr_sel,
                      wdata=wdata_sel,
                      wstrb=wstrb_sel,
                      depth=MEM_SIZE,
                      name="dmem")
    ld_word_raw = dmem
    m.output("dbg_d_rdata", dmem)

    ld_word = ld_word_raw
    ld_word = (ld_word_raw >> u(64, 8)) if (x_addr_lo == c(1, width=5)) else ld_word
    ld_word = (ld_word_raw >> u(64, 16)) if (x_addr_lo == c(2, width=5)) else ld_word
    ld_word = (ld_word_raw >> u(64, 24)) if (x_addr_lo == c(3, width=5)) else ld_word
    ld_word = (ld_word_raw >> u(64, 32)) if (x_addr_lo == c(4, width=5)) else ld_word
    ld_word = (ld_word_raw >> u(64, 40)) if (x_addr_lo == c(5, width=5)) else ld_word
    ld_word = (ld_word_raw >> u(64, 48)) if (x_addr_lo == c(6, width=5)) else ld_word
    ld_word = (ld_word_raw >> u(64, 56)) if (x_addr_lo == c(7, width=5)) else ld_word
    ld_f3 = x_f3
    ld_b = ld_word[0:8]
    ld_h = ld_word[0:16]
    ld_w = ld_word[0:32]
    ld_val = sext(ld_b, width=64) if (ld_f3 == c(F3_LB, width=3)) else X_ZERO
    ld_val = zext(ld_b, width=64) if (ld_f3 == c(F3_LBU, width=3)) else ld_val
    ld_val = sext(ld_h, width=64) if (ld_f3 == c(F3_LH, width=3)) else ld_val
    ld_val = zext(ld_h, width=64) if (ld_f3 == c(F3_LHU, width=3)) else ld_val
    ld_val = sext(ld_w, width=64) if (ld_f3 == c(F3_LW, width=3)) else ld_val
    ld_val = zext(ld_w, width=64) if (ld_f3 == c(F3_LWU, width=3)) else ld_val
    ld_val = ld_word if (ld_f3 == c(F3_LD, width=3)) else ld_val

    # ---------------- 写回（EX 当拍直写 rf；x0 恒 0）----------------
    we = x_valid & (is_x_opimm | is_x_op | is_x_load | is_x_jal | is_x_jalr | is_x_lui | is_x_auipc)
    wdata = alu
    wdata = ld_val if is_x_load else wdata
    wdata = (x_pc + u(40, 4)) if (is_x_jal | is_x_jalr) else wdata
    for i in range(1, 32):
        hit = we & (x_rd == c(i, width=5))
        rf[i].set(wdata, when=hit)

    # ---------------- 观测口 ----------------
    m.output("dbg_commit_valid", x_valid)
    m.output("dbg_commit_insn", x_insn)
    m.output("dbg_x_pc", x_pc)
    m.output("dbg_commit_pc", x_pc)
    pv = X_ZERO
    for i in range(1, 32):
        pv = rf[i].out() if (dbg_probe_addr == c(i, width=5)) else pv
    m.output("dbg_probe_val", pv)
    m.output("dbg_i_rdata", insn_word)


F3_LB, F3_LH, F3_LW, F3_LD = 0, 1, 2, 3
F3_LBU, F3_LHU, F3_LWU = 4, 5, 6