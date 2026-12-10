# ROM page 6
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_6(m: Circuit, addr, insn_out):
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
    out_comb = w1 if (addr == u(11, 385)) else out_comb
    out_comb = w2 if (addr == u(11, 386)) else out_comb
    out_comb = w3 if (addr == u(11, 387)) else out_comb
    out_comb = w4 if (addr == u(11, 388)) else out_comb
    out_comb = w5 if (addr == u(11, 389)) else out_comb
    out_comb = w6 if (addr == u(11, 390)) else out_comb
    out_comb = w7 if (addr == u(11, 391)) else out_comb
    out_comb = w8 if (addr == u(11, 392)) else out_comb
    out_comb = w9 if (addr == u(11, 393)) else out_comb
    out_comb = w10 if (addr == u(11, 394)) else out_comb
    out_comb = w11 if (addr == u(11, 395)) else out_comb
    out_comb = w12 if (addr == u(11, 396)) else out_comb
    out_comb = w13 if (addr == u(11, 397)) else out_comb
    out_comb = w14 if (addr == u(11, 398)) else out_comb
    out_comb = w15 if (addr == u(11, 399)) else out_comb
    out_comb = w16 if (addr == u(11, 400)) else out_comb
    out_comb = w17 if (addr == u(11, 401)) else out_comb
    out_comb = w18 if (addr == u(11, 402)) else out_comb
    out_comb = w19 if (addr == u(11, 403)) else out_comb
    out_comb = w20 if (addr == u(11, 404)) else out_comb
    out_comb = w21 if (addr == u(11, 405)) else out_comb
    out_comb = w22 if (addr == u(11, 406)) else out_comb
    out_comb = w23 if (addr == u(11, 407)) else out_comb
    out_comb = w24 if (addr == u(11, 408)) else out_comb
    out_comb = w25 if (addr == u(11, 409)) else out_comb
    out_comb = w26 if (addr == u(11, 410)) else out_comb
    out_comb = w27 if (addr == u(11, 411)) else out_comb
    out_comb = w28 if (addr == u(11, 412)) else out_comb
    out_comb = w29 if (addr == u(11, 413)) else out_comb
    out_comb = w30 if (addr == u(11, 414)) else out_comb
    out_comb = w31 if (addr == u(11, 415)) else out_comb
    out_comb = w32 if (addr == u(11, 416)) else out_comb
    out_comb = w33 if (addr == u(11, 417)) else out_comb
    out_comb = w34 if (addr == u(11, 418)) else out_comb
    out_comb = w35 if (addr == u(11, 419)) else out_comb
    out_comb = w36 if (addr == u(11, 420)) else out_comb
    out_comb = w37 if (addr == u(11, 421)) else out_comb
    out_comb = w38 if (addr == u(11, 422)) else out_comb
    out_comb = w39 if (addr == u(11, 423)) else out_comb
    out_comb = w40 if (addr == u(11, 424)) else out_comb
    out_comb = w41 if (addr == u(11, 425)) else out_comb
    out_comb = w42 if (addr == u(11, 426)) else out_comb
    out_comb = w43 if (addr == u(11, 427)) else out_comb
    out_comb = w44 if (addr == u(11, 428)) else out_comb
    out_comb = w45 if (addr == u(11, 429)) else out_comb
    out_comb = w46 if (addr == u(11, 430)) else out_comb
    out_comb = w47 if (addr == u(11, 431)) else out_comb
    out_comb = w48 if (addr == u(11, 432)) else out_comb
    out_comb = w49 if (addr == u(11, 433)) else out_comb
    out_comb = w50 if (addr == u(11, 434)) else out_comb
    out_comb = w51 if (addr == u(11, 435)) else out_comb
    out_comb = w52 if (addr == u(11, 436)) else out_comb
    out_comb = w53 if (addr == u(11, 437)) else out_comb
    out_comb = w54 if (addr == u(11, 438)) else out_comb
    out_comb = w55 if (addr == u(11, 439)) else out_comb
    out_comb = w56 if (addr == u(11, 440)) else out_comb
    out_comb = w57 if (addr == u(11, 441)) else out_comb
    out_comb = w58 if (addr == u(11, 442)) else out_comb
    out_comb = w59 if (addr == u(11, 443)) else out_comb
    out_comb = w60 if (addr == u(11, 444)) else out_comb
    out_comb = w61 if (addr == u(11, 445)) else out_comb
    out_comb = w62 if (addr == u(11, 446)) else out_comb
    out_comb = w63 if (addr == u(11, 447)) else out_comb
    insn_out.set(out_comb)
