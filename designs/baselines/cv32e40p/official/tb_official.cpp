#include <cstdint>

#include <verilated.h>

#include "Vcv32e40p_official_top.h"
#include "ibex_harness.hpp"

namespace {

class OfficialAdapter {
public:
  OfficialAdapter() {
    dut.clk_i = 0;
    dut.eval();
  }

  void drive(const ibex_baseline::Inputs &in) {
    dut.boot_addr_i = in.boot_addr;
    dut.fetch_enable_i = in.fetch_enable;
    dut.instr_gnt_i = in.instr_gnt;
    dut.instr_rvalid_i = in.instr_rvalid;
    dut.instr_rdata_i = in.instr_rdata;
    dut.data_gnt_i = in.data_gnt;
    dut.data_rvalid_i = in.data_rvalid;
    dut.data_rdata_i = in.data_rdata;
    dut.rst_ni = !in.rst;
  }

  void settle() { dut.eval(); }
  void posedge() {
    dut.clk_i = 1;
    dut.eval();
  }
  void negedge() {
    dut.clk_i = 0;
    dut.eval();
  }

  ibex_baseline::Outputs sample() const {
    ibex_baseline::Outputs out;
    out.instr_req = dut.instr_req_o;
    out.instr_addr = dut.instr_addr_o;
    out.data_req = dut.data_req_o;
    out.data_we = dut.data_we_o;
    out.data_be = dut.data_be_o;
    out.data_addr = dut.data_addr_o;
    out.data_wdata = dut.data_wdata_o;
    out.commit_valid = dut.commit_valid_o;
    // The wrapper counter points to the next order after the registered event.
    out.commit_order = dut.commit_order_o == 0 ? 0 : dut.commit_order_o - 1;
    out.commit_pc = dut.commit_pc_o;
    out.commit_insn = dut.commit_insn_o;
    out.commit_len = dut.commit_len_o;
    out.commit_next_pc = dut.commit_pc_o + dut.commit_len_o;
    out.trap_valid = dut.trap_valid_o;
    out.trap_cause = dut.trap_cause_o;
    out.cycle_count = dut.cycle_count_o;
    return out;
  }

private:
  Vcv32e40p_official_top dut{};
};

} // namespace

int main(int argc, char **argv) {
  try {
    Verilated::commandArgs(argc, argv);
    OfficialAdapter adapter;
    return ibex_baseline::run(adapter, "official-cv32e40p-verilator",
                              ibex_baseline::parse_options(argc, argv));
  } catch (const std::exception &error) {
    std::cerr << "error: " << error.what() << "\n";
    return 1;
  }
}
