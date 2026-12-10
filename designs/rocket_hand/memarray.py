# tile 级访存模型（lead）：阻塞式 1 拍同步读 + 字节写。
# 镜像装载协议：dbg_mode=1 期间 dbg 写口/读口接管（tb/driver 驱动的普通输入端口，与 rst 完全解耦）。
# 为什么不用 rst 检测：!pyc.reset 禁 eq/~/extract；m.wire(rst)== 也炸（Wire 仍带 reset 类型）；
# running 寄存器 idioms 的 set(1) 会覆盖复位 → in_rst 恒 0（frontend-fe probe 实测）→ dbg_mode 是唯一可靠方案。
from __future__ import annotations

from pycircuit import Circuit, module, u

from .params import MEM_SIZE


@module
def mem_model(m: Circuit, clk, rst,
              req_valid, req_is_store, req_addr, req_wdata, req_mask,
              dbg_mode, dbg_wvalid, dbg_waddr, dbg_wdata, dbg_wstrb, dbg_raddr):
    """同步 1 拍：req_valid 当拍采，下一拍 resp_valid=1（load/store 都脉冲；下游用 has_data 区分）。
    dbg_mode=1 时 dbg 写口/读口接管（镜像装载与 tohost 轮询）。addr 单位=字节。"""
    # IfExp 不可作 kwarg 子表达式（JIT 误编译，mem 实测）——分支放语句顶层局部变量
    is_dbg = dbg_mode == u(1, 1)
    raddr_sel = dbg_raddr if is_dbg else req_addr
    waddr_sel = dbg_waddr if is_dbg else req_addr
    wdata_sel = dbg_wdata if is_dbg else req_wdata
    wstrb_sel = dbg_wstrb if is_dbg else req_mask
    wv = dbg_wvalid if is_dbg else (req_valid & req_is_store)
    ren = req_valid & (req_is_store == u(1, 0))
    mem = m.sync_mem(clk,
                     ren=ren,
                     raddr=raddr_sel,
                     wvalid=wv,
                     waddr=waddr_sel,
                     wdata=wdata_sel,
                     wstrb=wstrb_sel,
                     depth=MEM_SIZE,
                     name="array")
    rd_valid = m.out("rd_valid", clk=clk, rst=rst, width=1, init=u(1, 0))
    run = dbg_mode == u(1, 0)
    rd_valid.set(req_valid, when=run)
    m.output("resp_valid", rd_valid)
    m.output("resp_data", mem)
    m.output("dbg_rdata", mem)
