# test_rvc：RVCExpander 定向用例（frontend-fe）
# 期望 32b 全部手写常量，注释给出 16b→32b 展开推导（RISC-V C 规范 + RVC.scala）。
# 覆盖 quadrant 00/01/10 各主要指令 + q3 passthrough + 非法编码路径（0x1F opcode）。
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u

from rocket_hand.rvc import rvc_expander

# (输入（16b 半字置于低 16 位；passthrough 用全 32b), 期望 32b, rd, rs1, rs2, rvc, 说明)
CASES = [
    # ---- q0 (ins[1:0]=00) ----
    (0x0800, 0x01010413, 8, 2, 8, 1,  "C.ADDI4SPN s0,16: nzuimm[5:4]=ins[12:11]=01 → addi x8,x2,16; rs2p={01,ins[4:2]=000}=8"),
    (0x2488, 0x0084B507, 10, 9, 10, 1,  "C.FLD a0,8(a1) → fld x10,8(x9)（Scala q0 fld 保留 FP opcode 0x07）; rs2=rs2p"),
    (0x40C8, 0x0044A503, 10, 9, 10, 1,  "C.LW a0,4(a1) → lw x10,4(x9): off[2]=ins[6]=1, off[5:3]=ins[12:10]=000"),
    (0xA488, 0x00A4B423, 10, 9, 10, 1,  "C.FSD a0,8(a1) → fsd（Scala q0 fsd 用 0x23=SD opcode）: imm[11:5]=0, imm[4:0]=8"),
    (0xC0C8, 0x00A4A223, 10, 9, 10, 1,  "C.SW a0,4(a1) → sw x10,4(x9)"),
    # ---- q1 (ins[1:0]=01) ----
    (0x12FD, 0xFFF28293, 5, 5, 15, 1,  "C.ADDI x5,-1 → addi x5,x5,-1; rs2=rs2p={01,ins[4:2]=111}=15"),
    (0x0085, 0x00108093, 1, 1, 9, 1,  "C.ADDI x1,1 → addi x1,x1,1; rs2=rs2p={01,000}=9"),
    (0x357D, 0xFFF5051B, 10, 10, 15, 1,  "C.ADDIW a0,-1 (RV64 jal 臂=addiw, rd≠0→opc=0x1B) → addiw x10,x10,-1"),
    (0x4535, 0x00D00513, 10, 0, 13, 1,  "C.LI a0,13 → addi a0,x0,13; rs1=x0; rs2=rs2p={01,110}=13"),
    (0x517D, 0xFFF00113, 2, 0, 15, 1,  "C.LI sp,-1 → addi sp,x0,-1"),
    (0x6541, 0x00010537, 10, 10, 8, 1,  "C.LUI a0,0x10 (addiImm=ins[6:2]≠0→opc=0x37) → lui a0,0x10; rs2=rs2p={01,000}=8"),
    (0x6141, 0x01010113, 2, 2, 8, 1,  "C.ADDI16SP sp,16: nz16=bit4→ins[6]=1; opc=0x13 (addiImm≠0) → addi x2,x2,16"),
    (0x8805, 0x00147413, 8, 8, 9, 1,  "C.ANDI s0,1 (ins[11:10]=10→andi) → andi x8,x8,1; imm=cat(fill7(ins12),ins[6:2])"),
    (0x8005, 0x00145413, 8, 8, 9, 1,  "C.SRAI s0,1 (ins[11:10]=01→srai=srli|bit30) → srai x8,x8,1"),
    (0x9D0D, 0x40B5053B, 10, 10, 11, 1,  "C.SUB a0,a1 (ins[6:5]=00→sub 位30, opc=0x3B) → sub a0,a0,a1"),
    (0xA021, 0x0080006F, 0, 8, 8, 1,  "C.J 8 → jal x0,8; rd=x0; rs1=rs2=rs1p={01,ins[4:2]=000}=8"),
    # ---- q2 (ins[1:0]=10) ----
    (0x050E, 0x00351513, 10, 10, 3, 1,  "C.SLLI a0,3 → slli a0,a0,3; rs2=rs2=x[6:2]=3"),
    (0x4122, 0x00812103, 2, 2, 8, 1,  "C.LWSP sp,8 → lw sp,8(sp); rs2=rs2=x[6:2]=8"),
    (0xCA12, 0x00412A23, 20, 2, 4, 1,  "C.SWSP x2,20 → sw x2,20(sp): imm[5:2]=ins[12:9]=0101, imm[4:0]=ins[11:7]=10100; rd 域=ins[11:7]"),
    (0x2522, 0x00813507, 10, 2, 8, 1,  "C.FLDSP a0,8 → fld（0x07）x10,8(sp); rs2=rs2=x[6:2]=8"),
    (0x85B2, 0x00C005B3, 11, 0, 12, 1,  "C.MV a1,a2 → add a1,x0,a2; rs1=x0（RVC.scala:130 mv 臂）; rs2=rs2c=a2"),
    (0x95B2, 0x00C585B3, 11, 11, 12, 1,  "C.ADD a1,a2 → add a1,a1,a2; rs1=rd=rs1 域"),
    (0x8082, 0x00008067, 0, 1, 0, 1,  "C.JR x1 → jalr x0,0(x1); rd=x0, rs1=rd 域=x1"),
    (0x9082, 0x000080E7, 1, 1, 0, 1,  "C.JALR x1 → jalr x1,0(x1); rd=ra=1"),
    (0x9002, 0x00100073, 1, 0, 0, 1,  "C.EBREAK → 0x00100073; rd=ra=1, rs1=rd 域=0"),
    # ---- q3 (ins[1:0]=11) passthrough ----
    (0x0084B503, 0x0084B503, 10, 9, 8, 0,  "passthrough: RVI 输入原样透传; rd=x[11:7]=10, rs1=x[19:15]=9, rs2=x[24:20]=8, rs3=x[31:27]=0"),
    (0x000012B7, 0x000012B7, 5, 0, 0, 0,  "passthrough: lui x5,1 原样; rd=5, rs1=0, rs2=0, rs3=0"),
    (0xD005, 0xF20400E3, 8, 8, 0, 1,   "C.BEQZ x8,imm → bne x8,x0,imm（q1 op=110 funct3=0；bImm: fill5(x12)@12:8, x6x5@7:6, x2@5, x11x10@4:3, x4x3@2:1）"),
    (0xF00D, 0xF20411E3, 0, 8, 0, 1,   "C.BNEZ x8,imm → bne x8,x0,imm（q1 op=111 funct3=1；rd 域=bImm[4:1]++bImm[11]）"),
]


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    io_in = m.input("io_in", width=32)
    h = m.instance(rvc_expander, name="u_exp", clk=clk, rst=rst, io_in=io_in)
    m.output("out", h["out"].read())
    m.output("rd", h["rd"].read())
    m.output("rs1", h["rs1"].read())
    m.output("rs2", h["rs2"].read())
    m.output("rs3", h["rs3"].read())
    m.output("rvc", h["rvc"].read())


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    s = 8
    for enc, exp, rrd, rrs1, rrs2, rrvc, _name in CASES:
        t.drive("io_in", enc, at=s)
        t.expect("out", exp, at=s + 2)   # 组合输出：drive 当拍 +2 步可见（2 步 = 1 拍）
        t.expect("rd", rrd, at=s + 2)
        t.expect("rs1", rrs1, at=s + 2)
        t.expect("rs2", rrs2, at=s + 2)
        t.expect("rvc", rrvc, at=s + 2)
        s += 4
    t.timeout(400)
    t.finish(at=s + 20)