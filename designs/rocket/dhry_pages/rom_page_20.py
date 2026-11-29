# ROM page 20
from __future__ import annotations
from pycircuit import Circuit, module, u

@module
def rom_page_20(m: Circuit, addr, insn_out):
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
    out_comb = w1 if (addr == u(11, 1281)) else out_comb
    out_comb = w2 if (addr == u(11, 1282)) else out_comb
    out_comb = w3 if (addr == u(11, 1283)) else out_comb
    out_comb = w4 if (addr == u(11, 1284)) else out_comb
    out_comb = w5 if (addr == u(11, 1285)) else out_comb
    out_comb = w6 if (addr == u(11, 1286)) else out_comb
    out_comb = w7 if (addr == u(11, 1287)) else out_comb
    out_comb = w8 if (addr == u(11, 1288)) else out_comb
    out_comb = w9 if (addr == u(11, 1289)) else out_comb
    out_comb = w10 if (addr == u(11, 1290)) else out_comb
    out_comb = w11 if (addr == u(11, 1291)) else out_comb
    out_comb = w12 if (addr == u(11, 1292)) else out_comb
    out_comb = w13 if (addr == u(11, 1293)) else out_comb
    out_comb = w14 if (addr == u(11, 1294)) else out_comb
    out_comb = w15 if (addr == u(11, 1295)) else out_comb
    out_comb = w16 if (addr == u(11, 1296)) else out_comb
    out_comb = w17 if (addr == u(11, 1297)) else out_comb
    out_comb = w18 if (addr == u(11, 1298)) else out_comb
    out_comb = w19 if (addr == u(11, 1299)) else out_comb
    out_comb = w20 if (addr == u(11, 1300)) else out_comb
    out_comb = w21 if (addr == u(11, 1301)) else out_comb
    out_comb = w22 if (addr == u(11, 1302)) else out_comb
    out_comb = w23 if (addr == u(11, 1303)) else out_comb
    out_comb = w24 if (addr == u(11, 1304)) else out_comb
    out_comb = w25 if (addr == u(11, 1305)) else out_comb
    out_comb = w26 if (addr == u(11, 1306)) else out_comb
    out_comb = w27 if (addr == u(11, 1307)) else out_comb
    out_comb = w28 if (addr == u(11, 1308)) else out_comb
    out_comb = w29 if (addr == u(11, 1309)) else out_comb
    out_comb = w30 if (addr == u(11, 1310)) else out_comb
    out_comb = w31 if (addr == u(11, 1311)) else out_comb
    out_comb = w32 if (addr == u(11, 1312)) else out_comb
    out_comb = w33 if (addr == u(11, 1313)) else out_comb
    out_comb = w34 if (addr == u(11, 1314)) else out_comb
    out_comb = w35 if (addr == u(11, 1315)) else out_comb
    out_comb = w36 if (addr == u(11, 1316)) else out_comb
    out_comb = w37 if (addr == u(11, 1317)) else out_comb
    out_comb = w38 if (addr == u(11, 1318)) else out_comb
    out_comb = w39 if (addr == u(11, 1319)) else out_comb
    out_comb = w40 if (addr == u(11, 1320)) else out_comb
    out_comb = w41 if (addr == u(11, 1321)) else out_comb
    out_comb = w42 if (addr == u(11, 1322)) else out_comb
    out_comb = w43 if (addr == u(11, 1323)) else out_comb
    out_comb = w44 if (addr == u(11, 1324)) else out_comb
    out_comb = w45 if (addr == u(11, 1325)) else out_comb
    out_comb = w46 if (addr == u(11, 1326)) else out_comb
    out_comb = w47 if (addr == u(11, 1327)) else out_comb
    out_comb = w48 if (addr == u(11, 1328)) else out_comb
    out_comb = w49 if (addr == u(11, 1329)) else out_comb
    out_comb = w50 if (addr == u(11, 1330)) else out_comb
    out_comb = w51 if (addr == u(11, 1331)) else out_comb
    out_comb = w52 if (addr == u(11, 1332)) else out_comb
    out_comb = w53 if (addr == u(11, 1333)) else out_comb
    out_comb = w54 if (addr == u(11, 1334)) else out_comb
    out_comb = w55 if (addr == u(11, 1335)) else out_comb
    out_comb = w56 if (addr == u(11, 1336)) else out_comb
    out_comb = w57 if (addr == u(11, 1337)) else out_comb
    out_comb = w58 if (addr == u(11, 1338)) else out_comb
    out_comb = w59 if (addr == u(11, 1339)) else out_comb
    out_comb = w60 if (addr == u(11, 1340)) else out_comb
    out_comb = w61 if (addr == u(11, 1341)) else out_comb
    out_comb = w62 if (addr == u(11, 1342)) else out_comb
    out_comb = w63 if (addr == u(11, 1343)) else out_comb
    insn_out.set(out_comb)
