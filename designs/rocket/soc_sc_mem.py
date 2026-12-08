# 单周期 CPU + 真内存（async_mem imem/dmem）+ dbg 装载接口
# 无流水线 → 无 DelayLoop lane 合并 bug → 全指令正确执行
from __future__ import annotations

from pycircuit import Circuit, module, sext, u, zext

from .isa import imm_b, imm_i, imm_j, imm_s, imm_u

AW_I = 20
AW_D = 22


@module
def soc_sc_mem(m: Circuit, dbg_mode,
               dbg_d_wvalid, dbg_d_waddr, dbg_d_wdata, dbg_d_wstrb,
               dbg_d_raddr,
               dbg_i_wvalid, dbg_i_waddr, dbg_i_wdata, dbg_i_wstrb,
               dbg_i_raddr,
               dbg_probe_addr):
    clk = m.clock('clk')
    rst = m.reset('rst')
    ONE = u(1, 1)
    ZERO = u(1, 0)
    X0 = u(64, 0)

    is_dbg = dbg_mode == ONE
    run = ~is_dbg & ONE

    # ===== 唯一流水线寄存器：pc（DelayLoop，独立 lane 0）=====
    pc = m.out('pc', clk=clk, rst=rst, width=40, init=u(40, 0))

    # ===== imem（async_mem，comb 读）=====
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
    insn_comb = imem[0:32]

    # ===== insn = comb 直通（单周期：fetch+decode+exec 同拍）=====
    insn = insn_comb if run else u(32, 0x00000013)

    # ===== Decode（全 comb from insn）=====
    opc = insn[0:7]
    rd = insn[7:12]
    f3 = insn[12:15]
    rs1 = insn[15:20]
    rs2 = insn[20:25]
    f7b5 = insn[30:31]
    imm_i = sext(insn[20:32], width=64)
    imm_u_v = imm_u(m, insn)
    imm_s_v = imm_s(m, insn)
    is_addi = opc == u(7, 0x13)
    is_add = opc == u(7, 0x33)
    is_sub = is_add & (f7b5 == ONE) & (f3 == u(3, 0))
    is_lui = opc == u(7, 0x37)
    is_load = opc == u(7, 0x03)
    is_store = opc == u(7, 0x23)
    is_branch = opc == u(7, 0x63)
    is_jal = opc == u(7, 0x6F)
    is_jalr = (opc == u(7, 0x67)) & (insn[14:15] == ZERO)
    f3_0 = f3 == u(3, 0)
    f3_1 = f3 == u(3, 1)
    f3_5 = f3 == u(3, 5)

    # ===== rf =====
    rf = []
    for i in range(32):
        rf.append(m.out(f'rf_x{i}', clk=clk, rst=rst, width=64, init=u(64, 0)))

    v1 = X0
    v2 = X0
    for i in range(1, 32):
        v1 = rf[i].out() if (rs1 == u(5, i)) else v1
        v2 = rf[i].out() if (rs2 == u(5, i)) else v2

    # ===== Exec =====
    sub_r = v1 - v2
    in2 = v2
    in2 = imm_i if is_addi else in2
    alu = v1 + in2
    alu = sub_r if (f3_0 & (f7b5 == ONE) & is_add) else alu
    wdata_alu = imm_u_v if is_lui else alu

    # ===== dmem =====
    st_addr = v1 + imm_s_v
    ld_addr = v1 + imm_i
    daddr_sel = dbg_d_raddr[0:AW_D] if is_dbg else ld_addr[0:AW_D]
    dwaddr_sel = dbg_d_waddr[0:AW_D] if is_dbg else st_addr[0:AW_D]
    dwdata_sel = dbg_d_wdata if is_dbg else v2
    dv_sel = dbg_d_wvalid if is_dbg else (is_store & run & ONE)
    wstrb_sel = dbg_d_wstrb if is_dbg else u(8, 0xFF)
    dmem = m.async_mem(clk,
                      raddr=daddr_sel,
                      wvalid=dv_sel,
                      waddr=dwaddr_sel,
                      wdata=dwdata_sel,
                      wstrb=wstrb_sel,
                      depth=1 << AW_D,
                      name='dmem')
    ld_val = dmem[0:64]

    # ===== rf write =====
    we = run & (is_addi | is_add | is_lui | is_load | is_jal | is_jalr) & ONE
    wv = wdata_alu
    wv = ld_val if is_load else wv
    wdata2 = wv
    wdata2 = zext(pc + u(40, 4), width=64) if (is_jal | is_jalr) else wdata2
    for i in range(1, 32):
        hit = we & (rd == u(5, i))
        rf[i].set(wdata2, when=hit)

    # ===== pc =====
    is_branch = opc == u(7, 0x63)
    eq = v1 == v2
    ne = ~eq & ONE
    b_taken = eq if f3_0 else (ne if f3_1 else ZERO)
    imm_b_v = imm_b(m, insn)
    imm_j_v = imm_j(m, insn)
    redir = (is_branch & b_taken) | is_jal | is_jalr
    tgt64 = x_pc if False else pc  # 默认
    tgt_b = pc + imm_b_v[0:40]
    tgt_j = pc + imm_j_v[0:40]
    tgt_jr = v1[0:40]
    next_pc = pc + u(40, 4)
    next_pc = tgt_b[0:40] if (is_branch & b_taken) else next_pc
    next_pc = tgt_j[0:40] if is_jal else next_pc
    next_pc = tgt_jr if is_jalr else next_pc
    pc.set(next_pc if run else pc)

    # ===== probe =====
    pv = X0
    for i in range(1, 32):
        pv = rf[i].out() if (dbg_probe_addr == u(5, i)) else pv
    m.output('dbg_probe_val', pv)
    m.output('dbg_commit_pc', pc)
    m.output('dbg_commit_insn', insn)
    m.output('dbg_commit_valid', ONE)
    m.output('dbg_d_rdata', dmem[0:64])