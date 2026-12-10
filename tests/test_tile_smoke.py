# tile 冒烟测试：smoke1.img 经 dbg 写口装载（rst+dbg_mode 期）→ 核执行 → dbg 回读 [0x80]/[0x88] 判 PASS
# tb 时序口径：1 step = 1 cycle；drive at=N 当拍 posedge 生效。
from __future__ import annotations

import struct
import sys
from pathlib import Path

from pycircuit import Circuit, module, testbench, Tb, u

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "designs"))

from rocket_hand.tile import rocket_tile  # noqa: E402

IMG = (_ROOT / "workload" / "programs" / "smoke1.img").read_bytes()
IMG += b"\x00" * ((-len(IMG)) % 8)
QWORDS = [struct.unpack("<Q", IMG[i:i + 8])[0] for i in range(0, len(IMG), 8)]
LOAD_CYCLES = len(QWORDS)
RUN_CYCLES = 300


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst_dbg = m.reset("rst_dbg")
    _h = m.instance(rocket_tile, name="u_tile", clk=clk,
               io_reset_vector=u(32, 0), rst_dbg=rst_dbg,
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


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst_dbg", cycles_asserted=LOAD_CYCLES + 4, cycles_deasserted=1)
    t.timeout(4000)
    t.drive("dbg_mode", 1, at=2)
    # rst+dbg 期：逐 8B 装载镜像
    for k, q in enumerate(QWORDS):
        at = 3 + k
        t.drive("dbg_d_wvalid", 1, at=at)
        t.drive("dbg_d_waddr", k * 8, at=at)
        t.drive("dbg_d_wdata", q, at=at)
        t.drive("dbg_d_wstrb", 0xFF, at=at)
    end_load = 3 + LOAD_CYCLES
    t.drive("dbg_d_wvalid", 0, at=end_load)
    t.drive("dbg_mode", 0, at=end_load)

    base = end_load + 2 + RUN_CYCLES
    t.drive("dbg_d_raddr", 0x00, at=base)
    t.expect("dbg_d_rdata", 0x0070011300500093, at=base + 1)
    t.drive("dbg_d_raddr", 0x80, at=base + 2)
    t.expect("dbg_d_rdata", 0, at=base + 3)
    t.drive("dbg_d_raddr", 0x88, at=base + 4)
    t.expect("dbg_d_rdata", 0, at=base + 5)
    t.finish(at=base + 10)
