"""Two-stage pipelined variant of soc_vn (RV64IMA+Zicsr, von Neumann).

Stage split: S1 = IF + RF read + branch resolve (+ EX->IF forwarding),
S2 = EX + MEM + WB.
Pipeline registers (s2_*) load only when issue_en holds, so bubble/stall
cycles leave the S2 cone unchanged (change-driven scheduling sparsity).
Hazards:
  - RAW/WAW: full forwarding of S2 write-back into S1 RF read (no stall);
    WAW of rd=x0 needs no forwarding (write port skips x0).
  - Control: branches/jals/jalrs resolve in S1 on RF/forwarded operands
    and redirect pc combinationally (zero bubble); traps/mret resolve in
    S2 and squash one fetch slot; the S1 redirect is suppressed on the
    AMO first pass so the held successor refetches on the drain pass.
  - AMO keeps the baseline two-pass micro-op: the first pass holds the
    instruction in S2 for the drain pass, so amo_pend toggling and the
    write-port drain match the single-cycle core (two cycles, no bubble).
  - dmem read timing: loads present the read address from S2 and take the
    data from a registered read output one cycle later (sync-read memory
    semantics); each load stalls one cycle (pc and S2 payload hold, the
    S1 redirect is suppressed) and writes back on the second pass. AMO
    keeps the async read data path, so the two-pass micro-op is unchanged.
Unsupported (by construction, same limits as the drivers): mid-run imem
rewrite while an instruction is in flight would commit the stale s2_insn.
"""
from __future__ import annotations

from pycircuit import Circuit, module, sext, u, zext
from pycircuit.hw import cat

from designs.rocket_hand.isa import imm_b, imm_j, imm_s, imm_u


