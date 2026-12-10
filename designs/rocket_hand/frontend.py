# frontend 取指前端（frontend-fe）——契约 v2：docs/contracts/INSTANCE-CONTRACTS.md
# 签名：(m, clk, rst, fetch_req_valid, fetch_req_pc, dbg_wvalid, dbg_waddr, dbg_wdata,
#        dbg_wstrb, dbg_raddr)
# named outputs：fetch_resp_valid / fetch_resp_pc(40) / fetch_resp_data(32) / dbg_rdata
# 语义（契约 v2）：被动响应器——每个 fetch_req 恰一次 fetch_resp（带 pc 回传）。内部
#   mem_model 作 imem 阵列（async_mem async read：rdata=mem[raddr..raddr+7] 小端装配，
#   低 32b 即 pc 处指令字）；req 2 项 FIFO 缓冲（队头发射，mem 无反压，1 拍响应）；
#   dbg_* 透传（rst 期 dbg 写口装载镜像、dbg_raddr 组合回读 tohost）。
# 行为权威：docs/contracts/chisel-src/Frontend.scala（功能子集）。
# SCOPE-CUT: 与 ARCHITECTURE.md —— 无 BTB/BHT/icache 精化（phase-2）；fetch_resp_data =
#   mem[pc..pc+3]（async_mem 小端装配低 32b）；pc 高位（>24b，imem 1MiB）截断。
# 实现注意（JIT 实测，与 ibuf 同款）：i1 参数 &u(1,1) 升格 wire；i32..i64 参数 +u(W,0)；
#   reset 类型不可比较（running 寄存器 idioms，memarray 同款）；IfExp 分支不放 tuple。
from __future__ import annotations

from pycircuit import Circuit, module, u

from .memarray import mem_model


@module
def frontend(m: Circuit, clk, rst, fetch_req_valid, fetch_req_pc, dbg_mode, dbg_wvalid,
             dbg_waddr, dbg_wdata, dbg_wstrb, dbg_raddr):
    Z0 = u(1, 0)
    O1 = u(1, 1)
    frv = fetch_req_valid & u(1, 1)          # i1 参数升格 wire
    dwv = dbg_wvalid & u(1, 1)
    frpc = fetch_req_pc + u(40, 0)           # i40 参数升格 wire
    dwaddr = dbg_waddr + u(24, 0)
    dwdata = dbg_wdata + u(64, 0)
    dwstrb = dbg_wstrb + u(8, 0)
    draddr = dbg_raddr + u(24, 0)

    # running 寄存器 idioms（memarray 同款）：非复位电平
    running = m.out("running", clk=clk, rst=rst, width=1, init=Z0)
    running.set(O1)
    in_rst = ~running
    nr = in_rst == Z0

    # ---- 2 项请求 FIFO {pc}（f0=队头）----
    f0v = m.out("f0v", clk=clk, rst=rst, width=1, init=Z0)
    f1v = m.out("f1v", clk=clk, rst=rst, width=1, init=Z0)
    f0pc = m.out("f0pc", clk=clk, rst=rst, width=40, init=u(40, 0))
    f1pc = m.out("f1pc", clk=clk, rst=rst, width=40, init=u(40, 0))

    # ---- 在途 pc + 响应寄存（每请求恰一次 resp）----
    ipc = m.out("ipc", clk=clk, rst=rst, width=40, init=u(40, 0))
    rv = m.out("rv", clk=clk, rst=rst, width=1, init=Z0)
    rdw = m.out("rdw", clk=clk, rst=rst, width=32, init=u(32, 0))

    # ---- mem 请求（队头发射；async_mem 1 拍同步写 + async comb 读）----
    mem_req_fire = f0v & nr                  # 复位期不发射（mem_model 内部也门控）
    mem_addr = f0pc[0:24]                    # imem 1MiB 字节地址
    h_mem = m.instance(mem_model, name="u_imem", clk=clk, rst=rst,
                       req_valid=mem_req_fire, req_is_store=Z0, req_addr=mem_addr, dbg_mode=dbg_mode,
                       req_wdata=u(64, 0), req_mask=u(8, 0),
                       dbg_wvalid=dwv, dbg_waddr=dwaddr, dbg_wdata=dwdata,
                       dbg_wstrb=dwstrb, dbg_raddr=draddr)
    mem_rdata = h_mem["resp_data"].read()    # 64b 组合读（当前队头地址）

    # ---- FIFO 更新（pop=队头发射；push=fetch_req 接收；同拍 pop+push 先移位再注入）----
    push = frv & nr
    pop = mem_req_fire
    nxt_f0v = O1 if (pop & (f1v != Z0)) else (O1 if (pop & push) else (O1 if (push & (f0v == Z0)) else (Z0 if pop else f0v)))
    nxt_f0pc = (f1pc if (f1v != Z0) else frpc) if pop else (frpc if (push & (f0v == Z0)) else f0pc)
    nxt_f1v = O1 if (pop & push & (f1v != Z0)) else (O1 if (push & (f0v != Z0) & (1 - pop)) else (Z0 if pop else f1v))
    nxt_f1pc = frpc if ((pop & push & (f1v != Z0)) | (push & (f0v != Z0) & (1 - pop))) else f1pc
    f0v.set(nxt_f0v)
    f0pc.set(nxt_f0pc)
    f1v.set(nxt_f1v)
    f1pc.set(nxt_f1pc)

    # ---- 响应寄存（发射沿采样组合读，pc 随行）----
    ipc.set(f0pc, when=pop)
    rv.set(pop)
    rdw.set(mem_rdata[0:32], when=pop)

    # ---- 输出 ----
    m.output("fetch_resp_valid", rv)
    m.output("fetch_resp_pc", ipc)
    m.output("fetch_resp_data", rdw)
    m.output("dbg_rdata", h_mem["dbg_rdata"].read())