#include <cstdint>

#include <verilated.h>

#include "Vibex_maxperf.h"
#include "ibex_harness.hpp"

namespace {

class VerilatorAdapter {
public:
  VerilatorAdapter() {
    dut.clk = 0;
    dut.eval();
  }

  void drive(const ibex_baseline::Inputs &in) {
    dut.boot_addr_i = in.boot_addr;
    dut.fetch_enable_i = in.fetch_enable;
    dut.instr_gnt_i = in.instr_gnt;
    dut.instr_rvalid_i = in.instr_rvalid;
    dut.instr_rdata_i = in.instr_rdata;
    dut.instr_err_i = in.instr_err;
    dut.data_gnt_i = in.data_gnt;
    dut.data_rvalid_i = in.data_rvalid;
    dut.data_rdata_i = in.data_rdata;
    dut.data_err_i = in.data_err;
    dut.irq_software_i = 0;
    dut.irq_timer_i = 0;
    dut.irq_external_i = 0;
    dut.rst = in.rst;
  }

  void settle() { dut.eval(); }
  void posedge() {
    dut.clk = 1;
    dut.eval();
  }
  void negedge() {
    dut.clk = 0;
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
    out.commit_valid = dut.commit_valid;
    out.commit_order = dut.commit_order;
    out.commit_pc = dut.commit_pc;
    out.commit_insn = dut.commit_insn;
    out.commit_len = dut.commit_len;
    out.commit_next_pc = dut.commit_next_pc;
    out.wb_valid = dut.wb_valid;
    out.wb_rd = dut.wb_rd;
    out.wb_data = dut.wb_data;
    out.mem_valid = dut.mem_valid;
    out.mem_is_store = dut.mem_is_store;
    out.mem_addr = dut.mem_addr;
    out.mem_wdata = dut.mem_wdata;
    out.mem_rdata = dut.mem_rdata;
    out.mem_size = dut.mem_size;
    out.mem_rmask = dut.mem_rmask;
    out.mem_wmask = dut.mem_wmask;
    out.trap_valid = dut.trap_valid;
    out.trap_cause = dut.trap_cause;
    out.cycle_count = dut.cycle_count;
    return out;
  }

private:
  Vibex_maxperf dut{};
};

} // namespace

int main(int argc, char **argv) {
  try {
    Verilated::commandArgs(argc, argv);
    VerilatorAdapter adapter;
    return ibex_baseline::run(adapter, "verilog",
                              ibex_baseline::parse_options(argc, argv));
  } catch (const std::exception &error) {
    std::cerr << "error: " << error.what() << "\n";
    return 1;
  }
}