@module(name="SocVnPipe")
def soc_vn_pipe(m: Circuit, clk, rst, dbg_mode, dbg_ld_valid, dbg_ld_addr, dbg_ld_data,
                dbg_ld_strb, dbg_probe_addr, dbg_dmem_sel) -> None:
    ONE = u(1, 1)
    ZERO = u(1, 0)
    X0 = u(64, 0)
    run = dbg_mode == ZERO

    # ---- arch state (same set as soc_vn) ----
    boot = m.out("boot", clk=clk, rst=rst, width=4, init=u(4, 0))
    res = m.out("res", clk=clk, rst=rst, width=1, init=u(1, 0))
    amo_pend = m.out("amo_pend", clk=clk, rst=rst, width=1, init=u(1, 0))
    amo_addr_r = m.out("amo_addr", clk=clk, rst=rst, width=16, init=u(16, 0))
    amo_data_r = m.out("amo_data", clk=clk, rst=rst, width=64, init=u(64, 0))
    amo_strb_r = m.out("amo_strb", clk=clk, rst=rst, width=8, init=u(8, 0))
    mtvec_r = m.out("mtvec", clk=clk, rst=rst, width=64, init=u(64, 0))
    mepc_r = m.out("mepc", clk=clk, rst=rst, width=64, init=u(64, 0))
    mcause_r = m.out("mcause", clk=clk, rst=rst, width=64, init=u(64, 0))
    mstatus_r = m.out("mstatus", clk=clk, rst=rst, width=64, init=u(64, 0))

    # ---- program counter (S1) ----
    pc = m.out("pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    pc_off = pc[0:15]

    # ---- S2 pipeline registers ----
    s2_valid = m.out("s2_valid", clk=clk, rst=rst, width=1, init=u(1, 0))
    s2_pc = m.out("s2_pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    s2_v1 = m.out("s2_v1", clk=clk, rst=rst, width=64, init=u(64, 0))
    s2_v2 = m.out("s2_v2", clk=clk, rst=rst, width=64, init=u(64, 0))
    s2_insn = m.out("s2_insn", clk=clk, rst=rst, width=32, init=u(32, 0))
    ld_data_r = m.out("ld_data", clk=clk, rst=rst, width=64, init=u(64, 0))
    ld_pend = m.out("ld_pend", clk=clk, rst=rst, width=1, init=u(1, 0))

    # ---- imem: async_mem instance 1 (async fetch at pc) ----
    imem_wsel = dbg_ld_valid & (dbg_ld_addr[15:16] == ZERO)
    imem = m.async_mem(clk, raddr=pc_off, wvalid=imem_wsel,
                      waddr=dbg_ld_addr[0:15], wdata=dbg_ld_data,
                      wstrb=dbg_ld_strb, depth=32768, name="soc_imem")
    insn1 = imem[0:32]
    rs1_1 = insn1[15:20]
    rs2_1 = insn1[20:25]

    # ---- register file ----
    rf = []
    for i in range(32):
        rf.append(m.out(f"rf_x{i}", clk=clk, rst=rst, width=64, init=u(64, 0)))
    v1_raw = X0
    v2_raw = X0
    for i in range(1, 32):
        v1_raw = rf[i].out() if (rs1_1 == u(5, i)) else v1_raw
        v2_raw = rf[i].out() if (rs2_1 == u(5, i)) else v2_raw

    # ---- S2 decode ----
    insn = s2_insn
    opc = insn[0:7]
    rd = insn[7:12]
    f3 = insn[12:15]
    f7b5 = insn[30:31]
    rs1 = insn[15:20]
    rs2 = insn[20:25]
    f3_0 = f3 == u(3, 0)
    f3_1 = f3 == u(3, 1)
    f3_2 = f3 == u(3, 2)
    f3_3 = f3 == u(3, 3)
    f3_4 = f3 == u(3, 4)
    f3_5 = f3 == u(3, 5)
    f3_6 = f3 == u(3, 6)
    f3_7 = f3 == u(3, 7)
    imm_i = sext(insn[20:32], width=64)
    imm_u_v = imm_u(m, insn)
    imm_s_v = imm_s(m, insn)
    is_load = opc == u(7, 0x03)
    is_store = opc == u(7, 0x23)
    is_branch = opc == u(7, 0x63)
    is_jal = opc == u(7, 0x6F)
    is_jalr = (opc == u(7, 0x67)) & (insn[14:15] == ZERO)
    is_addi = opc == u(7, 0x13)
    is_addiw = opc == u(7, 0x1B)
    is_add = opc == u(7, 0x33)
    is_op32 = opc == u(7, 0x3B)
    is_lui = opc == u(7, 0x37)
    is_auipc = opc == u(7, 0x17)
    is_amo = opc == u(7, 0x2F)
    is_system = opc == u(7, 0x73)
    is_ecall = is_system & (f3 == u(3, 0)) & (insn[20:32] == u(12, 0))
    is_ebreak = is_system & (f3 == u(3, 0)) & (insn[20:32] == u(12, 1))
    is_mret = is_system & (f3 == u(3, 0)) & (insn[20:32] == u(12, 0x302))
    is_csr_op = is_system & (f3_1 | f3_2 | f3_3 | f3_5 | f3_6 | f3_7)
    is_csrrw = f3_1 | f3_5
    is_csrrs = f3_2 | f3_6
    is_csrrc = f3_3 | f3_7
    csr_addr = insn[20:32]
    f5 = insn[27:32]
    is_lr = (f5 == u(5, 0x02)) & (rs2 == u(5, 0))
    is_sc = f5 == u(5, 0x03)
    is_amoswap = f5 == u(5, 0x01)
    is_amoadd = f5 == u(5, 0x00)
    is_amoxor = f5 == u(5, 0x04)
    is_amoand = f5 == u(5, 0x0C)
    is_amoor = f5 == u(5, 0x08)
    is_amomin = f5 == u(5, 0x10)
    is_amomax = f5 == u(5, 0x14)
    is_amominu = f5 == u(5, 0x18)
    is_amomaxu = f5 == u(5, 0x1C)
    v1 = s2_v1
    v2 = s2_v2

    # ---- S2 commit gate ----
    s2_live = run & s2_valid
    is_st = is_store & s2_live
    amo_first = is_amo & s2_live & (amo_pend == ZERO)
    ld_stall = s2_live & is_load & (ld_pend == ZERO)

    # ---- load/store addresses ----
    ld_addr = v1 + imm_i
    st_addr = (v1 + imm_s_v) if is_store else v1

    # ---- store strobe ----
    strb_b = u(8, 0x01)
    strb_b = u(8, 0x03) if f3_1 else strb_b
    strb_b = u(8, 0x0F) if f3_2 else strb_b
    strb_b = u(8, 0xFF) if f3_3 else strb_b
    st_strb = strb_b

    st_off = st_addr[0:15]
    st_waddr = st_off + u(16, 8)
    # ---- dmem: async_mem instance 2 (data+stack; base +8 skips broken word 0) ----
    dbg_w0 = (cat(u(4, 0), dbg_dmem_sel) << u(16, 3)) + u(16, 8)
    dbg_dload = dbg_ld_valid & (dbg_ld_addr[15:16] == ONE)
    dmem_wvalid = is_st | (amo_pend & run) | dbg_dload
    dmem_waddr = st_waddr if is_st else (amo_addr_r if (amo_pend & run) else (dbg_ld_addr[0:15] + u(16, 8)))
    dmem_wstrb = st_strb if is_st else (amo_strb_r if (amo_pend & run) else dbg_ld_strb)
    dmem_raddr = dbg_w0 if (run == ZERO) else ((st_waddr) if (is_amo & s2_live) else (ld_addr[0:15] + u(16, 8)))
    dmem_wdata = dbg_ld_data
    dmem_wdata = v2 if is_st else dmem_wdata
    dmem_wdata = amo_data_r if (amo_pend & run) else dmem_wdata
    dmem = m.async_mem(clk, raddr=dmem_raddr, wvalid=dmem_wvalid,
                      waddr=dmem_waddr, wdata=dmem_wdata,
                      wstrb=dmem_wstrb, depth=33000, name="soc_dmem")
    dmem_rdata = dmem

    # ---- A extension: AMO/LR/SC, two-pass micro-op in S2 ----
    old = dmem_rdata
    old_w = sext(old[0:32], width=64) if (is_amo & f3_2) else old
    v2_w = sext(v2[0:32], width=64) if (is_amo & f3_2) else v2
    old_u = zext(old[0:32], width=64) if (is_amo & f3_2) else old
    v2_u = zext(v2[0:32], width=64) if (is_amo & f3_2) else v2
    t_ov = old_w - v2_w
    o_msb = old_w[63:64]
    v_msb = v2_w[63:64]
    amo_lt_s = t_ov[63:64] if (o_msb == v_msb) else o_msb
    x63c = u(64, 0x8000000000000000)
    au_f = old_u ^ x63c
    av_f = v2_u ^ x63c
    sub_uf = au_f - av_f
    amo_lt_u = sub_uf[63:64] if (au_f[63:64] == av_f[63:64]) else au_f[63:64]
    amo_add = old_w + v2_w
    amo_xor = old_w ^ v2_w
    amo_and = old_w & v2_w
    amo_or = old_w | v2_w
    amo_min = old_w if (amo_lt_s == ONE) else v2_w
    amo_max = v2_w if (amo_lt_s == ONE) else old_w
    amo_minu = old_u if (amo_lt_u == ONE) else v2_u
    amo_maxu = v2_u if (amo_lt_u == ONE) else old_u
    amo_res = v2_w if (is_amoswap | is_sc) else (amo_add if is_amoadd else (amo_xor if is_amoxor else (amo_and if is_amoand else (amo_or if is_amoor else (amo_min if is_amomin else (amo_max if is_amomax else (amo_minu if is_amominu else amo_maxu)))))))
    amo_stb = u(8, 0) if (is_sc & (res == ZERO)) else st_strb

    # ---- Zicsr + machine trap ----
    csr_wval = zext(insn[15:20], width=64) if (f3_5 | f3_6 | f3_7) else v1
    hit_mtvec = csr_addr == u(12, 0x305)
    hit_mepc = csr_addr == u(12, 0x341)
    hit_mcause = csr_addr == u(12, 0x342)
    hit_mstatus = csr_addr == u(12, 0x300)
    csr_old = u(64, 0)
    csr_old = mtvec_r if hit_mtvec else csr_old
    csr_old = mepc_r if hit_mepc else csr_old
    csr_old = mcause_r if hit_mcause else csr_old
    csr_old = mstatus_r if hit_mstatus else csr_old
    csr_new = csr_wval if is_csrrw else csr_old
    csr_new = (csr_old | csr_wval) if is_csrrs else csr_new
    csr_new = (csr_old & ~csr_wval) if is_csrrc else csr_new
    csr_write_en = is_csr_op & s2_live & (~((is_csrrs | is_csrrc) & (insn[15:20] == u(5, 0))) & ONE)
    is_trap = (is_ecall | is_ebreak) & s2_live
    trap_cause = u(64, 11) if is_ecall else u(64, 3)

    # ---- loads (sync-read: data registered on the stall pass) ----
    ld_val = ld_data_r
    ld_val = sext(ld_val[0:8], width=64) if (is_load & f3_0) else ld_val
    ld_val = sext(ld_val[0:16], width=64) if (is_load & f3_1) else ld_val
    ld_val = sext(ld_val[0:32], width=64) if (is_load & f3_2) else ld_val
    ld_val = zext(ld_val[0:8], width=64) if (is_load & f3_4) else ld_val
    ld_val = zext(ld_val[0:16], width=64) if (is_load & f3_5) else ld_val
    ld_val = zext(ld_val[0:32], width=64) if (is_load & f3_6) else ld_val

    # ---- full integer ALU ----
    in2 = imm_i if (is_addi | is_addiw) else v2
    sub_r = v1 - v2
    sub_i = v1 - in2
    v1_msb = v1[63:64]
    opb_msb = in2[63:64]
    slt_s = sub_i[63:64] if (v1_msb == opb_msb) else v1_msb
    x63 = u(64, 0x8000000000000000)
    sltu_a = v1 ^ x63
    sltu_b = in2 ^ x63
    sub_u = sltu_a - sltu_b
    sltu_s = sub_u[63:64] if (sltu_a[63:64] == sltu_b[63:64]) else sltu_a[63:64]
    shamt = in2[0:6] if (is_addi | is_addiw) else (zext(v2[0:5], width=6) if is_op32 else v2[0:6])
    ones64 = u(64, 0xFFFFFFFFFFFFFFFF) + (v1 - v1)
    srl_r = v1
    sra_r = v1
    sll_r = v1
    for bi in range(6):
        sh_amt = u(64, 1 << bi)
        sh_bit = shamt[bi:bi+1]
        srl_r = srl_r.lshr(amount=sh_amt) if (sh_bit == ONE) else srl_r
        sra_r = sra_r.ashr(amount=sh_amt) if (sh_bit == ONE) else sra_r
        sll_r = sll_r.shl(amount=sh_amt) if (sh_bit == ONE) else sll_r
    v1_lo = v1[0:32]
    sll_w = v1_lo
    for bi in range(5):
        sll_w = sll_w.shl(amount=u(32, 1 << bi)) if (shamt[bi:bi+1] == ONE) else sll_w
    srl_w = v1_lo.lshr(amount=shamt[0:5])
    sra_w = v1_lo.ashr(amount=shamt[0:5])
    alu = v1 + in2
    alu = sub_r if ((is_add | is_op32) & f3_0 & (f7b5 == ONE)) else alu
    alu = sll_r if (f3_1 == ONE) else alu
    alu = (u(64, 1) if (slt_s == ONE) else u(64, 0)) if ((is_addi | is_add | is_op32) & (f3_2 == ONE)) else alu
    alu = (u(64, 1) if (sltu_s == ONE) else u(64, 0)) if ((is_addi | is_add | is_op32) & (f3_3 == ONE)) else alu
    alu = (v1 ^ in2) if (f3_4 == ONE) else alu
    alu = (sra_r if (f7b5 == ONE) else srl_r) if (f3_5 == ONE) else alu
    alu = (v1 | in2) if (f3_6 == ONE) else alu
    alu = (v1 & in2) if (f3_7 == ONE) else alu

    # ---- M extension ----
    is_m = ((is_add | is_op32) & (insn[25:26] == ONE)) & ONE
    a_msb = v1[63:64]
    b_msb = v2[63:64]
    ua_mag = (u(64, 0) - v1) if (a_msb == ONE) else v1
    ub_mag = (u(64, 0) - v2) if (b_msb == ONE) else v2
    m_zero_b = v2 == u(64, 0)
    m_ovf = (v1 == u(64, 0x8000000000000000)) & (v2 == u(64, 0xFFFFFFFFFFFFFFFF))
    m_b64 = u(64, 1) if (m_zero_b | m_ovf) else ub_mag
    m_a64 = u(64, 1) if m_ovf else ua_mag
    m_q = m_a64 // m_b64
    m_r = m_a64 % m_b64
    m_qflip = (u(64, 0) - m_q) if (a_msb != b_msb) else m_q
    m_rflip = (u(64, 0) - m_r) if (a_msb == ONE) else m_r
    mul64 = v1 * v2
    mulh_ss = (sext(v1, width=128) * sext(v2, width=128))[64:128]
    mulh_su = (sext(v1, width=128) * zext(v2, width=128))[64:128]
    mulh_uu = (zext(v1, width=128) * zext(v2, width=128))[64:128]
    div64 = u(64, 0xFFFFFFFFFFFFFFFF) if m_zero_b else (u(64, 0x8000000000000000) if m_ovf else m_qflip)
    rem64 = v1 if m_zero_b else (u(64, 0) if m_ovf else m_rflip)
    m_bu64 = u(64, 1) if m_zero_b else v2
    divu64 = u(64, 0xFFFFFFFFFFFFFFFF) if m_zero_b else (v1 // m_bu64)
    remu64 = v1 if m_zero_b else (v1 % m_bu64)
    v2_lo = v2[0:32]
    a32m = (u(32, 0) - v1_lo) if (v1[31:32] == ONE) else v1_lo
    b32m = (u(32, 0) - v2_lo) if (v2[31:32] == ONE) else v2_lo
    w_zero_b = v2_lo == u(32, 0)
    w_ovf = (v1_lo == u(32, 0x80000000)) & (v2_lo == u(32, 0xFFFFFFFF))
    w_b = u(32, 1) if (w_zero_b | w_ovf) else b32m
    w_a = u(32, 1) if w_ovf else a32m
    w_q = w_a // w_b
    w_r = w_a % w_b
    w_qflip = (u(32, 0) - w_q) if (v1[31:32] != v2[31:32]) else w_q
    w_rflip = (u(32, 0) - w_r) if (v1[31:32] == ONE) else w_r
    w_bu = u(32, 1) if w_zero_b else v2_lo
    mulw_r = sext(v1_lo * v2_lo, width=64)
    divw_r = sext((u(32, 0xFFFFFFFF) if w_zero_b else (u(32, 0x80000000) if w_ovf else w_qflip)), width=64)
    remw_r = sext((v1_lo if w_zero_b else (u(32, 0) if w_ovf else w_rflip)), width=64)
    divuw_r = sext((u(32, 0xFFFFFFFF) if w_zero_b else (v1_lo // w_bu)), width=64)
    remuw_r = sext((v1_lo if w_zero_b else (v1_lo % w_bu)), width=64)

    # ---- write-back ----
    wdata = sext(imm_u_v[0:32], width=64) if is_lui else alu
    wdata = (s2_pc + sext(imm_u_v[0:32], width=64)) if is_auipc else wdata
    wdata = ld_val if is_load else wdata
    sll_w_sext = sext(sll_w, width=64)
    srl_w_sext = sext(srl_w, width=64)
    sra_w_sext = sext(sra_w, width=64)
    wdata = sll_w_sext if ((is_addiw | is_op32) & (f3_1 == ONE)) else wdata
    wdata = (sra_w_sext if (f7b5 == ONE) else srl_w_sext) if ((is_addiw | is_op32) & (f3_5 == ONE)) else wdata
    wdata = sext(alu[0:32], width=64) if ((is_addiw | is_op32) & (f3_0 == ONE)) else wdata
    wdata = mul64 if (is_add & is_m & f3_0) else wdata
    wdata = mulh_ss if (is_add & is_m & f3_1) else wdata
    wdata = mulh_su if (is_add & is_m & f3_2) else wdata
    wdata = mulh_uu if (is_add & is_m & f3_3) else wdata
    wdata = div64 if (is_add & is_m & f3_4) else wdata
    wdata = divu64 if (is_add & is_m & f3_5) else wdata
    wdata = rem64 if (is_add & is_m & f3_6) else wdata
    wdata = remu64 if (is_add & is_m & f3_7) else wdata
    wdata = mulw_r if (is_op32 & is_m & f3_0) else wdata
    wdata = divw_r if (is_op32 & is_m & f3_4) else wdata
    wdata = divuw_r if (is_op32 & is_m & f3_5) else wdata
    wdata = remw_r if (is_op32 & is_m & f3_6) else wdata
    wdata = remuw_r if (is_op32 & is_m & f3_7) else wdata
    wdata = (s2_pc + u(64, 4)) if (is_jal | is_jalr) else wdata
    amo_rd = (zext(~res, width=64) if is_sc else old_w)
    wdata = amo_rd if amo_first else wdata
    wdata = csr_old if (is_csr_op & s2_live) else wdata

    we = s2_live & (is_addi | is_addiw | is_add | is_op32 | is_lui | is_auipc | is_jal | is_jalr | is_load | amo_first | is_csr_op) & ~ld_stall
    for i in range(1, 32):
        hit = we & (rd == u(5, i))
        rf[i].set(wdata, when=hit)

    # ---- S2 redirect: traps/mret only (taken control resolves in S1) ----
    redirect = s2_live & (is_trap | is_mret)
    redirect_target = (mtvec_r & ~u(64, 3))[0:40] if is_trap else mepc_r[0:40]

    # ---- S1 forward: EX write-back feeds this cycle's RF read ----
    fwd1 = we & (rs1_1 != u(5, 0)) & (rd == rs1_1)
    fwd2 = we & (rs2_1 != u(5, 0)) & (rd == rs2_1)
    v1_fwd = wdata if fwd1 else v1_raw
    v2_fwd = wdata if fwd2 else v2_raw

    # ---- S1 branch resolve: forwarded operands redirect pc same cycle ----
    s1_opc = insn1[0:7]
    s1_f3 = insn1[12:15]
    imm_i1 = sext(insn1[20:32], width=64)
    imm_b1 = imm_b(m, insn1)
    imm_j1 = imm_j(m, insn1)
    is_branch_1 = s1_opc == u(7, 0x63)
    is_jal_1 = s1_opc == u(7, 0x6F)
    is_jalr_1 = (s1_opc == u(7, 0x67)) & (insn1[14:15] == ZERO)
    s1_eq = v1_fwd == v2_fwd
    s1_btk = s1_eq if (s1_f3 == u(3, 0)) else (~s1_eq & ONE if (s1_f3 == u(3, 1)) else ZERO)
    s1_sub = v1_fwd - v2_fwd
    s1_am = v1_fwd[63:64]
    s1_bm = v2_fwd[63:64]
    s1_lt = s1_sub[63:64] if (s1_am == s1_bm) else s1_am
    s1_ua = v1_fwd ^ x63
    s1_ub = v2_fwd ^ x63
    s1_ltu = (s1_ua - s1_ub)[63:64] if (s1_ua[63:64] == s1_ub[63:64]) else s1_ua[63:64]
    s1_btk = s1_lt if (is_branch_1 & (s1_f3 == u(3, 4))) else s1_btk
    s1_btk = ~s1_lt if (is_branch_1 & (s1_f3 == u(3, 5))) else s1_btk
    s1_btk = s1_ltu if (is_branch_1 & (s1_f3 == u(3, 6))) else s1_btk
    s1_btk = ~s1_ltu if (is_branch_1 & (s1_f3 == u(3, 7))) else s1_btk
    s1_ctl = (is_branch_1 & s1_btk) | is_jal_1 | is_jalr_1
    s1_redirect = run & (boot != u(4, 0)) & ~amo_first & ~ld_stall & s1_ctl
    s1_target = (pc + imm_b1[0:40]) if (is_branch_1 & s1_btk) else (pc + imm_j1[0:40])
    s1_target = (pc + imm_j1[0:40]) if is_jal_1 else s1_target
    s1_target = ((v1_fwd + imm_i1) & ~u(64, 1))[0:40] if is_jalr_1 else s1_target

    # ---- arch state updates (all side effects live in S2) ----
    boot.set(u(4, 1), when=run & (boot == u(4, 0)))
    ld_data_r.set(dmem_rdata, when=ld_stall)
    ld_pend.set((u(1, 1) if (ld_pend == ZERO) else u(1, 0)), when=is_load & s2_live)
    res.set((u(1, 1) if is_lr else u(1, 0)), when=(is_amo | is_st) & s2_live)
    amo_addr_r.set(st_waddr, when=amo_first)
    amo_data_r.set(amo_res, when=amo_first)
    amo_strb_r.set(amo_stb, when=amo_first)
    amo_pend.set((u(1, 1) if (amo_pend == ZERO) else u(1, 0)), when=is_amo & s2_live)
    mtvec_r.set(csr_new & ~u(64, 3), when=csr_write_en & hit_mtvec)
    mepc_r.set((zext(s2_pc, width=64) if is_trap else csr_new), when=is_trap | (csr_write_en & hit_mepc))
    mcause_r.set((trap_cause if is_trap else csr_new), when=is_trap | (csr_write_en & hit_mcause))
    mstatus_r.set(csr_new, when=csr_write_en & hit_mstatus)

    # ---- S1 next pc: S2 trap redirect > S1 taken redirect > hold > +4 ----
    hold = (run == ZERO) | amo_first | ld_stall
    seq_pc = pc if hold else (pc + u(40, 4))
    pc_next = s1_target if s1_redirect else seq_pc
    pc_next = redirect_target if redirect else pc_next
    _pc_val = u(40, 0x80000000) if (boot == u(4, 0)) else pc_next
    pc.set(_pc_val if run else pc)

    # ---- S2 register load: inject only on valid, un-squashed slots ----
    issue_en = run & (boot != u(4, 0)) & ~redirect & ~amo_first & ~ld_stall
    s2_valid.set(ZERO)
    s2_valid.set(ONE, when=issue_en | amo_first | ld_stall | (~run & s2_valid))
    s2_pc.set(pc, when=issue_en)
    s2_v1.set(v1_fwd, when=issue_en)
    s2_v2.set(v2_fwd, when=issue_en)
    s2_insn.set(insn1, when=issue_en)

    # ---- dbg: rf probe + dmem window + S2 commit view ----
    probe_val = X0
    for i in range(1, 32):
        probe_val = rf[i].out() if (dbg_probe_addr == u(5, i)) else probe_val
    m.output("dbg_probe_val", probe_val)
    m.output("dbg_commit_pc", s2_pc)
    m.output("dbg_commit_insn", s2_insn)
    m.output("dbg_dmem_rdata", dmem_rdata)
