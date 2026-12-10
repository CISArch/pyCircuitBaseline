# 顶层集成（lead）：rocket_tile = frontend(含 icache+imem 阵列) + dcache(含 dmem 阵列) + rocket 核。
# 装配顺序环用寄存器打破（core→frontend/dcache 的请求经 1 拍延迟寄存；协议允许任意延迟，无正确性影响）：
#   取指 = 请求-响应（ibuf ≤2 在途，resp 每请求恰一次）；dmem = core W 级 pending-load 等待任意 ≥2 拍 resp。
# 驱动接口：rst 期 dbg 写口装载镜像（8B/wstrb）；dbg_raddr 组合回读（tohost 轮询）；dbg_commit_* 观测提交。
# SCOPE-CUT：PTW/TLB/HellaCacheArbiter 模块存在且有单测但 phase-1 不在数据通路（I/D 独立阵列）。
from __future__ import annotations

from pycircuit import Circuit, module, u

from .params import MEM_BASE, MEM_SIZE, IMEM_SIZE, DMEM_TAG
from .frontend import frontend
from .dcache import dcache
from .core import rocket

AW_D = MEM_SIZE.bit_length() - 1
AW_I = IMEM_SIZE.bit_length() - 1


@module
def rocket_tile(m: Circuit, io_reset_vector, rst_dbg, dbg_mode,
                dbg_d_wvalid, dbg_d_waddr, dbg_d_wdata, dbg_d_wstrb, dbg_d_raddr,
                dbg_i_wvalid, dbg_i_waddr, dbg_i_wdata, dbg_i_wstrb, dbg_i_raddr,
                dbg_probe_addr):
    clk = m.clock("clk")
    rst = rst_dbg
    ZERO, ONE = u(1, 0), u(1, 1)


    # ---- 解耦寄存器（core → frontend/dcache 请求路径，1 拍延迟）----
    freq_v = m.out("freq_v", clk=clk, rst=rst, width=1, init=u(1, 0))
    freq_pc = m.out("freq_pc", clk=clk, rst=rst, width=VADDR_PC, init=u(VADDR_PC, 0))
    dreq_v = m.out("dreq_v", clk=clk, rst=rst, width=1, init=u(1, 0))
    dreq_addr = m.out("dreq_addr", clk=clk, rst=rst, width=AW_D, init=u(AW_D, 0))
    dreq_tag = m.out("dreq_tag", clk=clk, rst=rst, width=DMEM_TAG, init=u(DMEM_TAG, 0))
    dreq_cmd = m.out("dreq_cmd", clk=clk, rst=rst, width=5, init=u(5, 0))
    dreq_size = m.out("dreq_size", clk=clk, rst=rst, width=2, init=u(2, 0))
    dreq_signed = m.out("dreq_signed", clk=clk, rst=rst, width=1, init=u(1, 0))
    dreq_data = m.out("dreq_data", clk=clk, rst=rst, width=64, init=u(64, 0))
    dreq_mask = m.out("dreq_mask", clk=clk, rst=rst, width=8, init=u(8, 0))

    # ---- frontend（frontend-fe）：fetch_req → icache → fetch_resp；内部含 imem 阵列 + dbg 口 ----
    h_front = m.instance(frontend, name="u_front", clk=clk, rst=rst, dbg_mode=dbg_mode,
                         fetch_req_valid=freq_v, fetch_req_pc=freq_pc,
                         dbg_wvalid=dbg_i_wvalid, dbg_waddr=dbg_i_waddr,
                         dbg_wdata=dbg_i_wdata, dbg_wstrb=dbg_i_wstrb, dbg_raddr=dbg_i_raddr)
    f_resp_valid = h_front["fetch_resp_valid"].read()
    f_resp_pc = h_front["fetch_resp_pc"].read()
    f_resp_data = h_front["fetch_resp_data"].read()

    # ---- dcache（mem）：cpu_req → resp（任意 ≥2 拍延迟，tag 回传）；内部含 dmem 阵列 + dbg 口 ----
    h_dcache = m.instance(dcache, name="u_dcache", clk=clk, rst=rst, dbg_mode=dbg_mode,
                          cpu_req_valid=dreq_v, cpu_req_addr=dreq_addr,
                          cpu_req_tag=dreq_tag, cpu_req_cmd=dreq_cmd,
                          cpu_req_size=dreq_size, cpu_req_signed=dreq_signed,
                          cpu_req_data=dreq_data, cpu_req_mask=dreq_mask,
                          dbg_wvalid=dbg_d_wvalid, dbg_waddr=dbg_d_waddr,
                          dbg_wdata=dbg_d_wdata, dbg_wstrb=dbg_d_wstrb, dbg_raddr=dbg_d_raddr)
    d_resp_valid = h_dcache["cpu_resp_valid"].read()
    d_resp_tag = h_dcache["cpu_resp_tag"].read()
    d_resp_data = h_dcache["cpu_resp_data"].read()
    d_resp_has_data = h_dcache["cpu_resp_has_data"].read()

    # ---- rocket 核 ----
    h_core = m.instance(rocket, name="u_core", clk=clk, rst=rst,
                        fetch_resp_valid=f_resp_valid,
                        fetch_resp_pc=f_resp_pc,
                        fetch_resp_data=f_resp_data,
                        io_dmem_req_ready=ONE,
                        io_dmem_resp_valid=d_resp_valid,
                        io_dmem_resp_bits_tag=d_resp_tag,
                        io_dmem_resp_bits_data=d_resp_data,
                        io_dmem_resp_bits_has_data=d_resp_has_data,
                        io_reset_vector=io_reset_vector,
                        dbg_probe_addr=dbg_probe_addr)
    core_freq_v = h_core["fetch_req_valid"].read()
    core_freq_pc = h_core["fetch_req_pc"].read()
    core_dreq_v = h_core["io_dmem_req_valid"].read()
    core_dreq_addr = h_core["io_dmem_req_bits_addr"].read()
    core_dreq_tag = h_core["io_dmem_req_bits_tag"].read()
    core_dreq_cmd = h_core["io_dmem_req_bits_cmd"].read()
    core_dreq_size = h_core["io_dmem_req_bits_size"].read()
    core_dreq_signed = h_core["io_dmem_req_bits_signed"].read()
    core_dreq_data = h_core["io_dmem_req_bits_data"].read()
    core_dreq_mask = h_core["io_dmem_req_bits_mask"].read()
    commit_valid = h_core["dbg_commit_valid"].read()
    commit_pc = h_core["dbg_commit_pc"].read()
    commit_insn = h_core["dbg_commit_insn"].read()
    probe_val = h_core["dbg_probe_val"].read()

    # ---- 回填解耦寄存器（dmem 地址：减基址后截 AW_D 位）----
    daddr_off = (core_dreq_addr - u(64, MEM_BASE))
    freq_v.set(core_freq_v, when=ONE)
    freq_pc.set(core_freq_pc, when=ONE)
    dreq_v.set(core_dreq_v, when=ONE)
    dreq_addr.set(daddr_off[0:AW_D], when=ONE)
    dreq_tag.set(core_dreq_tag, when=ONE)
    dreq_cmd.set(core_dreq_cmd, when=ONE)
    dreq_size.set(core_dreq_size, when=ONE)
    dreq_signed.set(core_dreq_signed, when=ONE)
    dreq_data.set(core_dreq_data, when=ONE)
    dreq_mask.set(core_dreq_mask, when=ONE)

    # ---- 输出 ----
    m.output("dbg_commit_valid", commit_valid)
    m.output("dbg_commit_pc", commit_pc)
    m.output("dbg_commit_insn", commit_insn)
    m.output("dbg_probe_val", probe_val)
    m.output("dbg_d_rdata", h_dcache["dbg_rdata"].read())
    m.output("dbg_i_rdata", h_front["dbg_rdata"].read())


VADDR_PC = 40
