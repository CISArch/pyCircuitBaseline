# Rocket 流水线核心（手写 pyc，对齐 rocket-chip v1.6 RocketCore.scala）
# ibuf → D(译码/冒险) → E(rf 捕获/ALU/分支解析/dmem+muldiv 发射) → M → W(写回/CSR/scoreboard)
# 语义权威：docs/contracts/chisel-src/RocketCore.scala；端口权威：firrtl-ports/Rocket.ports.txt
# 配置：PIPELINED_MUL=False → mul/div 均走 MulDiv（RocketCore.scala:141 非流水路径；v1.6 合法配置）
# 停顿语义：E 级自停顿（dmem/muldiv 未 ready）冻结全流水；D 级数据冒险只停 D。
# 重定向：E 级分支/跳转（杀 D）；CSR trap/mret（杀 D/E/M，W 提交该条）。
# SCOPE-CUT：fpu/rocc/ptw bundle/性能计数剔除；illegal-insn 按 nop（phase-2）；btb/bht 反馈 tie 0。
# 实例契约（docs/contracts/INSTANCE-CONTRACTS.md；联调以各 owner 交付为准）：
#   ibuf(m, clk, rst, redirect_valid, redirect_pc, reset_vector, enq_ready,
#        fetch_resp_valid, fetch_resp_pc, fetch_resp_data)
#     → fetch_req_valid, fetch_req_pc(40), enq_valid, enq_pc(40), enq_insn(32)
#     （ibuf 内部：≤2 在途取指请求 + 4 项指令队列 + redirect 全冲刷；resp 每请求恰一次，resp_ready 恒 1）
#   csrfile(m, clk, rst, rw_valid, rw_addr(12), rw_wdata(64), rw_cmd(3), wb_pc(40))
#     → rdata(64), redirect_valid, redirect_pc(40)
#   alu(m, clk, rst, in1(64), in2(64), fn(4), dw(1)) → out(64), eq(1), ne(1), cmp_out(1), adder_out(64)
#   muldiv(m, clk, rst, req_valid, req_kill, req_fn(4), req_dw(1), req_waddr(5), req_in1, req_in2, resp_ready)
#     → req_ready, resp_valid, resp_waddr(5), resp_data(64)
from __future__ import annotations

from pycircuit import Circuit, module, function, u

from .params import VADDR, DMEM_TAG
from .isa import (f_opcode, f_funct3, f_funct7, f_rs1, f_rs2, f_rd, imm_s,
                  imm_b, imm_i, imm_j, imm_u, imm_z,
                  OP_LUI, OP_AUIPC, OP_JAL, OP_JALR, OP_BRANCH, OP_LOAD,
                  OP_STORE, OP_OPIMM, OP_OP, OP_SYSTEM)
from .ibuf import ibuf
from .csr import csrfile
from .alu import alu
from .muldiv import muldiv

FN_ADD, FN_SL, FN_SEQ, FN_SNE, FN_XOR, FN_SR, FN_OR, FN_AND = 0, 1, 2, 3, 4, 5, 6, 7
FN_SUB, FN_SRA, FN_SLT, FN_SGE, FN_SLTU, FN_SGEU = 10, 11, 12, 13, 14, 15
CSR_N, CSR_R, CSR_I, CSR_W, CSR_S, CSR_C = 0, 2, 4, 5, 6, 7        # CSR.scala:158-163
M_XRD, M_XWR = 0, 1
A1_ZERO, A1_RS1, A1_PC = 0, 1, 2
A2_ZERO, A2_SIZE, A2_RS2, A2_IMM = 0, 1, 2, 3
IMM_S, IMM_SB, IMM_U, IMM_UJ, IMM_I, IMM_Z = 0, 1, 2, 3, 4, 5

CTRL_FIELDS = [
    ("legal", 1), ("branch", 1), ("jal", 1), ("jalr", 1), ("rxs1", 1), ("rxs2", 1),
    ("wxd", 1), ("mem", 1), ("div", 1),
    ("sel_alu1", 2), ("sel_alu2", 2), ("sel_imm", 3), ("alu_fn", 4),
    ("mem_cmd", 5), ("csr_cmd", 3), ("br_type", 3), ("dw32", 1)]


