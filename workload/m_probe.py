from pycircuit import Circuit, module, testbench, Tb, sext, u, zext

@module
def build(m: Circuit) -> None:
    clk = m.clock('clk')
    rst = m.reset('rst')
    a = m.input('a', width=64)
    b = m.input('b', width=64)
    low = a * b
    m.output('mul_low', low)
    a128 = sext(a, width=128)
    b128 = sext(b, width=128)
    prod = a128 * b128
    m.output('mulh', prod[64:128])
    pau = zext(a, width=128)
    pbu = zext(b, width=128)
    produ = pau * pbu
    m.output('mulhu', produ[64:128])
    prodsu = sext(a, width=128) * zext(b, width=128)
    m.output('mulhsu', prodsu[64:128])
    # unsigned div/rem
    m.output('divu', a // b)
    m.output('remu', a % b)

@testbench
def tb(t: Tb) -> None:
    t.clock('clk')
    t.reset('rst', cycles_asserted=2, cycles_deasserted=1)
    t.drive('a', 7, at=4)
    t.drive('b', 3, at=4)
    t.expect('mul_low', 21, at=6)
    t.expect('mulh', 0, at=6)
    t.expect('mulhu', 0, at=6)
    t.expect('mulhsu', 0, at=6)
    t.expect('divu', 2, at=6)
    t.expect('remu', 1, at=6)
    t.drive('a', 0xFFFFFFFFFFFFFFFF, at=8)   # -1 signed
    t.drive('b', 4, at=8)
    t.expect('mul_low', 0xFFFFFFFFFFFFFFFC, at=10)
    t.expect('mulh', 0xFFFFFFFFFFFFFFFF, at=10)
    t.expect('mulhu', 3, at=10)
    t.expect('mulhsu', 0xFFFFFFFFFFFFFFFF, at=10)
    t.expect('divu', 0x3FFFFFFFFFFFFFFF, at=10)
    t.expect('remu', 3, at=10)
    t.drive('a', 0x8000000000000000, at=12)  # INT64_MIN
    t.drive('b', 0x8000000000000000, at=12)  # INT64_MIN
    t.expect('mul_low', 0, at=14)
    t.expect('mulh', 0x4000000000000000, at=14)   # 2^126 >> 64 = 2^62
    t.expect('mulhu', 0x4000000000000000, at=14)
    t.expect('mulhsu', 0xC000000000000000, at=14) # (-2^63)*(2^63) = -2^126
    t.expect('divu', 1, at=14)
    t.expect('remu', 0, at=14)
    t.finish(at=18)
