# ROM page 1
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_1(m: Circuit, addr, insn_out):
    clk = m.clock("clk")
    rst = m.reset("rst")
    w0 = u(32, 0x170000EF)
    w1 = u(32, 0x00040593)
    w2 = u(32, 0x00C48513)
    w3 = u(32, 0x148000EF)
    w4 = u(32, 0x0164A423)
    w5 = u(32, 0x0164A623)
    w6 = u(32, 0xFFFA8A9B)
    w7 = u(32, 0x0C0A8663)
    w8 = u(32, 0x01AD8023)
    w9 = u(32, 0x00F14783)
    w10 = u(32, 0x00FC8023)
    w11 = u(32, 0x017C0023)
    w12 = u(32, 0x013A2023)
    w13 = u(32, 0x013A2223)
    w14 = u(32, 0x060A2C23)
    w15 = u(32, 0x00092023)
    w16 = u(32, 0x00092223)
    w17 = u(32, 0xFFC92783)
    w18 = u(32, 0x0017879B)
    w19 = u(32, 0xFEF92E23)
    w20 = u(32, 0x00009797)
    w21 = u(32, 0xEF37A823)
    w22 = u(32, 0x00008417)
    w23 = u(32, 0xED043403)
    w24 = u(32, 0x00043483)
    w25 = u(32, 0x00843603)
    w26 = u(32, 0x01043683)
    w27 = u(32, 0x01843703)
    w28 = u(32, 0x02043783)
    w29 = u(32, 0x0094B023)
    w30 = u(32, 0x00C4B423)
    w31 = u(32, 0x00D4B823)
    w32 = u(32, 0x00E4BC23)
    w33 = u(32, 0x02F4B023)
    w34 = u(32, 0x02843783)
    w35 = u(32, 0x02F4B423)
    w36 = u(32, 0x00008797)
    w37 = u(32, 0xEA07A783)
    w38 = u(32, 0xF4079AE3)
    w39 = u(32, 0x00043783)
    w40 = u(32, 0x00843583)
    w41 = u(32, 0x01043603)
    w42 = u(32, 0x01843683)
    w43 = u(32, 0x02043703)
    w44 = u(32, 0x00F7B023)
    w45 = u(32, 0x00B7B423)
    w46 = u(32, 0x00C7B823)
    w47 = u(32, 0x00D7BC23)
    w48 = u(32, 0x02E7B023)
    w49 = u(32, 0x02843703)
    w50 = u(32, 0x02E7B423)
    w51 = u(32, 0x00043783)
    w52 = u(32, 0x00F4B023)
    w53 = u(32, 0x00008797)
    w54 = u(32, 0xE547B783)
    w55 = u(32, 0x01100713)
    w56 = u(32, 0x00E7A623)
    w57 = u(32, 0xF09FF06F)
    w58 = u(32, 0x100017B7)
    w59 = u(32, 0x00379793)
    w60 = u(32, 0xD09E2737)
    w61 = u(32, 0x01170713)
    w62 = u(32, 0xF0E7A023)
    w63 = u(32, 0x06400713)
    out_comb = w0
    out_comb = w1 if (addr == u(11, 65)) else out_comb
    out_comb = w2 if (addr == u(11, 66)) else out_comb
    out_comb = w3 if (addr == u(11, 67)) else out_comb
    out_comb = w4 if (addr == u(11, 68)) else out_comb
    out_comb = w5 if (addr == u(11, 69)) else out_comb
    out_comb = w6 if (addr == u(11, 70)) else out_comb
    out_comb = w7 if (addr == u(11, 71)) else out_comb
    out_comb = w8 if (addr == u(11, 72)) else out_comb
    out_comb = w9 if (addr == u(11, 73)) else out_comb
    out_comb = w10 if (addr == u(11, 74)) else out_comb
    out_comb = w11 if (addr == u(11, 75)) else out_comb
    out_comb = w12 if (addr == u(11, 76)) else out_comb
    out_comb = w13 if (addr == u(11, 77)) else out_comb
    out_comb = w14 if (addr == u(11, 78)) else out_comb
    out_comb = w15 if (addr == u(11, 79)) else out_comb
    out_comb = w16 if (addr == u(11, 80)) else out_comb
    out_comb = w17 if (addr == u(11, 81)) else out_comb
    out_comb = w18 if (addr == u(11, 82)) else out_comb
    out_comb = w19 if (addr == u(11, 83)) else out_comb
    out_comb = w20 if (addr == u(11, 84)) else out_comb
    out_comb = w21 if (addr == u(11, 85)) else out_comb
    out_comb = w22 if (addr == u(11, 86)) else out_comb
    out_comb = w23 if (addr == u(11, 87)) else out_comb
    out_comb = w24 if (addr == u(11, 88)) else out_comb
    out_comb = w25 if (addr == u(11, 89)) else out_comb
    out_comb = w26 if (addr == u(11, 90)) else out_comb
    out_comb = w27 if (addr == u(11, 91)) else out_comb
    out_comb = w28 if (addr == u(11, 92)) else out_comb
    out_comb = w29 if (addr == u(11, 93)) else out_comb
    out_comb = w30 if (addr == u(11, 94)) else out_comb
    out_comb = w31 if (addr == u(11, 95)) else out_comb
    out_comb = w32 if (addr == u(11, 96)) else out_comb
    out_comb = w33 if (addr == u(11, 97)) else out_comb
    out_comb = w34 if (addr == u(11, 98)) else out_comb
    out_comb = w35 if (addr == u(11, 99)) else out_comb
    out_comb = w36 if (addr == u(11, 100)) else out_comb
    out_comb = w37 if (addr == u(11, 101)) else out_comb
    out_comb = w38 if (addr == u(11, 102)) else out_comb
    out_comb = w39 if (addr == u(11, 103)) else out_comb
    out_comb = w40 if (addr == u(11, 104)) else out_comb
    out_comb = w41 if (addr == u(11, 105)) else out_comb
    out_comb = w42 if (addr == u(11, 106)) else out_comb
    out_comb = w43 if (addr == u(11, 107)) else out_comb
    out_comb = w44 if (addr == u(11, 108)) else out_comb
    out_comb = w45 if (addr == u(11, 109)) else out_comb
    out_comb = w46 if (addr == u(11, 110)) else out_comb
    out_comb = w47 if (addr == u(11, 111)) else out_comb
    out_comb = w48 if (addr == u(11, 112)) else out_comb
    out_comb = w49 if (addr == u(11, 113)) else out_comb
    out_comb = w50 if (addr == u(11, 114)) else out_comb
    out_comb = w51 if (addr == u(11, 115)) else out_comb
    out_comb = w52 if (addr == u(11, 116)) else out_comb
    out_comb = w53 if (addr == u(11, 117)) else out_comb
    out_comb = w54 if (addr == u(11, 118)) else out_comb
    out_comb = w55 if (addr == u(11, 119)) else out_comb
    out_comb = w56 if (addr == u(11, 120)) else out_comb
    out_comb = w57 if (addr == u(11, 121)) else out_comb
    out_comb = w58 if (addr == u(11, 122)) else out_comb
    out_comb = w59 if (addr == u(11, 123)) else out_comb
    out_comb = w60 if (addr == u(11, 124)) else out_comb
    out_comb = w61 if (addr == u(11, 125)) else out_comb
    out_comb = w62 if (addr == u(11, 126)) else out_comb
    out_comb = w63 if (addr == u(11, 127)) else out_comb
    insn_out.set(out_comb)