@function
def decode_ctrl(m: Circuit, insn: Wire) -> dict:
    """IntCtrlSigs 子集（IDecode.scala 表逐行翻译，RV64IM+Zicsr）。"""
    opc = f_opcode(m, insn)
    f3 = f_funct3(m, insn)
    f7 = f_funct7(m, insn)
    c = m.const
    N, Y = u(1, 0), u(1, 1)
    is_opimm = opc == c(OP_OPIMM, width=7)
    is_op = opc == c(OP_OP, width=7)
    is_load = opc == c(OP_LOAD, width=7)
    is_store = opc == c(OP_STORE, width=7)
    is_branch = opc == c(OP_BRANCH, width=7)
    is_jal = opc == c(OP_JAL, width=7)
    is_jalr = opc == c(OP_JALR, width=7)
    is_lui = opc == c(OP_LUI, width=7)
    is_auipc = opc == c(OP_AUIPC, width=7)
    is_system = opc == c(OP_SYSTEM, width=7)
    f7_alt = f7 == c(0b0100000, width=7)
    is_mext = is_op & (f7 == c(0b0000001, width=7))
    is_op_base = is_op & (f7 == c(0, width=7))
    is_csr = is_system & (f3 != c(0, width=3)) & (f3 != c(4, width=3))
    f7_priv_ok = (f7 == c(0, width=7)) | (f7 == c(0b0001000, width=7)) | (f7 == c(0b11000, width=7))
    is_priv = is_system & (f3 == c(0, width=3)) & f7_priv_ok

    d = {}
    legal = N
    for cond in (is_opimm, is_op_base, is_mext, is_load, is_store, is_branch, is_jal,
                 is_jalr, is_lui, is_auipc, is_csr, is_priv):
        legal = Y if cond else legal
    d["legal"] = legal
    d["branch"] = Y if is_branch else N
    d["jal"] = Y if is_jal else N
    d["jalr"] = Y if is_jalr else N
    d["rxs1"] = Y if (is_opimm | is_op | is_load | is_store | is_branch | is_jalr | is_csr | is_priv) else N
    d["rxs2"] = Y if (is_op | is_store | is_branch) else N
    d["wxd"] = Y if (is_opimm | is_op | is_load | is_jal | is_jalr | is_lui | is_auipc) else N
    d["mem"] = Y if (is_load | is_store) else N
    d["div"] = Y if is_mext else N

    s1 = u(2, A1_RS1)
    s1 = u(2, A1_PC) if (is_auipc | is_jal | is_branch) else s1
    s1 = u(2, A1_ZERO) if is_lui else s1
    d["sel_alu1"] = s1
    s2 = u(2, A2_RS2)
    s2 = u(2, A2_IMM) if (is_opimm | is_load | is_store | is_jalr | is_lui) else s2
    s2 = u(2, A2_SIZE) if is_jal else s2
    s2 = u(2, A2_ZERO) if (is_csr | is_priv | is_mext) else s2
    d["sel_alu2"] = s2
    si = u(3, IMM_I)
    si = u(3, IMM_S) if is_store else si
    si = u(3, IMM_SB) if is_branch else si
    si = u(3, IMM_U) if (is_lui | is_auipc) else si
    si = u(3, IMM_UJ) if is_jal else si
    si = u(3, IMM_Z) if (is_csr & (f3[2:3] == c(1, width=1))) else si
    d["sel_imm"] = si

    fn = u(4, FN_ADD)
    fn = u(4, FN_SLT) if ((is_opimm | is_op) & (f3 == c(2, width=3))) else fn
    fn = u(4, FN_SLTU) if ((is_opimm | is_op) & (f3 == c(3, width=3))) else fn
    fn = u(4, FN_XOR) if ((is_opimm | is_op) & (f3 == c(4, width=3))) else fn
    fn = u(4, FN_OR) if ((is_opimm | is_op) & (f3 == c(6, width=3))) else fn
    fn = u(4, FN_AND) if ((is_opimm | is_op) & (f3 == c(7, width=3))) else fn
    fn = u(4, FN_SL) if ((is_opimm | is_op) & (f3 == c(1, width=3))) else fn
    is_sr = (is_opimm | is_op) & (f3 == c(5, width=3))
    fn = u(4, FN_SRA) if (is_sr & f7_alt) else fn
    fn = u(4, FN_SR) if (is_sr & (f7 == c(0, width=7))) else fn
    fn = u(4, FN_SUB) if (is_op & (f3 == c(0, width=3)) & f7_alt) else fn
    fn = u(4, FN_ADD) if ((is_op | is_opimm) & (f3 == c(0, width=3)) & (f7 == c(0, width=7))) else fn
    fn = u(4, FN_SEQ) if (is_branch & (f3 == c(0, width=3))) else fn
    fn = u(4, FN_SNE) if (is_branch & (f3 == c(1, width=3))) else fn
    fn = u(4, FN_SLT) if (is_branch & (f3 == c(4, width=3))) else fn
    fn = u(4, FN_SGE) if (is_branch & (f3 == c(5, width=3))) else fn
    fn = u(4, FN_SLTU) if (is_branch & (f3 == c(6, width=3))) else fn
    fn = u(4, FN_SGEU) if (is_branch & (f3 == c(7, width=3))) else fn
    fn = f3 if is_mext else fn       # M 扩展 fn 编码与 funct3 数值一致（ALU.scala:28-31）
    d["alu_fn"] = fn

    w32 = N
    w32 = Y if (is_op & f7_alt) else w32
    w32 = Y if ((is_opimm | is_op) & ((f3 == c(1, width=3)) | is_sr) & f7_alt) else w32
    w32 = Y if (is_opimm & (f3 == c(0, width=3)) & f7_alt) else w32
    d["dw32"] = w32

    mc = u(5, M_XRD)
    mc = u(5, M_XWR) if is_store else mc
    d["mem_cmd"] = mc

    cc = u(3, CSR_N)
    cc = u(3, CSR_W) if (is_csr & (f3 == c(1, width=3))) else cc
    cc = u(3, CSR_S) if (is_csr & (f3 == c(2, width=3))) else cc
    cc = u(3, CSR_C) if (is_csr & (f3 == c(3, width=3))) else cc
    cc = u(3, CSR_W) if (is_csr & (f3 == c(5, width=3))) else cc
    cc = u(3, CSR_S) if (is_csr & (f3 == c(6, width=3))) else cc
    cc = u(3, CSR_C) if (is_csr & (f3 == c(7, width=3))) else cc
    cc = u(3, CSR_I) if is_priv else cc
    cc = u(3, CSR_R) if (is_csr & ((f3 == c(2, width=3)) | (f3 == c(3, width=3))) & (f_rs1(m, insn) == c(0, width=5))) else cc
    d["csr_cmd"] = cc

    bt = u(3, 3)          # BR_N
    bt = f3 if is_branch else bt
    bt = u(3, 2) if (is_jal | is_jalr) else bt
    d["br_type"] = bt
    return d


