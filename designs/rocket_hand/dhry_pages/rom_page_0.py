# ROM page 0
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_0(m: Circuit, addr, insn_out):
    clk = m.clock("clk")
    rst = m.reset("rst")
    w0 = u(32, 0x80010137)
    w1 = u(32, 0x008000EF)
    w2 = u(32, 0x00100073)
    w3 = u(32, 0xF8010113)
    w4 = u(32, 0x06113C23)
    w5 = u(32, 0x06813823)
    w6 = u(32, 0x06913423)
    w7 = u(32, 0x07213023)
    w8 = u(32, 0x05313C23)
    w9 = u(32, 0x05413823)
    w10 = u(32, 0x05513423)
    w11 = u(32, 0x05613023)
    w12 = u(32, 0x03713C23)
    w13 = u(32, 0x03813823)
    w14 = u(32, 0x03913423)
    w15 = u(32, 0x03A13023)
    w16 = u(32, 0x01B13C23)
    w17 = u(32, 0x00008797)
    w18 = u(32, 0xFDC78793)
    w19 = u(32, 0x0007B703)
    w20 = u(32, 0x00073023)
    w21 = u(32, 0x0007B403)
    w22 = u(32, 0x00042423)
    w23 = u(32, 0x01F00613)
    w24 = u(32, 0x00008597)
    w25 = u(32, 0xFA058593)
    w26 = u(32, 0x00C40513)
    w27 = u(32, 0x204000EF)
    w28 = u(32, 0x00008797)
    w29 = u(32, 0xFB878793)
    w30 = u(32, 0x0007B703)
    w31 = u(32, 0x00873023)
    w32 = u(32, 0x0007B503)
    w33 = u(32, 0x00052423)
    w34 = u(32, 0x01F00613)
    w35 = u(32, 0x00008597)
    w36 = u(32, 0xF7458593)
    w37 = u(32, 0x00C50513)
    w38 = u(32, 0x1D8000EF)
    w39 = u(32, 0x00500793)
    w40 = u(32, 0x00008717)
    w41 = u(32, 0xF8F72C23)
    w42 = u(32, 0x06400A93)
    w43 = u(32, 0x00008D97)
    w44 = u(32, 0xF89D8D93)
    w45 = u(32, 0x04100D13)
    w46 = u(32, 0x00008C97)
    w47 = u(32, 0xF7EC8C93)
    w48 = u(32, 0x00100B13)
    w49 = u(32, 0x016107A3)
    w50 = u(32, 0x00008C17)
    w51 = u(32, 0xF6CC0C13)
    w52 = u(32, 0x04200B93)
    w53 = u(32, 0x0000AA17)
    w54 = u(32, 0x6DCA0A13)
    w55 = u(32, 0x00C00993)
    w56 = u(32, 0x00008917)
    w57 = u(32, 0xFC090913)
    w58 = u(32, 0x0380006F)
    w59 = u(32, 0x00C40413)
    w60 = u(32, 0x01F00613)
    w61 = u(32, 0x00008597)
    w62 = u(32, 0xF0C58593)
    w63 = u(32, 0x00040513)
    out_comb = w0
    out_comb = w1 if (addr == u(11, 1)) else out_comb
    out_comb = w2 if (addr == u(11, 2)) else out_comb
    out_comb = w3 if (addr == u(11, 3)) else out_comb
    out_comb = w4 if (addr == u(11, 4)) else out_comb
    out_comb = w5 if (addr == u(11, 5)) else out_comb
    out_comb = w6 if (addr == u(11, 6)) else out_comb
    out_comb = w7 if (addr == u(11, 7)) else out_comb
    out_comb = w8 if (addr == u(11, 8)) else out_comb
    out_comb = w9 if (addr == u(11, 9)) else out_comb
    out_comb = w10 if (addr == u(11, 10)) else out_comb
    out_comb = w11 if (addr == u(11, 11)) else out_comb
    out_comb = w12 if (addr == u(11, 12)) else out_comb
    out_comb = w13 if (addr == u(11, 13)) else out_comb
    out_comb = w14 if (addr == u(11, 14)) else out_comb
    out_comb = w15 if (addr == u(11, 15)) else out_comb
    out_comb = w16 if (addr == u(11, 16)) else out_comb
    out_comb = w17 if (addr == u(11, 17)) else out_comb
    out_comb = w18 if (addr == u(11, 18)) else out_comb
    out_comb = w19 if (addr == u(11, 19)) else out_comb
    out_comb = w20 if (addr == u(11, 20)) else out_comb
    out_comb = w21 if (addr == u(11, 21)) else out_comb
    out_comb = w22 if (addr == u(11, 22)) else out_comb
    out_comb = w23 if (addr == u(11, 23)) else out_comb
    out_comb = w24 if (addr == u(11, 24)) else out_comb
    out_comb = w25 if (addr == u(11, 25)) else out_comb
    out_comb = w26 if (addr == u(11, 26)) else out_comb
    out_comb = w27 if (addr == u(11, 27)) else out_comb
    out_comb = w28 if (addr == u(11, 28)) else out_comb
    out_comb = w29 if (addr == u(11, 29)) else out_comb
    out_comb = w30 if (addr == u(11, 30)) else out_comb
    out_comb = w31 if (addr == u(11, 31)) else out_comb
    out_comb = w32 if (addr == u(11, 32)) else out_comb
    out_comb = w33 if (addr == u(11, 33)) else out_comb
    out_comb = w34 if (addr == u(11, 34)) else out_comb
    out_comb = w35 if (addr == u(11, 35)) else out_comb
    out_comb = w36 if (addr == u(11, 36)) else out_comb
    out_comb = w37 if (addr == u(11, 37)) else out_comb
    out_comb = w38 if (addr == u(11, 38)) else out_comb
    out_comb = w39 if (addr == u(11, 39)) else out_comb
    out_comb = w40 if (addr == u(11, 40)) else out_comb
    out_comb = w41 if (addr == u(11, 41)) else out_comb
    out_comb = w42 if (addr == u(11, 42)) else out_comb
    out_comb = w43 if (addr == u(11, 43)) else out_comb
    out_comb = w44 if (addr == u(11, 44)) else out_comb
    out_comb = w45 if (addr == u(11, 45)) else out_comb
    out_comb = w46 if (addr == u(11, 46)) else out_comb
    out_comb = w47 if (addr == u(11, 47)) else out_comb
    out_comb = w48 if (addr == u(11, 48)) else out_comb
    out_comb = w49 if (addr == u(11, 49)) else out_comb
    out_comb = w50 if (addr == u(11, 50)) else out_comb
    out_comb = w51 if (addr == u(11, 51)) else out_comb
    out_comb = w52 if (addr == u(11, 52)) else out_comb
    out_comb = w53 if (addr == u(11, 53)) else out_comb
    out_comb = w54 if (addr == u(11, 54)) else out_comb
    out_comb = w55 if (addr == u(11, 55)) else out_comb
    out_comb = w56 if (addr == u(11, 56)) else out_comb
    out_comb = w57 if (addr == u(11, 57)) else out_comb
    out_comb = w58 if (addr == u(11, 58)) else out_comb
    out_comb = w59 if (addr == u(11, 59)) else out_comb
    out_comb = w60 if (addr == u(11, 60)) else out_comb
    out_comb = w61 if (addr == u(11, 61)) else out_comb
    out_comb = w62 if (addr == u(11, 62)) else out_comb
    out_comb = w63 if (addr == u(11, 63)) else out_comb
    insn_out.set(out_comb)
