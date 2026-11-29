#!/usr/bin/env python3
# RISC-V RV64I 指令参考编码器（生成 comb ROM 常量，避免手工编码错误）
M32 = 0xFFFFFFFF


def addi(rd, rs1, imm):
    return (((imm & 0xFFF) << 20) | (rs1 << 15) | (0 << 12) | (rd << 7) | 0x13) & M32


def add(rd, rs1, rs2):
    return ((0x00 << 25) | (rs2 << 20) | (rs1 << 15) | (0 << 12) | (rd << 7) | 0x33) & M32


def lui(rd, imm20):
    return (((imm20 & 0xFFFFF) << 12) | (rd << 7) | 0x37) & M32


def sd(rs2, rs1, imm):
    imm &= 0xFFF
    return ((((imm >> 5) & 0x7F) << 25) | (rs2 << 20) | (rs1 << 15) | (3 << 12) | ((imm & 0x1F) << 7) | 0x23) & M32


def ld(rd, rs1, imm):
    imm &= 0xFFF
    return ((imm << 20) | (rs1 << 15) | (3 << 12) | (rd << 7) | 0x03) & M32


def beq(rs1, rs2, off):
    return _br(rs1, rs2, off, 0)


def bne(rs1, rs2, off):
    return _br(rs1, rs2, off, 1)


def blt(rs1, rs2, off):
    return _br(rs1, rs2, off, 4)


def bge(rs1, rs2, off):
    return _br(rs1, rs2, off, 5)


def _br(rs1, rs2, off, f3):
    o = off & 0x1FFF
    b12 = (o >> 12) & 1
    b11 = (o >> 11) & 1
    b105 = (o >> 5) & 0x3F
    b41 = (o >> 1) & 0xF
    return ((b12 << 31) | (b105 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (b41 << 8) | (b11 << 7) | 0x63) & M32


def jal(rd, off):
    o = off & 0x1FFFFF
    b20 = (o >> 20) & 1
    b1912 = (o >> 12) & 0xFF
    b11 = (o >> 11) & 1
    b101 = (o >> 1) & 0x3FF
    return ((b20 << 31) | (b101 << 21) | (b11 << 20) | (b1912 << 12) | (rd << 7) | 0x6F) & M32


def nop():
    return addi(0, 0, 0)




def _rtype(f7, rs2, rs1, f3, rd):
    return (((f7 & 0x7F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | 0x33) & M32


def sub(rd, rs1, rs2):
    return _rtype(0x20, rs2, rs1, 0, rd)


def sll(rd, rs1, rs2):
    return _rtype(0x00, rs2, rs1, 1, rd)


def slt(rd, rs1, rs2):
    return _rtype(0x00, rs2, rs1, 2, rd)


def sltu(rd, rs1, rs2):
    return _rtype(0x00, rs2, rs1, 3, rd)


def xor_(rd, rs1, rs2):
    return _rtype(0x00, rs2, rs1, 4, rd)


def srl(rd, rs1, rs2):
    return _rtype(0x00, rs2, rs1, 5, rd)


def or_(rd, rs1, rs2):
    return _rtype(0x00, rs2, rs1, 6, rd)


def and_(rd, rs1, rs2):
    return _rtype(0x00, rs2, rs1, 7, rd)


def sw(rs2, rs1, imm):
    imm &= 0xFFF
    return ((((imm >> 5) & 0x7F) << 25) | (rs2 << 20) | (rs1 << 15) | (2 << 12) | ((imm & 0x1F) << 7) | 0x23) & M32



def slli(rd, rs1, sh):
    return (((0x00 & 0x7F) << 26) | ((sh & 0x3F) << 20) | (rs1 << 15) | (1 << 12) | (rd << 7) | 0x13) & M32


def srli(rd, rs1, sh):
    return (((0x10 & 0x7F) << 26) | ((sh & 0x3F) << 20) | (rs1 << 15) | (5 << 12) | (rd << 7) | 0x13) & M32

if __name__ == "__main__":
    # smoke1 验证：与此前手写对照
    assert addi(1, 0, 5) == 0x00500093, hex(addi(1, 0, 5))
    assert addi(2, 0, 7) == 0x00700113, hex(addi(2, 0, 7))
    assert add(3, 1, 2) == 0x002081B3, hex(add(3, 1, 2))
    assert lui(4, 0x80000) == 0x80000237, hex(lui(4, 0x80000))
    assert sd(3, 4, 128) == 0x08323023, hex(sd(3, 4, 128))
    assert ld(10, 4, 128) == 0x08023503, hex(ld(10, 4, 128))
    assert jal(0, 0) == 0x0000006F, hex(jal(0, 0))
    # smoke2
    print("addi x2,x2,1 =", hex(addi(2, 2, 1)))
    print("blt x2,x1,-8 =", hex(blt(2, 1, -8)))
    print("sd x2,128(x0) =", hex(sd(2, 0, 128)))
    print("ld x10,128(x0) =", hex(ld(10, 0, 128)))
    print("addi x2,x0,0 =", hex(addi(2, 0, 0)))
    print("ALL SMOKE1 ENCODINGS VERIFIED")
