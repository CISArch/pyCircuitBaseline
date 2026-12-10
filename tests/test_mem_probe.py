from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb

from designs.rocket_hand.mem_probe import mem_probe


@module
def build(m: Circuit) -> None:
    clk = m.clock('clk')
    rst = m.reset('rst')
    b_inc = m.input('b_inc', width=1)
    b_wvalid = m.input('b_wvalid', width=1)
    b_waddr = m.input('b_waddr', width=8)
    b_wdata = m.input('b_wdata', width=64)
    b_wstrb = m.input('b_wstrb', width=8)
    s_ren = m.input('s_ren', width=1)
    s_raddr = m.input('s_raddr', width=3)
    s_wvalid = m.input('s_wvalid', width=1)
    s_waddr = m.input('s_waddr', width=3)
    s_wdata = m.input('s_wdata', width=64)
    s_wstrb = m.input('s_wstrb', width=8)
    f_raddr = m.input('f_raddr', width=8)
    f_inc = m.input('f_inc', width=1)
    f_wvalid = m.input('f_wvalid', width=1)
    f_waddr = m.input('f_waddr', width=8)
    f_wdata = m.input('f_wdata', width=64)
    f_wstrb = m.input('f_wstrb', width=8)

    h = m.instance(mem_probe, name='u_probe', clk=clk, rst=rst,
                   b_inc=b_inc, b_wvalid=b_wvalid, b_waddr=b_waddr,
                   b_wdata=b_wdata, b_wstrb=b_wstrb,
                   s_ren=s_ren, s_raddr=s_raddr, s_wvalid=s_wvalid,
                   s_waddr=s_waddr, s_wdata=s_wdata, s_wstrb=s_wstrb,
                   f_raddr=f_raddr, f_inc=f_inc, f_wvalid=f_wvalid, f_waddr=f_waddr,
                   f_wdata=f_wdata, f_wstrb=f_wstrb)

    m.output('b_rdata', h['b_rdata'].read())
    m.output('s_rdata', h['s_rdata'].read())
    m.output('f_rdata', h['f_rdata'].read())


@testbench
def tb(t: TestBench) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=4, cycles_deasserted=1)

    # --- async_mem: per-address single write/read sweep ---
    t.drive("b_wvalid", 1, at=10)
    t.drive("b_wstrb", 0xFF, at=10)
    t.drive("b_waddr", 0x00, at=10)
    t.drive("b_wdata", 0xA1A2A3A4A5A6A7A8, at=10)
    t.drive("b_waddr", 0x08, at=12)
    t.drive("b_wdata", 0xB1B2B3B4B5B6B7B8, at=12)
    t.drive("b_waddr", 0x10, at=14)
    t.drive("b_wdata", 0xC1C2C3C4C5C6C7C8, at=14)
    t.drive("b_wvalid", 0, at=16)
    # register-driven sweep: b_raddr starts 0, +8 per inc pulse
    t.expect("b_rdata", 0xA1A2A3A4A5A6A7A8, at=19)
    t.drive("b_inc", 1, at=20)
    t.expect("b_rdata", 0xB1B2B3B4B5B6B7B8, at=23)
    t.drive("b_inc", 1, at=24)
    t.expect("b_rdata", 0xC1C2C3C4C5C6C7C8, at=27)
    t.drive("b_inc", 1, at=28)
    t.expect("b_rdata", 0x0, at=31)
    t.drive("b_inc", 0, at=33)
    # --- sync_mem write phase ---
    t.drive("s_wvalid", 1, at=10)
    t.drive("s_waddr", 2, at=10)
    t.drive("s_wdata", 0x1122334455667788, at=10)
    t.drive("s_wstrb", 0xFF, at=10)
    t.drive("s_waddr", 3, at=12)
    t.drive("s_wdata", 0x99AABBCCDDEEFF00, at=12)
    t.drive("s_wvalid", 0, at=14)

    # --- sync_mem read (registered: ren at N -> rdata visible N+1) ---
    t.drive("s_ren", 1, at=20)
    t.drive("s_raddr", 2, at=20)
    t.expect("s_rdata", 0x1122334455667788, at=23)
    t.drive("s_raddr", 3, at=24)
    t.expect("s_rdata", 0x99AABBCCDDEEFF00, at=27)
    t.drive("s_ren", 0, at=28)


    # --- f_mem: IDENTICAL stimulus to b_mem (isolate instance identity) ---
    t.drive("f_wvalid", 1, at=10)
    t.drive("f_waddr", 0x00, at=10)
    t.drive("f_wdata", 0xD1D2D3D4D5D6D7D8, at=10)
    t.drive("f_wstrb", 0xFF, at=10)
    t.drive("f_waddr", 0x18, at=12)
    t.drive("f_wdata", 0xE1E2E3E4E5E6E7E8, at=12)
    t.drive("f_wstrb", 0xFF, at=12)
    t.drive("f_waddr", 0x20, at=14)
    t.drive("f_wdata", 0xF1F2F3F4F5F6F7F8, at=14)
    t.drive("f_wstrb", 0xFF, at=14)
    # dense probe: does f_rdata EVER update? (mem[0]=0xD1D2.. from write at 10)
    t.drive("f_raddr", 0x00, at=15)
    t.expect("f_rdata", 0xD1D2D3D4D5D6D7D8, at=16)
    t.expect("f_rdata", 0xD1D2D3D4D5D6D7D8, at=17)
    t.expect("f_rdata", 0xD1D2D3D4D5D6D7D8, at=18)
    t.expect("f_rdata", 0xD1D2D3D4D5D6D7D8, at=20)
    t.drive("f_wvalid", 0, at=16)
    t.expect("f_rdata", 0xD1D2D3D4D5D6D7D8, at=22)
    t.drive("f_raddr", 0x18, at=24)
    t.expect("f_rdata", 0xE1E2E3E4E5E6E7E8, at=26)
    t.drive("f_raddr", 0x20, at=28)
    t.expect("f_rdata", 0xF1F2F3F4F5F6F7F8, at=30)
    t.drive("f_raddr", 0x10, at=32)
    t.expect("f_rdata", 0xD1D2D3D4D5D6D7D8, at=34)
    t.finish(at=60)