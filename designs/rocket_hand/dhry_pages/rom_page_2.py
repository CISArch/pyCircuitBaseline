# ROM page 2
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_2(m: Circuit, addr, insn_out):
    clk = m.clock("clk")
    rst = m.reset("rst")
    w0 = u(32, 0xF0E7A223)
    w1 = u(32, 0x00008717)
    w2 = u(32, 0xE3472703)
    w3 = u(32, 0xF0E7A423)
    w4 = u(32, 0x00100713)
    w5 = u(32, 0xF0E7A623)
    w6 = u(32, 0x04100713)
    w7 = u(32, 0xF0E7A823)
    w8 = u(32, 0x04200713)
    w9 = u(32, 0xF0E7AA23)
    w10 = u(32, 0x0000A697)
    w11 = u(32, 0x5A46A683)
    w12 = u(32, 0x00008717)
    w13 = u(32, 0x4CC72703)
    w14 = u(32, 0x00D7073B)
    w15 = u(32, 0xF0E7AC23)
    w16 = u(32, 0x0000E737)
    w17 = u(32, 0xEAD70713)
    w18 = u(32, 0xF0E7AE23)
    w19 = u(32, 0x00100073)
    w20 = u(32, 0x0000006F)
    w21 = u(32, 0x00050793)
    w22 = u(32, 0x00158593)
    w23 = u(32, 0x00178793)
    w24 = u(32, 0xFFF5C703)
    w25 = u(32, 0xFEE78FA3)
    w26 = u(32, 0xFE0718E3)
    w27 = u(32, 0x00008067)
    w28 = u(32, 0x02060463)
    w29 = u(32, 0x02061613)
    w30 = u(32, 0x02065613)
    w31 = u(32, 0x00C506B3)
    w32 = u(32, 0x00050793)
    w33 = u(32, 0x00158593)
    w34 = u(32, 0x00178793)
    w35 = u(32, 0xFFF5C703)
    w36 = u(32, 0xFEE78FA3)
    w37 = u(32, 0xFED798E3)
    w38 = u(32, 0x00008067)
    w39 = u(32, 0x00000004)
    w40 = u(32, 0x00000014)
    w41 = u(32, 0x00000003)
    w42 = u(32, 0x00554E47)
    w43 = u(32, 0x26E02B19)
    w44 = u(32, 0x2D5A1996)
    w45 = u(32, 0x0A3989B5)
    w46 = u(32, 0xE9F10325)
    w47 = u(32, 0x27427850)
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
    out_comb = w1 if (addr == u(11, 129)) else out_comb
    out_comb = w2 if (addr == u(11, 130)) else out_comb
    out_comb = w3 if (addr == u(11, 131)) else out_comb
    out_comb = w4 if (addr == u(11, 132)) else out_comb
    out_comb = w5 if (addr == u(11, 133)) else out_comb
    out_comb = w6 if (addr == u(11, 134)) else out_comb
    out_comb = w7 if (addr == u(11, 135)) else out_comb
    out_comb = w8 if (addr == u(11, 136)) else out_comb
    out_comb = w9 if (addr == u(11, 137)) else out_comb
    out_comb = w10 if (addr == u(11, 138)) else out_comb
    out_comb = w11 if (addr == u(11, 139)) else out_comb
    out_comb = w12 if (addr == u(11, 140)) else out_comb
    out_comb = w13 if (addr == u(11, 141)) else out_comb
    out_comb = w14 if (addr == u(11, 142)) else out_comb
    out_comb = w15 if (addr == u(11, 143)) else out_comb
    out_comb = w16 if (addr == u(11, 144)) else out_comb
    out_comb = w17 if (addr == u(11, 145)) else out_comb
    out_comb = w18 if (addr == u(11, 146)) else out_comb
    out_comb = w19 if (addr == u(11, 147)) else out_comb
    out_comb = w20 if (addr == u(11, 148)) else out_comb
    out_comb = w21 if (addr == u(11, 149)) else out_comb
    out_comb = w22 if (addr == u(11, 150)) else out_comb
    out_comb = w23 if (addr == u(11, 151)) else out_comb
    out_comb = w24 if (addr == u(11, 152)) else out_comb
    out_comb = w25 if (addr == u(11, 153)) else out_comb
    out_comb = w26 if (addr == u(11, 154)) else out_comb
    out_comb = w27 if (addr == u(11, 155)) else out_comb
    out_comb = w28 if (addr == u(11, 156)) else out_comb
    out_comb = w29 if (addr == u(11, 157)) else out_comb
    out_comb = w30 if (addr == u(11, 158)) else out_comb
    out_comb = w31 if (addr == u(11, 159)) else out_comb
    out_comb = w32 if (addr == u(11, 160)) else out_comb
    out_comb = w33 if (addr == u(11, 161)) else out_comb
    out_comb = w34 if (addr == u(11, 162)) else out_comb
    out_comb = w35 if (addr == u(11, 163)) else out_comb
    out_comb = w36 if (addr == u(11, 164)) else out_comb
    out_comb = w37 if (addr == u(11, 165)) else out_comb
    out_comb = w38 if (addr == u(11, 166)) else out_comb
    out_comb = w39 if (addr == u(11, 167)) else out_comb
    out_comb = w40 if (addr == u(11, 168)) else out_comb
    out_comb = w41 if (addr == u(11, 169)) else out_comb
    out_comb = w42 if (addr == u(11, 170)) else out_comb
    out_comb = w43 if (addr == u(11, 171)) else out_comb
    out_comb = w44 if (addr == u(11, 172)) else out_comb
    out_comb = w45 if (addr == u(11, 173)) else out_comb
    out_comb = w46 if (addr == u(11, 174)) else out_comb
    out_comb = w47 if (addr == u(11, 175)) else out_comb
    out_comb = w48 if (addr == u(11, 176)) else out_comb
    out_comb = w49 if (addr == u(11, 177)) else out_comb
    out_comb = w50 if (addr == u(11, 178)) else out_comb
    out_comb = w51 if (addr == u(11, 179)) else out_comb
    out_comb = w52 if (addr == u(11, 180)) else out_comb
    out_comb = w53 if (addr == u(11, 181)) else out_comb
    out_comb = w54 if (addr == u(11, 182)) else out_comb
    out_comb = w55 if (addr == u(11, 183)) else out_comb
    out_comb = w56 if (addr == u(11, 184)) else out_comb
    out_comb = w57 if (addr == u(11, 185)) else out_comb
    out_comb = w58 if (addr == u(11, 186)) else out_comb
    out_comb = w59 if (addr == u(11, 187)) else out_comb
    out_comb = w60 if (addr == u(11, 188)) else out_comb
    out_comb = w61 if (addr == u(11, 189)) else out_comb
    out_comb = w62 if (addr == u(11, 190)) else out_comb
    out_comb = w63 if (addr == u(11, 191)) else out_comb
    insn_out.set(out_comb)
