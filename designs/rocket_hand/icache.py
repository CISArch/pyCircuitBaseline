# icache 取指缓存（frontend-fe）——接口权威：docs/contracts/firrtl-ports/ICache.ports.txt
# 直通形态（lead 批准降级；缓存阵列/命中精化 phase-2）：io.req → s1(锁存 paddr) → TileLink a
#   Get(4B) → d 收数 → io.resp（1 拍脉冲）。errors 恒 0；s1_kill/s2_kill/s2_cacheable/
#   s2_prefetch/invalidate/clock_enabled 按端口保留不接线（SCOPE-CUT）；perf.acquire 在
#   a 通道发射拍脉冲；keep_clock_enabled 恒 1。
# 实现注意（JIT 实测，与 ibuf 同款）：i1 参数 &u(1,1) 升格 wire；宽参数 +u(W,0)；
#   reset 类型不可比较（无 rst 读，靠 reg 硬件复位语义）；IfExp 分支不放 tuple。
from __future__ import annotations

from pycircuit import Circuit, module, u


@module
def icache(m: Circuit, clock, reset, io_req_valid, io_req_bits_addr, io_s2_vaddr,
           io_s1_kill, io_s2_kill, io_s2_cacheable, io_s2_prefetch, io_invalidate,
           io_clock_enabled, a_ready, d_valid, d_bits_opcode, d_bits_param,
           d_bits_size, d_bits_source, d_bits_sink, d_bits_denied, d_bits_data,
           d_bits_corrupt):
    Z0 = u(1, 0)
    O1 = u(1, 1)
    req_v = io_req_valid & u(1, 1)
    a_rdy = a_ready & u(1, 1)
    d_v = d_valid & u(1, 1)
    req_addr = io_req_bits_addr + u(39, 0)
    d_data = d_bits_data + u(64, 0)

    # ---- 流水状态：s1（锁存 paddr/发 a）→ d_wait（等 L2 D）→ resp（1 拍脉冲）----
    s1_v = m.out("s1_v", clk=clock, rst=reset, width=1, init=Z0)
    s1_addr = m.out("s1_addr", clk=clock, rst=reset, width=32, init=u(32, 0))
    d_wait = m.out("d_wait", clk=clock, rst=reset, width=1, init=Z0)
    resp_v = m.out("resp_v", clk=clock, rst=reset, width=1, init=Z0)
    resp_data = m.out("resp_data", clk=clock, rst=reset, width=32, init=u(32, 0))

    # ---- 组合 ----
    req_accept = req_v & (s1_v == Z0) & (d_wait == Z0) & (resp_v == Z0)
    req_ready_w = (s1_v == Z0) & (d_wait == Z0) & (resp_v == Z0)
    a_fire = s1_v & a_rdy
    d_fire = d_wait & d_v
    req_addr32 = req_addr[0:32]
    d_data32 = d_data[0:32]

    # ---- 状态更新 ----
    s1_v.set(O1, when=req_accept)
    s1_v.set(Z0, when=a_fire)
    s1_addr.set(req_addr32, when=req_accept)
    d_wait.set(O1, when=a_fire)
    d_wait.set(Z0, when=d_fire)
    resp_v.set(d_fire)                       # 1 拍脉冲（d_fire 寄存一拍）
    resp_data.set(d_data32, when=d_fire)

    # ---- TileLink a 通道（Get 4B）----
    a_v = m.out("a_v", clk=clock, rst=reset, width=1, init=Z0)
    a_addr = m.out("a_addr", clk=clock, rst=reset, width=32, init=u(32, 0))
    a_v.set(O1, when=req_accept)
    a_v.set(Z0, when=a_fire)
    a_addr.set(req_addr32, when=req_accept)
    perf_w = a_v & a_rdy

    # ---- 常量输出寄存（errors 恒 0；keep 恒 1）----
    err_v = m.out("err_v", clk=clock, rst=reset, width=1, init=Z0)
    err_b = m.out("err_b", clk=clock, rst=reset, width=32, init=u(32, 0))
    keep = m.out("keep", clk=clock, rst=reset, width=1, init=O1)
    a_opc = m.out("a_opc", clk=clock, rst=reset, width=3, init=u(3, 4))    # Get
    a_par = m.out("a_par", clk=clock, rst=reset, width=3, init=u(3, 0))
    a_sz = m.out("a_sz", clk=clock, rst=reset, width=4, init=u(4, 2))      # 4B
    a_src = m.out("a_src", clk=clock, rst=reset, width=1, init=Z0)
    a_msk = m.out("a_msk", clk=clock, rst=reset, width=8, init=u(8, 0x0F))
    a_dat = m.out("a_dat", clk=clock, rst=reset, width=64, init=u(64, 0))
    a_cor = m.out("a_cor", clk=clock, rst=reset, width=1, init=Z0)
    d_rdy = m.out("d_rdy", clk=clock, rst=reset, width=1, init=O1)
    rep0 = m.out("rep0", clk=clock, rst=reset, width=1, init=Z0)
    ae0 = m.out("ae0", clk=clock, rst=reset, width=1, init=Z0)

    # ---- 输出 ----
    m.output("io_req_ready", req_ready_w)
    m.output("io_s1_paddr", s1_addr)
    m.output("io_resp_valid", resp_v)
    m.output("io_resp_bits_data", resp_data)
    m.output("io_resp_bits_replay", rep0)
    m.output("io_resp_bits_ae", ae0)
    m.output("io_errors_bus_valid", err_v)
    m.output("io_errors_bus_bits", err_b)
    m.output("io_perf_acquire", perf_w)
    m.output("io_keep_clock_enabled", keep)
    m.output("auto_master_out_a_ready", a_rdy)
    m.output("auto_master_out_a_valid", a_v)
    m.output("auto_master_out_a_bits_opcode", a_opc)
    m.output("auto_master_out_a_bits_param", a_par)
    m.output("auto_master_out_a_bits_size", a_sz)
    m.output("auto_master_out_a_bits_source", a_src)
    m.output("auto_master_out_a_bits_address", a_addr)
    m.output("auto_master_out_a_bits_mask", a_msk)
    m.output("auto_master_out_a_bits_data", a_dat)
    m.output("auto_master_out_a_bits_corrupt", a_cor)
    m.output("auto_master_out_d_ready", d_rdy)