# RVC expander (RV64) - rocket-chip v1.6 RVC.scala port (frontend-fe)
# contract: docs/contracts/firrtl-ports/RVCExpander.ports.txt (io_in: UInt<32>);
#   named-output per docs/contracts/INSTANCE-CONTRACTS.md: out/rd/rs1/rs2/rs3/rvc
# behavior authority: docs/contracts/chisel-src/RVC.scala (RVCDecoder, xLen=64)
# NOTE(toolchain, probed): cat must be called inline inside @module body;
#   wire-cond ternary must be inline with bare-Wire branches; no *args/genexp;
#   Fill realized by explicit slice repetition. Widths annotated per line.
# SCOPE-CUT: none (full table port).
from __future__ import annotations

from pycircuit import Circuit, module, u
from pycircuit.hw import cat  # v5.cat shadowed at package top; hw.cat is the plain op builder


@module
def rvc_expander(m: Circuit, clk, rst, io_in):
    # ---- fields (RVC.scala:30-33,47-49) ----
    rs1p = cat(u(2, 1), io_in[7:10])
    rs2p = cat(u(2, 1), io_in[2:5])
    rd = io_in[7:12]
    rs3d = io_in[27:32]
    x0 = u(5, 0)
    ra = u(5, 1)
    sp = u(5, 2)
    rs2 = io_in[2:7]
    # ---- immediates (RVC.scala:34-46; Fill = explicit slice repetition) ----
    addi4spn_imm = cat(io_in[7:11], io_in[11:13], io_in[5:6], io_in[6:7], u(2, 0))          # 10b
    lw_imm = cat(io_in[5:6], io_in[10:13], io_in[6:7], u(2, 0))                             # 7b
    ld_imm = cat(io_in[5:7], io_in[10:13], u(3, 0))                                         # 8b
    lwsp_imm = cat(io_in[2:4], io_in[12:13], io_in[4:7], u(2, 0))                           # 8b
    ldsp_imm = cat(io_in[2:5], io_in[12:13], io_in[5:7], u(3, 0))                           # 9b
    swsp_imm = cat(io_in[7:9], io_in[9:13], u(2, 0))                                        # 8b
    sdsp_imm = cat(io_in[7:10], io_in[10:13], u(3, 0))                                      # 9b
    lui_imm = cat(io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[2:7], u(12, 0))                     # 32b
    addi16sp_imm = cat(io_in[12:13], io_in[12:13], io_in[12:13], io_in[3:5], io_in[5:6], io_in[2:3], io_in[6:7], u(4, 0))   # 12b
    addi_imm = cat(io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[2:7])                              # 12b
    j_imm = cat(io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[8:9], io_in[9:11], io_in[6:7], io_in[7:8], io_in[2:3], io_in[11:12], io_in[3:6], u(1, 0))   # 21b
    b_imm = cat(io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[6:7], io_in[5:6], io_in[2:3], io_in[11:12], io_in[10:11], io_in[4:5], io_in[3:4], u(1, 0))         # 13b
    shamt = cat(io_in[12:13], io_in[2:7])                                                   # 6b
    nz_c5 = (io_in[12:13] != u(1, 0)) | (io_in[2:7] != u(5, 0))     # addiImm.orR (Fill bits do not affect orR)
    # ---- q0 (RVC.scala:51-72; xLen=64: flw=ld, fsw=sd) ----
    opc_a4s = u(7, 19) if (io_in[5:13] != u(8, 0)) else u(7, 31)                # :53
    a0_b = cat(u(2, 0), addi4spn_imm, sp, u(3, 0), rs2p, opc_a4s)               # addi4spn :52-55
    a0_rd = rs2p
    a0_rs1 = sp
    a0_rs2 = rs2p
    a0_rs3 = rs3d
    a1_b = cat(u(4, 0), ld_imm, rs1p, u(3, 3), rs2p, u(7, 7))                   # fld :56
    a1_rd = rs2p
    a1_rs1 = rs1p
    a1_rs2 = rs2p
    a1_rs3 = rs3d
    a2_b = cat(u(5, 0), lw_imm, rs1p, u(3, 2), rs2p, u(7, 3))                   # lw :57
    a2_rd = rs2p
    a2_rs1 = rs1p
    a2_rs2 = rs2p
    a2_rs3 = rs3d
    a3_b = a1_b                                                                 # flw=ld (64) :60-62
    a3_rd = a1_rd
    a3_rs1 = a1_rs1
    a3_rs2 = a1_rs2
    a3_rs3 = a1_rs3
    a4_b = cat(u(5, 0), io_in[5:6], io_in[12:13], rs2p, rs1p, u(3, 2), io_in[10:12], io_in[6:7], u(2, 0), u(7, 63))    # unimp :63
    a4_rd = rs2p
    a4_rs1 = rs1p
    a4_rs2 = rs2p
    a4_rs3 = rs3d
    a5_b = cat(u(5, 0), io_in[6:7], io_in[12:13], rs2p, rs1p, u(3, 3), io_in[10:12], u(3, 0), u(7, 35))                # fsd :66
    a5_rd = rs2p
    a5_rs1 = rs1p
    a5_rs2 = rs2p
    a5_rs3 = rs3d
    a6_b = cat(u(5, 0), io_in[5:6], io_in[12:13], rs2p, rs1p, u(3, 2), io_in[10:12], io_in[6:7], u(2, 0), u(7, 35))    # sw :65
    a6_rd = rs2p
    a6_rs1 = rs1p
    a6_rs2 = rs2p
    a6_rs3 = rs3d
    a7_b = a5_b                                                                 # fsw=sd (64) :68-70
    a7_rd = a5_rd
    a7_rs1 = a5_rs1
    a7_rs2 = a5_rs2
    a7_rs3 = a5_rs3
    # ---- q1 (RVC.scala:74-110; xLen=64: jal=addiw) ----
    opc_aw = u(7, 27) if (rd != u(5, 0)) else u(7, 31)                          # :77
    a8_b = cat(addi_imm, rd, u(3, 0), rd, u(7, 19))                    # addi :75
    a8_rd = rd
    a8_rs1 = rd
    a8_rs2 = rs2p
    a8_rs3 = rs3d
    a9_b = cat(addi_imm, rd, u(3, 0), rd, opc_aw)                      # jal->addiw :76-83
    a9_rd = rd
    a9_rs1 = rd
    a9_rs2 = rs2p
    a9_rs3 = rs3d
    a10_b = cat(addi_imm, x0, u(3, 0), rd, u(7, 19))                   # li :84
    a10_rd = rd
    a10_rs1 = x0
    a10_rs2 = rs2p
    a10_rs3 = rs3d
    opc_a16 = u(7, 19) if nz_c5 else u(7, 31)                                   # :86
    opc_lui = u(7, 55) if nz_c5 else u(7, 63)                                   # :90
    me_b = cat(io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[2:7], rd, opc_lui)   # luiImm[31:12] :91
    a16_b = cat(addi16sp_imm, rd, u(3, 0), rd, opc_a16)                # addi16sp :87
    a11_b = a16_b if ((rd == u(5, 0)) | (rd == u(5, 2))) else me_b              # :92
    a11_rd = rd
    a11_rs1 = rd
    a11_rs2 = rs2p
    a11_rs3 = rs3d
    srli_b = cat(u(6, 0), shamt, rs1p, u(3, 5), rs1p, u(7, 19))                 # :98
    srai_b = srli_b | u(32, 1073741824)                                         # :99
    andi_b = cat(addi_imm, rs1p, u(3, 7), rs1p, u(7, 19))              # :100
    q3idx = cat(io_in[12:13], io_in[5:7])                                       # :102 Cat(x(12), x(6,5))
    funct = u(3, 3) if (q3idx == u(3, 7)) else (u(3, 2) if (q3idx == u(3, 6)) else (u(3, 0) if (q3idx == u(3, 5)) else (u(3, 0) if (q3idx == u(3, 4)) else (u(3, 7) if (q3idx == u(3, 3)) else (u(3, 6) if (q3idx == u(3, 2)) else (u(3, 4) if (q3idx == u(3, 1)) else u(3, 0)))))))
    sub_opc = u(7, 59) if (io_in[12:13] != u(1, 0)) else u(7, 51)               # :104
    rtype_raw = cat(u(7, 0), rs2p, rs1p, funct, rs1p, sub_opc)                  # :105
    rtype_b = (rtype_raw | u(32, 1073741824)) if (io_in[6:8] == u(2, 0)) else rtype_raw     # :103
    a12_b = (rtype_b if (io_in[10:12] == u(2, 3)) else (andi_b if (io_in[10:12] == u(2, 2)) else (srai_b if (io_in[10:12] == u(2, 1)) else srli_b)))    # :107
    a12_rd = rs1p
    a12_rs1 = rs1p
    a12_rs2 = rs2p
    a12_rs3 = rs3d
    a13_b = cat(io_in[12:13], cat(io_in[8:9], io_in[9:11], io_in[6:7], io_in[7:8], io_in[2:3], io_in[11:12], io_in[3:6]), io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], io_in[12:13], x0, u(7, 111))   # j :94
    a13_rd = x0
    a13_rs1 = rs1p
    a13_rs2 = rs2p
    a13_rs3 = rs3d
    a14_b = cat(b_imm[12:13], cat(b_imm[10:11], b_imm[9:10], b_imm[8:9], b_imm[7:8], b_imm[6:7], b_imm[5:6]), x0, rs1p, u(3, 0), cat(b_imm[4:5], b_imm[3:4], b_imm[2:3], b_imm[1:2]), b_imm[11:12], u(7, 99))    # beqz :95
    a14_rd = rs1p
    a14_rs1 = rs1p
    a14_rs2 = x0
    a14_rs3 = rs3d
    a15_b = cat(b_imm[12:13], cat(b_imm[10:11], b_imm[9:10], b_imm[8:9], b_imm[7:8], b_imm[6:7], b_imm[5:6]), x0, rs1p, u(3, 1), cat(b_imm[4:5], b_imm[3:4], b_imm[2:3], b_imm[1:2]), b_imm[11:12], u(7, 99))    # bnez :96
    a15_rd = x0
    a15_rs1 = rs1p
    a15_rs2 = x0
    a15_rs3 = rs3d
    # ---- q2 (RVC.scala:112-143; xLen=64: flwsp=ldsp, fswsp=sdsp) ----
    load_opc = u(7, 3) if (rd != u(5, 0)) else u(7, 31)                         # :113
    a16_b = cat(u(6, 0), shamt, rd, u(3, 1), rd, u(7, 19))                      # slli :114
    a16_rd = rd
    a16_rs1 = rd
    a16_rs2 = rs2
    a16_rs3 = rs3d
    a17_b = cat(u(3, 0), ldsp_imm, sp, u(3, 3), rd, u(7, 7))                    # fldsp :117
    a17_rd = rd
    a17_rs1 = sp
    a17_rs2 = rs2
    a17_rs3 = rs3d
    a18_b = cat(u(4, 0), lwsp_imm, sp, u(3, 2), rd, load_opc)                   # lwsp :116
    a18_rd = rd
    a18_rs1 = sp
    a18_rs2 = rs2
    a18_rs3 = rs3d
    a19_b = a17_b                                                               # flwsp=ldsp (64) :118-121
    a19_rd = a17_rd
    a19_rs1 = a17_rs1
    a19_rs2 = a17_rs2
    a19_rs3 = a17_rs3
    # jalr block (RVC.scala:129-141)
    mv_b = cat(u(7, 0), rs2, x0, u(3, 0), rd, u(7, 51))                         # :130
    add_b = cat(u(7, 0), rs2, rd, u(3, 0), rd, u(7, 51))                        # :131
    jr_b = cat(u(7, 0), rs2, rd, u(3, 0), x0, u(7, 103))                        # :132
    jr_res_b = cat((jr_b >> 7)[0:25], u(7, 31))                              # :133 reserved
    jalr_b = cat(u(7, 0), rs2, rd, u(3, 0), ra, u(7, 103))                      # :136
    ebreak_b = cat((jr_b >> 7)[0:25], u(7, 115)) | u(32, 1048576)            # :137 ebreak
    jmv_rd = rd if (rs2 != u(5, 0)) else x0                                     # :135
    a20_b = ((mv_b if (rs2 != u(5, 0)) else (jr_b if (rd != u(5, 0)) else jr_res_b)) if (io_in[12:13] == u(1, 0)) else ((add_b if (rs2 != u(5, 0)) else (jalr_b if (rd != u(5, 0)) else ebreak_b))) if (io_in[12:13] != u(1, 0)) else mv_b)    # :129-141
    a20_rd = (jmv_rd if (io_in[12:13] == u(1, 0)) else (ra if (rs2 == u(5, 0)) else rd))    # rd field
    a20_rs1 = (x0 if ((rs2 != u(5, 0)) & (io_in[12:13] == u(1, 0))) else rd)   # mv arm rs1=x0 (RVC.scala:130/135)
    a20_rs2 = rs2
    a20_rs3 = rs3d
    a21_b = cat(u(3, 0), io_in[9:10], io_in[8:9], io_in[7:8], io_in[12:13], rs2, sp, u(3, 3), io_in[10:12], u(3, 0), u(7, 35))    # fsdsp->sdsp :124
    a21_rd = rd
    a21_rs1 = sp
    a21_rs2 = rs2
    a21_rs3 = rs3d
    a22_b = cat(u(4, 0), io_in[8:9], io_in[7:8], io_in[12:13], rs2, sp, u(3, 2), io_in[9:12], u(2, 0), u(7, 35))    # swsp :123
    a22_rd = rd
    a22_rs1 = sp
    a22_rs2 = rs2
    a22_rs3 = rs3d
    a23_b = a21_b                                                               # fswsp=sdsp (64) :125-128
    a23_rd = a21_rd
    a23_rs1 = a21_rs1
    a23_rs2 = a21_rs2
    a23_rs3 = a21_rs3
    # ---- q3 passthrough x8 (RVC.scala:145-147; default rd/rs1/rs2/rs3) ----
    pt_b = io_in
    pt_rd = io_in[7:12]
    pt_rs1 = io_in[15:20]
    pt_rs2 = io_in[20:25]
    pt_rs3 = io_in[27:32]
    a24_b = pt_b
    a24_rd = pt_rd
    a24_rs1 = pt_rs1
    a24_rs2 = pt_rs2
    a24_rs3 = pt_rs3
    a25_b = pt_b
    a25_rd = pt_rd
    a25_rs1 = pt_rs1
    a25_rs2 = pt_rs2
    a25_rs3 = pt_rs3
    a26_b = pt_b
    a26_rd = pt_rd
    a26_rs1 = pt_rs1
    a26_rs2 = pt_rs2
    a26_rs3 = pt_rs3
    a27_b = pt_b
    a27_rd = pt_rd
    a27_rs1 = pt_rs1
    a27_rs2 = pt_rs2
    a27_rs3 = pt_rs3
    a28_b = pt_b
    a28_rd = pt_rd
    a28_rs1 = pt_rs1
    a28_rs2 = pt_rs2
    a28_rs3 = pt_rs3
    a29_b = pt_b
    a29_rd = pt_rd
    a29_rs1 = pt_rs1
    a29_rs2 = pt_rs2
    a29_rs3 = pt_rs3
    a30_b = pt_b
    a30_rd = pt_rd
    a30_rs1 = pt_rs1
    a30_rs2 = pt_rs2
    a30_rs3 = pt_rs3
    a31_b = pt_b
    a31_rd = pt_rd
    a31_rs1 = pt_rs1
    a31_rs2 = pt_rs2
    a31_rs3 = pt_rs3
    # ---- 32-way select: Cat(x(1,0), x(15,13)) index (RVC.scala:151) ----
    idx = cat(io_in[0:2], io_in[13:16])
    sel_b = (a31_b if (idx == u(7, 31)) else (a30_b if (idx == u(7, 30)) else (a29_b if (idx == u(7, 29)) else (a28_b if (idx == u(7, 28)) else (a27_b if (idx == u(7, 27)) else (a26_b if (idx == u(7, 26)) else (a25_b if (idx == u(7, 25)) else (a24_b if (idx == u(7, 24)) else (a23_b if (idx == u(7, 23)) else (a22_b if (idx == u(7, 22)) else (a21_b if (idx == u(7, 21)) else (a20_b if (idx == u(7, 20)) else (a19_b if (idx == u(7, 19)) else (a18_b if (idx == u(7, 18)) else (a17_b if (idx == u(7, 17)) else (a16_b if (idx == u(7, 16)) else (a15_b if (idx == u(7, 15)) else (a14_b if (idx == u(7, 14)) else (a13_b if (idx == u(7, 13)) else (a12_b if (idx == u(7, 12)) else (a11_b if (idx == u(7, 11)) else (a10_b if (idx == u(7, 10)) else (a9_b if (idx == u(7, 9)) else (a8_b if (idx == u(7, 8)) else (a7_b if (idx == u(7, 7)) else (a6_b if (idx == u(7, 6)) else (a5_b if (idx == u(7, 5)) else (a4_b if (idx == u(7, 4)) else (a3_b if (idx == u(7, 3)) else (a2_b if (idx == u(7, 2)) else (a1_b if (idx == u(7, 1)) else a0_b)))))))))))))))))))))))))))))))
    sel_rd = (a31_rd if (idx == u(7, 31)) else (a30_rd if (idx == u(7, 30)) else (a29_rd if (idx == u(7, 29)) else (a28_rd if (idx == u(7, 28)) else (a27_rd if (idx == u(7, 27)) else (a26_rd if (idx == u(7, 26)) else (a25_rd if (idx == u(7, 25)) else (a24_rd if (idx == u(7, 24)) else (a23_rd if (idx == u(7, 23)) else (a22_rd if (idx == u(7, 22)) else (a21_rd if (idx == u(7, 21)) else (a20_rd if (idx == u(7, 20)) else (a19_rd if (idx == u(7, 19)) else (a18_rd if (idx == u(7, 18)) else (a17_rd if (idx == u(7, 17)) else (a16_rd if (idx == u(7, 16)) else (a15_rd if (idx == u(7, 15)) else (a14_rd if (idx == u(7, 14)) else (a13_rd if (idx == u(7, 13)) else (a12_rd if (idx == u(7, 12)) else (a11_rd if (idx == u(7, 11)) else (a10_rd if (idx == u(7, 10)) else (a9_rd if (idx == u(7, 9)) else (a8_rd if (idx == u(7, 8)) else (a7_rd if (idx == u(7, 7)) else (a6_rd if (idx == u(7, 6)) else (a5_rd if (idx == u(7, 5)) else (a4_rd if (idx == u(7, 4)) else (a3_rd if (idx == u(7, 3)) else (a2_rd if (idx == u(7, 2)) else (a1_rd if (idx == u(7, 1)) else a0_rd)))))))))))))))))))))))))))))))
    sel_rs1 = (a31_rs1 if (idx == u(7, 31)) else (a30_rs1 if (idx == u(7, 30)) else (a29_rs1 if (idx == u(7, 29)) else (a28_rs1 if (idx == u(7, 28)) else (a27_rs1 if (idx == u(7, 27)) else (a26_rs1 if (idx == u(7, 26)) else (a25_rs1 if (idx == u(7, 25)) else (a24_rs1 if (idx == u(7, 24)) else (a23_rs1 if (idx == u(7, 23)) else (a22_rs1 if (idx == u(7, 22)) else (a21_rs1 if (idx == u(7, 21)) else (a20_rs1 if (idx == u(7, 20)) else (a19_rs1 if (idx == u(7, 19)) else (a18_rs1 if (idx == u(7, 18)) else (a17_rs1 if (idx == u(7, 17)) else (a16_rs1 if (idx == u(7, 16)) else (a15_rs1 if (idx == u(7, 15)) else (a14_rs1 if (idx == u(7, 14)) else (a13_rs1 if (idx == u(7, 13)) else (a12_rs1 if (idx == u(7, 12)) else (a11_rs1 if (idx == u(7, 11)) else (a10_rs1 if (idx == u(7, 10)) else (a9_rs1 if (idx == u(7, 9)) else (a8_rs1 if (idx == u(7, 8)) else (a7_rs1 if (idx == u(7, 7)) else (a6_rs1 if (idx == u(7, 6)) else (a5_rs1 if (idx == u(7, 5)) else (a4_rs1 if (idx == u(7, 4)) else (a3_rs1 if (idx == u(7, 3)) else (a2_rs1 if (idx == u(7, 2)) else (a1_rs1 if (idx == u(7, 1)) else a0_rs1)))))))))))))))))))))))))))))))
    sel_rs2 = (a31_rs2 if (idx == u(7, 31)) else (a30_rs2 if (idx == u(7, 30)) else (a29_rs2 if (idx == u(7, 29)) else (a28_rs2 if (idx == u(7, 28)) else (a27_rs2 if (idx == u(7, 27)) else (a26_rs2 if (idx == u(7, 26)) else (a25_rs2 if (idx == u(7, 25)) else (a24_rs2 if (idx == u(7, 24)) else (a23_rs2 if (idx == u(7, 23)) else (a22_rs2 if (idx == u(7, 22)) else (a21_rs2 if (idx == u(7, 21)) else (a20_rs2 if (idx == u(7, 20)) else (a19_rs2 if (idx == u(7, 19)) else (a18_rs2 if (idx == u(7, 18)) else (a17_rs2 if (idx == u(7, 17)) else (a16_rs2 if (idx == u(7, 16)) else (a15_rs2 if (idx == u(7, 15)) else (a14_rs2 if (idx == u(7, 14)) else (a13_rs2 if (idx == u(7, 13)) else (a12_rs2 if (idx == u(7, 12)) else (a11_rs2 if (idx == u(7, 11)) else (a10_rs2 if (idx == u(7, 10)) else (a9_rs2 if (idx == u(7, 9)) else (a8_rs2 if (idx == u(7, 8)) else (a7_rs2 if (idx == u(7, 7)) else (a6_rs2 if (idx == u(7, 6)) else (a5_rs2 if (idx == u(7, 5)) else (a4_rs2 if (idx == u(7, 4)) else (a3_rs2 if (idx == u(7, 3)) else (a2_rs2 if (idx == u(7, 2)) else (a1_rs2 if (idx == u(7, 1)) else a0_rs2)))))))))))))))))))))))))))))))
    sel_rs3 = (a31_rs3 if (idx == u(7, 31)) else (a30_rs3 if (idx == u(7, 30)) else (a29_rs3 if (idx == u(7, 29)) else (a28_rs3 if (idx == u(7, 28)) else (a27_rs3 if (idx == u(7, 27)) else (a26_rs3 if (idx == u(7, 26)) else (a25_rs3 if (idx == u(7, 25)) else (a24_rs3 if (idx == u(7, 24)) else (a23_rs3 if (idx == u(7, 23)) else (a22_rs3 if (idx == u(7, 22)) else (a21_rs3 if (idx == u(7, 21)) else (a20_rs3 if (idx == u(7, 20)) else (a19_rs3 if (idx == u(7, 19)) else (a18_rs3 if (idx == u(7, 18)) else (a17_rs3 if (idx == u(7, 17)) else (a16_rs3 if (idx == u(7, 16)) else (a15_rs3 if (idx == u(7, 15)) else (a14_rs3 if (idx == u(7, 14)) else (a13_rs3 if (idx == u(7, 13)) else (a12_rs3 if (idx == u(7, 12)) else (a11_rs3 if (idx == u(7, 11)) else (a10_rs3 if (idx == u(7, 10)) else (a9_rs3 if (idx == u(7, 9)) else (a8_rs3 if (idx == u(7, 8)) else (a7_rs3 if (idx == u(7, 7)) else (a6_rs3 if (idx == u(7, 6)) else (a5_rs3 if (idx == u(7, 5)) else (a4_rs3 if (idx == u(7, 4)) else (a3_rs3 if (idx == u(7, 3)) else (a2_rs3 if (idx == u(7, 2)) else (a1_rs3 if (idx == u(7, 1)) else a0_rs3)))))))))))))))))))))))))))))))

    m.output("out", sel_b)
    m.output("rd", sel_rd)
    m.output("rs1", sel_rs1)
    m.output("rs2", sel_rs2)
    m.output("rs3", sel_rs3)
    m.output("rvc", io_in[0:2] != u(2, 3))                                      # RVC.scala:163
