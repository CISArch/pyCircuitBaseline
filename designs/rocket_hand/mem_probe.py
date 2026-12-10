# Memory primitive probe: async_mem (async read) + sync_mem (registered read)
# Purpose: verify change-driven dirty propagation for memory reads after the
# transitive-fanout wake fix. A freeze shows up as stale rdata on later reads.
from __future__ import annotations

from pycircuit import Circuit, module, u


@module(name="MemProbe")
def mem_probe(m: Circuit, clk, rst) -> None:
    # --- async_mem: async read, sync write, byte-addressed ---
    b_raddr = m.out("b_raddr", clk=clk, rst=rst, width=8, init=u(8, 0))
    b_inc = m.input("b_inc", width=1)
    b_wvalid = m.input("b_wvalid", width=1)
    b_waddr = m.input("b_waddr", width=8)
    b_wdata = m.input("b_wdata", width=64)
    b_wstrb = m.input("b_wstrb", width=8)
    b_rdata = m.async_mem(
        clk,
        raddr=b_raddr,
        wvalid=b_wvalid,
        waddr=b_waddr,
        wdata=b_wdata,
        wstrb=b_wstrb,
        depth=256,
        name="probe_bm",
    )
    b_raddr.set(b_raddr + u(8, 8), when=b_inc == u(1, 1))
    m.output("b_rdata", b_rdata)

    # --- sync_mem: registered read, word-addressed ---
    s_ren = m.input("s_ren", width=1)
    s_raddr = m.input("s_raddr", width=3)
    s_wvalid = m.input("s_wvalid", width=1)
    s_waddr = m.input("s_waddr", width=3)
    s_wdata = m.input("s_wdata", width=64)
    s_wstrb = m.input("s_wstrb", width=8)
    s_rdata = m.sync_mem(
        clk,
        ren=s_ren,
        raddr=s_raddr,
        wvalid=s_wvalid,
        waddr=s_waddr,
        wdata=s_wdata,
        wstrb=s_wstrb,
        depth=8,
        name="probe_sm",
    )
    m.output("s_rdata", s_rdata)

    # --- async_mem #2: raddr driven by an INTERNAL register (CPU-fetch-like) ---
    f_raddr = m.input("f_raddr", width=8)  # EXPERIMENT: input-driven
    f_inc = m.input("f_inc", width=1)
    f_wvalid = m.input("f_wvalid", width=1)
    f_waddr = m.input("f_waddr", width=8)
    f_wdata = m.input("f_wdata", width=64)
    f_wstrb = m.input("f_wstrb", width=8)
    f_rdata = m.async_mem(
        clk,
        raddr=f_raddr,
        wvalid=f_wvalid,
        waddr=f_waddr,
        wdata=f_wdata,
        wstrb=f_wstrb,
        depth=256,
        name="probe_fm",
    )
    m.output("f_rdata", f_rdata)
    # EXPERIMENT: register increment disabled