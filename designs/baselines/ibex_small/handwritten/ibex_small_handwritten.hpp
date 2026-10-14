#pragma once

#include <array>
#include <cstdint>

#include "ibex_harness.hpp"

namespace ibex_baseline {

template <bool Enabled> struct HandwrittenWritebackState {};

template <> struct HandwrittenWritebackState<true> {
  bool stage_valid = false;
  std::uint64_t stage_order = 0;
  std::uint32_t stage_pc = 0;
  std::uint32_t stage_insn = 0;
  std::uint8_t stage_len = 0;
  std::uint32_t stage_next_pc = 0;
  bool stage_wb_valid = false;
  std::uint8_t stage_wb_rd = 0;
  std::uint32_t stage_wb_data = 0;
  bool stage_mem_valid = false;
  bool stage_mem_is_store = false;
  std::uint32_t stage_mem_addr = 0;
  std::uint32_t stage_mem_wdata = 0;
  std::uint32_t stage_mem_rdata = 0;
  std::uint8_t stage_mem_size = 0;
  std::uint8_t stage_mem_rmask = 0;
  std::uint8_t stage_mem_wmask = 0;
  bool stage_trap_valid = false;
  std::uint32_t stage_trap_cause = 0;
};

// Independently handwritten cycle model for the frozen pyCircuit Ibex
// profiles. This is deliberately a flat, allocation-free state machine: it
// models every externally visible cycle and handshake, but carries none of the
// generic graph/runtime machinery used by the generated C++ backend.
template <bool Maxperf> class HandwrittenIbex {
public:
  void drive(const Inputs &inputs) { inputs_ = inputs; }

  void settle() {
    comb_ = evaluate();
    update_outputs();
  }

  void posedge() {
    if (inputs_.rst) {
      state_ = State{};
      update_outputs();
      return;
    }

    const State old = state_;
    State next = old;
    const Comb &c = comb_;
    const Decoded &d = c.decoded;

    if (c.start_fire)
      next.started = true;

    if (c.start_fire)
      next.pc = inputs_.boot_addr;
    if (c.exec_commit && !c.exec_trap)
      next.pc = d.next_pc;
    if (c.data_resp_fire && !inputs_.data_err)
      next.pc = old.mem_pc + old.mem_len;
    if (c.m_finish)
      next.pc = old.m_pc + old.m_len;

    if (c.instr_accept)
      next.instr_outstanding = true;
    if (c.fetch_resp)
      next.instr_outstanding = false;

    if (c.cross_start) {
      next.cross_active = true;
      next.cross_low = c.first_half;
    }
    if (c.cross_complete)
      next.cross_active = false;

    if (c.start_mem) {
      next.mem_active = true;
      next.mem_granted = false;
      next.mem_is_store = d.legal_store;
      next.mem_addr = d.data_addr;
      next.mem_wdata = d.store_wdata;
      next.mem_be = d.mem_be;
      next.mem_size = d.mem_size;
      next.mem_funct3 = d.funct3;
      next.mem_rd = d.rd;
      next.mem_pc = old.pc;
      next.mem_insn = d.trace_insn;
      next.mem_len = d.length;
    }
    if (c.data_accept)
      next.mem_granted = true;
    if (c.data_resp_fire) {
      next.mem_active = false;
      next.mem_granted = false;
    }

    if (c.csr_write_enable) {
      switch (d.csr_addr) {
      case 0x300:
        next.csr_mstatus = d.csr_write_value;
        break;
      case 0x305:
        next.csr_mtvec = d.csr_write_value;
        break;
      case 0x340:
        next.csr_mscratch = d.csr_write_value;
        break;
      case 0x341:
        next.csr_mepc = d.csr_write_value;
        break;
      case 0x342:
        next.csr_mcause = d.csr_write_value;
        break;
      default:
        break;
      }
    }
    if (c.exec_commit && c.exec_trap) {
      next.csr_mepc = old.pc;
      next.csr_mcause = c.trap_cause;
    }

    if (c.start_m) {
      next.m_active = true;
      next.m_count = d.m_initial_count;
      next.m_result = d.m_result;
      next.m_rd = d.rd;
      next.m_pc = old.pc;
      next.m_insn = d.trace_insn;
      next.m_len = d.length;
    } else if (old.m_active && !c.m_finish) {
      next.m_count = static_cast<std::uint8_t>(old.m_count - 1u);
    }
    if (c.m_finish) {
      next.m_active = false;
      next.m_count = 0;
    }

    if constexpr (Maxperf) {
      if (old.stage_valid && old.stage_wb_valid)
        next.gpr[old.stage_wb_rd] = old.stage_wb_data;
    } else {
      if (c.exec_wb_valid)
        next.gpr[d.rd] = d.alu_result;
      if (c.data_wb_valid)
        next.gpr[old.mem_rd] = c.load_result;
      if (c.m_wb_valid)
        next.gpr[old.m_rd] = old.m_result;
    }
    next.gpr[0] = 0;

    bool commit_event = c.retire_event;
    if constexpr (Maxperf)
      commit_event = old.stage_valid;
    next.commit_valid = commit_event;
    if (commit_event) {
      if constexpr (Maxperf) {
        next.commit_order = old.stage_order;
        next.commit_pc = old.stage_pc;
        next.commit_insn = old.stage_insn;
        next.commit_len = old.stage_len;
        next.commit_next_pc = old.stage_next_pc;
        next.wb_valid = old.stage_wb_valid;
        next.wb_rd = old.stage_wb_rd;
        next.wb_data = old.stage_wb_data;
        next.commit_mem_valid = old.stage_mem_valid;
        next.commit_mem_is_store = old.stage_mem_is_store;
        next.commit_mem_addr = old.stage_mem_addr;
        next.commit_mem_wdata = old.stage_mem_wdata;
        next.commit_mem_rdata = old.stage_mem_rdata;
        next.commit_mem_size = old.stage_mem_size;
        next.commit_mem_rmask = old.stage_mem_rmask;
        next.commit_mem_wmask = old.stage_mem_wmask;
        next.trap_valid = old.stage_trap_valid;
        next.trap_cause = old.stage_trap_cause;
      } else {
        next.commit_order = old.order;
        next.commit_pc = c.retire_pc;
        next.commit_insn = c.retire_insn;
        next.commit_len = c.retire_len;
        next.commit_next_pc = c.retire_next_pc;
        next.wb_valid = c.retire_wb_valid;
        next.wb_rd = c.retire_wb_rd;
        next.wb_data = c.retire_wb_data;
        next.commit_mem_valid = c.data_resp_fire;
        next.commit_mem_is_store = old.mem_is_store;
        next.commit_mem_addr = old.mem_addr;
        next.commit_mem_wdata = old.mem_wdata;
        next.commit_mem_rdata = inputs_.data_rdata;
        next.commit_mem_size = old.mem_size;
        next.commit_mem_rmask =
            c.data_resp_fire && !old.mem_is_store ? old.mem_be : 0;
        next.commit_mem_wmask =
            c.data_resp_fire && old.mem_is_store ? old.mem_be : 0;
        next.trap_valid = c.retire_trap_valid;
        next.trap_cause = c.trap_cause;
      }
      next.order = old.order + 1u;
    }

    if constexpr (Maxperf) {
      next.stage_valid = c.retire_event;
      if (c.retire_event) {
        next.stage_order = old.order;
        next.stage_pc = c.retire_pc;
        next.stage_insn = c.retire_insn;
        next.stage_len = c.retire_len;
        next.stage_next_pc = c.retire_next_pc;
        next.stage_wb_valid = c.retire_wb_valid;
        next.stage_wb_rd = c.retire_wb_rd;
        next.stage_wb_data = c.retire_wb_data;
        next.stage_mem_valid = c.data_resp_fire;
        next.stage_mem_is_store = old.mem_is_store;
        next.stage_mem_addr = old.mem_addr;
        next.stage_mem_wdata = old.mem_wdata;
        next.stage_mem_rdata = inputs_.data_rdata;
        next.stage_mem_size = old.mem_size;
        next.stage_mem_rmask =
            c.data_resp_fire && !old.mem_is_store ? old.mem_be : 0;
        next.stage_mem_wmask =
            c.data_resp_fire && old.mem_is_store ? old.mem_be : 0;
        next.stage_trap_valid = c.retire_trap_valid;
        next.stage_trap_cause = c.trap_cause;
      }
    }
    next.cycle = old.cycle + 1u;

    state_ = next;
    update_outputs();
  }

  void negedge() {}

  const Outputs &sample() const { return outputs_; }

private:
  void update_outputs() {
    outputs_.instr_req = state_.started && inputs_.fetch_enable &&
                         !state_.instr_outstanding && !state_.mem_active &&
                         !state_.m_active;
    const std::uint32_t base_addr = state_.pc & 0xfffffffcu;
    const std::uint32_t cross_addr = (state_.pc + 2u) & 0xfffffffcu;
    outputs_.instr_addr = state_.cross_active ? cross_addr : base_addr;
    outputs_.data_req = state_.mem_active && !state_.mem_granted;
    outputs_.data_we = state_.mem_is_store;
    outputs_.data_be = state_.mem_be;
    outputs_.data_addr = state_.mem_addr;
    outputs_.data_wdata = state_.mem_wdata;
    outputs_.commit_valid = state_.commit_valid;
    outputs_.commit_order = state_.commit_order;
    outputs_.commit_pc = state_.commit_pc;
    outputs_.commit_insn = state_.commit_insn;
    outputs_.commit_len = state_.commit_len;
    outputs_.commit_next_pc = state_.commit_next_pc;
    outputs_.wb_valid = state_.wb_valid;
    outputs_.wb_rd = state_.wb_rd;
    outputs_.wb_data = state_.wb_data;
    outputs_.mem_valid = state_.commit_mem_valid;
    outputs_.mem_is_store = state_.commit_mem_is_store;
    outputs_.mem_addr = state_.commit_mem_addr;
    outputs_.mem_wdata = state_.commit_mem_wdata;
    outputs_.mem_rdata = state_.commit_mem_rdata;
    outputs_.mem_size = state_.commit_mem_size;
    outputs_.mem_rmask = state_.commit_mem_rmask;
    outputs_.mem_wmask = state_.commit_mem_wmask;
    outputs_.trap_valid = state_.trap_valid;
    outputs_.trap_cause = state_.trap_cause;
    outputs_.cycle_count = state_.cycle;
  }
  struct State : HandwrittenWritebackState<Maxperf> {
    bool started = false;
    std::uint32_t pc = 0;
    bool instr_outstanding = false;
    bool cross_active = false;
    std::uint16_t cross_low = 0;
    std::uint64_t order = 0;
    std::uint64_t cycle = 0;

    bool mem_active = false;
    bool mem_granted = false;
    bool mem_is_store = false;
    std::uint32_t mem_addr = 0;
    std::uint32_t mem_wdata = 0;
    std::uint8_t mem_be = 0;
    std::uint8_t mem_size = 0;
    std::uint8_t mem_funct3 = 0;
    std::uint8_t mem_rd = 0;
    std::uint32_t mem_pc = 0;
    std::uint32_t mem_insn = 0;
    std::uint8_t mem_len = 0;

    bool m_active = false;
    std::uint8_t m_count = 0;
    std::uint32_t m_result = 0;
    std::uint8_t m_rd = 0;
    std::uint32_t m_pc = 0;
    std::uint32_t m_insn = 0;
    std::uint8_t m_len = 0;

    std::uint32_t csr_mstatus = 0;
    std::uint32_t csr_mtvec = 0;
    std::uint32_t csr_mscratch = 0;
    std::uint32_t csr_mepc = 0;
    std::uint32_t csr_mcause = 0;
    std::array<std::uint32_t, 32> gpr{};

    bool commit_valid = false;
    std::uint64_t commit_order = 0;
    std::uint32_t commit_pc = 0;
    std::uint32_t commit_insn = 0;
    std::uint8_t commit_len = 0;
    std::uint32_t commit_next_pc = 0;
    bool wb_valid = false;
    std::uint8_t wb_rd = 0;
    std::uint32_t wb_data = 0;
    bool commit_mem_valid = false;
    bool commit_mem_is_store = false;
    std::uint32_t commit_mem_addr = 0;
    std::uint32_t commit_mem_wdata = 0;
    std::uint32_t commit_mem_rdata = 0;
    std::uint8_t commit_mem_size = 0;
    std::uint8_t commit_mem_rmask = 0;
    std::uint8_t commit_mem_wmask = 0;
    bool trap_valid = false;
    std::uint32_t trap_cause = 0;
  };

  struct Decompressed {
    std::uint32_t instruction = 0x00000013u;
    bool legal = false;
  };

  struct Decoded {
    std::uint32_t trace_insn = 0;
    std::uint8_t length = 4;
    std::uint8_t rd = 0;
    std::uint8_t funct3 = 0;
    std::uint16_t csr_addr = 0;
    bool legal_store = false;
    std::uint32_t alu_result = 0;
    std::uint32_t next_pc = 0;
    std::uint32_t data_addr = 0;
    std::uint32_t store_wdata = 0;
    std::uint8_t mem_be = 0;
    std::uint8_t mem_size = 0;
    std::uint32_t m_result = 0;
    std::uint8_t m_initial_count = 0;
    std::uint32_t csr_write_value = 0;
  };

  struct Comb {
    bool instr_req = false;
    std::uint32_t instr_addr = 0;
    bool data_req = false;
    bool instr_accept = false;
    bool fetch_resp = false;
    bool cross_start = false;
    bool cross_complete = false;
    std::uint16_t first_half = 0;
    bool start_fire = false;
    bool start_mem = false;
    bool start_m = false;
    bool m_finish = false;
    bool exec_commit = false;
    bool exec_trap = false;
    bool exec_wb_valid = false;
    bool data_accept = false;
    bool data_resp_fire = false;
    bool data_wb_valid = false;
    bool m_wb_valid = false;
    bool csr_write_enable = false;
    std::uint32_t load_result = 0;
    bool retire_event = false;
    std::uint32_t retire_pc = 0;
    std::uint32_t retire_insn = 0;
    std::uint8_t retire_len = 0;
    std::uint32_t retire_next_pc = 0;
    bool retire_wb_valid = false;
    std::uint8_t retire_wb_rd = 0;
    std::uint32_t retire_wb_data = 0;
    bool retire_trap_valid = false;
    std::uint32_t trap_cause = 2;
    Decoded decoded{};
  };

  static constexpr std::uint32_t mask(unsigned width) {
    return width == 32 ? 0xffffffffu : ((std::uint32_t{1} << width) - 1u);
  }

  static constexpr std::uint32_t bits(std::uint32_t value, unsigned low,
                                      unsigned width) {
    return (value >> low) & mask(width);
  }

  static constexpr std::uint32_t sign_extend(std::uint32_t value,
                                             unsigned width) {
    const std::uint32_t sign = std::uint32_t{1} << (width - 1u);
    return (value ^ sign) - sign;
  }

  static constexpr std::uint32_t pack_i(std::uint32_t imm, std::uint8_t rs1,
                                        std::uint8_t funct3, std::uint8_t rd,
                                        std::uint8_t opcode = 0x13) {
    return ((imm & 0xfffu) << 20) | (std::uint32_t{rs1} << 15) |
           (std::uint32_t{funct3} << 12) | (std::uint32_t{rd} << 7) | opcode;
  }

  static constexpr std::uint32_t pack_r(std::uint8_t funct7, std::uint8_t rs2,
                                        std::uint8_t rs1, std::uint8_t funct3,
                                        std::uint8_t rd,
                                        std::uint8_t opcode = 0x33) {
    return (std::uint32_t{funct7} << 25) | (std::uint32_t{rs2} << 20) |
           (std::uint32_t{rs1} << 15) | (std::uint32_t{funct3} << 12) |
           (std::uint32_t{rd} << 7) | opcode;
  }

  static constexpr std::uint32_t pack_s(std::uint32_t imm, std::uint8_t rs2,
                                        std::uint8_t rs1, std::uint8_t funct3) {
    return ((imm >> 5) & 0x7fu) << 25 | (std::uint32_t{rs2} << 20) |
           (std::uint32_t{rs1} << 15) | (std::uint32_t{funct3} << 12) |
           ((imm & 0x1fu) << 7) | 0x23u;
  }

  static constexpr std::uint32_t pack_b(std::uint32_t imm, std::uint8_t rs2,
                                        std::uint8_t rs1, std::uint8_t funct3) {
    return (((imm >> 12) & 1u) << 31) | (((imm >> 5) & 0x3fu) << 25) |
           (std::uint32_t{rs2} << 20) | (std::uint32_t{rs1} << 15) |
           (std::uint32_t{funct3} << 12) | (((imm >> 1) & 0xfu) << 8) |
           (((imm >> 11) & 1u) << 7) | 0x63u;
  }

  static constexpr std::uint32_t pack_u(std::uint32_t imm, std::uint8_t rd) {
    return ((imm & 0xfffffu) << 12) | (std::uint32_t{rd} << 7) | 0x37u;
  }

  static constexpr std::uint32_t pack_j(std::uint32_t imm, std::uint8_t rd) {
    return (((imm >> 20) & 1u) << 31) | (((imm >> 1) & 0x3ffu) << 21) |
           (((imm >> 11) & 1u) << 20) | (((imm >> 12) & 0xffu) << 12) |
           (std::uint32_t{rd} << 7) | 0x6fu;
  }

  static Decompressed decompress_zca(std::uint16_t c) {
    Decompressed out;
    const std::uint8_t q = c & 0x3u;
    const std::uint8_t cf3 = static_cast<std::uint8_t>(c >> 13);
    const std::uint8_t rd = static_cast<std::uint8_t>(bits(c, 7, 5));
    const std::uint8_t rs2 = static_cast<std::uint8_t>(bits(c, 2, 5));
    const std::uint8_t rd_p = static_cast<std::uint8_t>(8u + bits(c, 2, 3));
    const std::uint8_t rs1_p = static_cast<std::uint8_t>(8u + bits(c, 7, 3));
    auto select = [&](bool condition, std::uint32_t instruction) {
      if (condition) {
        out.instruction = instruction;
        out.legal = true;
      }
    };

    const std::uint32_t addi4spn_imm =
        (bits(c, 7, 4) << 6) | (bits(c, 11, 2) << 4) | (bits(c, 5, 1) << 3) |
        (bits(c, 6, 1) << 2);
    select(q == 0 && cf3 == 0 && bits(c, 5, 8) != 0,
           pack_i(addi4spn_imm, 2, 0, rd_p));

    const std::uint32_t compact_word_imm =
        (bits(c, 5, 1) << 6) | (bits(c, 10, 3) << 3) | (bits(c, 6, 1) << 2);
    select(q == 0 && cf3 == 2, pack_i(compact_word_imm, rs1_p, 2, rd_p, 0x03));
    select(q == 0 && cf3 == 6, pack_s(compact_word_imm, rd_p, rs1_p, 2));

    const std::uint32_t ci_imm =
        sign_extend((bits(c, 12, 1) << 5) | bits(c, 2, 5), 6);
    select(q == 1 && cf3 == 0, pack_i(ci_imm, rd, 0, rd));

    const std::uint32_t cj_bits =
        (bits(c, 12, 1) << 11) | (bits(c, 8, 1) << 10) | (bits(c, 9, 2) << 8) |
        (bits(c, 6, 1) << 7) | (bits(c, 7, 1) << 6) | (bits(c, 2, 1) << 5) |
        (bits(c, 11, 1) << 4) | (bits(c, 3, 3) << 1);
    const std::uint32_t cj_imm = sign_extend(cj_bits, 12);
    select(q == 1 && (cf3 == 1 || cf3 == 5), pack_j(cj_imm, cf3 == 1 ? 1 : 0));

    select(q == 1 && cf3 == 2, pack_i(ci_imm, 0, 0, rd));

    const std::uint32_t lui_imm =
        sign_extend((bits(c, 12, 1) << 5) | bits(c, 2, 5), 6);
    const std::uint32_t addi16sp_bits =
        (bits(c, 12, 1) << 9) | (bits(c, 3, 2) << 7) | (bits(c, 5, 1) << 6) |
        (bits(c, 2, 1) << 5) | (bits(c, 6, 1) << 4);
    const std::uint32_t addi16sp_imm = sign_extend(addi16sp_bits, 10);
    select(q == 1 && cf3 == 3 && ((bits(c, 12, 1) << 5) | bits(c, 2, 5)) != 0,
           rd == 2 ? pack_i(addi16sp_imm, 2, 0, 2) : pack_u(lui_imm, rd));

    const std::uint32_t shift_imm = bits(c, 2, 5);
    select(q == 1 && cf3 == 4 && bits(c, 10, 2) == 0 && bits(c, 12, 1) == 0,
           pack_i(shift_imm, rs1_p, 5, rs1_p));
    select(q == 1 && cf3 == 4 && bits(c, 10, 2) == 1 && bits(c, 12, 1) == 0,
           pack_i(0x400u | shift_imm, rs1_p, 5, rs1_p));
    select(q == 1 && cf3 == 4 && bits(c, 10, 2) == 2,
           pack_i(ci_imm, rs1_p, 7, rs1_p));

    const std::uint8_t ca_selector =
        static_cast<std::uint8_t>((bits(c, 12, 1) << 2) | bits(c, 5, 2));
    const bool ca_base = q == 1 && cf3 == 4 && bits(c, 10, 2) == 3;
    select(ca_base && ca_selector == 0, pack_r(0x20, rd_p, rs1_p, 0, rs1_p));
    select(ca_base && ca_selector == 1, pack_r(0, rd_p, rs1_p, 4, rs1_p));
    select(ca_base && ca_selector == 2, pack_r(0, rd_p, rs1_p, 6, rs1_p));
    select(ca_base && ca_selector == 3, pack_r(0, rd_p, rs1_p, 7, rs1_p));

    const std::uint32_t cb_bits = (bits(c, 12, 1) << 8) | (bits(c, 5, 2) << 6) |
                                  (bits(c, 2, 1) << 5) | (bits(c, 10, 2) << 3) |
                                  (bits(c, 3, 2) << 1);
    const std::uint32_t cb_imm = sign_extend(cb_bits, 9);
    select(q == 1 && cf3 == 6, pack_b(cb_imm, 0, rs1_p, 0));
    select(q == 1 && cf3 == 7, pack_b(cb_imm, 0, rs1_p, 1));

    select(q == 2 && cf3 == 0 && bits(c, 12, 1) == 0,
           pack_i(shift_imm, rd, 1, rd));

    const std::uint32_t lwsp_imm =
        (bits(c, 2, 2) << 6) | (bits(c, 12, 1) << 5) | (bits(c, 4, 3) << 2);
    select(q == 2 && cf3 == 2 && rd != 0, pack_i(lwsp_imm, 2, 2, rd, 0x03));

    const bool cr_base = q == 2 && cf3 == 4;
    select(cr_base && bits(c, 12, 1) == 0 && rs2 != 0,
           pack_r(0, rs2, 0, 0, rd));
    select(cr_base && bits(c, 12, 1) == 0 && rs2 == 0 && rd != 0,
           pack_i(0, rd, 0, 0, 0x67));
    select(cr_base && bits(c, 12, 1) == 1 && rs2 != 0,
           pack_r(0, rs2, rd, 0, rd));
    select(cr_base && bits(c, 12, 1) == 1 && rs2 == 0 && rd == 0, 0x00100073u);
    select(cr_base && bits(c, 12, 1) == 1 && rs2 == 0 && rd != 0,
           pack_i(0, rd, 0, 1, 0x67));

    const std::uint32_t swsp_imm =
        (bits(c, 7, 2) << 6) | (bits(c, 12, 1) << 5) | (bits(c, 9, 3) << 2);
    select(q == 2 && cf3 == 6, pack_s(swsp_imm, rs2, 2, 2));
    return out;
  }

  static std::uint32_t arithmetic_shift_right(std::uint32_t value,
                                              unsigned amount) {
    if (amount == 0)
      return value;
    const std::uint32_t shifted = value >> amount;
    if ((value & 0x80000000u) == 0)
      return shifted;
    return shifted | (0xffffffffu << (32u - amount));
  }

  Comb evaluate() const {
    Comb c;
    Decoded &d = c.decoded;
    const State &s = state_;
    const Inputs &in = inputs_;

    c.start_fire = !s.started && in.fetch_enable;
    c.instr_req = s.started && in.fetch_enable && !s.instr_outstanding &&
                  !s.mem_active && !s.m_active;
    const std::uint32_t instr_base_addr = s.pc & 0xfffffffcu;
    const std::uint32_t instr_cross_addr = (s.pc + 2u) & 0xfffffffcu;
    c.instr_addr = s.cross_active ? instr_cross_addr : instr_base_addr;
    c.instr_accept = c.instr_req && in.instr_gnt;
    c.fetch_resp =
        s.instr_outstanding && in.instr_rvalid && !s.mem_active && !s.m_active;
    c.first_half = static_cast<std::uint16_t>(
        (s.pc & 2u) ? (in.instr_rdata >> 16) : in.instr_rdata);
    c.cross_start = c.fetch_resp && !s.cross_active && (s.pc & 2u) &&
                    ((c.first_half & 3u) == 3u) && !in.instr_err;
    c.cross_complete = c.fetch_resp && s.cross_active;
    const bool exec_fire = c.fetch_resp && !c.cross_start;

    // LSU and M completion are independent of instruction decode.  Most model
    // cycles do not carry an instruction response, so retire these paths and
    // return before touching the decoder or arithmetic datapath.
    c.m_finish = s.m_active && s.m_count == 1;
    c.m_wb_valid = c.m_finish && s.m_rd != 0;
    c.data_req = s.mem_active && !s.mem_granted;
    c.data_accept = c.data_req && in.data_gnt;
    c.data_resp_fire =
        s.mem_active && in.data_rvalid && (s.mem_granted || c.data_accept);
    const std::uint32_t load_shifted =
        in.data_rdata >> ((s.mem_addr & 3u) * 8u);
    c.load_result = in.data_rdata;
    if (s.mem_funct3 == 0)
      c.load_result = sign_extend(load_shifted & 0xffu, 8);
    if (s.mem_funct3 == 1)
      c.load_result = sign_extend(load_shifted & 0xffffu, 16);
    if (s.mem_funct3 == 4)
      c.load_result = load_shifted & 0xffu;
    if (s.mem_funct3 == 5)
      c.load_result = load_shifted & 0xffffu;
    c.data_wb_valid =
        c.data_resp_fire && !s.mem_is_store && !in.data_err && s.mem_rd != 0;

    if (!exec_fire) {
      c.retire_event = c.data_resp_fire || c.m_finish;
      if (c.data_resp_fire) {
        c.retire_pc = s.mem_pc;
        c.retire_insn = s.mem_insn;
        c.retire_len = s.mem_len;
        c.retire_next_pc = s.mem_pc + s.mem_len;
        c.retire_wb_valid = c.data_wb_valid;
        c.retire_wb_rd = s.mem_rd;
        c.retire_wb_data = c.load_result;
        c.retire_trap_valid = in.data_err;
        if (in.data_err)
          c.trap_cause = s.mem_is_store ? 7 : 5;
      }
      if (c.m_finish) {
        c.retire_pc = s.m_pc;
        c.retire_insn = s.m_insn;
        c.retire_len = s.m_len;
        c.retire_next_pc = s.m_pc + s.m_len;
        c.retire_wb_valid = c.m_wb_valid;
        c.retire_wb_rd = s.m_rd;
        c.retire_wb_data = s.m_result;
      }
      return c;
    }

    const std::uint32_t first_raw =
        (s.pc & 2u) ? std::uint32_t{c.first_half} : in.instr_rdata;
    const std::uint32_t cross_raw =
        (in.instr_rdata << 16) | std::uint32_t{s.cross_low};
    const std::uint32_t raw_insn = s.cross_active ? cross_raw : first_raw;
    const bool compressed = (raw_insn & 3u) != 3u;
    const Decompressed decompressed =
        compressed ? decompress_zca(static_cast<std::uint16_t>(raw_insn))
                   : Decompressed{};
    const std::uint32_t insn = compressed ? decompressed.instruction : raw_insn;
    d.trace_insn = compressed ? (raw_insn & 0xffffu) : raw_insn;
    d.length = compressed ? 2 : 4;

    const std::uint8_t opcode = static_cast<std::uint8_t>(insn & 0x7fu);
    d.rd = static_cast<std::uint8_t>(bits(insn, 7, 5));
    d.funct3 = static_cast<std::uint8_t>(bits(insn, 12, 3));
    const std::uint8_t rs1_idx = static_cast<std::uint8_t>(bits(insn, 15, 5));
    const std::uint8_t rs2_idx = static_cast<std::uint8_t>(bits(insn, 20, 5));
    const std::uint8_t funct7 = static_cast<std::uint8_t>(bits(insn, 25, 7));
    d.csr_addr = static_cast<std::uint16_t>(bits(insn, 20, 12));
    const std::uint32_t rs1 = s.gpr[rs1_idx];
    const std::uint32_t rs2 = s.gpr[rs2_idx];

    const std::uint32_t imm_i = sign_extend(bits(insn, 20, 12), 12);
    const std::uint32_t imm_s =
        sign_extend((bits(insn, 25, 7) << 5) | bits(insn, 7, 5), 12);
    const std::uint32_t imm_b =
        sign_extend((bits(insn, 31, 1) << 12) | (bits(insn, 7, 1) << 11) |
                        (bits(insn, 25, 6) << 5) | (bits(insn, 8, 4) << 1),
                    13);
    const std::uint32_t imm_u = insn & 0xfffff000u;
    const std::uint32_t imm_j =
        sign_extend((bits(insn, 31, 1) << 20) | (bits(insn, 12, 8) << 12) |
                        (bits(insn, 20, 1) << 11) | (bits(insn, 21, 10) << 1),
                    21);

    const bool op_load = opcode == 0x03;
    const bool op_misc_mem = opcode == 0x0f;
    const bool op_imm = opcode == 0x13;
    const bool op_auipc = opcode == 0x17;
    const bool op_store = opcode == 0x23;
    const bool op_reg = opcode == 0x33;
    const bool op_lui = opcode == 0x37;
    const bool op_branch = opcode == 0x63;
    const bool op_jalr = opcode == 0x67;
    const bool op_jal = opcode == 0x6f;
    const bool op_system = opcode == 0x73;
    const bool f7_zero = funct7 == 0;
    const bool f7_m = funct7 == 1;
    const bool f7_alt = funct7 == 0x20;

    const bool legal_load =
        op_load && (d.funct3 == 0 || d.funct3 == 1 || d.funct3 == 2 ||
                    d.funct3 == 4 || d.funct3 == 5);
    d.legal_store =
        op_store && (d.funct3 == 0 || d.funct3 == 1 || d.funct3 == 2);
    const bool legal_branch =
        op_branch && (d.funct3 == 0 || d.funct3 == 1 || d.funct3 == 4 ||
                      d.funct3 == 5 || d.funct3 == 6 || d.funct3 == 7);
    const bool legal_jalr = op_jalr && d.funct3 == 0;
    const bool legal_op_imm =
        op_imm &&
        (d.funct3 == 0 || d.funct3 == 2 || d.funct3 == 3 || d.funct3 == 4 ||
         d.funct3 == 6 || d.funct3 == 7 || (d.funct3 == 1 && f7_zero) ||
         (d.funct3 == 5 && (f7_zero || f7_alt)));
    const bool legal_op_reg =
        op_reg && ((f7_zero && d.funct3 <= 7) || (f7_m && d.funct3 <= 7) ||
                   (f7_alt && (d.funct3 == 0 || d.funct3 == 5)));
    const bool m_op = op_reg && f7_m;
    const bool system_ecall = op_system && d.funct3 == 0 && d.csr_addr == 0;
    const bool system_ebreak = op_system && d.funct3 == 0 && d.csr_addr == 1;
    const bool csr_access =
        op_system && (d.funct3 == 1 || d.funct3 == 2 || d.funct3 == 3 ||
                      d.funct3 == 5 || d.funct3 == 6 || d.funct3 == 7);
    const bool csr_supported =
        d.csr_addr == 0x300 || d.csr_addr == 0x305 || d.csr_addr == 0x340 ||
        d.csr_addr == 0x341 || d.csr_addr == 0x342 || d.csr_addr == 0xc00 ||
        d.csr_addr == 0xc01 || d.csr_addr == 0xc02 || d.csr_addr == 0xc80 ||
        d.csr_addr == 0xc81 || d.csr_addr == 0xc82;
    const bool csr_write_command = d.funct3 == 1 || d.funct3 == 5;
    const bool csr_set_clear_command =
        d.funct3 == 2 || d.funct3 == 3 || d.funct3 == 6 || d.funct3 == 7;
    const bool csr_write_intent =
        csr_write_command || (csr_set_clear_command && rs1_idx != 0);
    const bool csr_read_only = (d.csr_addr >> 10) == 3;
    const bool legal_csr =
        csr_access && csr_supported && !(csr_read_only && csr_write_intent);
    const bool system_trap = system_ecall || system_ebreak;
    const bool legal_system = system_trap || legal_csr;
    const bool legal_nonmem = legal_op_imm || legal_op_reg || op_lui ||
                              op_auipc || legal_branch || legal_jalr ||
                              op_jal || op_misc_mem || legal_system;
    const bool legal = (insn & 3u) == 3u &&
                       (legal_load || d.legal_store || legal_nonmem) &&
                       !(compressed && !decompressed.legal);

    const std::uint32_t seq_pc = s.pc + d.length;
    d.alu_result = 0;
    if (op_lui)
      d.alu_result = imm_u;
    if (op_auipc)
      d.alu_result = s.pc + imm_u;
    if (op_jal || legal_jalr)
      d.alu_result = seq_pc;
    if (op_imm) {
      switch (d.funct3) {
      case 0:
        d.alu_result = rs1 + imm_i;
        break;
      case 1:
        d.alu_result = rs1 << bits(insn, 20, 5);
        break;
      case 2:
        d.alu_result =
            static_cast<std::int32_t>(rs1) < static_cast<std::int32_t>(imm_i)
                ? 1u
                : 0u;
        break;
      case 3:
        d.alu_result = rs1 < imm_i ? 1u : 0u;
        break;
      case 4:
        d.alu_result = rs1 ^ imm_i;
        break;
      case 5:
        d.alu_result = f7_alt ? arithmetic_shift_right(rs1, bits(insn, 20, 5))
                              : rs1 >> bits(insn, 20, 5);
        break;
      case 6:
        d.alu_result = rs1 | imm_i;
        break;
      case 7:
        d.alu_result = rs1 & imm_i;
        break;
      }
    }
    if (op_reg && f7_zero) {
      switch (d.funct3) {
      case 0:
        d.alu_result = rs1 + rs2;
        break;
      case 1:
        d.alu_result = rs1 << (rs2 & 31u);
        break;
      case 2:
        d.alu_result =
            static_cast<std::int32_t>(rs1) < static_cast<std::int32_t>(rs2)
                ? 1u
                : 0u;
        break;
      case 3:
        d.alu_result = rs1 < rs2 ? 1u : 0u;
        break;
      case 4:
        d.alu_result = rs1 ^ rs2;
        break;
      case 5:
        d.alu_result = rs1 >> (rs2 & 31u);
        break;
      case 6:
        d.alu_result = rs1 | rs2;
        break;
      case 7:
        d.alu_result = rs1 & rs2;
        break;
      }
    }
    if (op_reg && f7_alt) {
      if (d.funct3 == 0)
        d.alu_result = rs1 - rs2;
      if (d.funct3 == 5)
        d.alu_result = arithmetic_shift_right(rs1, rs2 & 31u);
    }

    std::uint32_t csr_read = 0;
    switch (d.csr_addr) {
    case 0x300:
      csr_read = s.csr_mstatus;
      break;
    case 0x305:
      csr_read = s.csr_mtvec;
      break;
    case 0x340:
      csr_read = s.csr_mscratch;
      break;
    case 0x341:
      csr_read = s.csr_mepc;
      break;
    case 0x342:
      csr_read = s.csr_mcause;
      break;
    case 0xc00:
    case 0xc01:
      csr_read = static_cast<std::uint32_t>(s.cycle);
      break;
    case 0xc02:
      csr_read = static_cast<std::uint32_t>(s.order);
      break;
    case 0xc80:
    case 0xc81:
      csr_read = static_cast<std::uint32_t>(s.cycle >> 32);
      break;
    case 0xc82:
      csr_read = static_cast<std::uint32_t>(s.order >> 32);
      break;
    default:
      break;
    }
    if (legal_csr)
      d.alu_result = csr_read;

    const bool div_zero = rs2 == 0;
    const bool div_overflow = rs1 == 0x80000000u && rs2 == 0xffffffffu;
    if (m_op) {
      const std::uint64_t mul_uu = std::uint64_t{rs1} * std::uint64_t{rs2};
      const std::int64_t mul_ss = std::int64_t{static_cast<std::int32_t>(rs1)} *
                                  std::int64_t{static_cast<std::int32_t>(rs2)};
      const std::int64_t mul_su =
          std::int64_t{static_cast<std::int32_t>(rs1)} * std::int64_t{rs2};
      switch (d.funct3) {
      case 0:
        d.m_result = static_cast<std::uint32_t>(mul_uu);
        break;
      case 1:
        d.m_result = static_cast<std::uint32_t>(
            static_cast<std::uint64_t>(mul_ss) >> 32);
        break;
      case 2:
        d.m_result = static_cast<std::uint32_t>(
            static_cast<std::uint64_t>(mul_su) >> 32);
        break;
      case 3:
        d.m_result = static_cast<std::uint32_t>(mul_uu >> 32);
        break;
      case 4:
        if (div_zero)
          d.m_result = 0xffffffffu;
        else if (div_overflow)
          d.m_result = 0x80000000u;
        else
          d.m_result = static_cast<std::uint32_t>(
              static_cast<std::int32_t>(rs1) / static_cast<std::int32_t>(rs2));
        break;
      case 5:
        d.m_result = div_zero ? 0xffffffffu : rs1 / rs2;
        break;
      case 6:
        if (div_zero)
          d.m_result = rs1;
        else if (div_overflow)
          d.m_result = 0;
        else
          d.m_result = static_cast<std::uint32_t>(
              static_cast<std::int32_t>(rs1) % static_cast<std::int32_t>(rs2));
        break;
      case 7:
        d.m_result = div_zero ? rs1 : rs1 % rs2;
        break;
      }
      d.m_initial_count = 36;
      if (div_zero)
        d.m_initial_count = 1;
      if (d.funct3 == 1 || d.funct3 == 2 || d.funct3 == 3)
        d.m_initial_count = Maxperf ? 1 : 3;
      if (d.funct3 == 0)
        d.m_initial_count = 2;
    }

    bool branch_taken = false;
    switch (d.funct3) {
    case 0:
      branch_taken = rs1 == rs2;
      break;
    case 1:
      branch_taken = rs1 != rs2;
      break;
    case 4:
      branch_taken =
          static_cast<std::int32_t>(rs1) < static_cast<std::int32_t>(rs2);
      break;
    case 5:
      branch_taken =
          static_cast<std::int32_t>(rs1) >= static_cast<std::int32_t>(rs2);
      break;
    case 6:
      branch_taken = rs1 < rs2;
      break;
    case 7:
      branch_taken = rs1 >= rs2;
      break;
    default:
      break;
    }
    d.next_pc = seq_pc;
    if (op_branch && branch_taken)
      d.next_pc = s.pc + imm_b;
    if (op_jal)
      d.next_pc = s.pc + imm_j;
    if (legal_jalr)
      d.next_pc = (rs1 + imm_i) & 0xfffffffeu;

    d.data_addr = rs1 + (op_store ? imm_s : imm_i);
    const std::uint8_t address_offset = d.data_addr & 3u;
    const bool load_misaligned =
        legal_load &&
        (((d.funct3 == 1 || d.funct3 == 5) && (d.data_addr & 1u)) ||
         (d.funct3 == 2 && address_offset != 0));
    const bool store_misaligned =
        d.legal_store && ((d.funct3 == 1 && (d.data_addr & 1u)) ||
                          (d.funct3 == 2 && address_offset != 0));
    const bool mem_misaligned = load_misaligned || store_misaligned;
    d.store_wdata = rs2 << (address_offset * 8u);
    if (d.funct3 == 0)
      d.mem_be = static_cast<std::uint8_t>(1u << address_offset);
    else if (d.funct3 == 1)
      d.mem_be = (d.data_addr & 2u) ? 0xcu : 0x3u;
    else
      d.mem_be = 0xfu;
    d.mem_size = d.funct3 == 0 ? 0 : (d.funct3 == 1 ? 1 : 2);

    const bool irq_any = false;
    c.start_mem = exec_fire && legal && (legal_load || d.legal_store) &&
                  !mem_misaligned && !in.instr_err && !irq_any;
    c.start_m = exec_fire && legal && m_op && !(Maxperf && d.funct3 == 0) &&
                !in.instr_err && !irq_any;
    c.exec_trap =
        in.instr_err || !legal || mem_misaligned || system_trap || irq_any;
    c.exec_commit = exec_fire && !c.start_mem && !c.start_m;
    const bool exec_writes_rd = legal && !c.exec_trap &&
                                (legal_op_imm || legal_op_reg || op_lui ||
                                 op_auipc || op_jal || legal_jalr || legal_csr);
    c.exec_wb_valid = c.exec_commit && exec_writes_rd && d.rd != 0;

    const std::uint32_t csr_source =
        d.funct3 >= 5 ? std::uint32_t{rs1_idx} : rs1;
    d.csr_write_value = csr_source;
    if (d.funct3 == 2 || d.funct3 == 6)
      d.csr_write_value = csr_read | csr_source;
    if (d.funct3 == 3 || d.funct3 == 7)
      d.csr_write_value = csr_read & ~csr_source;
    c.csr_write_enable = c.exec_commit && legal_csr && csr_write_intent;

    c.retire_event = c.exec_commit || c.data_resp_fire || c.m_finish;
    c.retire_pc = c.data_resp_fire ? s.mem_pc : s.pc;
    if (c.m_finish)
      c.retire_pc = s.m_pc;
    c.retire_insn = c.data_resp_fire ? s.mem_insn : d.trace_insn;
    if (c.m_finish)
      c.retire_insn = s.m_insn;
    c.retire_len = c.data_resp_fire ? s.mem_len : d.length;
    if (c.m_finish)
      c.retire_len = s.m_len;
    c.retire_next_pc = c.data_resp_fire ? s.mem_pc + s.mem_len : d.next_pc;
    if (c.exec_commit && c.exec_trap)
      c.retire_next_pc = s.pc;
    if (c.m_finish)
      c.retire_next_pc = s.m_pc + s.m_len;
    c.retire_wb_valid = c.exec_wb_valid || c.data_wb_valid || c.m_wb_valid;
    c.retire_wb_rd = c.data_resp_fire ? s.mem_rd : d.rd;
    if (c.m_finish)
      c.retire_wb_rd = s.m_rd;
    c.retire_wb_data = c.data_resp_fire ? c.load_result : d.alu_result;
    if (c.m_finish)
      c.retire_wb_data = s.m_result;
    if constexpr (Maxperf) {
      if (exec_fire && m_op && d.funct3 == 0)
        c.retire_wb_data = d.m_result;
    }
    c.retire_trap_valid =
        (c.exec_commit && c.exec_trap) || (c.data_resp_fire && in.data_err);

    c.trap_cause = 2;
    if (in.instr_err)
      c.trap_cause = 1;
    if (load_misaligned)
      c.trap_cause = 4;
    if (store_misaligned)
      c.trap_cause = 6;
    if (system_ecall)
      c.trap_cause = 11;
    if (system_ebreak)
      c.trap_cause = 3;
    if (irq_any)
      c.trap_cause = 0x8000000bu;
    if (c.data_resp_fire && in.data_err)
      c.trap_cause = s.mem_is_store ? 7 : 5;
    return c;
  }

  Inputs inputs_{};
  Outputs outputs_{};
  State state_{};
  Comb comb_{};
};

using HandwrittenIbexSmall = HandwrittenIbex<false>;

} // namespace ibex_baseline
