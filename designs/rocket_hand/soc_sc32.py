# 单周期 CPU 32 词 comb ROM
from __future__ import annotations

from pycircuit import Circuit, module, sext, u, zext

from .isa import imm_j, imm_u


@module
def soc_sc32(m: Circuit, dbg_mode,
             dbg_probe_addr, dbg_d_raddr):
    clk = m.clock('clk')
    rst = m.reset('rst')
    ONE = u(1, 1)
    ZERO = u(1, 0)
    X0 = u(64, 0)
    NOP = u(32, 0x00000013)

    run = dbg_mode == ZERO

    pc = m.out('pc', clk=clk, rst=rst, width=40, init=u(40, 0))

    i0  = u(32, 0x0F000093)  # addi x1, x0, 240
    i1  = u(32, 0x00F00113)  # addi x2, x0, 15
    i2  = u(32, 0x402081B3)  # sub  x3, x1, x2 → 225
    i3  = u(32, 0x123456B7)  # lui  x13, 0x12345
    i4  = u(32, 0x67868713)  # addi x14, x13, 0x678 → 0x12345678
    i5  = u(32, 0x00200493)  # addi x9, x0, 2
    i6  = u(32, 0x009093B3)  # sll  x7, x1, x9 → 960
    i7  = u(32, 0x0090D433)  # srl  x8, x1, x9 → 60
    i8  = u(32, 0x00000013)  # nop
    i9  = u(32, 0x00000013)  # nop
    i10 = u(32, 0x00000013)  # nop
    i11 = u(32, 0x00000013)  # nop
    i12 = u(32, 0x00000013)  # nop
    i13 = u(32, 0x00000013)  # nop
    i14 = u(32, 0x00000013)  # nop
    i15 = u(32, 0x00000013)  # nop
    i16 = u(32, 0x00000013)  # nop
    i17 = u(32, 0x00000013)  # nop
    i18 = u(32, 0x00000013)  # nop
    i19 = u(32, 0x00000013)  # nop
    i20 = u(32, 0x00000013)  # nop
    i21 = u(32, 0x00000013)  # nop
    i22 = u(32, 0x00000013)  # nop
    i23 = u(32, 0x00000013)  # nop
    i24 = u(32, 0x00000013)  # nop
    i25 = u(32, 0x00000013)  # nop
    i26 = u(32, 0x00000013)  # nop
    i27 = u(32, 0x00000013)  # nop
    i28 = u(32, 0x00000013)  # nop
    i29 = u(32, 0x00000013)  # nop
    i30 = u(32, 0x00000013)  # nop
    i31 = u(32, 0x0000006F)  # jal x0, 0 (self)
    sel = pc[2:7]
    insn_comb = i0
    insn_comb = i1 if (sel == u(5, 1)) else insn_comb
    insn_comb = i2 if (sel == u(5, 2)) else insn_comb
    insn_comb = i3 if (sel == u(5, 3)) else insn_comb
    insn_comb = i4 if (sel == u(5, 4)) else insn_comb
    insn_comb = i5 if (sel == u(5, 5)) else insn_comb
    insn_comb = i6 if (sel == u(5, 6)) else insn_comb
    insn_comb = i7 if (sel == u(5, 7)) else insn_comb
    insn_comb = NOP if (sel > u(5, 14)) else insn_comb

    insn = insn_comb if run else NOP

    # Decode
    opc = insn[0:7]
    rd = insn[7:12]
    f3 = insn[12:15]
    rs1_f = insn[15:20]
    rs2_f = insn[20:25]
    f7b5 = insn[30:31]
    imm_i = sext(insn[20:32], width=64)
    imm_u_v = imm_u(m, insn)
    is_addi = opc == u(7, 0x13)
    is_add = opc == u(7, 0x33)
    is_lui = opc == u(7, 0x37)

    rf = []
    for i in range(32):
        rf.append(m.out(f'rf_x{i}', clk=clk, rst=rst, width=64, init=u(64, 0)))

    v1 = X0
    for i in range(1, 32):
        v1 = rf[i].out() if (rs1_f == u(5, i)) else v1

    # Exec
    v2 = X0
    for i in range(1, 32):
        v2 = rf[i].out() if (rs2_f == u(5, i)) else v2
    sub_r = v1 - v2
    in2 = imm_i if is_addi else v2
    alu = v1 + in2
    alu = sub_r if (is_add & (f7b5 == ONE) & (f3 == u(3, 0))) else alu
    shamt = in2[0:6]
    sll_v = v1
    srl_v = v1
    for bi in range(6):
        amt = u(64, 1 << bi)
        sbit = shamt[bi:bi+1]
        sll_v = (sll_v << amt) if (sbit == ONE) else sll_v
        srl_v = (srl_v >> amt) if (sbit == ONE) else srl_v
    alu = sll_v if (is_add & (f3 == u(3, 1))) else alu
    alu = srl_v if (is_add & (f3 == u(3, 5)) & (f7b5 == ZERO)) else alu
    wdata = imm_u_v if is_lui else alu

    # rf write
    we = run & (is_addi | is_lui | is_add) & ONE
    for i in range(1, 32):
        hit = we & (rd == u(5, i))
        rf[i].set(wdata, when=hit)

    # pc
    next_pc = pc + u(40, 4)
    pc.set(next_pc if run else pc)

    # probe
    pv = X0
    for i in range(1, 32):
        pv = rf[i].out() if (dbg_probe_addr == u(5, i)) else pv
    m.output('dbg_probe_val', pv)
    m.output('dbg_commit_pc', pc)
    m.output('dbg_commit_insn', insn)
    m.output('dbg_commit_valid', ONE)
    m.output('dbg_d_rdata', X0)

    # ROM constants
