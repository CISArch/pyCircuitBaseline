# TLB -- pyCircuit port of rocket-chip v1.6 TLB.scala (D-TLB configuration)
# (port contract = docs/contracts/firrtl-ports/TLB.ports.txt; behavior authority =
#  docs/contracts/chisel-src/TLB.scala + PMP.scala + TLBPermissions.scala)
#
# SCOPE-CUT (ARCHITECTURE.md VM/TLB row): bare-metal mode.
#  - CAM/PTW path structure kept on the port contract but never initiated: no TLB
#    entries (real_hits = 0), no refill FSM (state stays s_ready, io.ptw.req = 0).
#    If software enables satp.mode with prv<=S, resp.miss rises but no PTW walk
#    starts -- bare-metal keeps ptbr.MODE = Bare so vm_enabled = 0.
#  - passthrough (v = paddr) is the functional path: paddr = vaddr[31:0]
#    (TLB.scala ppn mux !vm_enabled arm); PMA cacheable = DRAM window from
#    params.MEM_BASE/MEM_SIZE (replaces edge.manager fastCheck); exceptions per
#    TLB.scala:398-431 with empty-entry arrays collapsed to constants.
#  - PMP checker = faithful PMP.scala fold (granularity 4, lowest matching index
#    wins, pmp0 all-zero with default = prv > S; comparand per PMP.scala -- the CSR
#    supplies the precomputed mask port, tests drive the CSR-side values).
#  - hypervisor (priv_v/hstatus/gstatus/vsatp/hgatp/sfence/kill) ports kept, logic
#    tied to the !usingHypervisor arms of TLB.scala.
from pycircuit import Circuit, module, u
from .params import MEM_BASE, MEM_SIZE


