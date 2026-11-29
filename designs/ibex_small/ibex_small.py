from __future__ import annotations

import json

from pycircuit import Circuit, module, mux, sext, u, zext


CPU_CONFIG = {
    "branch_predictor": False,
    "branch_target_alu": False,
    "debug_trigger": False,
    "icache": False,
    "pmp": False,
    "rv32e": False,
    "rv32m": "fast",
    "rv32zc": "zca",
    "secure": False,
    "writeback_stage": False,
}

IBEX_MAXPERF_CONFIG = {
    **CPU_CONFIG,
    "branch_target_alu": True,
    "rv32m": "single-cycle",
    "rv32zc": "zca_zcb_zcmp",
    "writeback_stage": True,
}

CV32E40P_CONFIG = {
    "corev_pulp": False,
    "fpu": False,
    "pmp": False,
    "pulp_cluster": False,
    "rv32c": True,
    "rv32m": "single-cycle-mul",
    "zfinx": False,
}


def _pack_i(m: Circuit, imm, rs1, funct3: int, rd, opcode: int = 0x13):
    return m.cat(imm, rs1, u(3, funct3), rd, u(7, opcode))


def _pack_r(m: Circuit, funct7: int, rs2, rs1, funct3: int, rd, opcode: int = 0x33):
    return m.cat(u(7, funct7), rs2, rs1, u(3, funct3), rd, u(7, opcode))


def _pack_s(m: Circuit, imm, rs2, rs1, funct3: int, opcode: int = 0x23):
    return m.cat(imm[5:12], rs2, rs1, u(3, funct3), imm[0:5], u(7, opcode))


def _pack_b(m: Circuit, imm, rs2, rs1, funct3: int, opcode: int = 0x63):
    return m.cat(
        imm[12:13],
        imm[5:11],
        rs2,
        rs1,
        u(3, funct3),
        imm[1:5],
        imm[11:12],
        u(7, opcode),
    )


def _pack_u(m: Circuit, imm, rd, opcode: int = 0x37):
    return m.cat(imm, rd, u(7, opcode))


def _pack_j(m: Circuit, imm, rd, opcode: int = 0x6F):
    return m.cat(
        imm[20:21],
        imm[1:11],
        imm[11:12],
        imm[12:20],
        rd,
        u(7, opcode),
    )


def _decompress_zca(m: Circuit, c):
    """Return (expanded RV32I instruction, legal) for one Zca half-word.

    Bit mappings follow the upstream Ibex compressed decoder anchored by the
    baseline contract.  Zcb/Zcmp and floating-point quadrants remain illegal.
    """

    zero1 = u(1, 0)
    zero5 = u(5, 0)
    q = c[0:2]
    cf3 = c[13:16]
    rd = c[7:12]
    rs2 = c[2:7]
    rd_p = m.cat(u(2, 1), c[2:5])
    rs1_p = m.cat(u(2, 1), c[7:10])

    expanded = u(32, 0x00000013)
    legal = zero1

    # Quadrant 0: stack-relative immediate and compact-register word memory.
    addi4spn_imm = m.cat(u(2, 0), c[7:11], c[11:13], c[5:6], c[6:7], u(2, 0))
    addi4spn = _pack_i(m, addi4spn_imm, u(5, 2), 0, rd_p)
    addi4spn_valid = (q == 0) & (cf3 == 0) & (c[5:13] != 0)
    expanded = mux(addi4spn_valid, addi4spn, expanded)
    legal = legal | addi4spn_valid

    compact_word_imm = m.cat(u(5, 0), c[5:6], c[10:13], c[6:7], u(2, 0))
    c_lw = _pack_i(m, compact_word_imm, rs1_p, 2, rd_p, opcode=0x03)
    c_lw_valid = (q == 0) & (cf3 == 2)
    expanded = mux(c_lw_valid, c_lw, expanded)
    legal = legal | c_lw_valid
    c_sw = _pack_s(m, compact_word_imm, rd_p, rs1_p, 2)
    c_sw_valid = (q == 0) & (cf3 == 6)
    expanded = mux(c_sw_valid, c_sw, expanded)
    legal = legal | c_sw_valid

    # Quadrant 1: immediate/control instructions and compact-register ALU.
    ci_imm = sext(m.cat(c[12:13], c[2:7]), width=12)
    c_addi = _pack_i(m, ci_imm, rd, 0, rd)
    c_addi_valid = (q == 1) & (cf3 == 0)
    expanded = mux(c_addi_valid, c_addi, expanded)
    legal = legal | c_addi_valid

    cj_imm = sext(
        m.cat(
            c[12:13],
            c[8:9],
            c[9:11],
            c[6:7],
            c[7:8],
            c[2:3],
            c[11:12],
            c[3:6],
            zero1,
        ),
        width=21,
    )
    c_j_rd = mux(cf3 == 1, u(5, 1), zero5)
    c_j = _pack_j(m, cj_imm, c_j_rd)
    c_j_valid = (q == 1) & ((cf3 == 1) | (cf3 == 5))
    expanded = mux(c_j_valid, c_j, expanded)
    legal = legal | c_j_valid

    c_li = _pack_i(m, ci_imm, zero5, 0, rd)
    c_li_valid = (q == 1) & (cf3 == 2)
    expanded = mux(c_li_valid, c_li, expanded)
    legal = legal | c_li_valid

    lui_imm = sext(m.cat(c[12:13], c[2:7]), width=20)
    c_lui = _pack_u(m, lui_imm, rd)
    addi16sp_imm = sext(
        m.cat(c[12:13], c[3:5], c[5:6], c[2:3], c[6:7], u(4, 0)),
        width=12,
    )
    c_addi16sp = _pack_i(m, addi16sp_imm, u(5, 2), 0, u(5, 2))
    c_lui_select = mux(rd == 2, c_addi16sp, c_lui)
    c_lui_valid = (q == 1) & (cf3 == 3) & (m.cat(c[12:13], c[2:7]) != 0)
    expanded = mux(c_lui_valid, c_lui_select, expanded)
    legal = legal | c_lui_valid

    shift_imm = m.cat(u(7, 0), c[2:7])
    c_srli = _pack_i(m, shift_imm, rs1_p, 5, rs1_p)
    c_srli_valid = (q == 1) & (cf3 == 4) & (c[10:12] == 0) & (c[12:13] == 0)
    expanded = mux(c_srli_valid, c_srli, expanded)
    legal = legal | c_srli_valid
    srai_imm = m.cat(u(7, 0x20), c[2:7])
    c_srai = _pack_i(m, srai_imm, rs1_p, 5, rs1_p)
    c_srai_valid = (q == 1) & (cf3 == 4) & (c[10:12] == 1) & (c[12:13] == 0)
    expanded = mux(c_srai_valid, c_srai, expanded)
    legal = legal | c_srai_valid
    c_andi = _pack_i(m, ci_imm, rs1_p, 7, rs1_p)
    c_andi_valid = (q == 1) & (cf3 == 4) & (c[10:12] == 2)
    expanded = mux(c_andi_valid, c_andi, expanded)
    legal = legal | c_andi_valid

    ca_selector = m.cat(c[12:13], c[5:7])
    c_sub = _pack_r(m, 0x20, rd_p, rs1_p, 0, rs1_p)
    c_xor = _pack_r(m, 0, rd_p, rs1_p, 4, rs1_p)
    c_or = _pack_r(m, 0, rd_p, rs1_p, 6, rs1_p)
    c_and = _pack_r(m, 0, rd_p, rs1_p, 7, rs1_p)
    ca_base = (q == 1) & (cf3 == 4) & (c[10:12] == 3)
    for selector, instruction in enumerate((c_sub, c_xor, c_or, c_and)):
        condition = ca_base & (ca_selector == selector)
        expanded = mux(condition, instruction, expanded)
        legal = legal | condition

    cb_imm = sext(
        m.cat(c[12:13], c[5:7], c[2:3], c[10:12], c[3:5], zero1),
        width=13,
    )
    c_beqz = _pack_b(m, cb_imm, zero5, rs1_p, 0)
    c_bnez = _pack_b(m, cb_imm, zero5, rs1_p, 1)
    c_beqz_valid = (q == 1) & (cf3 == 6)
    c_bnez_valid = (q == 1) & (cf3 == 7)
    expanded = mux(c_beqz_valid, c_beqz, expanded)
    expanded = mux(c_bnez_valid, c_bnez, expanded)
    legal = legal | c_beqz_valid | c_bnez_valid

    # Quadrant 2: stack word memory, shifts, register moves, and returns.
    c_slli = _pack_i(m, shift_imm, rd, 1, rd)
    c_slli_valid = (q == 2) & (cf3 == 0) & (c[12:13] == 0)
    expanded = mux(c_slli_valid, c_slli, expanded)
    legal = legal | c_slli_valid

    lwsp_imm = m.cat(u(4, 0), c[2:4], c[12:13], c[4:7], u(2, 0))
    c_lwsp = _pack_i(m, lwsp_imm, u(5, 2), 2, rd, opcode=0x03)
    c_lwsp_valid = (q == 2) & (cf3 == 2) & (rd != zero5)
    expanded = mux(c_lwsp_valid, c_lwsp, expanded)
    legal = legal | c_lwsp_valid

    c_mv = _pack_r(m, 0, rs2, zero5, 0, rd)
    c_jr = _pack_i(m, u(12, 0), rd, 0, zero5, opcode=0x67)
    c_add = _pack_r(m, 0, rs2, rd, 0, rd)
    c_ebreak = u(32, 0x00100073)
    c_jalr = _pack_i(m, u(12, 0), rd, 0, u(5, 1), opcode=0x67)
    cr_base = (q == 2) & (cf3 == 4)
    c_mv_valid = cr_base & (c[12:13] == 0) & (rs2 != zero5)
    c_jr_valid = cr_base & (c[12:13] == 0) & (rs2 == zero5) & (rd != zero5)
    c_add_valid = cr_base & (c[12:13] == 1) & (rs2 != zero5)
    c_ebreak_valid = cr_base & (c[12:13] == 1) & (rs2 == zero5) & (rd == zero5)
    c_jalr_valid = cr_base & (c[12:13] == 1) & (rs2 == zero5) & (rd != zero5)
    for condition, instruction in (
        (c_mv_valid, c_mv),
        (c_jr_valid, c_jr),
        (c_add_valid, c_add),
        (c_ebreak_valid, c_ebreak),
        (c_jalr_valid, c_jalr),
    ):
        expanded = mux(condition, instruction, expanded)
        legal = legal | condition

    swsp_imm = m.cat(u(4, 0), c[7:9], c[12:13], c[9:12], u(2, 0))
    c_swsp = _pack_s(m, swsp_imm, rs2, u(5, 2), 2)
    c_swsp_valid = (q == 2) & (cf3 == 6)
    expanded = mux(c_swsp_valid, c_swsp, expanded)
    legal = legal | c_swsp_valid

    return expanded, legal