@function
def gen_imm(m: Circuit, insn: Wire, sel: Wire) -> Wire:
    i = imm_i(m, insn)
    i = imm_s(m, insn) if (sel == u(3, IMM_S)) else i
    i = imm_b(m, insn) if (sel == u(3, IMM_SB)) else i
    i = imm_u(m, insn) if (sel == u(3, IMM_U)) else i
    i = imm_j(m, insn) if (sel == u(3, IMM_UJ)) else i
    i = imm_z(m, insn) if (sel == u(3, IMM_Z)) else i
    return i


@function
def shift_left_bytes(m: Circuit, data: Wire, sh: Wire) -> Wire:
    d = data
    d = d << u(64, 8) if (sh == u(3, 1)) else d
    d = d << u(64, 16) if (sh == u(3, 2)) else d
    d = d << u(64, 32) if (sh == u(3, 4)) else d
    return d


@function
def store_mask(m: Circuit, size_f3: Wire, addr_lo: Wire) -> Wire:
    base = u(8, 0x01)
    base = u(8, 0x03) if (size_f3 == u(3, 1)) else base
    base = u(8, 0x0F) if (size_f3 == u(3, 2)) else base
    base = u(8, 0xFF) if (size_f3 == u(3, 3)) else base
    mk = base
    mk = base << u(8, 1) if (addr_lo == u(3, 1)) else mk
    mk = base << u(8, 2) if (addr_lo == u(3, 2)) else mk
    mk = base << u(8, 3) if (addr_lo == u(3, 3)) else mk
    mk = base << u(8, 4) if (addr_lo == u(3, 4)) else mk
    mk = base << u(8, 5) if (addr_lo == u(3, 5)) else mk
    mk = base << u(8, 6) if (addr_lo == u(3, 6)) else mk
    mk = base << u(8, 7) if (addr_lo == u(3, 7)) else mk
    return mk


