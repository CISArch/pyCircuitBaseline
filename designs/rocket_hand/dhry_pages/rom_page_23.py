# ROM page 23
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_23(m: Circuit, addr, insn_out):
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
    out_comb = w1 if (addr == u(11, 1473)) else out_comb
    out_comb = w2 if (addr == u(11, 1474)) else out_comb
    out_comb = w3 if (addr == u(11, 1475)) else out_comb
    out_comb = w4 if (addr == u(11, 1476)) else out_comb
    out_comb = w5 if (addr == u(11, 1477)) else out_comb
    out_comb = w6 if (addr == u(11, 1478)) else out_comb
    out_comb = w7 if (addr == u(11, 1479)) else out_comb
    out_comb = w8 if (addr == u(11, 1480)) else out_comb
    out_comb = w9 if (addr == u(11, 1481)) else out_comb
    out_comb = w10 if (addr == u(11, 1482)) else out_comb
    out_comb = w11 if (addr == u(11, 1483)) else out_comb
    out_comb = w12 if (addr == u(11, 1484)) else out_comb
    out_comb = w13 if (addr == u(11, 1485)) else out_comb
    out_comb = w14 if (addr == u(11, 1486)) else out_comb
    out_comb = w15 if (addr == u(11, 1487)) else out_comb
    out_comb = w16 if (addr == u(11, 1488)) else out_comb
    out_comb = w17 if (addr == u(11, 1489)) else out_comb
    out_comb = w18 if (addr == u(11, 1490)) else out_comb
    out_comb = w19 if (addr == u(11, 1491)) else out_comb
    out_comb = w20 if (addr == u(11, 1492)) else out_comb
    out_comb = w21 if (addr == u(11, 1493)) else out_comb
    out_comb = w22 if (addr == u(11, 1494)) else out_comb
    out_comb = w23 if (addr == u(11, 1495)) else out_comb
    out_comb = w24 if (addr == u(11, 1496)) else out_comb
    out_comb = w25 if (addr == u(11, 1497)) else out_comb
    out_comb = w26 if (addr == u(11, 1498)) else out_comb
    out_comb = w27 if (addr == u(11, 1499)) else out_comb
    out_comb = w28 if (addr == u(11, 1500)) else out_comb
    out_comb = w29 if (addr == u(11, 1501)) else out_comb
    out_comb = w30 if (addr == u(11, 1502)) else out_comb
    out_comb = w31 if (addr == u(11, 1503)) else out_comb
    out_comb = w32 if (addr == u(11, 1504)) else out_comb
    out_comb = w33 if (addr == u(11, 1505)) else out_comb
    out_comb = w34 if (addr == u(11, 1506)) else out_comb
    out_comb = w35 if (addr == u(11, 1507)) else out_comb
    out_comb = w36 if (addr == u(11, 1508)) else out_comb
    out_comb = w37 if (addr == u(11, 1509)) else out_comb
    out_comb = w38 if (addr == u(11, 1510)) else out_comb
    out_comb = w39 if (addr == u(11, 1511)) else out_comb
    out_comb = w40 if (addr == u(11, 1512)) else out_comb
    out_comb = w41 if (addr == u(11, 1513)) else out_comb
    out_comb = w42 if (addr == u(11, 1514)) else out_comb
    out_comb = w43 if (addr == u(11, 1515)) else out_comb
    out_comb = w44 if (addr == u(11, 1516)) else out_comb
    out_comb = w45 if (addr == u(11, 1517)) else out_comb
    out_comb = w46 if (addr == u(11, 1518)) else out_comb
    out_comb = w47 if (addr == u(11, 1519)) else out_comb
    out_comb = w48 if (addr == u(11, 1520)) else out_comb
    out_comb = w49 if (addr == u(11, 1521)) else out_comb
    out_comb = w50 if (addr == u(11, 1522)) else out_comb
    out_comb = w51 if (addr == u(11, 1523)) else out_comb
    out_comb = w52 if (addr == u(11, 1524)) else out_comb
    out_comb = w53 if (addr == u(11, 1525)) else out_comb
    out_comb = w54 if (addr == u(11, 1526)) else out_comb
    out_comb = w55 if (addr == u(11, 1527)) else out_comb
    out_comb = w56 if (addr == u(11, 1528)) else out_comb
    out_comb = w57 if (addr == u(11, 1529)) else out_comb
    out_comb = w58 if (addr == u(11, 1530)) else out_comb
    out_comb = w59 if (addr == u(11, 1531)) else out_comb
    out_comb = w60 if (addr == u(11, 1532)) else out_comb
    out_comb = w61 if (addr == u(11, 1533)) else out_comb
    out_comb = w62 if (addr == u(11, 1534)) else out_comb
    out_comb = w63 if (addr == u(11, 1535)) else out_comb
    insn_out.set(out_comb)
