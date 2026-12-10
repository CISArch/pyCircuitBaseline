#include <cstdint>

#include <cpp/pyc_bits.hpp>

#include "ibex_harness.hpp"
#include "tick_compat.hpp"
#include "ibex_maxperf.hpp"

namespace {

using pyc::cpp::Wire;

class CppAdapter {
public:
  void drive(const ibex_baseline::Inputs &in) {
    dut.boot_addr_i = Wire<32>(in.boot_addr);
    dut.fetch_enable_i = Wire<1>(in.fetch_enable);
    dut.instr_gnt_i = Wire<1>(in.instr_gnt);
    dut.instr_rvalid_i = Wire<1>(in.instr_rvalid);
    dut.instr_rdata_i = Wire<32>(in.instr_rdata);
    dut.instr_err_i = Wire<1>(in.instr_err);
    dut.data_gnt_i = Wire<1>(in.data_gnt);
    dut.data_rvalid_i = Wire<1>(in.data_rvalid);
    dut.data_rdata_i = Wire<32>(in.data_rdata);
    dut.data_err_i = Wire<1>(in.data_err);
    dut.irq_software_i = Wire<1>(0);
    dut.irq_timer_i = Wire<1>(0);
    dut.irq_external_i = Wire<1>(0);
    dut.rst = Wire<1>(in.rst);
  }

  void settle() { dut.eval(); }
  void posedge() {
    dut.clk = Wire<1>(1);
    dut.tick_sample();
    dut.tick_commit();
    dut.eval();
  }
  void negedge() {
    dut.clk = Wire<1>(0);
    dut.tick_sample();
    dut.tick_commit();
  }

  ibex_baseline::Outputs sample() const {
    ibex_baseline::Outputs out;
    out.instr_req = dut.instr_req_o.toBool();
    out.instr_addr = static_cast<std::uint32_t>(dut.instr_addr_o.value());
    out.data_req = dut.data_req_o.toBool();
    out.data_we = dut.data_we_o.toBool();
    out.data_be = static_cast<std::uint8_t>(dut.data_be_o.value());
    out.data_addr = static_cast<std::uint32_t>(dut.data_addr_o.value());
    out.data_wdata = static_cast<std::uint32_t>(dut.data_wdata_o.value());
    out.commit_valid = dut.commit_valid.toBool();
    out.commit_order = dut.commit_order.value();
    out.commit_pc = static_cast<std::uint32_t>(dut.commit_pc.value());
    out.commit_insn = static_cast<std::uint32_t>(dut.commit_insn.value());
    out.commit_len = static_cast<std::uint8_t>(dut.commit_len.value());
    out.commit_next_pc = static_cast<std::uint32_t>(dut.commit_next_pc.value());
    out.wb_valid = dut.wb_valid.toBool();
    out.wb_rd = static_cast<std::uint8_t>(dut.wb_rd.value());
    out.wb_data = static_cast<std::uint32_t>(dut.wb_data.value());
    out.mem_valid = dut.mem_valid.toBool();
    out.mem_is_store = dut.mem_is_store.toBool();
    out.mem_addr = static_cast<std::uint32_t>(dut.mem_addr.value());
    out.mem_wdata = static_cast<std::uint32_t>(dut.mem_wdata.value());
    out.mem_rdata = static_cast<std::uint32_t>(dut.mem_rdata.value());
    out.mem_size = static_cast<std::uint8_t>(dut.mem_size.value());
    out.mem_rmask = static_cast<std::uint8_t>(dut.mem_rmask.value());
    out.mem_wmask = static_cast<std::uint8_t>(dut.mem_wmask.value());
    out.trap_valid = dut.trap_valid.toBool();
    out.trap_cause = static_cast<std::uint32_t>(dut.trap_cause.value());
    out.cycle_count = dut.cycle_count.value();
    return out;
  }

private:
  pyc::gen::ibex_maxperf dut{};
};

} // namespace

int main(int argc, char **argv) {
  try {
    CppAdapter adapter;
    return ibex_baseline::run(adapter, "cpp",
                              ibex_baseline::parse_options(argc, argv));
  } catch (const std::exception &error) {
    std::cerr << "error: " << error.what() << "\n";
    return 1;
  }
}
