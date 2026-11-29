# ROM page 9
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_9(m: Circuit, addr, insn_out):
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
    out_comb = w1 if (addr == u(11, 577)) else out_comb
    out_comb = w2 if (addr == u(11, 578)) else out_comb
    out_comb = w3 if (addr == u(11, 579)) else out_comb
    out_comb = w4 if (addr == u(11, 580)) else out_comb
    out_comb = w5 if (addr == u(11, 581)) else out_comb
    out_comb = w6 if (addr == u(11, 582)) else out_comb
    out_comb = w7 if (addr == u(11, 583)) else out_comb
    out_comb = w8 if (addr == u(11, 584)) else out_comb
    out_comb = w9 if (addr == u(11, 585)) else out_comb
    out_comb = w10 if (addr == u(11, 586)) else out_comb
    out_comb = w11 if (addr == u(11, 587)) else out_comb
    out_comb = w12 if (addr == u(11, 588)) else out_comb
    out_comb = w13 if (addr == u(11, 589)) else out_comb
    out_comb = w14 if (addr == u(11, 590)) else out_comb
    out_comb = w15 if (addr == u(11, 591)) else out_comb
    out_comb = w16 if (addr == u(11, 592)) else out_comb
    out_comb = w17 if (addr == u(11, 593)) else out_comb
    out_comb = w18 if (addr == u(11, 594)) else out_comb
    out_comb = w19 if (addr == u(11, 595)) else out_comb
    out_comb = w20 if (addr == u(11, 596)) else out_comb
    out_comb = w21 if (addr == u(11, 597)) else out_comb
    out_comb = w22 if (addr == u(11, 598)) else out_comb
    out_comb = w23 if (addr == u(11, 599)) else out_comb
    out_comb = w24 if (addr == u(11, 600)) else out_comb
    out_comb = w25 if (addr == u(11, 601)) else out_comb
    out_comb = w26 if (addr == u(11, 602)) else out_comb
    out_comb = w27 if (addr == u(11, 603)) else out_comb
    out_comb = w28 if (addr == u(11, 604)) else out_comb
    out_comb = w29 if (addr == u(11, 605)) else out_comb
    out_comb = w30 if (addr == u(11, 606)) else out_comb
    out_comb = w31 if (addr == u(11, 607)) else out_comb
    out_comb = w32 if (addr == u(11, 608)) else out_comb
    out_comb = w33 if (addr == u(11, 609)) else out_comb
    out_comb = w34 if (addr == u(11, 610)) else out_comb
    out_comb = w35 if (addr == u(11, 611)) else out_comb
    out_comb = w36 if (addr == u(11, 612)) else out_comb
    out_comb = w37 if (addr == u(11, 613)) else out_comb
    out_comb = w38 if (addr == u(11, 614)) else out_comb
    out_comb = w39 if (addr == u(11, 615)) else out_comb
    out_comb = w40 if (addr == u(11, 616)) else out_comb
    out_comb = w41 if (addr == u(11, 617)) else out_comb
    out_comb = w42 if (addr == u(11, 618)) else out_comb
    out_comb = w43 if (addr == u(11, 619)) else out_comb
    out_comb = w44 if (addr == u(11, 620)) else out_comb
    out_comb = w45 if (addr == u(11, 621)) else out_comb
    out_comb = w46 if (addr == u(11, 622)) else out_comb
    out_comb = w47 if (addr == u(11, 623)) else out_comb
    out_comb = w48 if (addr == u(11, 624)) else out_comb
    out_comb = w49 if (addr == u(11, 625)) else out_comb
    out_comb = w50 if (addr == u(11, 626)) else out_comb
    out_comb = w51 if (addr == u(11, 627)) else out_comb
    out_comb = w52 if (addr == u(11, 628)) else out_comb
    out_comb = w53 if (addr == u(11, 629)) else out_comb
    out_comb = w54 if (addr == u(11, 630)) else out_comb
    out_comb = w55 if (addr == u(11, 631)) else out_comb
    out_comb = w56 if (addr == u(11, 632)) else out_comb
    out_comb = w57 if (addr == u(11, 633)) else out_comb
    out_comb = w58 if (addr == u(11, 634)) else out_comb
    out_comb = w59 if (addr == u(11, 635)) else out_comb
    out_comb = w60 if (addr == u(11, 636)) else out_comb
    out_comb = w61 if (addr == u(11, 637)) else out_comb
    out_comb = w62 if (addr == u(11, 638)) else out_comb
    out_comb = w63 if (addr == u(11, 639)) else out_comb
    insn_out.set(out_comb)
