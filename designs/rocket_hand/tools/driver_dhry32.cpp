// Dhrystone driver shared by the RV32 baselines (ibex_small / ibex_maxperf /
// cv32e40p).  The image carries its own result block at 0x408; the verdict is
// made by checking that block after the architectural trap.
//
// Build: -DMODEL_HPP_DEF='"<model>.hpp"' -DMODEL_CLASS=<class>
#include <cstdint>
#include <cstdio>
#include <chrono>
#include <string>

#include <cpp/pyc_bits.hpp>

using pyc::cpp::Wire;

#include "tick_compat.hpp"
#include "ibex_harness.hpp"

#ifndef MODEL_CLASS
#error "define MODEL_CLASS"
#endif
#define STR_INNER(x) #x
#define STR(x) STR_INNER(x)
#define MODEL_NAME STR(MODEL_CLASS)

namespace {

const std::uint32_t kResultBase = 0x408u;
const std::uint32_t kMagic = 0xD09E2011u;
const std::uint32_t kTail = 0xDEADu;

template <typename Dut>
struct Adapter {
  void drive(const ibex_baseline::Inputs &in) {
    Dut &dut = dut_;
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

  void settle() { dut_.eval(); }

  void posedge() {
    dut_.clk = Wire<1>(1);
    dut_.tick_sample();
    dut_.tick_commit();
    dut_.eval();
  }

  void negedge() {
    dut_.clk = Wire<1>(0);
    dut_.tick_sample();
    dut_.tick_commit();
    dut_.eval();
  }

  ibex_baseline::Outputs sample() const {
    MODEL_CLASS &dut = const_cast<MODEL_CLASS &>(dut_);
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
    out.mem_valid = dut.mem_valid.toBool();
    out.mem_is_store = dut.mem_is_store.toBool();
    out.mem_addr = static_cast<std::uint32_t>(dut.mem_addr.value());
    out.mem_wdata = static_cast<std::uint32_t>(dut.mem_wdata.value());
    out.mem_size = static_cast<std::uint8_t>(dut.mem_size.value());
    out.mem_rmask = static_cast<std::uint8_t>(dut.mem_rmask.value());
    out.mem_wmask = static_cast<std::uint8_t>(dut.mem_wmask.value());
    out.trap_valid = dut.trap_valid.toBool();
    out.trap_cause = static_cast<std::uint32_t>(dut.trap_cause.value());
    out.cycle_count = dut.cycle_count.value();
    return out;
  }

  MODEL_CLASS dut_{};
};

} // namespace

int main(int argc, char **argv) {
  ibex_baseline::Options options;
  std::uint32_t runs = 0;
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    auto value = [&](const char *name) -> std::string {
      if (++i >= argc)
        throw std::runtime_error(std::string("missing value for ") + name);
      return argv[i];
    };
    if (arg == "--image")
      options.image = value("--image");
    else if (arg == "--max-cycles")
      options.max_cycles = static_cast<std::uint64_t>(ibex_baseline::parse_integer(value("--max-cycles")));
    else if (arg == "--runs")
      runs = static_cast<std::uint32_t>(ibex_baseline::parse_integer(value("--runs")));
    else
      throw std::runtime_error("unknown argument: " + arg);
  }
  if (options.image.empty())
    throw std::runtime_error("usage: --image program.memh [--max-cycles N] [--runs N]");
  if (runs == 0)
    runs = 1000;

  try {
    Adapter<MODEL_CLASS> adapter;
    ibex_baseline::Memory memory(1u << 21);
    memory.load_memh(options.image);

    ibex_baseline::Inputs inputs;
    inputs.rst = true;
    inputs.boot_addr = 0;
    adapter.drive(inputs);
    adapter.settle();
    adapter.posedge();
    adapter.negedge();
    adapter.settle();
    inputs.rst = false;
    inputs.fetch_enable = true;

    std::uint64_t commits = 0;
    std::uint64_t cycle = 0;
    bool trapped = false;
    std::uint32_t trap_cause = 0;
    const auto begin = std::chrono::steady_clock::now();

    for (cycle = 0; cycle < options.max_cycles; ++cycle) {
      adapter.drive(inputs);
      adapter.settle();
      const auto pre = adapter.sample();
      const bool instr_accept = pre.instr_req && inputs.instr_gnt;
      const bool data_accept = pre.data_req && inputs.data_gnt;
      const std::uint32_t instr_addr = pre.instr_addr;
      const std::uint32_t data_addr = pre.data_addr;
      const std::uint32_t data_before_write = memory.read32(data_addr);
      if (data_accept && pre.data_we)
        memory.write32(data_addr, pre.data_wdata, pre.data_be);

      adapter.posedge();
      const auto post = adapter.sample();
      if (post.commit_valid)
        ++commits;
      if (post.trap_valid) {
        trapped = true;
        trap_cause = post.trap_cause;
        adapter.negedge();
        break;
      }
      adapter.negedge();

      inputs.instr_rvalid = instr_accept;
      inputs.instr_rdata = memory.read32(instr_addr);
      inputs.instr_err = instr_accept && !memory.valid_word(instr_addr);
      inputs.data_rvalid = data_accept;
      inputs.data_rdata = data_before_write;
      inputs.data_err = data_accept && !memory.valid_word(data_addr);
    }

    const auto end = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(end - begin).count();

    if (!trapped) {
      std::fprintf(stderr, "error: timeout without architectural trap\n");
      return 2;
    }
    if (trap_cause != 3) {
      std::fprintf(stderr, "error: expected trap cause 3 (ebreak), got %u\n", trap_cause);
      return 4;
    }

    std::uint32_t results[8];
    for (unsigned w = 0; w < 8; ++w)
      results[w] = memory.read32(kResultBase + w * 4u);

    const bool magic_ok = results[0] == kMagic;
    const bool tail_ok = results[7] == kTail;
    const bool runs_ok = results[1] == runs;
    const bool int_glob_ok = results[2] == 5u;
    const bool bool_glob_ok = results[3] == 1u;
    const bool ch1_ok = results[4] == 65u;
    const bool ch2_ok = results[5] == 66u;
    const bool all_ok = magic_ok && tail_ok && runs_ok && int_glob_ok &&
                        bool_glob_ok && ch1_ok && ch2_ok;

    std::printf("DHRYSTONE backend=%s runs=%u magic=%s tail=%s runs_field=%s ",
                MODEL_NAME, runs, magic_ok ? "ok" : "BAD", tail_ok ? "ok" : "BAD",
                runs_ok ? "ok" : "BAD");
    std::printf("Int_Glob=%u Bool_Glob=%u Ch_1=%u Ch_2=%u verdict=%s\n",
                results[2], results[3], results[4], results[5],
                all_ok ? "PASS" : "FAIL");
    std::printf("RESULT backend=%s cycles=%llu commits=%llu seconds=%.3f "
                "cycles_per_second=%.1f\n",
                MODEL_NAME, static_cast<unsigned long long>(cycle + 1),
                static_cast<unsigned long long>(commits), seconds,
                (cycle + 1) / (seconds > 0 ? seconds : 1e-9));
    return all_ok ? 0 : 1;
  } catch (const std::exception &error) {
    std::fprintf(stderr, "error: %s\n", error.what());
    return 1;
  }
}