def _attach_cpu_contract(m: Circuit, *, profile: str) -> None:
    """Stamp the gate-first contract consumed by CheckCPUContractPass."""

    if profile == "small":
        baseline = "ibex-small"
        microarch = "2stage-inorder-single-issue"
        config = CPU_CONFIG
        protocol = "ibex-simple-v1"
    elif profile == "maxperf":
        baseline = "ibex-maxperf"
        microarch = "3stage-inorder-single-issue"
        config = IBEX_MAXPERF_CONFIG
        protocol = "ibex-simple-v1"
    elif profile == "cv32e40p":
        baseline = "cv32e40p"
        microarch = "4stage-inorder-single-issue"
        config = CV32E40P_CONFIG
        protocol = "obi-v1"
    else:
        raise ValueError(f"unsupported CPU baseline profile: {profile}")

    m.set_func_attr("pyc.cpu.contract", "PYC-CPU-BASELINE-V1")
    m.set_func_attr("pyc.cpu.baseline", baseline)
    m.set_func_attr("pyc.cpu.isa", "rv32imc_zicsr")
    m.set_func_attr("pyc.cpu.microarch", microarch)
    m.set_func_attr("pyc.cpu.commit_schema", "LC-COMMIT-BUNDLE-V2")
    m.set_func_attr("pyc.cpu.commit_observation", "xfer")
    m.set_func_attr("pyc.cpu.instr_protocol", protocol)
    m.set_func_attr("pyc.cpu.data_protocol", protocol)
    m.set_func_attr(
        "pyc.cpu.config",
        json.dumps(config, sort_keys=True, separators=(",", ":")),
    )