@module
def rocket(m: Circuit,
           # 取指：请求-响应协议（ibuf 发 fetch_req，≤2 在途；frontend 回 fetch_resp 恰一次）
           fetch_resp_valid, fetch_resp_pc, fetch_resp_data,
           # dmem（HellaCache 子集；resp.data=已按 size/signed 提取的 64b）
           io_dmem_req_ready, io_dmem_resp_valid, io_dmem_resp_bits_tag,
           io_dmem_resp_bits_data, io_dmem_resp_bits_has_data,
           io_reset_vector, dbg_probe_addr):
    clk = m.clock("clk")
    rst = m.reset("rst")
    c = m.const


    ONE, ZERO = u(1, 1), u(1, 0)

    # ---------------- 寄存器堆 ----------------
    rf: list = []
    for i in range(32):
        rf.append(m.out(f"rf_x{i}", clk=clk, rst=rst, width=64, init=u(64, 0)))

    # ---------------- 流水寄存器 ----------------
    id_valid = m.out("id_valid", clk=clk, rst=rst, width=1, init=u(1, 0))
    id_pc = m.out("id_pc", clk=clk, rst=rst, width=VADDR, init=u(VADDR, 0))
    id_insn = m.out("id_insn", clk=clk, rst=rst, width=32, init=u(32, 0))
    ex_valid = m.out("ex_valid", clk=clk, rst=rst, width=1, init=u(1, 0))
    ex_pc = m.out("ex_pc", clk=clk, rst=rst, width=VADDR, init=u(VADDR, 0))
    ex_insn = m.out("ex_insn", clk=clk, rst=rst, width=32, init=u(32, 0))
    ex_waddr = m.out("ex_waddr", clk=clk, rst=rst, width=5, init=u(5, 0))
    ex_r1 = m.out("ex_r1", clk=clk, rst=rst, width=64, init=u(64, 0))
    ex_r2 = m.out("ex_r2", clk=clk, rst=rst, width=64, init=u(64, 0))
    mem_valid = m.out("mem_valid", clk=clk, rst=rst, width=1, init=u(1, 0))
    mem_pc = m.out("mem_pc", clk=clk, rst=rst, width=VADDR, init=u(VADDR, 0))
    mem_insn = m.out("mem_insn", clk=clk, rst=rst, width=32, init=u(32, 0))
    mem_alu = m.out("mem_alu", clk=clk, rst=rst, width=64, init=u(64, 0))
    mem_waddr = m.out("mem_waddr", clk=clk, rst=rst, width=5, init=u(5, 0))
    mem_tag = m.out("mem_tag", clk=clk, rst=rst, width=DMEM_TAG, init=u(DMEM_TAG, 0))
    wb_valid = m.out("wb_valid", clk=clk, rst=rst, width=1, init=u(1, 0))
    wb_pc = m.out("wb_pc", clk=clk, rst=rst, width=VADDR, init=u(VADDR, 0))
    wb_alu = m.out("wb_alu", clk=clk, rst=rst, width=64, init=u(64, 0))
    wb_waddr = m.out("wb_waddr", clk=clk, rst=rst, width=5, init=u(5, 0))
    wb_insn = m.out("wb_insn", clk=clk, rst=rst, width=32, init=u(32, 0))
    wb_tag = m.out("wb_tag", clk=clk, rst=rst, width=DMEM_TAG, init=u(DMEM_TAG, 0))
    dmem_fired = m.out("dmem_fired", clk=clk, rst=rst, width=1, init=u(1, 0))
    div_fired = m.out("div_fired", clk=clk, rst=rst, width=1, init=u(1, 0))
    div_pending = m.out("div_pending", clk=clk, rst=rst, width=1, init=u(1, 0))
    div_pending_waddr = m.out("div_pending_waddr", clk=clk, rst=rst, width=5, init=u(5, 0))
    sb = [m.out(f"sb_{i}", clk=clk, rst=rst, width=1, init=u(1, 0)) for i in range(32)]

    id_c = {}
    ex_c = {}
    mem_c = {}
    wb_c = {}
    for pfx, cc in (("id", id_c), ("ex", ex_c), ("mem", mem_c), ("wb", wb_c)):
        for name, w in CTRL_FIELDS:
            cc[name] = m.out(f"{pfx}_{name}", clk=clk, rst=rst, width=w, init=u(w, 0))

    # ---------------- E 级：ALU 实例 ----------------
    ex_imm = gen_imm(m, ex_insn, ex_c["sel_imm"])
    ex_in1 = ex_r1
    ex_in1 = ex_pc if (ex_c["sel_alu1"] == u(2, A1_PC)) else ex_in1
    ex_in1 = u(64, 0) if (ex_c["sel_alu1"] == u(2, A1_ZERO)) else ex_in1
    ex_in2 = ex_r2
    ex_in2 = ex_imm if (ex_c["sel_alu2"] == u(2, A2_IMM)) else ex_in2
    ex_in2 = u(64, 4) if (ex_c["sel_alu2"] == u(2, A2_SIZE)) else ex_in2
    ex_in2 = u(64, 0) if (ex_c["sel_alu2"] == u(2, A2_ZERO)) else ex_in2

    h_alu = m.instance(alu, name="alu", clk=clk, rst=rst,
                       in1=ex_in1, in2=ex_in2, alu_fn=ex_c["alu_fn"], dw=ex_c["dw32"])
    alu_out = h_alu["out"].read()
    alu_eq = h_alu["eq"].read()
    alu_ne = h_alu["ne"].read()
    alu_cmp = h_alu["cmp_out"].read()
    alu_adder = h_alu["adder_out"].read()

    # 分支判定（ALU.scala:39-44：cmp_out 在 SGE/SGEU 已取反）
    br_eq = alu_eq if (ex_c["br_type"] == u(3, 0)) else ZERO
    br_ne = alu_ne if (ex_c["br_type"] == u(3, 1)) else ZERO
    br_cmp = alu_cmp if ((ex_c["br_type"] != u(3, 0)) & (ex_c["br_type"] != u(3, 1)) &
                         (ex_c["br_type"] != u(3, 2)) & (ex_c["br_type"] != u(3, 3))) else ZERO
    br_taken = br_eq | br_ne | br_cmp
    do_jump = ex_c["jal"] | ex_c["jalr"]
    do_branch = ex_c["branch"] & br_taken

    tgt_branch = ex_pc + imm_b(m, ex_insn)
    tgt_jal = ex_pc + imm_j(m, ex_insn)
    tgt_jalr = (ex_r1 + imm_i(m, ex_insn)) & u(64, 0xFFFFFFFFFFFFFFFE)
    redir_target = tgt_branch
    redir_target = tgt_jal if (ex_c["jal"] == ONE) else redir_target
    redir_target = tgt_jalr if (ex_c["jalr"] == ONE) else redir_target

    # ---------------- muldiv 实例 ----------------
    div_req_v = ex_valid & (ex_c["div"] == ONE) & (div_fired == ZERO)
    h_div = m.instance(muldiv, name="muldiv", clk=clk, rst=rst,
                       req_valid=div_req_v, req_kill=ZERO, req_fn=ex_c["alu_fn"],
                       req_dw=ex_c["dw32"], req_waddr=ex_waddr,
                       req_in1=ex_in1, req_in2=ex_in2, resp_ready=ONE)
    div_req_ready = h_div["req_ready"].read()
    div_resp_valid = h_div["resp_valid"].read()
    div_resp_waddr = h_div["resp_waddr"].read()
    div_resp_data = h_div["resp_data"].read()

    # ---------------- csr 实例 ----------------
    h_csr = m.instance(csrfile, name="csr", clk=clk, rst=rst,
                       rw_valid=(wb_valid & (wb_c["csr_cmd"] != u(3, CSR_N))),
                       rw_addr=wb_insn.out()[20:32], rw_wdata=wb_alu, rw_cmd=wb_c["csr_cmd"],
                       wb_pc=wb_pc)
    csr_rdata = h_csr["rdata"].read()
    csr_redirect_valid = h_csr["redirect_valid"].read()
    csr_redirect_pc = h_csr["redirect_pc"].read()

    # ---------------- W 级数据 mux（RocketCore.scala:705）----------------
    tag_hit = wb_tag == io_dmem_resp_bits_tag
    wb_load_pending = wb_valid & (wb_c["mem"] == ONE) & (wb_c["mem_cmd"] == u(5, M_XRD)) & ~((io_dmem_resp_valid == ONE) & tag_hit & (io_dmem_resp_bits_has_data == ONE))
    wb_is_load = wb_valid & (wb_c["mem"] == ONE) & (wb_c["mem_cmd"] == u(5, M_XRD)) &                  io_dmem_resp_valid & io_dmem_resp_bits_has_data & tag_hit
    wb_wdata = wb_alu
    wb_wdata = csr_rdata if (wb_c["csr_cmd"] != u(3, CSR_N)) else wb_wdata
    wb_wdata = io_dmem_resp_bits_data if wb_is_load else wb_wdata

    # ---------------- 长延迟写回（div 落地，恰好一次）----------------
    ll_wen = div_pending & div_resp_valid

    # ---------------- 冒险检测（D 级源寄存器 vs 在途不可旁路目标）----------------
    id_rs1 = f_rs1(m, id_insn)
    id_rs2 = f_rs2(m, id_insn)
    id_opc = f_opcode(m, id_insn)
    uses_rs1 = (id_opc == c(OP_OPIMM, width=7)) | (id_opc == c(OP_OP, width=7)) |                (id_opc == c(OP_LOAD, width=7)) | (id_opc == c(OP_STORE, width=7)) |                (id_opc == c(OP_BRANCH, width=7)) | (id_opc == c(OP_JALR, width=7)) |                (id_opc == c(OP_SYSTEM, width=7))
    uses_rs2 = (id_opc == c(OP_OP, width=7)) | (id_opc == c(OP_STORE, width=7)) |                (id_opc == c(OP_BRANCH, width=7))

    hz1 = ZERO
    hz2 = ZERO
    hz1 = ZERO
    hit_ex1 = ex_valid & (ex_c["wxd"] == ONE) & (ex_waddr == id_rs1)
    hit_mem1 = mem_valid & (mem_c["wxd"] == ONE) & (mem_waddr == id_rs1)
    ex_nb1 = (ex_c["csr_cmd"] != u(3, CSR_N)) | (ex_c["div"] == ONE) | ((ex_c["mem"] == ONE) & (ex_c["mem_cmd"] == u(5, M_XRD)))
    mem_nb1 = (mem_c["csr_cmd"] != u(3, CSR_N)) | (mem_c["div"] == ONE) | ((mem_c["mem"] == ONE) & (mem_c["mem_cmd"] == u(5, M_XRD)))
    h1 = ZERO
    h1 = ONE if (hit_ex1 & ex_nb1) else h1
    h1 = ONE if (hit_mem1 & mem_nb1) else h1
    wb_div_hit1 = wb_valid & (wb_c["div"] == ONE) & (wb_c["wxd"] == ONE) & (wb_waddr == id_rs1)
    h1 = ONE if wb_div_hit1 else h1
    for i in range(1, 32):
        sbv = sb[i].out()
        clr = ll_wen & (div_resp_waddr == c(i, width=5))
        h1 = ONE if ((sbv == ONE) & (id_rs1 == c(i, width=5)) & (clr == ZERO)) else h1
    hz1 = h1

    hz2 = ZERO
    hit_ex2 = ex_valid & (ex_c["wxd"] == ONE) & (ex_waddr == id_rs2)
    hit_mem2 = mem_valid & (mem_c["wxd"] == ONE) & (mem_waddr == id_rs2)
    ex_nb2 = (ex_c["csr_cmd"] != u(3, CSR_N)) | (ex_c["div"] == ONE) | ((ex_c["mem"] == ONE) & (ex_c["mem_cmd"] == u(5, M_XRD)))
    mem_nb2 = (mem_c["csr_cmd"] != u(3, CSR_N)) | (mem_c["div"] == ONE) | ((mem_c["mem"] == ONE) & (mem_c["mem_cmd"] == u(5, M_XRD)))
    h2 = ZERO
    h2 = ONE if (hit_ex2 & ex_nb2) else h2
    h2 = ONE if (hit_mem2 & mem_nb2) else h2
    wb_div_hit2 = wb_valid & (wb_c["div"] == ONE) & (wb_c["wxd"] == ONE) & (wb_waddr == id_rs2)
    h2 = ONE if wb_div_hit2 else h2
    for i in range(1, 32):
        sbv = sb[i].out()
        clr = ll_wen & (div_resp_waddr == c(i, width=5))
        h2 = ONE if ((sbv == ONE) & (id_rs2 == c(i, width=5)) & (clr == ZERO)) else h2
    hz2 = h2
    # ---------------- 停顿/冲刷 ----------------
    g_stall = ex_valid & (((ex_c["mem"] == ONE) & (dmem_fired == ZERO) & (io_dmem_req_ready == ZERO)) |
                           ((ex_c["div"] == ONE) & (div_fired == ZERO) & (div_req_ready == ZERO)))
    g_stall = g_stall | wb_load_pending   # W 级等 dmem resp：任意 ≥2 拍延迟均正确（tag 命中释放）
    stall_D = hz1 | hz2 | g_stall
    ex_redirect = ex_valid & (do_branch | do_jump)
    d_kill = ex_redirect | csr_redirect_valid
    ex_kill = csr_redirect_valid
    mem_kill = csr_redirect_valid

    # ---------------- ibuf 实例（取指请求-响应）----------------
    reset_vec40 = io_reset_vector & u(40, 0xFFFFFFFF)
    h_ibuf = m.instance(ibuf, name="ibuf", clk=clk, rst=rst,
                        redirect_valid=d_kill, redirect_pc=redir_target[0:40],
                        reset_vector=reset_vec40,
                        enq_ready=(stall_D | d_kill) == ZERO,
                        fetch_resp_valid=fetch_resp_valid,
                        fetch_resp_pc=fetch_resp_pc,
                        fetch_resp_data=fetch_resp_data)
    fetch_req_valid = h_ibuf["fetch_req_valid"].read()
    fetch_req_pc = h_ibuf["fetch_req_pc"].read()
    enq_valid = h_ibuf["enq_valid"].read()
    enq_pc = h_ibuf["enq_pc"].read()
    enq_insn = h_ibuf["enq_insn"].read()

    # ---------------- D 级：译码 + 推进 ----------------
    id_dec = decode_ctrl(m, enq_insn)
    take_enq = enq_valid & (stall_D == ZERO) & (d_kill == ZERO)
    id_valid.set(take_enq, when=ONE)
    id_pc.set(enq_pc, when=take_enq)
    id_insn.set(enq_insn, when=take_enq)
    for name, _w in CTRL_FIELDS:
        id_c[name].set(id_dec[name], when=take_enq)

    # E 级寄存（g_stall 保持；csr redirect 清）
    ex_valid.set(ex_valid if g_stall else (id_valid & (d_kill == ZERO)), when=ONE)
    ex_pc.set(ex_pc if g_stall else id_pc, when=ONE)
    ex_insn.set(ex_insn if g_stall else id_insn, when=ONE)
    ex_waddr.set(ex_waddr if g_stall else f_rd(m, id_insn), when=ONE)
    for name, _w in CTRL_FIELDS:
        ex_c[name].set(ex_c[name] if g_stall else id_c[name], when=ONE)
    # 捕获期旁路（D→E 捕获 rf 读值；M=alu 已就绪可旁路；W=wb_wdata 全可旁路；不可旁路源已停 D）
    r1q = u(64, 0)
    r2q = u(64, 0)
    for i in range(1, 32):
        r1q = rf[i].out() if (id_rs1 == c(i, width=5)) else r1q
        r2q = rf[i].out() if (id_rs2 == c(i, width=5)) else r2q
    cap1_hit_mem = mem_valid & (mem_c["wxd"] == ONE) & (mem_waddr == r1q)
    cap1_hit_wb = wb_valid & (wb_c["wxd"] == ONE) & (wb_waddr == r1q)
    cap1 = r1q
    cap1 = mem_alu if cap1_hit_mem else cap1
    cap1 = wb_wdata if cap1_hit_wb else cap1
    cap2_hit_mem = mem_valid & (mem_c["wxd"] == ONE) & (mem_waddr == r2q)
    cap2_hit_wb = wb_valid & (wb_c["wxd"] == ONE) & (wb_waddr == r2q)
    cap2 = r2q
    cap2 = mem_alu if cap2_hit_mem else cap2
    cap2 = wb_wdata if cap2_hit_wb else cap2
    ex_r1.set(ex_r1 if g_stall else cap1, when=ONE)
    ex_r2.set(ex_r2 if g_stall else cap2, when=ONE)

    # M 级寄存
    mem_valid.set(mem_valid if g_stall else (ZERO if mem_kill else ex_valid), when=ONE)
    mem_pc.set(mem_pc if g_stall else ex_pc, when=ONE)
    mem_insn.set(mem_insn if g_stall else ex_insn, when=ONE)
    mem_alu.set(mem_alu if g_stall else alu_out, when=ONE)
    mem_waddr.set(mem_waddr if g_stall else ex_waddr, when=ONE)
    mem_tag.set(mem_tag if g_stall else (ex_pc.out()[2:9] & u(DMEM_TAG, (1 << DMEM_TAG) - 1)), when=ONE)
    for name, _w in CTRL_FIELDS:
        mem_c[name].set(mem_c[name] if g_stall else ex_c[name], when=ONE)

    # W 级寄存（pending-load 冻结时保持；trap 重定向当拍 W 提交）
    wb_hold = wb_load_pending
    wb_valid.set((wb_valid if wb_hold else (ZERO if mem_kill else mem_valid)), when=ONE)
    wb_pc.set(wb_pc if wb_hold else mem_pc, when=ONE)
    wb_alu.set(wb_alu if wb_hold else mem_alu, when=ONE)
    wb_waddr.set(wb_waddr if wb_hold else mem_waddr, when=ONE)
    wb_insn.set(wb_insn if wb_hold else mem_insn, when=ONE)
    wb_tag.set(wb_tag if wb_hold else mem_tag, when=ONE)
    for name, _w in CTRL_FIELDS:
        wb_c[name].set(wb_c[name] if wb_hold else mem_c[name], when=ONE)

    # ---------------- 发射锁存 ----------------
    fire_dmem = ex_valid & (ex_c["mem"] == ONE) & (io_dmem_req_ready == ONE) & (dmem_fired == ZERO) & (g_stall == ZERO)
    fire_div = ex_valid & (ex_c["div"] == ONE) & (div_req_ready == ONE) & (div_fired == ZERO) & (g_stall == ZERO)
    dmem_fired.set(fire_dmem | (dmem_fired & g_stall), when=ONE)
    div_fired.set(fire_div | (div_fired & g_stall), when=ONE)
    div_pending.set(ONE, when=fire_div)
    div_pending.set(ZERO, when=ll_wen)   # TODO-2: trap 打断在途 div 时的 pending/sboard 清理（phase-2）
    div_pending_waddr.set(ex_waddr, when=fire_div)

    # ---------------- 寄存器堆写 ----------------
    rf_wen = (wb_valid & (wb_c["wxd"] == ONE) & (wb_c["div"] == ZERO)) | ll_wen
    rf_waddr = wb_waddr if (ll_wen == ZERO) else div_resp_waddr
    rf_wdata = wb_wdata if (ll_wen == ZERO) else div_resp_data
    for i in range(1, 32):
        rf[i].set(rf_wdata, when=(rf_wen & (rf_waddr == c(i, width=5))))

    # ---------------- sboard（clear 先于 set，RocketCore.scala:767-775）----------------
    for i in range(1, 32):
        v = sb[i].out()
        v = ZERO if (ll_wen & (div_resp_waddr == c(i, width=5))) else v
        v = ONE if (wb_valid & (wb_c["div"] == ONE) & (wb_c["wxd"] == ONE) & (wb_waddr == c(i, width=5))) else v
        sb[i].set(v, when=ONE)

    # ---------------- 输出 ----------------
    redir_any = ex_redirect | csr_redirect_valid
    redir_pc40 = (redir_target[0:40]) if (ex_redirect == ONE) else csr_redirect_pc[0:40]
    m.output("fetch_req_valid", fetch_req_valid | redir_any)   # 重定向当拍强制重发取指请求
    m.output("fetch_req_pc", (redir_pc40) if (redir_any == ONE) else fetch_req_pc)
    m.output("enq_ready", (stall_D | d_kill) == ZERO)

    addr_lo = alu_adder[2:5]
    m.output("io_dmem_req_valid", fire_dmem)
    m.output("io_dmem_req_bits_addr", alu_adder[0:40])
    m.output("io_dmem_req_bits_tag", ex_pc.out()[2:9])
    m.output("io_dmem_req_bits_cmd", ex_c["mem_cmd"])
    m.output("io_dmem_req_bits_size", f_funct3(m, ex_insn)[0:2])
    m.output("io_dmem_req_bits_signed", f_funct3(m, ex_insn)[2:3])
    m.output("io_dmem_req_bits_data", shift_left_bytes(m, ex_r2, addr_lo))
    m.output("io_dmem_req_bits_mask", store_mask(m, f_funct3(m, ex_insn), addr_lo))
    m.output("io_dmem_s1_kill", ZERO)
    m.output("io_dmem_s1_data_data", u(64, 0))
    m.output("io_dmem_s1_data_mask", u(8, 0))

    m.output("dbg_commit_valid", wb_valid & (wb_c["legal"] == ONE))
    m.output("dbg_commit_pc", wb_pc)
    m.output("dbg_commit_insn", wb_insn)
    pv = u(64, 0)
    for i in range(1, 32):
        pv = rf[i].out() if (dbg_probe_addr == c(i, width=5)) else pv
    m.output("dbg_probe_val", pv)
