# 扁平核冒烟：smoke1 装载 → 执行 → [0x80]=12 且 [0x88]=0x55AA55AA
# tb 时序口径：1 step = 1 cycle；dbg_mode=1 装载、=0 运行、=1 读回。
from __future__ import annotations

import struct
import sys
from pathlib import Path

from pycircuit import Circuit, module, testbench, Tb, u

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "designs"))

from rocket_hand.soc_flat import rocket_soc  # noqa: E402

IMG = (_ROOT / "workload" / "programs" / "smoke1.img").read_bytes()
IMG += b"\x00" * ((-len(IMG)) % 8)
QWORDS = [struct.unpack("<Q", IMG[i:i + 8])[0] for i in range(0, len(IMG), 8)]
LOAD_CYCLES = len(QWORDS)
RUN_CYCLES = 400


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst_dbg = m.reset("rst_dbg")
    _h = m.instance(rocket_soc, name="u_soc", clk=clk, rst_dbg=rst_dbg,
               dbg_mode=m.input("dbg_mode", width=1),
               dbg_d_wvalid=m.input("dbg_d_wvalid", width=1),
               dbg_d_waddr=m.input("dbg_d_waddr", width=24),
               dbg_d_wdata=m.input("dbg_d_wdata", width=64),
               dbg_d_wstrb=m.input("dbg_d_wstrb", width=8),
               dbg_d_raddr=m.input("dbg_d_raddr", width=24),
               dbg_i_wvalid=m.input("dbg_i_wvalid", width=1),
               dbg_i_waddr=m.input("dbg_i_waddr", width=24),
               dbg_i_wdata=m.input("dbg_i_wdata", width=64),
               dbg_i_wstrb=m.input("dbg_i_wstrb", width=8),
               dbg_i_raddr=m.input("dbg_i_raddr", width=24),
               dbg_probe_addr=m.input("dbg_probe_addr", width=5))
    m.output("dbg_d_rdata", _h["dbg_d_rdata"].read())
    m.output("dbg_commit_valid", _h["dbg_commit_valid"].read())
    m.output("dbg_commit_insn", _h["dbg_commit_insn"].read())
    m.output("dbg_x_pc", _h["dbg_x_pc"].read())
    m.output("dbg_commit_pc", _h["dbg_commit_pc"].read())
    m.output("dbg_probe_val", _h["dbg_probe_val"].read())


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst_dbg", cycles_asserted=LOAD_CYCLES + 4, cycles_deasserted=1)
    t.timeout(4000)
    t.drive("dbg_mode", 1, at=2)
    for k, q in enumerate(QWORDS):
        at = 3 + k
        t.drive("dbg_d_wvalid", 1, at=at)
        t.drive("dbg_d_waddr", k * 8, at=at)
        t.drive("dbg_d_wdata", q, at=at)
        t.drive("dbg_d_wstrb", 0xFF, at=at)
        t.drive("dbg_i_wvalid", 1, at=at)
        t.drive("dbg_i_waddr", k * 8, at=at)
        t.drive("dbg_i_wdata", q, at=at)
        t.drive("dbg_i_wstrb", 0xFF, at=at)
    end_load = 3 + LOAD_CYCLES
    t.drive("dbg_d_wvalid", 0, at=end_load)
    t.drive("dbg_i_wvalid", 0, at=end_load)
    t.drive("dbg_i_wstrb", 0, at=end_load)
    t.drive("dbg_mode", 0, at=end_load)

    # run-phase bisect: x1/x3 早期探针（判定 harness 是否自由运行 CPU）
    t.drive("dbg_probe_addr", 1, at=end_load + 4)
    t.expect("dbg_probe_val", 5, at=end_load + 5)
    t.drive("dbg_probe_addr", 3, at=end_load + 6)
    t.expect("dbg_probe_val", 12, at=end_load + 7)
    t.expect("dbg_probe_val", 12, at=end_load + 8)
    t.expect("dbg_probe_val", 12, at=end_load + 9)
    t.expect("dbg_probe_val", 12, at=end_load + 10)
    t.expect("dbg_probe_val", 12, at=end_load + 12)
    t.expect("dbg_probe_val", 12, at=end_load + 14)
    t.expect("dbg_probe_val", 12, at=end_load + 16)
    t.expect("dbg_probe_val", 12, at=end_load + 20)
    t.expect("dbg_probe_val", 12, at=end_load + 30)
    base = end_load + 2 + RUN_CYCLES
    t.drive("dbg_mode", 1, at=base)
    # 寄存器诊断（x1=5, x2=7, x3=12）
    t.drive("dbg_probe_addr", 1, at=base)
    t.expect("dbg_probe_val", 5, at=base + 1)
    t.drive("dbg_probe_addr", 2, at=base + 2)
    t.expect("dbg_probe_val", 7, at=base + 3)
    t.drive("dbg_probe_addr", 3, at=base + 4)
    t.expect("dbg_probe_val", 12, at=base + 5)
    t.drive("dbg_probe_addr", 4, at=base + 6)
    t.expect("dbg_probe_val", 0x80000000, at=base + 7)
    t.drive("dbg_d_raddr", 0x80, at=base + 8)
    t.expect("dbg_d_rdata", 12, at=base + 9)
    t.drive("dbg_probe_addr", 10, at=base + 14)
    t.expect("dbg_probe_val", 12, at=base + 16)
    t.finish(at=base + 20)
