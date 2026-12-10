# ROM page 25
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_25(m: Circuit, addr, insn_out):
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
    out_comb = w1 if (addr == u(11, 1601)) else out_comb
    out_comb = w2 if (addr == u(11, 1602)) else out_comb
    out_comb = w3 if (addr == u(11, 1603)) else out_comb
    out_comb = w4 if (addr == u(11, 1604)) else out_comb
    out_comb = w5 if (addr == u(11, 1605)) else out_comb
    out_comb = w6 if (addr == u(11, 1606)) else out_comb
    out_comb = w7 if (addr == u(11, 1607)) else out_comb
    out_comb = w8 if (addr == u(11, 1608)) else out_comb
    out_comb = w9 if (addr == u(11, 1609)) else out_comb
    out_comb = w10 if (addr == u(11, 1610)) else out_comb
    out_comb = w11 if (addr == u(11, 1611)) else out_comb
    out_comb = w12 if (addr == u(11, 1612)) else out_comb
    out_comb = w13 if (addr == u(11, 1613)) else out_comb
    out_comb = w14 if (addr == u(11, 1614)) else out_comb
    out_comb = w15 if (addr == u(11, 1615)) else out_comb
    out_comb = w16 if (addr == u(11, 1616)) else out_comb
    out_comb = w17 if (addr == u(11, 1617)) else out_comb
    out_comb = w18 if (addr == u(11, 1618)) else out_comb
    out_comb = w19 if (addr == u(11, 1619)) else out_comb
    out_comb = w20 if (addr == u(11, 1620)) else out_comb
    out_comb = w21 if (addr == u(11, 1621)) else out_comb
    out_comb = w22 if (addr == u(11, 1622)) else out_comb
    out_comb = w23 if (addr == u(11, 1623)) else out_comb
    out_comb = w24 if (addr == u(11, 1624)) else out_comb
    out_comb = w25 if (addr == u(11, 1625)) else out_comb
    out_comb = w26 if (addr == u(11, 1626)) else out_comb
    out_comb = w27 if (addr == u(11, 1627)) else out_comb
    out_comb = w28 if (addr == u(11, 1628)) else out_comb
    out_comb = w29 if (addr == u(11, 1629)) else out_comb
    out_comb = w30 if (addr == u(11, 1630)) else out_comb
    out_comb = w31 if (addr == u(11, 1631)) else out_comb
    out_comb = w32 if (addr == u(11, 1632)) else out_comb
    out_comb = w33 if (addr == u(11, 1633)) else out_comb
    out_comb = w34 if (addr == u(11, 1634)) else out_comb
    out_comb = w35 if (addr == u(11, 1635)) else out_comb
    out_comb = w36 if (addr == u(11, 1636)) else out_comb
    out_comb = w37 if (addr == u(11, 1637)) else out_comb
    out_comb = w38 if (addr == u(11, 1638)) else out_comb
    out_comb = w39 if (addr == u(11, 1639)) else out_comb
    out_comb = w40 if (addr == u(11, 1640)) else out_comb
    out_comb = w41 if (addr == u(11, 1641)) else out_comb
    out_comb = w42 if (addr == u(11, 1642)) else out_comb
    out_comb = w43 if (addr == u(11, 1643)) else out_comb
    out_comb = w44 if (addr == u(11, 1644)) else out_comb
    out_comb = w45 if (addr == u(11, 1645)) else out_comb
    out_comb = w46 if (addr == u(11, 1646)) else out_comb
    out_comb = w47 if (addr == u(11, 1647)) else out_comb
    out_comb = w48 if (addr == u(11, 1648)) else out_comb
    out_comb = w49 if (addr == u(11, 1649)) else out_comb
    out_comb = w50 if (addr == u(11, 1650)) else out_comb
    out_comb = w51 if (addr == u(11, 1651)) else out_comb
    out_comb = w52 if (addr == u(11, 1652)) else out_comb
    out_comb = w53 if (addr == u(11, 1653)) else out_comb
    out_comb = w54 if (addr == u(11, 1654)) else out_comb
    out_comb = w55 if (addr == u(11, 1655)) else out_comb
    out_comb = w56 if (addr == u(11, 1656)) else out_comb
    out_comb = w57 if (addr == u(11, 1657)) else out_comb
    out_comb = w58 if (addr == u(11, 1658)) else out_comb
    out_comb = w59 if (addr == u(11, 1659)) else out_comb
    out_comb = w60 if (addr == u(11, 1660)) else out_comb
    out_comb = w61 if (addr == u(11, 1661)) else out_comb
    out_comb = w62 if (addr == u(11, 1662)) else out_comb
    out_comb = w63 if (addr == u(11, 1663)) else out_comb
    insn_out.set(out_comb)
