# ROM page 16
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_16(m: Circuit, addr, insn_out):
    clk = m.clock("clk")
    rst = m.reset("rst")
    w0 = u(32, 0x00000000)
    w1 = u(32, 0x00000000)
    w2 = u(32, 0x00000000)
    w3 = u(32, 0x00000000)
    w4 = u(32, 0x00000000)
    w5 = u(32, 0x00000000)
    w6 = u(32, 0x00000000)
    w7 = u(32, 0x00000000)
    w8 = u(32, 0x00000000)
    w9 = u(32, 0x00000000)
    w10 = u(32, 0x00000000)
    w11 = u(32, 0x00000000)
    w12 = u(32, 0x00000000)
    w13 = u(32, 0x00000000)
    w14 = u(32, 0x00000000)
    w15 = u(32, 0x00000000)
    w16 = u(32, 0x00000000)
    w17 = u(32, 0x00000000)
    w18 = u(32, 0x00000000)
    w19 = u(32, 0x00000000)
    w20 = u(32, 0x00000000)
    w21 = u(32, 0x00000000)
    w22 = u(32, 0x00000000)
    w23 = u(32, 0x00000000)
    w24 = u(32, 0x00000000)
    w25 = u(32, 0x00000000)
    w26 = u(32, 0x00000000)
    w27 = u(32, 0x00000000)
    w28 = u(32, 0x00000000)
    w29 = u(32, 0x00000000)
    w30 = u(32, 0x00000000)
    w31 = u(32, 0x00000000)
    w32 = u(32, 0x00000000)
    w33 = u(32, 0x00000000)
    w34 = u(32, 0x00000000)
    w35 = u(32, 0x00000000)
    w36 = u(32, 0x00000000)
    w37 = u(32, 0x00000000)
    w38 = u(32, 0x00000000)
    w39 = u(32, 0x00000000)
    w40 = u(32, 0x00000000)
    w41 = u(32, 0x00000000)
    w42 = u(32, 0x00000000)
    w43 = u(32, 0x00000000)
    w44 = u(32, 0x00000000)
    w45 = u(32, 0x00000000)
    w46 = u(32, 0x00000000)
    w47 = u(32, 0x00000000)
    w48 = u(32, 0x00000000)
    w49 = u(32, 0x00000000)
    w50 = u(32, 0x00000000)
    w51 = u(32, 0x00000000)
    w52 = u(32, 0x00000000)
    w53 = u(32, 0x00000000)
    w54 = u(32, 0x00000000)
    w55 = u(32, 0x00000000)
    w56 = u(32, 0x00000000)
    w57 = u(32, 0x00000000)
    w58 = u(32, 0x00000000)
    w59 = u(32, 0x00000000)
    w60 = u(32, 0x00000000)
    w61 = u(32, 0x00000000)
    w62 = u(32, 0x00000000)
    w63 = u(32, 0x00000000)
    out_comb = w0
    out_comb = w1 if (addr == u(11, 1025)) else out_comb
    out_comb = w2 if (addr == u(11, 1026)) else out_comb
    out_comb = w3 if (addr == u(11, 1027)) else out_comb
    out_comb = w4 if (addr == u(11, 1028)) else out_comb
    out_comb = w5 if (addr == u(11, 1029)) else out_comb
    out_comb = w6 if (addr == u(11, 1030)) else out_comb
    out_comb = w7 if (addr == u(11, 1031)) else out_comb
    out_comb = w8 if (addr == u(11, 1032)) else out_comb
    out_comb = w9 if (addr == u(11, 1033)) else out_comb
    out_comb = w10 if (addr == u(11, 1034)) else out_comb
    out_comb = w11 if (addr == u(11, 1035)) else out_comb
    out_comb = w12 if (addr == u(11, 1036)) else out_comb
    out_comb = w13 if (addr == u(11, 1037)) else out_comb
    out_comb = w14 if (addr == u(11, 1038)) else out_comb
    out_comb = w15 if (addr == u(11, 1039)) else out_comb
    out_comb = w16 if (addr == u(11, 1040)) else out_comb
    out_comb = w17 if (addr == u(11, 1041)) else out_comb
    out_comb = w18 if (addr == u(11, 1042)) else out_comb
    out_comb = w19 if (addr == u(11, 1043)) else out_comb
    out_comb = w20 if (addr == u(11, 1044)) else out_comb
    out_comb = w21 if (addr == u(11, 1045)) else out_comb
    out_comb = w22 if (addr == u(11, 1046)) else out_comb
    out_comb = w23 if (addr == u(11, 1047)) else out_comb
    out_comb = w24 if (addr == u(11, 1048)) else out_comb
    out_comb = w25 if (addr == u(11, 1049)) else out_comb
    out_comb = w26 if (addr == u(11, 1050)) else out_comb
    out_comb = w27 if (addr == u(11, 1051)) else out_comb
    out_comb = w28 if (addr == u(11, 1052)) else out_comb
    out_comb = w29 if (addr == u(11, 1053)) else out_comb
    out_comb = w30 if (addr == u(11, 1054)) else out_comb
    out_comb = w31 if (addr == u(11, 1055)) else out_comb
    out_comb = w32 if (addr == u(11, 1056)) else out_comb
    out_comb = w33 if (addr == u(11, 1057)) else out_comb
    out_comb = w34 if (addr == u(11, 1058)) else out_comb
    out_comb = w35 if (addr == u(11, 1059)) else out_comb
    out_comb = w36 if (addr == u(11, 1060)) else out_comb
    out_comb = w37 if (addr == u(11, 1061)) else out_comb
    out_comb = w38 if (addr == u(11, 1062)) else out_comb
    out_comb = w39 if (addr == u(11, 1063)) else out_comb
    out_comb = w40 if (addr == u(11, 1064)) else out_comb
    out_comb = w41 if (addr == u(11, 1065)) else out_comb
    out_comb = w42 if (addr == u(11, 1066)) else out_comb
    out_comb = w43 if (addr == u(11, 1067)) else out_comb
    out_comb = w44 if (addr == u(11, 1068)) else out_comb
    out_comb = w45 if (addr == u(11, 1069)) else out_comb
    out_comb = w46 if (addr == u(11, 1070)) else out_comb
    out_comb = w47 if (addr == u(11, 1071)) else out_comb
    out_comb = w48 if (addr == u(11, 1072)) else out_comb
    out_comb = w49 if (addr == u(11, 1073)) else out_comb
    out_comb = w50 if (addr == u(11, 1074)) else out_comb
    out_comb = w51 if (addr == u(11, 1075)) else out_comb
    out_comb = w52 if (addr == u(11, 1076)) else out_comb
    out_comb = w53 if (addr == u(11, 1077)) else out_comb
    out_comb = w54 if (addr == u(11, 1078)) else out_comb
    out_comb = w55 if (addr == u(11, 1079)) else out_comb
    out_comb = w56 if (addr == u(11, 1080)) else out_comb
    out_comb = w57 if (addr == u(11, 1081)) else out_comb
    out_comb = w58 if (addr == u(11, 1082)) else out_comb
    out_comb = w59 if (addr == u(11, 1083)) else out_comb
    out_comb = w60 if (addr == u(11, 1084)) else out_comb
    out_comb = w61 if (addr == u(11, 1085)) else out_comb
    out_comb = w62 if (addr == u(11, 1086)) else out_comb
    out_comb = w63 if (addr == u(11, 1087)) else out_comb
    insn_out.set(out_comb)