@module(name="ibex_small")
def build(m: Circuit, *, profile: str = "small") -> None:
    """Shared Ibex baseline graph specialized by a compile-time profile.

    The module deliberately exposes its instruction/data buses and retirement
    bundle. Memory and test policy live in the harness, so both generated
    backends execute exactly the same state machine and external transactions.
    """

    maxperf = profile == "maxperf"
    cv32e40p = profile == "cv32e40p"
    pipelined = maxperf or cv32e40p
    _attach_cpu_contract(m, profile=profile)

    clk = m.clock("clk")
    rst = m.reset("rst")

    boot_addr_i = m.input("boot_addr_i", width=32)
    fetch_enable_i = m.input("fetch_enable_i", width=1)
    instr_gnt_i = m.input("instr_gnt_i", width=1)
    instr_rvalid_i = m.input("instr_rvalid_i", width=1)
    instr_rdata_i = m.input("instr_rdata_i", width=32)
    instr_err_i = m.input("instr_err_i", width=1)
    data_gnt_i = m.input("data_gnt_i", width=1)
    data_rvalid_i = m.input("data_rvalid_i", width=1)
    data_rdata_i = m.input("data_rdata_i", width=32)
    data_err_i = m.input("data_err_i", width=1)
    irq_software_i = m.input("irq_software_i", width=1)
    irq_timer_i = m.input("irq_timer_i", width=1)
    irq_external_i = m.input("irq_external_i", width=1)

    zero1 = u(1, 0)
    one1 = u(1, 1)
    zero2 = u(2, 0)
    zero4 = u(4, 0)
    zero5 = u(5, 0)
    zero12 = u(12, 0)
    zero32 = u(32, 0)

    started = m.out("started", clk=clk, rst=rst, width=1, init=0)
    pc = m.out("pc", clk=clk, rst=rst, width=32, init=0)
    instr_outstanding = m.out("instr_outstanding", clk=clk, rst=rst, width=1, init=0)
    cross_active = m.out("cross_active", clk=clk, rst=rst, width=1, init=0)
    cross_low_q = m.out("cross_low_q", clk=clk, rst=rst, width=16, init=0)
    order = m.out("order", clk=clk, rst=rst, width=64, init=0)
    cycle = m.out("cycle", clk=clk, rst=rst, width=64, init=0)

    mem_active = m.out("mem_active", clk=clk, rst=rst, width=1, init=0)
    mem_granted = m.out("mem_granted", clk=clk, rst=rst, width=1, init=0)
    mem_is_store_q = m.out("mem_is_store_q", clk=clk, rst=rst, width=1, init=0)
    mem_addr_q = m.out("mem_addr_q", clk=clk, rst=rst, width=32, init=0)
    mem_wdata_q = m.out("mem_wdata_q", clk=clk, rst=rst, width=32, init=0)
    mem_be_q = m.out("mem_be_q", clk=clk, rst=rst, width=4, init=0)
    mem_size_q = m.out("mem_size_q", clk=clk, rst=rst, width=3, init=0)
    mem_funct3_q = m.out("mem_funct3_q", clk=clk, rst=rst, width=3, init=0)
    mem_rd_q = m.out("mem_rd_q", clk=clk, rst=rst, width=5, init=0)
    mem_pc_q = m.out("mem_pc_q", clk=clk, rst=rst, width=32, init=0)
    mem_insn_q = m.out("mem_insn_q", clk=clk, rst=rst, width=32, init=0)
    mem_len_q = m.out("mem_len_q", clk=clk, rst=rst, width=3, init=0)

    # RV32MFast is modeled as an explicit multi-cycle ID/EX occupant.  The
    # arithmetic result and architectural metadata are captured at issue;
    # retirement happens only when the contract latency expires.
    m_active = m.out("m_active", clk=clk, rst=rst, width=1, init=0)
    m_count = m.out("m_count", clk=clk, rst=rst, width=6, init=0)
    m_result_q = m.out("m_result_q", clk=clk, rst=rst, width=32, init=0)
    m_rd_q = m.out("m_rd_q", clk=clk, rst=rst, width=5, init=0)
    m_pc_q = m.out("m_pc_q", clk=clk, rst=rst, width=32, init=0)
    m_insn_q = m.out("m_insn_q", clk=clk, rst=rst, width=32, init=0)
    m_len_q = m.out("m_len_q", clk=clk, rst=rst, width=3, init=0)

    # The three/four-stage profiles contain an architectural writeback stage.
    # Capture every completed ID/EX or LSU operation here before exposing it at
    # XFER-OBS.  The small specialization elides the entire state group.
    if pipelined:
        wb_stage_valid = m.out("wb_stage_valid", clk=clk, rst=rst, width=1, init=0)
        wb_stage_order = m.out("wb_stage_order", clk=clk, rst=rst, width=64, init=0)
        wb_stage_pc = m.out("wb_stage_pc", clk=clk, rst=rst, width=32, init=0)
        wb_stage_insn = m.out("wb_stage_insn", clk=clk, rst=rst, width=32, init=0)
        wb_stage_len = m.out("wb_stage_len", clk=clk, rst=rst, width=3, init=0)
        wb_stage_next_pc = m.out("wb_stage_next_pc", clk=clk, rst=rst, width=32, init=0)
        wb_stage_wb_valid = m.out("wb_stage_wb_valid", clk=clk, rst=rst, width=1, init=0)
        wb_stage_wb_rd = m.out("wb_stage_wb_rd", clk=clk, rst=rst, width=5, init=0)
        wb_stage_wb_data = m.out("wb_stage_wb_data", clk=clk, rst=rst, width=32, init=0)
        wb_stage_mem_valid = m.out("wb_stage_mem_valid", clk=clk, rst=rst, width=1, init=0)
        wb_stage_mem_is_store = m.out(
            "wb_stage_mem_is_store", clk=clk, rst=rst, width=1, init=0
        )
        wb_stage_mem_addr = m.out("wb_stage_mem_addr", clk=clk, rst=rst, width=32, init=0)
        wb_stage_mem_wdata = m.out("wb_stage_mem_wdata", clk=clk, rst=rst, width=32, init=0)
        wb_stage_mem_rdata = m.out("wb_stage_mem_rdata", clk=clk, rst=rst, width=32, init=0)
        wb_stage_mem_size = m.out("wb_stage_mem_size", clk=clk, rst=rst, width=3, init=0)
        wb_stage_mem_rmask = m.out("wb_stage_mem_rmask", clk=clk, rst=rst, width=4, init=0)
        wb_stage_mem_wmask = m.out("wb_stage_mem_wmask", clk=clk, rst=rst, width=4, init=0)
        wb_stage_trap_valid = m.out("wb_stage_trap_valid", clk=clk, rst=rst, width=1, init=0)
        wb_stage_trap_cause = m.out("wb_stage_trap_cause", clk=clk, rst=rst, width=32, init=0)

    # CV32E40P is the independent four-stage profile.  Its final observation
    # stage deliberately sits after writeback, making the additional pipeline
    # state visible in both generated backends without changing ISA semantics.
    if cv32e40p:
        ret_stage_valid = m.out("ret_stage_valid", clk=clk, rst=rst, width=1, init=0)
        ret_stage_order = m.out("ret_stage_order", clk=clk, rst=rst, width=64, init=0)
        ret_stage_pc = m.out("ret_stage_pc", clk=clk, rst=rst, width=32, init=0)
        ret_stage_insn = m.out("ret_stage_insn", clk=clk, rst=rst, width=32, init=0)
        ret_stage_len = m.out("ret_stage_len", clk=clk, rst=rst, width=3, init=0)
        ret_stage_next_pc = m.out("ret_stage_next_pc", clk=clk, rst=rst, width=32, init=0)
        ret_stage_wb_valid = m.out("ret_stage_wb_valid", clk=clk, rst=rst, width=1, init=0)
        ret_stage_wb_rd = m.out("ret_stage_wb_rd", clk=clk, rst=rst, width=5, init=0)
        ret_stage_wb_data = m.out("ret_stage_wb_data", clk=clk, rst=rst, width=32, init=0)
        ret_stage_mem_valid = m.out("ret_stage_mem_valid", clk=clk, rst=rst, width=1, init=0)
        ret_stage_mem_is_store = m.out(
            "ret_stage_mem_is_store", clk=clk, rst=rst, width=1, init=0
        )
        ret_stage_mem_addr = m.out("ret_stage_mem_addr", clk=clk, rst=rst, width=32, init=0)
        ret_stage_mem_wdata = m.out("ret_stage_mem_wdata", clk=clk, rst=rst, width=32, init=0)
        ret_stage_mem_rdata = m.out("ret_stage_mem_rdata", clk=clk, rst=rst, width=32, init=0)
        ret_stage_mem_size = m.out("ret_stage_mem_size", clk=clk, rst=rst, width=3, init=0)
        ret_stage_mem_rmask = m.out("ret_stage_mem_rmask", clk=clk, rst=rst, width=4, init=0)
        ret_stage_mem_wmask = m.out("ret_stage_mem_wmask", clk=clk, rst=rst, width=4, init=0)
        ret_stage_trap_valid = m.out("ret_stage_trap_valid", clk=clk, rst=rst, width=1, init=0)
        ret_stage_trap_cause = m.out("ret_stage_trap_cause", clk=clk, rst=rst, width=32, init=0)

    # Minimal machine-mode CSR bank used by the baseline programs.  Counter
    # CSRs are views of the architectural cycle/order state and are read-only.
    csr_mstatus = m.out("csr_mstatus", clk=clk, rst=rst, width=32, init=0)
    csr_mtvec = m.out("csr_mtvec", clk=clk, rst=rst, width=32, init=0)
    csr_mscratch = m.out("csr_mscratch", clk=clk, rst=rst, width=32, init=0)
    csr_mepc = m.out("csr_mepc", clk=clk, rst=rst, width=32, init=0)
    csr_mcause = m.out("csr_mcause", clk=clk, rst=rst, width=32, init=0)

    # Retirement is an architectural transfer.  Register the complete bundle
    # so it is stable at XFER-OBS after sequential state has committed.
    commit_valid_q = m.out("commit_valid_q", clk=clk, rst=rst, width=1, init=0)
    commit_order_q = m.out("commit_order_q", clk=clk, rst=rst, width=64, init=0)
    commit_pc_q = m.out("commit_pc_q", clk=clk, rst=rst, width=32, init=0)
    commit_insn_q = m.out("commit_insn_q", clk=clk, rst=rst, width=32, init=0)
    commit_len_q = m.out("commit_len_q", clk=clk, rst=rst, width=3, init=0)
    commit_next_pc_q = m.out("commit_next_pc_q", clk=clk, rst=rst, width=32, init=0)
    wb_valid_q = m.out("wb_valid_q", clk=clk, rst=rst, width=1, init=0)
    wb_rd_q = m.out("wb_rd_q", clk=clk, rst=rst, width=5, init=0)
    wb_data_q = m.out("wb_data_q", clk=clk, rst=rst, width=32, init=0)
    commit_mem_valid_q = m.out("commit_mem_valid_q", clk=clk, rst=rst, width=1, init=0)
    commit_mem_is_store_q = m.out("commit_mem_is_store_q", clk=clk, rst=rst, width=1, init=0)
    commit_mem_addr_q = m.out("commit_mem_addr_q", clk=clk, rst=rst, width=32, init=0)
    commit_mem_wdata_q = m.out("commit_mem_wdata_q", clk=clk, rst=rst, width=32, init=0)
    commit_mem_rdata_q = m.out("commit_mem_rdata_q", clk=clk, rst=rst, width=32, init=0)
    commit_mem_size_q = m.out("commit_mem_size_q", clk=clk, rst=rst, width=3, init=0)
    commit_mem_rmask_q = m.out("commit_mem_rmask_q", clk=clk, rst=rst, width=4, init=0)
    commit_mem_wmask_q = m.out("commit_mem_wmask_q", clk=clk, rst=rst, width=4, init=0)
    trap_valid_q = m.out("trap_valid_q", clk=clk, rst=rst, width=1, init=0)
    trap_cause_q = m.out("trap_cause_q", clk=clk, rst=rst, width=32, init=0)

    gpr = [m.out(f"x{i}", clk=clk, rst=rst, width=32, init=0) for i in range(1, 32)]

    start_fire = (~started.out()) & fetch_enable_i
    instr_req_o = (
        started.out()
        & fetch_enable_i
        & (~instr_outstanding.out())
        & (~mem_active.out())
        & (~m_active.out())
    )
    instr_base_addr = pc.out() & u(32, 0xFFFFFFFC)
    instr_cross_addr = (pc.out() + 2) & u(32, 0xFFFFFFFC)
    instr_addr_o = mux(cross_active.out(), instr_cross_addr, instr_base_addr)
    instr_accept = instr_req_o & instr_gnt_i
    fetch_resp = (
        instr_outstanding.out()
        & instr_rvalid_i
        & (~mem_active.out())
        & (~m_active.out())
    )
    first_half = mux(pc.out()[1:2], instr_rdata_i[16:32], instr_rdata_i[0:16])
    cross_start = (
        fetch_resp
        & (~cross_active.out())
        & pc.out()[1:2]
        & (first_half[0:2] == 3)
        & (~instr_err_i)
    )
    exec_fire = fetch_resp & (~cross_start)
    first_raw = mux(pc.out()[1:2], zext(first_half, width=32), instr_rdata_i)
    cross_raw = m.cat(instr_rdata_i[0:16], cross_low_q.out())
    raw_insn = mux(cross_active.out(), cross_raw, first_raw)
    is_compressed = raw_insn[0:2] != 3
    decompressed_insn, compressed_legal = _decompress_zca(m, raw_insn[0:16])
    insn = mux(is_compressed, decompressed_insn, raw_insn)
    trace_insn = mux(is_compressed, zext(raw_insn[0:16], width=32), raw_insn)
    instr_len = mux(is_compressed, u(3, 2), u(3, 4))
    opcode = insn[0:7]
    rd = insn[7:12]
    funct3 = insn[12:15]
    rs1_idx = insn[15:20]
    rs2_idx = insn[20:25]
    funct7 = insn[25:32]
    csr_addr = insn[20:32]

    rs1 = zero32
    rs2 = zero32
    for i in range(1, 32):
        rs1 = mux(rs1_idx == i, gpr[i - 1].out(), rs1)
        rs2 = mux(rs2_idx == i, gpr[i - 1].out(), rs2)

    imm_i = sext(insn[20:32], width=32)
    imm_s = sext(m.cat(insn[25:32], insn[7:12]), width=32)
    imm_b = sext(m.cat(insn[31:32], insn[7:8], insn[25:31], insn[8:12], zero1), width=32)
    imm_u = m.cat(insn[12:32], zero12)
    imm_j = sext(m.cat(insn[31:32], insn[12:20], insn[20:21], insn[21:31], zero1), width=32)

    op_load = opcode == 0x03
    op_misc_mem = opcode == 0x0F
    op_imm = opcode == 0x13
    op_auipc = opcode == 0x17
    op_store = opcode == 0x23
    op_reg = opcode == 0x33
    op_lui = opcode == 0x37
    op_branch = opcode == 0x63
    op_jalr = opcode == 0x67
    op_jal = opcode == 0x6F
    op_system = opcode == 0x73

    f3_0 = funct3 == 0
    f3_1 = funct3 == 1
    f3_2 = funct3 == 2
    f3_3 = funct3 == 3
    f3_4 = funct3 == 4
    f3_5 = funct3 == 5
    f3_6 = funct3 == 6
    f3_7 = funct3 == 7
    f7_zero = funct7 == 0
    f7_m = funct7 == 1
    f7_alt = funct7 == 0x20

    is_32bit = insn[0:2] == 3
    legal_load = op_load & (f3_0 | f3_1 | f3_2 | f3_4 | f3_5)
    legal_store = op_store & (f3_0 | f3_1 | f3_2)
    legal_branch = op_branch & (f3_0 | f3_1 | f3_4 | f3_5 | f3_6 | f3_7)
    legal_jalr = op_jalr & f3_0
    legal_op_imm = op_imm & (
        f3_0
        | f3_2
        | f3_3
        | f3_4
        | f3_6
        | f3_7
        | (f3_1 & f7_zero)
        | (f3_5 & (f7_zero | f7_alt))
    )
    legal_op_reg = op_reg & (
        (f7_zero & (f3_0 | f3_1 | f3_2 | f3_3 | f3_4 | f3_5 | f3_6 | f3_7))
        | (f7_m & (f3_0 | f3_1 | f3_2 | f3_3 | f3_4 | f3_5 | f3_6 | f3_7))
        | (f7_alt & (f3_0 | f3_5))
    )
    m_op = op_reg & f7_m
    system_ecall = op_system & f3_0 & (csr_addr == 0)
    system_ebreak = op_system & f3_0 & (csr_addr == 1)
    csr_access = op_system & (f3_1 | f3_2 | f3_3 | f3_5 | f3_6 | f3_7)
    csr_supported = (
        (csr_addr == 0x300)
        | (csr_addr == 0x305)
        | (csr_addr == 0x340)
        | (csr_addr == 0x341)
        | (csr_addr == 0x342)
        | (csr_addr == 0xC00)
        | (csr_addr == 0xC01)
        | (csr_addr == 0xC02)
        | (csr_addr == 0xC80)
        | (csr_addr == 0xC81)
        | (csr_addr == 0xC82)
    )
    csr_write_command = f3_1 | f3_5
    csr_set_clear_command = f3_2 | f3_3 | f3_6 | f3_7
    csr_write_intent = csr_write_command | (csr_set_clear_command & (rs1_idx != zero5))
    csr_read_only = csr_addr[10:12] == 3
    legal_csr = csr_access & csr_supported & (~(csr_read_only & csr_write_intent))
    system_trap = system_ecall | system_ebreak
    legal_system = system_trap | legal_csr
    legal_nonmem = (
        legal_op_imm
        | legal_op_reg
        | op_lui
        | op_auipc
        | legal_branch
        | legal_jalr
        | op_jal
        | op_misc_mem
        | legal_system
    )
    legal = (
        is_32bit
        & (legal_load | legal_store | legal_nonmem)
        & (~(is_compressed & (~compressed_legal)))
    )

    shamt_i = insn[20:25]
    shamt_r = rs2[0:5]
    alu_result = zero32
    alu_result = mux(op_lui, imm_u, alu_result)
    alu_result = mux(op_auipc, pc.out() + imm_u, alu_result)
    seq_pc = pc.out() + mux(is_compressed, u(32, 2), u(32, 4))
    alu_result = mux(op_jal | legal_jalr, seq_pc, alu_result)
    alu_result = mux(op_imm & f3_0, rs1 + imm_i, alu_result)
    alu_result = mux(op_imm & f3_2, zext(rs1.slt(imm_i), width=32), alu_result)
    alu_result = mux(op_imm & f3_3, zext(rs1.ult(imm_i), width=32), alu_result)
    alu_result = mux(op_imm & f3_4, rs1 ^ imm_i, alu_result)
    alu_result = mux(op_imm & f3_6, rs1 | imm_i, alu_result)
    alu_result = mux(op_imm & f3_7, rs1 & imm_i, alu_result)
    alu_result = mux(op_imm & f3_1, rs1.shl(amount=shamt_i), alu_result)
    alu_result = mux(op_imm & f3_5 & f7_zero, rs1.lshr(amount=shamt_i), alu_result)
    alu_result = mux(op_imm & f3_5 & f7_alt, rs1.ashr(amount=shamt_i), alu_result)
    alu_result = mux(op_reg & f3_0 & f7_zero, rs1 + rs2, alu_result)
    alu_result = mux(op_reg & f3_0 & f7_alt, rs1 - rs2, alu_result)
    alu_result = mux(op_reg & f3_1 & f7_zero, rs1.shl(amount=shamt_r), alu_result)
    alu_result = mux(op_reg & f3_2 & f7_zero, zext(rs1.slt(rs2), width=32), alu_result)
    alu_result = mux(op_reg & f3_3 & f7_zero, zext(rs1.ult(rs2), width=32), alu_result)
    alu_result = mux(op_reg & f3_4 & f7_zero, rs1 ^ rs2, alu_result)
    alu_result = mux(op_reg & f3_5 & f7_zero, rs1.lshr(amount=shamt_r), alu_result)
    alu_result = mux(op_reg & f3_5 & f7_alt, rs1.ashr(amount=shamt_r), alu_result)
    alu_result = mux(op_reg & f3_6 & f7_zero, rs1 | rs2, alu_result)
    alu_result = mux(op_reg & f3_7 & f7_zero, rs1 & rs2, alu_result)

    csr_read = zero32
    csr_read = mux(csr_addr == 0x300, csr_mstatus.out(), csr_read)
    csr_read = mux(csr_addr == 0x305, csr_mtvec.out(), csr_read)
    csr_read = mux(csr_addr == 0x340, csr_mscratch.out(), csr_read)
    csr_read = mux(csr_addr == 0x341, csr_mepc.out(), csr_read)
    csr_read = mux(csr_addr == 0x342, csr_mcause.out(), csr_read)
    csr_read = mux((csr_addr == 0xC00) | (csr_addr == 0xC01), cycle.out()[0:32], csr_read)
    csr_read = mux(csr_addr == 0xC02, order.out()[0:32], csr_read)
    csr_read = mux((csr_addr == 0xC80) | (csr_addr == 0xC81), cycle.out()[32:64], csr_read)
    csr_read = mux(csr_addr == 0xC82, order.out()[32:64], csr_read)
    alu_result = mux(legal_csr, csr_read, alu_result)

    # RV32M arithmetic is fully specified in the dialect graph.  In
    # particular, do not inherit C++/SystemVerilog divide-by-zero behavior.
    rs1_u64 = zext(rs1, width=64)
    rs2_u64 = zext(rs2, width=64)
    rs1_s64 = sext(rs1, width=64)
    rs2_s64 = sext(rs2, width=64)
    mul_uu = rs1_u64 * rs2_u64
    mul_ss = rs1_s64 * rs2_s64
    mul_su = rs1_s64 * rs2_u64

    div_zero = rs2 == zero32
    div_overflow = (rs1 == u(32, 0x80000000)) & (rs2 == u(32, 0xFFFFFFFF))
    safe_divisor = mux(div_zero, u(32, 1), rs2)
    div_signed = rs1.as_signed() // safe_divisor.as_signed()
    rem_signed = rs1.as_signed() % safe_divisor.as_signed()
    div_unsigned = rs1 // safe_divisor
    rem_unsigned = rs1 % safe_divisor
    div_result = mux(div_overflow, u(32, 0x80000000), div_signed)
    div_result = mux(div_zero, u(32, 0xFFFFFFFF), div_result)
    divu_result = mux(div_zero, u(32, 0xFFFFFFFF), div_unsigned)
    rem_result = mux(div_overflow, zero32, rem_signed)
    rem_result = mux(div_zero, rs1, rem_result)
    remu_result = mux(div_zero, rs1, rem_unsigned)

    m_result = mul_uu[0:32]
    m_result = mux(f3_1, mul_ss[32:64], m_result)
    m_result = mux(f3_2, mul_su[32:64], m_result)
    m_result = mux(f3_3, mul_uu[32:64], m_result)
    m_result = mux(f3_4, div_result, m_result)
    m_result = mux(f3_5, divu_result, m_result)
    m_result = mux(f3_6, rem_result, m_result)
    m_result = mux(f3_7, remu_result, m_result)

    branch_taken = (
        (f3_0 & (rs1 == rs2))
        | (f3_1 & (rs1 != rs2))
        | (f3_4 & rs1.slt(rs2))
        | (f3_5 & rs1.sge(rs2))
        | (f3_6 & rs1.ult(rs2))
        | (f3_7 & rs1.uge(rs2))
    )
    branch_pc = pc.out() + imm_b
    jal_pc = pc.out() + imm_j
    jalr_pc = (rs1 + imm_i) & u(32, 0xFFFFFFFE)
    next_pc_exec = seq_pc
    next_pc_exec = mux(op_branch & branch_taken, branch_pc, next_pc_exec)
    next_pc_exec = mux(op_jal, jal_pc, next_pc_exec)
    next_pc_exec = mux(legal_jalr, jalr_pc, next_pc_exec)

    data_addr_calc = rs1 + mux(op_store, imm_s, imm_i)
    addr_offset = data_addr_calc[0:2]
    load_half_misaligned = f3_1 | f3_5
    load_word_misaligned = f3_2
    store_half_misaligned = f3_1
    store_word_misaligned = f3_2
    load_misaligned = legal_load & (
        (load_half_misaligned & data_addr_calc[0:1])
        | (load_word_misaligned & (addr_offset != zero2))
    )
    store_misaligned = legal_store & (
        (store_half_misaligned & data_addr_calc[0:1])
        | (store_word_misaligned & (addr_offset != zero2))
    )
    mem_misaligned = load_misaligned | store_misaligned

    byte_shift = zext(addr_offset, width=32).shl(amount=3)
    store_wdata = rs2.shl(amount=byte_shift)
    byte_be = mux(addr_offset == 0, u(4, 0x1), u(4, 0x2))
    byte_be = mux(addr_offset == 2, u(4, 0x4), byte_be)
    byte_be = mux(addr_offset == 3, u(4, 0x8), byte_be)
    half_be = mux(data_addr_calc[1:2], u(4, 0xC), u(4, 0x3))
    store_be = mux(f3_0, byte_be, mux(f3_1, half_be, u(4, 0xF)))
    store_size = mux(f3_0, u(3, 0), mux(f3_1, u(3, 1), u(3, 2)))
    irq_any = irq_software_i | irq_timer_i | irq_external_i
    start_mem = (
        exec_fire
        & legal
        & (legal_load | legal_store)
        & (~mem_misaligned)
        & (~instr_err_i)
        & (~irq_any)
    )
    m_is_low_mul = f3_0
    m_is_high_mul = f3_1 | f3_2 | f3_3
    if pipelined:
        # Single-cycle multiplier profiles retire low MUL through WB without
        # occupying the multicycle unit. MULH variants occupy one extra execute
        # cycle; the iterative divider retains the frozen Ibex divide latency.
        start_m = (
            exec_fire
            & legal
            & m_op
            & (~m_is_low_mul)
            & (~instr_err_i)
            & (~irq_any)
        )
        m_initial_count = u(6, 36)
        m_initial_count = mux(div_zero, u(6, 1), m_initial_count)
        m_initial_count = mux(m_is_high_mul, u(6, 1), m_initial_count)
    else:
        start_m = exec_fire & legal & m_op & (~instr_err_i) & (~irq_any)
        m_initial_count = u(6, 36)
        m_initial_count = mux(div_zero, u(6, 1), m_initial_count)
        m_initial_count = mux(m_is_high_mul, u(6, 3), m_initial_count)
        m_initial_count = mux(m_is_low_mul, u(6, 2), m_initial_count)
    m_finish = m_active.out() & (m_count.out() == 1)

    exec_trap = instr_err_i | (~legal) | mem_misaligned | system_trap | irq_any
    exec_commit = exec_fire & (~start_mem) & (~start_m)
    exec_writes_rd = legal & (~exec_trap) & (
        legal_op_imm | legal_op_reg | op_lui | op_auipc | op_jal | legal_jalr | legal_csr
    )
    exec_wb_valid = exec_commit & exec_writes_rd & (rd != zero5)

    data_req_o = mem_active.out() & (~mem_granted.out())
    data_accept = data_req_o & data_gnt_i
    data_resp_fire = mem_active.out() & data_rvalid_i & (mem_granted.out() | data_accept)
    load_shift = zext(mem_addr_q.out()[0:2], width=32).shl(amount=3)
    load_word_shifted = data_rdata_i.lshr(amount=load_shift)
    load_byte = load_word_shifted[0:8]
    load_half = load_word_shifted[0:16]
    load_result = data_rdata_i
    load_result = mux(mem_funct3_q.out() == 0, sext(load_byte, width=32), load_result)
    load_result = mux(mem_funct3_q.out() == 1, sext(load_half, width=32), load_result)
    load_result = mux(mem_funct3_q.out() == 4, zext(load_byte, width=32), load_result)
    load_result = mux(mem_funct3_q.out() == 5, zext(load_half, width=32), load_result)
    data_wb_valid = data_resp_fire & (~mem_is_store_q.out()) & (~data_err_i) & (mem_rd_q.out() != zero5)

    retire_event = exec_commit | data_resp_fire | m_finish
    retire_pc = mux(data_resp_fire, mem_pc_q.out(), pc.out())
    retire_pc = mux(m_finish, m_pc_q.out(), retire_pc)
    retire_insn = mux(data_resp_fire, mem_insn_q.out(), trace_insn)
    retire_insn = mux(m_finish, m_insn_q.out(), retire_insn)
    retire_len = mux(data_resp_fire, mem_len_q.out(), instr_len)
    retire_len = mux(m_finish, m_len_q.out(), retire_len)
    retire_next_pc = mux(
        data_resp_fire,
        mem_pc_q.out() + zext(mem_len_q.out(), width=32),
        next_pc_exec,
    )
    retire_next_pc = mux(exec_commit & exec_trap, pc.out(), retire_next_pc)
    retire_next_pc = mux(
        m_finish,
        m_pc_q.out() + zext(m_len_q.out(), width=32),
        retire_next_pc,
    )
    m_wb_valid = m_finish & (m_rd_q.out() != zero5)
    retire_wb_valid = exec_wb_valid | data_wb_valid | m_wb_valid
    retire_wb_rd = mux(data_resp_fire, mem_rd_q.out(), rd)
    retire_wb_rd = mux(m_finish, m_rd_q.out(), retire_wb_rd)
    retire_wb_data = mux(data_resp_fire, load_result, alu_result)
    retire_wb_data = mux(m_finish, m_result_q.out(), retire_wb_data)
    if pipelined:
        retire_wb_data = mux(exec_fire & m_op & m_is_low_mul, m_result, retire_wb_data)
    retire_mem_valid = data_resp_fire
    retire_trap_valid = (exec_commit & exec_trap) | (data_resp_fire & data_err_i)
    trap_cause = u(32, 2)
    trap_cause = mux(instr_err_i, u(32, 1), trap_cause)
    trap_cause = mux(load_misaligned, u(32, 4), trap_cause)
    trap_cause = mux(store_misaligned, u(32, 6), trap_cause)
    trap_cause = mux(system_ecall, u(32, 11), trap_cause)
    trap_cause = mux(system_ebreak, u(32, 3), trap_cause)
    trap_cause = mux(irq_any, u(32, 0x8000000B), trap_cause)
    data_error_cause = mux(mem_is_store_q.out(), u(32, 7), u(32, 5))
    trap_cause = mux(data_resp_fire & data_err_i, data_error_cause, trap_cause)

    # Select the architectural transfer source.  Small exposes a completion
    # directly through its registered commit bundle. Three/four-stage profiles
    # first traverse explicit WB state; CV32E40P then traverses one more
    # architectural observation stage.
    commit_event = retire_event
    commit_order = order.out()
    commit_pc = retire_pc
    commit_insn = retire_insn
    commit_len = retire_len
    commit_next_pc = retire_next_pc
    commit_wb_valid = retire_wb_valid
    commit_wb_rd = retire_wb_rd
    commit_wb_data = retire_wb_data
    commit_mem_valid = retire_mem_valid
    commit_mem_is_store = mem_is_store_q.out()
    commit_mem_addr = mem_addr_q.out()
    commit_mem_wdata = mem_wdata_q.out()
    commit_mem_rdata = data_rdata_i
    commit_mem_size = mem_size_q.out()
    commit_mem_rmask = mux(
        data_resp_fire & (~mem_is_store_q.out()), mem_be_q.out(), zero4
    )
    commit_mem_wmask = mux(data_resp_fire & mem_is_store_q.out(), mem_be_q.out(), zero4)
    commit_trap_valid = retire_trap_valid
    commit_trap_cause = trap_cause
    if pipelined:
        commit_event = wb_stage_valid.out()
        commit_order = wb_stage_order.out()
        commit_pc = wb_stage_pc.out()
        commit_insn = wb_stage_insn.out()
        commit_len = wb_stage_len.out()
        commit_next_pc = wb_stage_next_pc.out()
        commit_wb_valid = wb_stage_wb_valid.out()
        commit_wb_rd = wb_stage_wb_rd.out()
        commit_wb_data = wb_stage_wb_data.out()
        commit_mem_valid = wb_stage_mem_valid.out()
        commit_mem_is_store = wb_stage_mem_is_store.out()
        commit_mem_addr = wb_stage_mem_addr.out()
        commit_mem_wdata = wb_stage_mem_wdata.out()
        commit_mem_rdata = wb_stage_mem_rdata.out()
        commit_mem_size = wb_stage_mem_size.out()
        commit_mem_rmask = wb_stage_mem_rmask.out()
        commit_mem_wmask = wb_stage_mem_wmask.out()
        commit_trap_valid = wb_stage_trap_valid.out()
        commit_trap_cause = wb_stage_trap_cause.out()
    if cv32e40p:
        commit_event = ret_stage_valid.out()
        commit_order = ret_stage_order.out()
        commit_pc = ret_stage_pc.out()
        commit_insn = ret_stage_insn.out()
        commit_len = ret_stage_len.out()
        commit_next_pc = ret_stage_next_pc.out()
        commit_wb_valid = ret_stage_wb_valid.out()
        commit_wb_rd = ret_stage_wb_rd.out()
        commit_wb_data = ret_stage_wb_data.out()
        commit_mem_valid = ret_stage_mem_valid.out()
        commit_mem_is_store = ret_stage_mem_is_store.out()
        commit_mem_addr = ret_stage_mem_addr.out()
        commit_mem_wdata = ret_stage_mem_wdata.out()
        commit_mem_rdata = ret_stage_mem_rdata.out()
        commit_mem_size = ret_stage_mem_size.out()
        commit_mem_rmask = ret_stage_mem_rmask.out()
        commit_mem_wmask = ret_stage_mem_wmask.out()
        commit_trap_valid = ret_stage_trap_valid.out()
        commit_trap_cause = ret_stage_trap_cause.out()

    # CV32E40P's architectural state update happens in WB, while its public
    # retirement observation is one stage later. This is the same split used
    # by the independent handwritten profile.
    state_event = commit_event
    state_wb_valid = commit_wb_valid
    state_wb_rd = commit_wb_rd
    state_wb_data = commit_wb_data
    if cv32e40p:
        state_event = wb_stage_valid.out()
        state_wb_valid = wb_stage_wb_valid.out()
        state_wb_rd = wb_stage_wb_rd.out()
        state_wb_data = wb_stage_wb_data.out()

    m.output("instr_req_o", instr_req_o)
    m.output("instr_addr_o", instr_addr_o)
    m.output("data_req_o", data_req_o)
    m.output("data_we_o", mem_is_store_q.out())
    m.output("data_be_o", mem_be_q.out())
    m.output("data_addr_o", mem_addr_q.out())
    m.output("data_wdata_o", mem_wdata_q.out())
    m.output("commit_valid", commit_valid_q.out())
    m.output("commit_order", commit_order_q.out())
    m.output("commit_pc", commit_pc_q.out())
    m.output("commit_insn", commit_insn_q.out())
    m.output("commit_len", commit_len_q.out())
    m.output("commit_next_pc", commit_next_pc_q.out())
    m.output("wb_valid", wb_valid_q.out())
    m.output("wb_rd", wb_rd_q.out())
    m.output("wb_data", wb_data_q.out())
    m.output("mem_valid", commit_mem_valid_q.out())
    m.output("mem_is_store", commit_mem_is_store_q.out())
    m.output("mem_addr", commit_mem_addr_q.out())
    m.output("mem_wdata", commit_mem_wdata_q.out())
    m.output("mem_rdata", commit_mem_rdata_q.out())
    m.output("mem_size", commit_mem_size_q.out())
    m.output("mem_rmask", commit_mem_rmask_q.out())
    m.output("mem_wmask", commit_mem_wmask_q.out())
    m.output("trap_valid", trap_valid_q.out())
    m.output("trap_cause", trap_cause_q.out())
    m.output("cycle_count", cycle.out())

    started.set(one1, when=start_fire)

    pc_next = pc.out()
    pc_next = mux(start_fire, boot_addr_i, pc_next)
    pc_next = mux(exec_commit & (~exec_trap), next_pc_exec, pc_next)
    pc_next = mux(
        data_resp_fire & (~data_err_i),
        mem_pc_q.out() + zext(mem_len_q.out(), width=32),
        pc_next,
    )
    pc_next = mux(m_finish, m_pc_q.out() + zext(m_len_q.out(), width=32), pc_next)
    pc.set(pc_next)

    instr_outstanding_next = instr_outstanding.out()
    instr_outstanding_next = mux(instr_accept, one1, instr_outstanding_next)
    instr_outstanding_next = mux(fetch_resp, zero1, instr_outstanding_next)
    instr_outstanding.set(instr_outstanding_next)

    cross_complete = fetch_resp & cross_active.out()
    cross_active_next = cross_active.out()
    cross_active_next = mux(cross_start, one1, cross_active_next)
    cross_active_next = mux(cross_complete, zero1, cross_active_next)
    cross_active.set(cross_active_next)
    cross_low_q.set(first_half, when=cross_start)

    mem_active_next = mem_active.out()
    mem_active_next = mux(start_mem, one1, mem_active_next)
    mem_active_next = mux(data_resp_fire, zero1, mem_active_next)
    mem_active.set(mem_active_next)
    mem_granted_next = mem_granted.out()
    mem_granted_next = mux(start_mem, zero1, mem_granted_next)
    mem_granted_next = mux(data_accept, one1, mem_granted_next)
    mem_granted_next = mux(data_resp_fire, zero1, mem_granted_next)
    mem_granted.set(mem_granted_next)

    mem_is_store_q.set(legal_store, when=start_mem)
    mem_addr_q.set(data_addr_calc, when=start_mem)
    mem_wdata_q.set(store_wdata, when=start_mem)
    mem_be_q.set(store_be, when=start_mem)
    mem_size_q.set(store_size, when=start_mem)
    mem_funct3_q.set(funct3, when=start_mem)
    mem_rd_q.set(rd, when=start_mem)
    mem_pc_q.set(pc.out(), when=start_mem)
    mem_insn_q.set(trace_insn, when=start_mem)
    mem_len_q.set(instr_len, when=start_mem)

    csr_source = mux(f3_5 | f3_6 | f3_7, zext(rs1_idx, width=32), rs1)
    csr_write_value = csr_source
    csr_write_value = mux(f3_2 | f3_6, csr_read | csr_source, csr_write_value)
    csr_write_value = mux(f3_3 | f3_7, csr_read & (~csr_source), csr_write_value)
    csr_write_enable = exec_commit & legal_csr & csr_write_intent
    csr_mstatus.set(csr_write_value, when=csr_write_enable & (csr_addr == 0x300))
    csr_mtvec.set(csr_write_value, when=csr_write_enable & (csr_addr == 0x305))
    csr_mscratch.set(csr_write_value, when=csr_write_enable & (csr_addr == 0x340))

    trap_state_update = exec_commit & exec_trap
    csr_mepc_next = csr_mepc.out()
    csr_mepc_next = mux(csr_write_enable & (csr_addr == 0x341), csr_write_value, csr_mepc_next)
    csr_mepc_next = mux(trap_state_update, pc.out(), csr_mepc_next)
    csr_mepc.set(csr_mepc_next)
    csr_mcause_next = csr_mcause.out()
    csr_mcause_next = mux(csr_write_enable & (csr_addr == 0x342), csr_write_value, csr_mcause_next)
    csr_mcause_next = mux(trap_state_update, trap_cause, csr_mcause_next)
    csr_mcause.set(csr_mcause_next)

    m_active_next = m_active.out()
    m_active_next = mux(start_m, one1, m_active_next)
    m_active_next = mux(m_finish, zero1, m_active_next)
    m_active.set(m_active_next)
    m_count_next = m_count.out()
    m_count_next = mux(m_active.out() & (~m_finish), m_count.out() - u(6, 1), m_count_next)
    m_count_next = mux(m_finish, u(6, 0), m_count_next)
    m_count_next = mux(start_m, m_initial_count, m_count_next)
    m_count.set(m_count_next)
    m_result_q.set(m_result, when=start_m)
    m_rd_q.set(rd, when=start_m)
    m_pc_q.set(pc.out(), when=start_m)
    m_insn_q.set(trace_insn, when=start_m)
    m_len_q.set(instr_len, when=start_m)

    for i in range(1, 32):
        if pipelined:
            commit_we_i = state_event & state_wb_valid & (state_wb_rd == i)
            gpr[i - 1].set(state_wb_data, when=commit_we_i)
        else:
            exec_we_i = exec_wb_valid & (rd == i)
            data_we_i = data_wb_valid & (mem_rd_q.out() == i)
            m_we_i = m_wb_valid & (m_rd_q.out() == i)
            write_data_i = mux(data_we_i, load_result, alu_result)
            write_data_i = mux(m_we_i, m_result_q.out(), write_data_i)
            gpr[i - 1].set(write_data_i, when=exec_we_i | data_we_i | m_we_i)

    if pipelined:
        wb_stage_valid.set(retire_event)
        wb_stage_order.set(order.out(), when=retire_event)
        wb_stage_pc.set(retire_pc, when=retire_event)
        wb_stage_insn.set(retire_insn, when=retire_event)
        wb_stage_len.set(retire_len, when=retire_event)
        wb_stage_next_pc.set(retire_next_pc, when=retire_event)
        wb_stage_wb_valid.set(retire_wb_valid, when=retire_event)
        wb_stage_wb_rd.set(retire_wb_rd, when=retire_event)
        wb_stage_wb_data.set(retire_wb_data, when=retire_event)
        wb_stage_mem_valid.set(retire_mem_valid, when=retire_event)
        wb_stage_mem_is_store.set(mem_is_store_q.out(), when=retire_event)
        wb_stage_mem_addr.set(mem_addr_q.out(), when=retire_event)
        wb_stage_mem_wdata.set(mem_wdata_q.out(), when=retire_event)
        wb_stage_mem_rdata.set(data_rdata_i, when=retire_event)
        wb_stage_mem_size.set(mem_size_q.out(), when=retire_event)
        wb_stage_mem_rmask.set(
            mux(data_resp_fire & (~mem_is_store_q.out()), mem_be_q.out(), zero4),
            when=retire_event,
        )
        wb_stage_mem_wmask.set(
            mux(data_resp_fire & mem_is_store_q.out(), mem_be_q.out(), zero4),
            when=retire_event,
        )
        wb_stage_trap_valid.set(retire_trap_valid, when=retire_event)
        wb_stage_trap_cause.set(trap_cause, when=retire_event)

    if cv32e40p:
        ret_stage_valid.set(wb_stage_valid.out())
        ret_stage_order.set(wb_stage_order.out(), when=wb_stage_valid.out())
        ret_stage_pc.set(wb_stage_pc.out(), when=wb_stage_valid.out())
        ret_stage_insn.set(wb_stage_insn.out(), when=wb_stage_valid.out())
        ret_stage_len.set(wb_stage_len.out(), when=wb_stage_valid.out())
        ret_stage_next_pc.set(wb_stage_next_pc.out(), when=wb_stage_valid.out())
        ret_stage_wb_valid.set(wb_stage_wb_valid.out(), when=wb_stage_valid.out())
        ret_stage_wb_rd.set(wb_stage_wb_rd.out(), when=wb_stage_valid.out())
        ret_stage_wb_data.set(wb_stage_wb_data.out(), when=wb_stage_valid.out())
        ret_stage_mem_valid.set(wb_stage_mem_valid.out(), when=wb_stage_valid.out())
        ret_stage_mem_is_store.set(
            wb_stage_mem_is_store.out(), when=wb_stage_valid.out()
        )
        ret_stage_mem_addr.set(wb_stage_mem_addr.out(), when=wb_stage_valid.out())
        ret_stage_mem_wdata.set(wb_stage_mem_wdata.out(), when=wb_stage_valid.out())
        ret_stage_mem_rdata.set(wb_stage_mem_rdata.out(), when=wb_stage_valid.out())
        ret_stage_mem_size.set(wb_stage_mem_size.out(), when=wb_stage_valid.out())
        ret_stage_mem_rmask.set(wb_stage_mem_rmask.out(), when=wb_stage_valid.out())
        ret_stage_mem_wmask.set(wb_stage_mem_wmask.out(), when=wb_stage_valid.out())
        ret_stage_trap_valid.set(wb_stage_trap_valid.out(), when=wb_stage_valid.out())
        ret_stage_trap_cause.set(wb_stage_trap_cause.out(), when=wb_stage_valid.out())

    commit_valid_q.set(commit_event)
    commit_order_q.set(commit_order, when=commit_event)
    commit_pc_q.set(commit_pc, when=commit_event)
    commit_insn_q.set(commit_insn, when=commit_event)
    commit_len_q.set(commit_len, when=commit_event)
    commit_next_pc_q.set(commit_next_pc, when=commit_event)
    wb_valid_q.set(commit_wb_valid, when=commit_event)
    wb_rd_q.set(commit_wb_rd, when=commit_event)
    wb_data_q.set(commit_wb_data, when=commit_event)
    commit_mem_valid_q.set(commit_mem_valid, when=commit_event)
    commit_mem_is_store_q.set(commit_mem_is_store, when=commit_event)
    commit_mem_addr_q.set(commit_mem_addr, when=commit_event)
    commit_mem_wdata_q.set(commit_mem_wdata, when=commit_event)
    commit_mem_rdata_q.set(commit_mem_rdata, when=commit_event)
    commit_mem_size_q.set(commit_mem_size, when=commit_event)
    commit_mem_rmask_q.set(commit_mem_rmask, when=commit_event)
    commit_mem_wmask_q.set(commit_mem_wmask, when=commit_event)
    trap_valid_q.set(commit_trap_valid, when=commit_event)
    trap_cause_q.set(commit_trap_cause, when=commit_event)

    order.set(order.out() + 1, when=state_event)
    cycle.set(cycle.out() + 1)


build.__pycircuit_name__ = "ibex_small"