@module
def tlb(m: Circuit, io_req_valid, io_req_bits_vaddr, io_req_bits_passthrough, io_req_bits_size, io_req_bits_cmd, io_req_bits_prv, io_req_bits_v, io_sfence_valid, io_sfence_bits_rs1, io_sfence_bits_rs2, io_sfence_bits_addr, io_sfence_bits_asid, io_sfence_bits_hv, io_sfence_bits_hg, io_ptw_req_ready, io_ptw_resp_valid, io_ptw_resp_bits_ae_ptw, io_ptw_resp_bits_ae_final, io_ptw_resp_bits_pf, io_ptw_resp_bits_gf, io_ptw_resp_bits_hr, io_ptw_resp_bits_hw, io_ptw_resp_bits_hx, io_ptw_resp_bits_pte_reserved_for_future, io_ptw_resp_bits_pte_ppn, io_ptw_resp_bits_pte_reserved_for_software, io_ptw_resp_bits_pte_d, io_ptw_resp_bits_pte_a, io_ptw_resp_bits_pte_g, io_ptw_resp_bits_pte_u, io_ptw_resp_bits_pte_x, io_ptw_resp_bits_pte_w, io_ptw_resp_bits_pte_r, io_ptw_resp_bits_pte_v, io_ptw_resp_bits_level, io_ptw_resp_bits_fragmented_superpage, io_ptw_resp_bits_homogeneous, io_ptw_resp_bits_gpa_valid, io_ptw_resp_bits_gpa_bits, io_ptw_resp_bits_gpa_is_pte, io_ptw_ptbr_mode, io_ptw_ptbr_asid, io_ptw_ptbr_ppn, io_ptw_hgatp_mode, io_ptw_hgatp_asid, io_ptw_hgatp_ppn, io_ptw_vsatp_mode, io_ptw_vsatp_asid, io_ptw_vsatp_ppn, io_ptw_status_debug, io_ptw_status_cease, io_ptw_status_wfi, io_ptw_status_isa, io_ptw_status_dprv, io_ptw_status_dv, io_ptw_status_prv, io_ptw_status_v, io_ptw_status_sd, io_ptw_status_zero2, io_ptw_status_mpv, io_ptw_status_gva, io_ptw_status_mbe, io_ptw_status_sbe, io_ptw_status_sxl, io_ptw_status_uxl, io_ptw_status_sd_rv32, io_ptw_status_zero1, io_ptw_status_tsr, io_ptw_status_tw, io_ptw_status_tvm, io_ptw_status_mxr, io_ptw_status_sum, io_ptw_status_mprv, io_ptw_status_xs, io_ptw_status_fs, io_ptw_status_mpp, io_ptw_status_vs, io_ptw_status_spp, io_ptw_status_mpie, io_ptw_status_ube, io_ptw_status_spie, io_ptw_status_upie, io_ptw_status_mie, io_ptw_status_hie, io_ptw_status_sie, io_ptw_status_uie, io_ptw_hstatus_zero6, io_ptw_hstatus_vsxl, io_ptw_hstatus_zero5, io_ptw_hstatus_vtsr, io_ptw_hstatus_vtw, io_ptw_hstatus_vtvm, io_ptw_hstatus_zero3, io_ptw_hstatus_vgein, io_ptw_hstatus_zero2, io_ptw_hstatus_hu, io_ptw_hstatus_spvp, io_ptw_hstatus_spv, io_ptw_hstatus_gva, io_ptw_hstatus_vsbe, io_ptw_hstatus_zero1, io_ptw_gstatus_debug, io_ptw_gstatus_cease, io_ptw_gstatus_wfi, io_ptw_gstatus_isa, io_ptw_gstatus_dprv, io_ptw_gstatus_dv, io_ptw_gstatus_prv, io_ptw_gstatus_v, io_ptw_gstatus_sd, io_ptw_gstatus_zero2, io_ptw_gstatus_mpv, io_ptw_gstatus_gva, io_ptw_gstatus_mbe, io_ptw_gstatus_sbe, io_ptw_gstatus_sxl, io_ptw_gstatus_uxl, io_ptw_gstatus_sd_rv32, io_ptw_gstatus_zero1, io_ptw_gstatus_tsr, io_ptw_gstatus_tw, io_ptw_gstatus_tvm, io_ptw_gstatus_mxr, io_ptw_gstatus_sum, io_ptw_gstatus_mprv, io_ptw_gstatus_xs, io_ptw_gstatus_fs, io_ptw_gstatus_mpp, io_ptw_gstatus_vs, io_ptw_gstatus_spp, io_ptw_gstatus_mpie, io_ptw_gstatus_ube, io_ptw_gstatus_spie, io_ptw_gstatus_upie, io_ptw_gstatus_mie, io_ptw_gstatus_hie, io_ptw_gstatus_sie, io_ptw_gstatus_uie, io_ptw_pmp_0_cfg_l, io_ptw_pmp_0_cfg_res, io_ptw_pmp_0_cfg_a, io_ptw_pmp_0_cfg_x, io_ptw_pmp_0_cfg_w, io_ptw_pmp_0_cfg_r, io_ptw_pmp_0_addr, io_ptw_pmp_0_mask, io_ptw_pmp_1_cfg_l, io_ptw_pmp_1_cfg_res, io_ptw_pmp_1_cfg_a, io_ptw_pmp_1_cfg_x, io_ptw_pmp_1_cfg_w, io_ptw_pmp_1_cfg_r, io_ptw_pmp_1_addr, io_ptw_pmp_1_mask, io_ptw_pmp_2_cfg_l, io_ptw_pmp_2_cfg_res, io_ptw_pmp_2_cfg_a, io_ptw_pmp_2_cfg_x, io_ptw_pmp_2_cfg_w, io_ptw_pmp_2_cfg_r, io_ptw_pmp_2_addr, io_ptw_pmp_2_mask, io_ptw_pmp_3_cfg_l, io_ptw_pmp_3_cfg_res, io_ptw_pmp_3_cfg_a, io_ptw_pmp_3_cfg_x, io_ptw_pmp_3_cfg_w, io_ptw_pmp_3_cfg_r, io_ptw_pmp_3_addr, io_ptw_pmp_3_mask, io_ptw_pmp_4_cfg_l, io_ptw_pmp_4_cfg_res, io_ptw_pmp_4_cfg_a, io_ptw_pmp_4_cfg_x, io_ptw_pmp_4_cfg_w, io_ptw_pmp_4_cfg_r, io_ptw_pmp_4_addr, io_ptw_pmp_4_mask, io_ptw_pmp_5_cfg_l, io_ptw_pmp_5_cfg_res, io_ptw_pmp_5_cfg_a, io_ptw_pmp_5_cfg_x, io_ptw_pmp_5_cfg_w, io_ptw_pmp_5_cfg_r, io_ptw_pmp_5_addr, io_ptw_pmp_5_mask, io_ptw_pmp_6_cfg_l, io_ptw_pmp_6_cfg_res, io_ptw_pmp_6_cfg_a, io_ptw_pmp_6_cfg_x, io_ptw_pmp_6_cfg_w, io_ptw_pmp_6_cfg_r, io_ptw_pmp_6_addr, io_ptw_pmp_6_mask, io_ptw_pmp_7_cfg_l, io_ptw_pmp_7_cfg_res, io_ptw_pmp_7_cfg_a, io_ptw_pmp_7_cfg_x, io_ptw_pmp_7_cfg_w, io_ptw_pmp_7_cfg_r, io_ptw_pmp_7_addr, io_ptw_pmp_7_mask, io_ptw_customCSRs_csrs_0_wen, io_ptw_customCSRs_csrs_0_wdata, io_ptw_customCSRs_csrs_0_value, io_ptw_customCSRs_csrs_1_wen, io_ptw_customCSRs_csrs_1_wdata, io_ptw_customCSRs_csrs_1_value, io_ptw_customCSRs_csrs_2_wen, io_ptw_customCSRs_csrs_2_wdata, io_ptw_customCSRs_csrs_2_value, io_ptw_customCSRs_csrs_3_wen, io_ptw_customCSRs_csrs_3_wdata, io_ptw_customCSRs_csrs_3_value, io_kill, clk, rst) -> None:
    # local aliases (req fields used throughout)
    cpu_cmd = io_req_bits_cmd
    cpu_size = io_req_bits_size

    # ---- vm enable (TLB.scala:230-233; priv_v = 0 under hypervisor SCOPE-CUT) ----
    stage1_en = (io_ptw_ptbr_mode & u(4, 8)) != u(4, 0)  # satp.mode msb = mode[3]
    priv_uses_vm = io_req_bits_prv < u(2, 3)             # priv <= PRV.S
    vm_enabled = stage1_en & priv_uses_vm & (io_req_bits_passthrough == u(1, 0))
    do_refill = io_ptw_resp_valid  # usingVM && ptw.resp.valid (TLB.scala:239)
    hit = vm_enabled == u(1, 0)    # hits = Cat(!vm_enabled, real_hits=0) (TLB.scala:257)

    # ---- PMA window (replaces edge.manager fastCheck; SCOPE-CUT single DRAM region)
    mpu_ppn = (u(20, 0) if (do_refill != u(1, 0)) else (u(20, 0) if (vm_enabled != u(1, 0)) else io_req_bits_vaddr[12:32]))
    mpu_addr = ((mpu_ppn * u(32, 4096)) | (io_req_bits_vaddr & u(32, 4095)))[0:32]  # Cat(ppn, pgOffset)
    in_range = ((~(mpu_addr < u(32, MEM_BASE))) & (mpu_addr < u(32, MEM_BASE + MEM_SIZE)))
    default_pmp = io_req_bits_prv > u(2, 2)  # PMPChecker default = prv > PRV.S

    # ---- cmd decode (Consts.scala:55-86) ----
    cmd_amo_logical = ((cpu_cmd == u(5, 4)) | (cpu_cmd == u(5, 9)) | (cpu_cmd == u(5, 10)) | (cpu_cmd == u(5, 11)))
    cmd_amo_arithmetic = ((cpu_cmd == u(5, 8)) | (cpu_cmd == u(5, 12)) | (cpu_cmd == u(5, 13)) | (cpu_cmd == u(5, 14)) | (cpu_cmd == u(5, 15)))
    cmd_read = ((cpu_cmd == u(5, 0)) | (cpu_cmd == u(5, 6)) | (cpu_cmd == u(5, 7)) | (cpu_cmd == u(5, 16)) | cmd_amo_logical | cmd_amo_arithmetic)
    cmd_write = ((cpu_cmd == u(5, 1)) | (cpu_cmd == u(5, 2)) | (cpu_cmd == u(5, 7)) | cmd_amo_logical | cmd_amo_arithmetic)
    cmd_write_perms = cmd_write | (cpu_cmd == u(5, 5)) | (cpu_cmd == u(5, 23))  # + M_FLUSH_ALL/M_WOK
    cmd_put_partial = cpu_cmd == u(5, 2)  # M_PWR
    cmd_lrsc = (cpu_cmd == u(5, 6)) | (cpu_cmd == u(5, 7))  # M_XLR/M_XSC
    # misaligned = (vaddr & ((1<<size)-1)).orR (TLB.scala:361)
    mis_mask = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))
    misaligned = (io_req_bits_vaddr & mis_mask) != u(32, 0)

    # ---- PMP entry 7 address/comparand (defined first: fold blocks reference lower entries)
    a_7 = io_ptw_pmp_7_cfg_a
    a4_7 = (io_ptw_pmp_7_addr * u(32, 4))[0:32]  # addr << lgAlign
    c_7 = ~((~a4_7) | u(32, 3))  # comparand

    # ---- PMP entry 6 address/comparand (defined first: fold blocks reference lower entries)
    a_6 = io_ptw_pmp_6_cfg_a
    a4_6 = (io_ptw_pmp_6_addr * u(32, 4))[0:32]  # addr << lgAlign
    c_6 = ~((~a4_6) | u(32, 3))  # comparand

    # ---- PMP entry 5 address/comparand (defined first: fold blocks reference lower entries)
    a_5 = io_ptw_pmp_5_cfg_a
    a4_5 = (io_ptw_pmp_5_addr * u(32, 4))[0:32]  # addr << lgAlign
    c_5 = ~((~a4_5) | u(32, 3))  # comparand

    # ---- PMP entry 4 address/comparand (defined first: fold blocks reference lower entries)
    a_4 = io_ptw_pmp_4_cfg_a
    a4_4 = (io_ptw_pmp_4_addr * u(32, 4))[0:32]  # addr << lgAlign
    c_4 = ~((~a4_4) | u(32, 3))  # comparand

    # ---- PMP entry 3 address/comparand (defined first: fold blocks reference lower entries)
    a_3 = io_ptw_pmp_3_cfg_a
    a4_3 = (io_ptw_pmp_3_addr * u(32, 4))[0:32]  # addr << lgAlign
    c_3 = ~((~a4_3) | u(32, 3))  # comparand

    # ---- PMP entry 2 address/comparand (defined first: fold blocks reference lower entries)
    a_2 = io_ptw_pmp_2_cfg_a
    a4_2 = (io_ptw_pmp_2_addr * u(32, 4))[0:32]  # addr << lgAlign
    c_2 = ~((~a4_2) | u(32, 3))  # comparand

    # ---- PMP entry 1 address/comparand (defined first: fold blocks reference lower entries)
    a_1 = io_ptw_pmp_1_cfg_a
    a4_1 = (io_ptw_pmp_1_addr * u(32, 4))[0:32]  # addr << lgAlign
    c_1 = ~((~a4_1) | u(32, 3))  # comparand

    # ---- PMP entry 0 address/comparand (defined first: fold blocks reference lower entries)
    a_0 = io_ptw_pmp_0_cfg_a
    a4_0 = (io_ptw_pmp_0_addr * u(32, 4))[0:32]  # addr << lgAlign
    c_0 = ~((~a4_0) | u(32, 3))  # comparand

    # ---- PMP entry 7 (PMP.scala pow2Match/boundMatch/aligned; prevPMP = entry 6)
    napot_7 = (a_7 & u(2, 2)) != u(2, 0)  # cfg.a(1)
    tor_7 = (a_7 & u(2, 1)) != u(2, 0)    # torNotNAPOT = a(0) & ~napot
    oh_7 = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))  # UIntToOH1(size, 3)
    msb_ok_7 = ((((mpu_addr >> 3) ^ (c_7 >> 3)) & (~(io_ptw_pmp_7_mask >> 3) & u(32, 536870911))) == u(1, 0))
    lsb_ok_7 = ((((mpu_addr & u(32, 7)) ^ (c_7 & u(32, 7))) & ((~(io_ptw_pmp_7_mask | oh_7)) & u(32, 7))) == u(1, 0))
    pow2_7 = msb_ok_7 & lsb_ok_7
    lb_7 = ((mpu_addr >> 3) < (c_6 >> 3)) | ((((mpu_addr >> 3) ^ (c_6 >> 3)) == u(1, 0)) & (((mpu_addr & u(32, 7)) | oh_7) < (c_6 & u(32, 7))))  # boundMatch vs prevPMP.comparand
    ub_7 = ((mpu_addr >> 3) < (c_7 >> 3)) | ((((mpu_addr >> 3) ^ (c_7 >> 3)) == u(1, 0)) & ((mpu_addr & u(32, 7)) < (c_7 & u(32, 7))))
    range_7 = ((~lb_7) & ub_7 & tor_7)
    hit_7 = (pow2_7 if (napot_7 != u(1, 0)) else range_7)
    sl_7 = (((mpu_addr >> 3) ^ (c_6 >> 3)) == u(1, 0)) & (((c_6 & u(32, 7)) & ((~(mpu_addr & u(32, 7)) & u(32, 7)))) != u(32, 0))
    su_7 = (((mpu_addr >> 3) ^ (c_7 >> 3)) == u(1, 0)) & (((c_7 & u(32, 7)) & ((mpu_addr & u(32, 7)) | oh_7)) != u(32, 0))
    algn_7 = (((oh_7 & ((~io_ptw_pmp_7_mask) & u(32, 7))) == u(1, 0)) if (napot_7 != u(1, 0)) else ((~sl_7) & (~su_7)))
    ign_7 = default_pmp & (io_ptw_pmp_7_cfg_l == u(1, 0))  # default && !cfg.l
    r_7 = algn_7 & (io_ptw_pmp_7_cfg_r | ign_7)
    w_7 = algn_7 & (io_ptw_pmp_7_cfg_w | ign_7)
    x_7 = algn_7 & (io_ptw_pmp_7_cfg_x | ign_7)

    # ---- PMP entry 6 (PMP.scala pow2Match/boundMatch/aligned; prevPMP = entry 5)
    napot_6 = (a_6 & u(2, 2)) != u(2, 0)  # cfg.a(1)
    tor_6 = (a_6 & u(2, 1)) != u(2, 0)    # torNotNAPOT = a(0) & ~napot
    oh_6 = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))  # UIntToOH1(size, 3)
    msb_ok_6 = ((((mpu_addr >> 3) ^ (c_6 >> 3)) & (~(io_ptw_pmp_6_mask >> 3) & u(32, 536870911))) == u(1, 0))
    lsb_ok_6 = ((((mpu_addr & u(32, 7)) ^ (c_6 & u(32, 7))) & ((~(io_ptw_pmp_6_mask | oh_6)) & u(32, 7))) == u(1, 0))
    pow2_6 = msb_ok_6 & lsb_ok_6
    lb_6 = ((mpu_addr >> 3) < (c_5 >> 3)) | ((((mpu_addr >> 3) ^ (c_5 >> 3)) == u(1, 0)) & (((mpu_addr & u(32, 7)) | oh_6) < (c_5 & u(32, 7))))  # boundMatch vs prevPMP.comparand
    ub_6 = ((mpu_addr >> 3) < (c_6 >> 3)) | ((((mpu_addr >> 3) ^ (c_6 >> 3)) == u(1, 0)) & ((mpu_addr & u(32, 7)) < (c_6 & u(32, 7))))
    range_6 = ((~lb_6) & ub_6 & tor_6)
    hit_6 = (pow2_6 if (napot_6 != u(1, 0)) else range_6)
    sl_6 = (((mpu_addr >> 3) ^ (c_5 >> 3)) == u(1, 0)) & (((c_5 & u(32, 7)) & ((~(mpu_addr & u(32, 7)) & u(32, 7)))) != u(32, 0))
    su_6 = (((mpu_addr >> 3) ^ (c_6 >> 3)) == u(1, 0)) & (((c_6 & u(32, 7)) & ((mpu_addr & u(32, 7)) | oh_6)) != u(32, 0))
    algn_6 = (((oh_6 & ((~io_ptw_pmp_6_mask) & u(32, 7))) == u(1, 0)) if (napot_6 != u(1, 0)) else ((~sl_6) & (~su_6)))
    ign_6 = default_pmp & (io_ptw_pmp_6_cfg_l == u(1, 0))  # default && !cfg.l
    r_6 = algn_6 & (io_ptw_pmp_6_cfg_r | ign_6)
    w_6 = algn_6 & (io_ptw_pmp_6_cfg_w | ign_6)
    x_6 = algn_6 & (io_ptw_pmp_6_cfg_x | ign_6)

    # ---- PMP entry 5 (PMP.scala pow2Match/boundMatch/aligned; prevPMP = entry 4)
    napot_5 = (a_5 & u(2, 2)) != u(2, 0)  # cfg.a(1)
    tor_5 = (a_5 & u(2, 1)) != u(2, 0)    # torNotNAPOT = a(0) & ~napot
    oh_5 = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))  # UIntToOH1(size, 3)
    msb_ok_5 = ((((mpu_addr >> 3) ^ (c_5 >> 3)) & (~(io_ptw_pmp_5_mask >> 3) & u(32, 536870911))) == u(1, 0))
    lsb_ok_5 = ((((mpu_addr & u(32, 7)) ^ (c_5 & u(32, 7))) & ((~(io_ptw_pmp_5_mask | oh_5)) & u(32, 7))) == u(1, 0))
    pow2_5 = msb_ok_5 & lsb_ok_5
    lb_5 = ((mpu_addr >> 3) < (c_4 >> 3)) | ((((mpu_addr >> 3) ^ (c_4 >> 3)) == u(1, 0)) & (((mpu_addr & u(32, 7)) | oh_5) < (c_4 & u(32, 7))))  # boundMatch vs prevPMP.comparand
    ub_5 = ((mpu_addr >> 3) < (c_5 >> 3)) | ((((mpu_addr >> 3) ^ (c_5 >> 3)) == u(1, 0)) & ((mpu_addr & u(32, 7)) < (c_5 & u(32, 7))))
    range_5 = ((~lb_5) & ub_5 & tor_5)
    hit_5 = (pow2_5 if (napot_5 != u(1, 0)) else range_5)
    sl_5 = (((mpu_addr >> 3) ^ (c_4 >> 3)) == u(1, 0)) & (((c_4 & u(32, 7)) & ((~(mpu_addr & u(32, 7)) & u(32, 7)))) != u(32, 0))
    su_5 = (((mpu_addr >> 3) ^ (c_5 >> 3)) == u(1, 0)) & (((c_5 & u(32, 7)) & ((mpu_addr & u(32, 7)) | oh_5)) != u(32, 0))
    algn_5 = (((oh_5 & ((~io_ptw_pmp_5_mask) & u(32, 7))) == u(1, 0)) if (napot_5 != u(1, 0)) else ((~sl_5) & (~su_5)))
    ign_5 = default_pmp & (io_ptw_pmp_5_cfg_l == u(1, 0))  # default && !cfg.l
    r_5 = algn_5 & (io_ptw_pmp_5_cfg_r | ign_5)
    w_5 = algn_5 & (io_ptw_pmp_5_cfg_w | ign_5)
    x_5 = algn_5 & (io_ptw_pmp_5_cfg_x | ign_5)

    # ---- PMP entry 4 (PMP.scala pow2Match/boundMatch/aligned; prevPMP = entry 3)
    napot_4 = (a_4 & u(2, 2)) != u(2, 0)  # cfg.a(1)
    tor_4 = (a_4 & u(2, 1)) != u(2, 0)    # torNotNAPOT = a(0) & ~napot
    oh_4 = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))  # UIntToOH1(size, 3)
    msb_ok_4 = ((((mpu_addr >> 3) ^ (c_4 >> 3)) & (~(io_ptw_pmp_4_mask >> 3) & u(32, 536870911))) == u(1, 0))
    lsb_ok_4 = ((((mpu_addr & u(32, 7)) ^ (c_4 & u(32, 7))) & ((~(io_ptw_pmp_4_mask | oh_4)) & u(32, 7))) == u(1, 0))
    pow2_4 = msb_ok_4 & lsb_ok_4
    lb_4 = ((mpu_addr >> 3) < (c_3 >> 3)) | ((((mpu_addr >> 3) ^ (c_3 >> 3)) == u(1, 0)) & (((mpu_addr & u(32, 7)) | oh_4) < (c_3 & u(32, 7))))  # boundMatch vs prevPMP.comparand
    ub_4 = ((mpu_addr >> 3) < (c_4 >> 3)) | ((((mpu_addr >> 3) ^ (c_4 >> 3)) == u(1, 0)) & ((mpu_addr & u(32, 7)) < (c_4 & u(32, 7))))
    range_4 = ((~lb_4) & ub_4 & tor_4)
    hit_4 = (pow2_4 if (napot_4 != u(1, 0)) else range_4)
    sl_4 = (((mpu_addr >> 3) ^ (c_3 >> 3)) == u(1, 0)) & (((c_3 & u(32, 7)) & ((~(mpu_addr & u(32, 7)) & u(32, 7)))) != u(32, 0))
    su_4 = (((mpu_addr >> 3) ^ (c_4 >> 3)) == u(1, 0)) & (((c_4 & u(32, 7)) & ((mpu_addr & u(32, 7)) | oh_4)) != u(32, 0))
    algn_4 = (((oh_4 & ((~io_ptw_pmp_4_mask) & u(32, 7))) == u(1, 0)) if (napot_4 != u(1, 0)) else ((~sl_4) & (~su_4)))
    ign_4 = default_pmp & (io_ptw_pmp_4_cfg_l == u(1, 0))  # default && !cfg.l
    r_4 = algn_4 & (io_ptw_pmp_4_cfg_r | ign_4)
    w_4 = algn_4 & (io_ptw_pmp_4_cfg_w | ign_4)
    x_4 = algn_4 & (io_ptw_pmp_4_cfg_x | ign_4)

    # ---- PMP entry 3 (PMP.scala pow2Match/boundMatch/aligned; prevPMP = entry 2)
    napot_3 = (a_3 & u(2, 2)) != u(2, 0)  # cfg.a(1)
    tor_3 = (a_3 & u(2, 1)) != u(2, 0)    # torNotNAPOT = a(0) & ~napot
    oh_3 = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))  # UIntToOH1(size, 3)
    msb_ok_3 = ((((mpu_addr >> 3) ^ (c_3 >> 3)) & (~(io_ptw_pmp_3_mask >> 3) & u(32, 536870911))) == u(1, 0))
    lsb_ok_3 = ((((mpu_addr & u(32, 7)) ^ (c_3 & u(32, 7))) & ((~(io_ptw_pmp_3_mask | oh_3)) & u(32, 7))) == u(1, 0))
    pow2_3 = msb_ok_3 & lsb_ok_3
    lb_3 = ((mpu_addr >> 3) < (c_2 >> 3)) | ((((mpu_addr >> 3) ^ (c_2 >> 3)) == u(1, 0)) & (((mpu_addr & u(32, 7)) | oh_3) < (c_2 & u(32, 7))))  # boundMatch vs prevPMP.comparand
    ub_3 = ((mpu_addr >> 3) < (c_3 >> 3)) | ((((mpu_addr >> 3) ^ (c_3 >> 3)) == u(1, 0)) & ((mpu_addr & u(32, 7)) < (c_3 & u(32, 7))))
    range_3 = ((~lb_3) & ub_3 & tor_3)
    hit_3 = (pow2_3 if (napot_3 != u(1, 0)) else range_3)
    sl_3 = (((mpu_addr >> 3) ^ (c_2 >> 3)) == u(1, 0)) & (((c_2 & u(32, 7)) & ((~(mpu_addr & u(32, 7)) & u(32, 7)))) != u(32, 0))
    su_3 = (((mpu_addr >> 3) ^ (c_3 >> 3)) == u(1, 0)) & (((c_3 & u(32, 7)) & ((mpu_addr & u(32, 7)) | oh_3)) != u(32, 0))
    algn_3 = (((oh_3 & ((~io_ptw_pmp_3_mask) & u(32, 7))) == u(1, 0)) if (napot_3 != u(1, 0)) else ((~sl_3) & (~su_3)))
    ign_3 = default_pmp & (io_ptw_pmp_3_cfg_l == u(1, 0))  # default && !cfg.l
    r_3 = algn_3 & (io_ptw_pmp_3_cfg_r | ign_3)
    w_3 = algn_3 & (io_ptw_pmp_3_cfg_w | ign_3)
    x_3 = algn_3 & (io_ptw_pmp_3_cfg_x | ign_3)

    # ---- PMP entry 2 (PMP.scala pow2Match/boundMatch/aligned; prevPMP = entry 1)
    napot_2 = (a_2 & u(2, 2)) != u(2, 0)  # cfg.a(1)
    tor_2 = (a_2 & u(2, 1)) != u(2, 0)    # torNotNAPOT = a(0) & ~napot
    oh_2 = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))  # UIntToOH1(size, 3)
    msb_ok_2 = ((((mpu_addr >> 3) ^ (c_2 >> 3)) & (~(io_ptw_pmp_2_mask >> 3) & u(32, 536870911))) == u(1, 0))
    lsb_ok_2 = ((((mpu_addr & u(32, 7)) ^ (c_2 & u(32, 7))) & ((~(io_ptw_pmp_2_mask | oh_2)) & u(32, 7))) == u(1, 0))
    pow2_2 = msb_ok_2 & lsb_ok_2
    lb_2 = ((mpu_addr >> 3) < (c_1 >> 3)) | ((((mpu_addr >> 3) ^ (c_1 >> 3)) == u(1, 0)) & (((mpu_addr & u(32, 7)) | oh_2) < (c_1 & u(32, 7))))  # boundMatch vs prevPMP.comparand
    ub_2 = ((mpu_addr >> 3) < (c_2 >> 3)) | ((((mpu_addr >> 3) ^ (c_2 >> 3)) == u(1, 0)) & ((mpu_addr & u(32, 7)) < (c_2 & u(32, 7))))
    range_2 = ((~lb_2) & ub_2 & tor_2)
    hit_2 = (pow2_2 if (napot_2 != u(1, 0)) else range_2)
    sl_2 = (((mpu_addr >> 3) ^ (c_1 >> 3)) == u(1, 0)) & (((c_1 & u(32, 7)) & ((~(mpu_addr & u(32, 7)) & u(32, 7)))) != u(32, 0))
    su_2 = (((mpu_addr >> 3) ^ (c_2 >> 3)) == u(1, 0)) & (((c_2 & u(32, 7)) & ((mpu_addr & u(32, 7)) | oh_2)) != u(32, 0))
    algn_2 = (((oh_2 & ((~io_ptw_pmp_2_mask) & u(32, 7))) == u(1, 0)) if (napot_2 != u(1, 0)) else ((~sl_2) & (~su_2)))
    ign_2 = default_pmp & (io_ptw_pmp_2_cfg_l == u(1, 0))  # default && !cfg.l
    r_2 = algn_2 & (io_ptw_pmp_2_cfg_r | ign_2)
    w_2 = algn_2 & (io_ptw_pmp_2_cfg_w | ign_2)
    x_2 = algn_2 & (io_ptw_pmp_2_cfg_x | ign_2)

    # ---- PMP entry 1 (PMP.scala pow2Match/boundMatch/aligned; prevPMP = entry 0)
    napot_1 = (a_1 & u(2, 2)) != u(2, 0)  # cfg.a(1)
    tor_1 = (a_1 & u(2, 1)) != u(2, 0)    # torNotNAPOT = a(0) & ~napot
    oh_1 = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))  # UIntToOH1(size, 3)
    msb_ok_1 = ((((mpu_addr >> 3) ^ (c_1 >> 3)) & (~(io_ptw_pmp_1_mask >> 3) & u(32, 536870911))) == u(1, 0))
    lsb_ok_1 = ((((mpu_addr & u(32, 7)) ^ (c_1 & u(32, 7))) & ((~(io_ptw_pmp_1_mask | oh_1)) & u(32, 7))) == u(1, 0))
    pow2_1 = msb_ok_1 & lsb_ok_1
    lb_1 = ((mpu_addr >> 3) < (c_0 >> 3)) | ((((mpu_addr >> 3) ^ (c_0 >> 3)) == u(1, 0)) & (((mpu_addr & u(32, 7)) | oh_1) < (c_0 & u(32, 7))))  # boundMatch vs prevPMP.comparand
    ub_1 = ((mpu_addr >> 3) < (c_1 >> 3)) | ((((mpu_addr >> 3) ^ (c_1 >> 3)) == u(1, 0)) & ((mpu_addr & u(32, 7)) < (c_1 & u(32, 7))))
    range_1 = ((~lb_1) & ub_1 & tor_1)
    hit_1 = (pow2_1 if (napot_1 != u(1, 0)) else range_1)
    sl_1 = (((mpu_addr >> 3) ^ (c_0 >> 3)) == u(1, 0)) & (((c_0 & u(32, 7)) & ((~(mpu_addr & u(32, 7)) & u(32, 7)))) != u(32, 0))
    su_1 = (((mpu_addr >> 3) ^ (c_1 >> 3)) == u(1, 0)) & (((c_1 & u(32, 7)) & ((mpu_addr & u(32, 7)) | oh_1)) != u(32, 0))
    algn_1 = (((oh_1 & ((~io_ptw_pmp_1_mask) & u(32, 7))) == u(1, 0)) if (napot_1 != u(1, 0)) else ((~sl_1) & (~su_1)))
    ign_1 = default_pmp & (io_ptw_pmp_1_cfg_l == u(1, 0))  # default && !cfg.l
    r_1 = algn_1 & (io_ptw_pmp_1_cfg_r | ign_1)
    w_1 = algn_1 & (io_ptw_pmp_1_cfg_w | ign_1)
    x_1 = algn_1 & (io_ptw_pmp_1_cfg_x | ign_1)

    # ---- PMP entry 0 (PMP.scala pow2Match/boundMatch/aligned; prevPMP = entry 0)
    napot_0 = (a_0 & u(2, 2)) != u(2, 0)  # cfg.a(1)
    tor_0 = (a_0 & u(2, 1)) != u(2, 0)    # torNotNAPOT = a(0) & ~napot
    oh_0 = (u(32, 0) if (cpu_size == u(2, 0)) else (u(32, 1) if (cpu_size == u(2, 1)) else (u(32, 3) if (cpu_size == u(2, 2)) else u(32, 7))))  # UIntToOH1(size, 3)
    msb_ok_0 = ((((mpu_addr >> 3) ^ (c_0 >> 3)) & (~(io_ptw_pmp_0_mask >> 3) & u(32, 536870911))) == u(1, 0))
    lsb_ok_0 = ((((mpu_addr & u(32, 7)) ^ (c_0 & u(32, 7))) & ((~(io_ptw_pmp_0_mask | oh_0)) & u(32, 7))) == u(1, 0))
    pow2_0 = msb_ok_0 & lsb_ok_0
    lb_0 = ((mpu_addr >> 3) < (u(32, 0) >> 3)) | ((((mpu_addr >> 3) ^ (u(32, 0) >> 3)) == u(1, 0)) & (((mpu_addr & u(32, 7)) | oh_0) < (u(32, 0) & u(32, 7))))  # boundMatch vs prevPMP.comparand
    ub_0 = ((mpu_addr >> 3) < (c_0 >> 3)) | ((((mpu_addr >> 3) ^ (c_0 >> 3)) == u(1, 0)) & ((mpu_addr & u(32, 7)) < (c_0 & u(32, 7))))
    range_0 = ((~lb_0) & ub_0 & tor_0)
    hit_0 = (pow2_0 if (napot_0 != u(1, 0)) else range_0)
    sl_0 = (((mpu_addr >> 3) ^ (u(32, 0) >> 3)) == u(1, 0)) & (((u(32, 0) & u(32, 7)) & ((~(mpu_addr & u(32, 7)) & u(32, 7)))) != u(32, 0))
    su_0 = (((mpu_addr >> 3) ^ (c_0 >> 3)) == u(1, 0)) & (((c_0 & u(32, 7)) & ((mpu_addr & u(32, 7)) | oh_0)) != u(32, 0))
    algn_0 = (((oh_0 & ((~io_ptw_pmp_0_mask) & u(32, 7))) == u(1, 0)) if (napot_0 != u(1, 0)) else ((~sl_0) & (~su_0)))
    ign_0 = default_pmp & (io_ptw_pmp_0_cfg_l == u(1, 0))  # default && !cfg.l
    r_0 = algn_0 & (io_ptw_pmp_0_cfg_r | ign_0)
    w_0 = algn_0 & (io_ptw_pmp_0_cfg_w | ign_0)
    x_0 = algn_0 & (io_ptw_pmp_0_cfg_x | ign_0)

    # ---- fold: lowest matching entry wins (PMPChecker res fold order) ----
    pmp_r = (r_7 if (hit_7 != u(1, 0)) else (r_6 if (hit_6 != u(1, 0)) else (r_5 if (hit_5 != u(1, 0)) else (r_4 if (hit_4 != u(1, 0)) else (r_3 if (hit_3 != u(1, 0)) else (r_2 if (hit_2 != u(1, 0)) else (r_1 if (hit_1 != u(1, 0)) else (r_0 if (hit_0 != u(1, 0)) else default_pmp))))))))
    pmp_w = (w_7 if (hit_7 != u(1, 0)) else (w_6 if (hit_6 != u(1, 0)) else (w_5 if (hit_5 != u(1, 0)) else (w_4 if (hit_4 != u(1, 0)) else (w_3 if (hit_3 != u(1, 0)) else (w_2 if (hit_2 != u(1, 0)) else (w_1 if (hit_1 != u(1, 0)) else (w_0 if (hit_0 != u(1, 0)) else default_pmp))))))))
    pmp_x = (x_7 if (hit_7 != u(1, 0)) else (x_6 if (hit_6 != u(1, 0)) else (x_5 if (hit_5 != u(1, 0)) else (x_4 if (hit_4 != u(1, 0)) else (x_3 if (hit_3 != u(1, 0)) else (x_2 if (hit_2 != u(1, 0)) else (x_1 if (hit_1 != u(1, 0)) else (x_0 if (hit_0 != u(1, 0)) else default_pmp))))))))
    prot_r = in_range & pmp_r  # fastCheck(supportsGet) && pmp.r
    prot_w = in_range & pmp_w
    prot_x = in_range & pmp_x
    prot_pp = in_range  # SCOPE-CUT: DRAM supports PutPartial/logical/arithmetic
    prot_al = in_range
    prot_aa = in_range
    cacheable = hit & in_range

    m.output('io_req_ready', u(1, 1))
    m.output('io_resp_miss', (do_refill | vm_enabled))
    m.output('io_resp_paddr', io_req_bits_vaddr[0:32])
    m.output('io_resp_gpa', io_req_bits_vaddr)
    m.output('io_resp_gpa_is_pte', u(1, 0))
    m.output('io_resp_pf_ld', u(1, 0))
    m.output('io_resp_pf_st', u(1, 0))
    m.output('io_resp_pf_inst', u(1, 0))
    m.output('io_resp_pf_v', u(1, 0))
    m.output('io_resp_gf_ld', u(1, 0))
    m.output('io_resp_gf_st', u(1, 0))
    m.output('io_resp_gf_inst', u(1, 0))
    m.output('io_resp_gf_v', u(1, 0))
    m.output('io_resp_ae_ld', (hit & ((cmd_read & ~prot_r) | (cmd_lrsc & ~cacheable))))
    m.output('io_resp_ae_st', (hit & ((cmd_write_perms & ~prot_w) | (cmd_put_partial & ~prot_pp) | (cmd_amo_logical & ~prot_al) | (cmd_amo_arithmetic & ~prot_aa) | (cmd_lrsc & ~cacheable))))
    m.output('io_resp_ae_inst', (hit & ~prot_x))
    m.output('io_resp_ae_v', u(1, 0))
    m.output('io_resp_ma_ld', (misaligned & cmd_read))
    m.output('io_resp_ma_st', (misaligned & cmd_write))
    m.output('io_resp_ma_inst', u(1, 0))
    m.output('io_resp_ma_v', u(1, 0))
    m.output('io_resp_cacheable', (hit & in_range))
    m.output('io_resp_must_alloc', (hit & (cmd_lrsc | (cmd_put_partial & ~in_range) | (cmd_amo_logical & ~in_range) | (cmd_amo_arithmetic & ~in_range))))
    m.output('io_resp_prefetchable', cacheable)
    m.output('io_ptw_req_valid', u(1, 0))
    m.output('io_ptw_req_bits_valid', u(1, 0))
    m.output('io_ptw_req_bits_bits_addr', u(27, 0))
    m.output('io_ptw_req_bits_bits_need_gpa', u(1, 0))
    m.output('io_ptw_req_bits_bits_vstage1', u(1, 0))
    m.output('io_ptw_req_bits_bits_stage2', u(1, 0))
