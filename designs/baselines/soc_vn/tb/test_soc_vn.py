from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb

from designs.baselines.soc_vn.soc_vn import soc_vn


@module
def build(m: Circuit) -> None:
    clk = m.clock('clk')
    rst = m.reset('rst')
    dbg_mode = m.input('dbg_mode', width=1)
    dbg_ld_valid = m.input('dbg_ld_valid', width=1)
    dbg_ld_addr = m.input('dbg_ld_addr', width=16)
    dbg_ld_data = m.input('dbg_ld_data', width=64)
    dbg_ld_strb = m.input('dbg_ld_strb', width=8)
    dbg_probe_addr = m.input('dbg_probe_addr', width=5)
    dbg_dmem_sel = m.input('dbg_dmem_sel', width=4)

    h = m.instance(soc_vn, name='u_soc', clk=clk, rst=rst,
                   dbg_mode=dbg_mode, dbg_ld_valid=dbg_ld_valid,
                   dbg_ld_addr=dbg_ld_addr, dbg_ld_data=dbg_ld_data,
                   dbg_ld_strb=dbg_ld_strb, dbg_probe_addr=dbg_probe_addr,
                   dbg_dmem_sel=dbg_dmem_sel)

    m.output('dbg_probe_val', h['dbg_probe_val'].read())
    m.output('dbg_commit_pc', h['dbg_commit_pc'].read())
    m.output('dbg_commit_insn', h['dbg_commit_insn'].read())
    m.output('dbg_dmem_rdata', h['dbg_dmem_rdata'].read())


@testbench
def tb(t: Tb) -> None:
    t.clock('clk')
    t.reset('rst', cycles_asserted=4, cycles_deasserted=1)
    t.drive('dbg_mode', 1, at=0)

    # --- loader: 8-word program into imem (0x80000000+) ---
    # addi x10, x0, 7      ; 0x00700513
    # addi x11, x0, 11     ; 0x00b00593
    # add  x12, x10, x11   ; 0x00b50633
    # sd   x12, 0(x10)? -> use sw x12, 8(x0): 0x00c02423 base x0
    # jal  x0, hang / self loop via beq x0,x0,-4: 0x00000063? use jal -4
    prog = [
        (0x00, 0x00700513),
        (0x04, 0x00B00593),
        (0x08, 0x00B50633),
        (0x0C, 0x00C02423),
        (0x10, 0x0000006F),
    ]
    for addr, word in prog:
        t.drive('dbg_ld_valid', 1, at=10 + addr // 4 * 2)
        t.drive('dbg_ld_addr', 0x0000 + addr, at=10 + addr // 4 * 2)
        t.drive('dbg_ld_data', word, at=10 + addr // 4 * 2)
        t.drive('dbg_ld_strb', 0xFF, at=10 + addr // 4 * 2)
    t.drive('dbg_ld_valid', 0, at=22)

    # --- dmem word store happens at runtime; verify via rf probe ---
    t.drive('dbg_mode', 0, at=24)

    # x10 = 7 by cycle ~30; x11 = 11; x12 = 18; sw x12, 8(x0) -> dmem
    t.drive('dbg_probe_addr', 10, at=40)
    t.expect('dbg_probe_val', 7, at=42)
    t.drive('dbg_probe_addr', 11, at=44)
    t.expect('dbg_probe_val', 11, at=46)
    t.drive('dbg_probe_addr', 12, at=48)
    t.expect('dbg_probe_val', 18, at=50)
    # dmem[8..15] = 18 (word 1 of dmem window = sel 0)
    t.drive('dbg_mode', 1, at=50)
    t.drive('dbg_dmem_sel', 1, at=52)
    t.expect('dbg_dmem_rdata', 18, at=54)
    t.finish(at=80)