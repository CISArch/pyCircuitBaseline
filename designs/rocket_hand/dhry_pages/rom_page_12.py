# ROM page 12
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_12(m: Circuit, addr, insn_out):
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
    out_comb = w1 if (addr == u(11, 769)) else out_comb
    out_comb = w2 if (addr == u(11, 770)) else out_comb
    out_comb = w3 if (addr == u(11, 771)) else out_comb
    out_comb = w4 if (addr == u(11, 772)) else out_comb
    out_comb = w5 if (addr == u(11, 773)) else out_comb
    out_comb = w6 if (addr == u(11, 774)) else out_comb
    out_comb = w7 if (addr == u(11, 775)) else out_comb
    out_comb = w8 if (addr == u(11, 776)) else out_comb
    out_comb = w9 if (addr == u(11, 777)) else out_comb
    out_comb = w10 if (addr == u(11, 778)) else out_comb
    out_comb = w11 if (addr == u(11, 779)) else out_comb
    out_comb = w12 if (addr == u(11, 780)) else out_comb
    out_comb = w13 if (addr == u(11, 781)) else out_comb
    out_comb = w14 if (addr == u(11, 782)) else out_comb
    out_comb = w15 if (addr == u(11, 783)) else out_comb
    out_comb = w16 if (addr == u(11, 784)) else out_comb
    out_comb = w17 if (addr == u(11, 785)) else out_comb
    out_comb = w18 if (addr == u(11, 786)) else out_comb
    out_comb = w19 if (addr == u(11, 787)) else out_comb
    out_comb = w20 if (addr == u(11, 788)) else out_comb
    out_comb = w21 if (addr == u(11, 789)) else out_comb
    out_comb = w22 if (addr == u(11, 790)) else out_comb
    out_comb = w23 if (addr == u(11, 791)) else out_comb
    out_comb = w24 if (addr == u(11, 792)) else out_comb
    out_comb = w25 if (addr == u(11, 793)) else out_comb
    out_comb = w26 if (addr == u(11, 794)) else out_comb
    out_comb = w27 if (addr == u(11, 795)) else out_comb
    out_comb = w28 if (addr == u(11, 796)) else out_comb
    out_comb = w29 if (addr == u(11, 797)) else out_comb
    out_comb = w30 if (addr == u(11, 798)) else out_comb
    out_comb = w31 if (addr == u(11, 799)) else out_comb
    out_comb = w32 if (addr == u(11, 800)) else out_comb
    out_comb = w33 if (addr == u(11, 801)) else out_comb
    out_comb = w34 if (addr == u(11, 802)) else out_comb
    out_comb = w35 if (addr == u(11, 803)) else out_comb
    out_comb = w36 if (addr == u(11, 804)) else out_comb
    out_comb = w37 if (addr == u(11, 805)) else out_comb
    out_comb = w38 if (addr == u(11, 806)) else out_comb
    out_comb = w39 if (addr == u(11, 807)) else out_comb
    out_comb = w40 if (addr == u(11, 808)) else out_comb
    out_comb = w41 if (addr == u(11, 809)) else out_comb
    out_comb = w42 if (addr == u(11, 810)) else out_comb
    out_comb = w43 if (addr == u(11, 811)) else out_comb
    out_comb = w44 if (addr == u(11, 812)) else out_comb
    out_comb = w45 if (addr == u(11, 813)) else out_comb
    out_comb = w46 if (addr == u(11, 814)) else out_comb
    out_comb = w47 if (addr == u(11, 815)) else out_comb
    out_comb = w48 if (addr == u(11, 816)) else out_comb
    out_comb = w49 if (addr == u(11, 817)) else out_comb
    out_comb = w50 if (addr == u(11, 818)) else out_comb
    out_comb = w51 if (addr == u(11, 819)) else out_comb
    out_comb = w52 if (addr == u(11, 820)) else out_comb
    out_comb = w53 if (addr == u(11, 821)) else out_comb
    out_comb = w54 if (addr == u(11, 822)) else out_comb
    out_comb = w55 if (addr == u(11, 823)) else out_comb
    out_comb = w56 if (addr == u(11, 824)) else out_comb
    out_comb = w57 if (addr == u(11, 825)) else out_comb
    out_comb = w58 if (addr == u(11, 826)) else out_comb
    out_comb = w59 if (addr == u(11, 827)) else out_comb
    out_comb = w60 if (addr == u(11, 828)) else out_comb
    out_comb = w61 if (addr == u(11, 829)) else out_comb
    out_comb = w62 if (addr == u(11, 830)) else out_comb
    out_comb = w63 if (addr == u(11, 831)) else out_comb
    insn_out.set(out_comb)
