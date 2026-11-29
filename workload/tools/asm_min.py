#!/usr/bin/env python3
"""最小 RV64IM 汇编器 + 平铺镜像生成（workload 专用；正式程序仍建议 clang）。
用法：python3 asm_min.py prog.asm out.img   （; 注释，标签，li/add/jal/sw 等子集）"""
import re, sys

REGS = {f"x{i}": i for i in range(32)}
for i, n in enumerate(["zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2", "s0", "s1",
                       "a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7",
                       "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11",
                       "t3", "t4", "t5", "t6"]):
    REGS[n] = i

def r(n): return REGS[n.strip()]
def imm(v): return int(v, 0)

def enc_r(op, rd, f3, rs1, rs2, f7): return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op
def enc_i(op, rd, f3, rs1, im): return ((im & 0xFFF) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op
def enc_s(op, f3, rs1, rs2, im): return (((im >> 5) & 0x7F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((im & 0x1F) << 7) | op
def enc_b(op, f3, rs1, rs2, im):
    return (((im >> 12) & 1) << 31) | (((im >> 5) & 0x3F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) |            (((im >> 1) & 0xF) << 8) | (((im >> 11) & 1) << 7) | op
def enc_u(op, rd, im): return ((im & 0xFFFFF) << 12) | (rd << 7) | op
def enc_j(op, rd, im):
    return (((im >> 20) & 1) << 31) | (((im >> 1) & 0x3FF) << 21) | (((im >> 11) & 1) << 20) |            (((im >> 12) & 0xFF) << 12) | (rd << 7) | op

BR = {"beq": 0, "bne": 1, "blt": 4, "bge": 5, "bltu": 6, "bgeu": 7}
OPX, OPI, OPL, OPS, OPB, OPU, OPJ, OPSYS = 0x33, 0x13, 0x03, 0x23, 0x63, 0x37, 0x6F, 0x73

def asm(lines, base=0x80000000):
    out, labels, pc = [], {}, 0
    for raw in lines:
        s = re.split(r"[;#]", raw)[0].strip()
        if not s: continue
        ml = re.match(r"^([A-Za-z_][\w]*):$", s)
        if ml: labels[ml.group(1)] = pc; continue
        out.append((pc, s)); pc += 4
    words = []
    for pc, s in out:
        t = s.split(None, 1)
        op = t[0].lower()
        args = [a.strip() for a in t[1].split(",")] if len(t) > 1 else []
        if op == "nop": words.append(enc_i(OPI, 0, 0, 0, 0))
        elif op == "li":
            rd, v = r(args[0]), imm(args[1])
            if -2048 <= v < 2048: words.append(enc_i(OPI, rd, 0, 0, v))
            else:
                hi = (v + 0x800) >> 12; lo = v - (hi << 12)
                if hi: words.append(enc_u(OPU, rd, hi & 0xFFFFF))
                words.append(enc_i(OPI, rd, 0, rd, lo & 0xFFF)) if (lo or hi == 0 or True) else None
        elif op in ("addi", "slti", "sltiu", "xori", "ori", "andi"):
            f3 = {0: 0, 2: 2, 3: 3, 4: 4, 6: 6, 7: 7}[{"addi": 0, "slti": 2, "sltiu": 3, "xori": 4, "ori": 6, "andi": 7}[op]]
            words.append(enc_i(OPI, r(args[0]), f3, r(args[1]), imm(args[2])))
        elif op in ("slli", "srli", "srai"):
            f3 = {"slli": 1, "srli": 5, "srai": 5}[op]
            f7 = 0 if op != "srai" else 0b0100000
            words.append(enc_r(OPX if False else OPI, r(args[0]), f3, r(args[1]), (f7 << 5) | imm(args[2]), 0))
        elif op in ("add", "sub", "and", "or", "xor", "slt", "sltu", "sll", "srl", "sra"):
            tbl = {"add": (0, 0), "sub": (0, 0b0100000), "sll": (1, 0), "slt": (2, 0), "sltu": (3, 0),
                   "xor": (4, 0), "srl": (5, 0), "sra": (5, 0b0100000), "or": (6, 0), "and": (7, 0)}
            f3, f7 = tbl[op]
            words.append(enc_r(OPX, r(args[0]), f3, r(args[1]), r(args[2]), f7))
        elif op in ("lw", "lh", "lb", "lbu", "lhu", "lwu", "ld"):
            f3 = {"lb": 0, "lh": 1, "lw": 2, "ld": 3, "lbu": 4, "lhu": 5, "lwu": 6}[op]
            mm = re.match(r"^(-?[\w]+)\((\w+)\)$", args[1])
            words.append(enc_i(OPL, r(args[0]), f3, r(mm.group(2)), imm(mm.group(1))))
        elif op in ("sw", "sh", "sb", "sd"):
            f3 = {"sb": 0, "sh": 1, "sw": 2, "sd": 3}[op]
            mm = re.match(r"^(-?[\w]+)\((\w+)\)$", args[1])
            words.append(enc_s(OPS, f3, r(mm.group(2)), r(args[0]), imm(mm.group(1))))
        elif op in BR:
            tgt = args[2]
            off = labels[tgt] - pc if tgt in labels else imm(tgt)
            words.append(enc_b(OPB, BR[op], r(args[0]), r(args[1]), off))
        elif op == "jal":
            tgt = args[1] if len(args) > 1 else args[0]
            rd = r(args[0]) if len(args) > 1 else 0
            off = labels[tgt] - pc if tgt in labels else imm(tgt)
            words.append(enc_j(OPJ, rd, off))
        elif op == "jalr":
            mm = re.match(r"^(-?[\w]+)\((\w+)\)$", args[1])
            words.append(enc_i(OPJ + 8 - 0x67 + 0x67 if False else 0x67, r(args[0]), 0, r(mm.group(2)), imm(mm.group(1))))
        elif op in ("csrrw", "csrrs", "csrrc", "csrrwi", "csrrsi", "csrrrci", "ecall", "ebreak", "mret"):
            raise SystemExit("csr/system: 扩展 asm_min 时再支持（先手写 .word）")
        elif op.startswith(".word"):
            words.append(imm(args[0]))
        else:
            raise SystemExit(f"unknown op: {s}")
    img = bytearray((max(words) if False else 0) and 0)
    img = bytearray()
    for w in words: img += w.to_bytes(4, "little")
    return bytes(img)

if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    base = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x80000000
    data = asm(open(src).read().splitlines(), base)
    open(dst, "wb").write(data)
    print(f"ok: {dst} ({len(data)} bytes)")
