#define PYC_IBEX_OFFICIAL_MAXPERF 1
// Copyright 2026 pyCircuit contributors.
// SPDX-License-Identifier: Apache-2.0

#include <chrono>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include <verilated.h>

#ifdef PYC_IBEX_OFFICIAL_MAXPERF
#include "Vibex_official_maxperf_top.h"
using OfficialIbexDut = Vibex_official_maxperf_top;
constexpr const char *kOfficialConfig = "maxperf";
constexpr const char *kOfficialBackend = "official-ibex-maxperf-verilator";
#else
#include "Vibex_official_perf_top.h"
using OfficialIbexDut = Vibex_official_perf_top;
constexpr const char *kOfficialConfig = "small";
constexpr const char *kOfficialBackend = "official-ibex-verilator";
#endif

namespace {

constexpr std::uint32_t kSignatureAddress = 0x404;
constexpr std::uint32_t kSignatureValue = 42;
constexpr std::uint32_t kIterationsAddress = 0x408;

struct Options {
  std::string image;
  std::string trace;
  std::uint64_t max_cycles = 100000000;
  std::uint32_t iterations = 64;
  std::uint32_t debug_cycles = 0;
  bool trace_enabled = true;
};

std::uint64_t parse_integer(const std::string &text) {
  std::size_t used = 0;
  const std::uint64_t value = std::stoull(text, &used, 0);
  if (used != text.size())
    throw std::runtime_error("invalid integer: " + text);
  return value;
}

Options parse_options(int argc, char **argv) {
  Options options;
  for (int index = 1; index < argc; ++index) {
    const std::string argument = argv[index];
    auto value = [&](const char *name) -> std::string {
      if (++index >= argc)
        throw std::runtime_error(std::string("missing value for ") + name);
      return argv[index];
    };
    if (argument == "--image")
      options.image = value("--image");
    else if (argument == "--trace")
      options.trace = value("--trace");
    else if (argument == "--max-cycles")
      options.max_cycles = parse_integer(value("--max-cycles"));
    else if (argument == "--iterations")
      options.iterations =
          static_cast<std::uint32_t>(parse_integer(value("--iterations")));
    else if (argument == "--debug-cycles")
      options.debug_cycles =
          static_cast<std::uint32_t>(parse_integer(value("--debug-cycles")));
    else if (argument == "--no-trace")
      options.trace_enabled = false;
    else
      throw std::runtime_error("unknown argument: " + argument);
  }
  if (options.image.empty() || options.iterations == 0 ||
      (options.trace_enabled && options.trace.empty())) {
    throw std::runtime_error(
        "usage: --image perf_mix.memh --iterations N "
        "(--trace commits.jsonl | --no-trace) [--max-cycles N]");
  }
  return options;
}

class Memory {
 public:
  explicit Memory(std::size_t size = 1u << 20) : bytes_(size, 0) {}

  void load_memh(const std::string &path) {
    std::ifstream stream(path);
    if (!stream)
      throw std::runtime_error("cannot open image: " + path);
    std::string line;
    std::size_t address = 0;
    while (std::getline(stream, line)) {
      const auto comment = line.find_first_of("#;");
      if (comment != std::string::npos)
        line.resize(comment);
      std::istringstream tokens(line);
      std::string token;
      while (tokens >> token) {
        if (token.rfind("//", 0) == 0)
          break;
        if (token.front() == '@') {
          address = static_cast<std::size_t>(
              std::stoull(token.substr(1), nullptr, 16));
          continue;
        }
        if (address >= bytes_.size())
          throw std::runtime_error("image exceeds modeled memory");
        bytes_[address++] =
            static_cast<std::uint8_t>(std::stoul(token, nullptr, 16));
      }
    }
  }

  bool valid_word(std::uint32_t address) const {
    const std::size_t base = address & ~std::uint32_t{3};
    return base + 3 < bytes_.size();
  }

  std::uint32_t read32(std::uint32_t address) const {
    const std::size_t base = address & ~std::uint32_t{3};
    if (base + 3 >= bytes_.size())
      return 0;
    return static_cast<std::uint32_t>(bytes_[base]) |
           (static_cast<std::uint32_t>(bytes_[base + 1]) << 8) |
           (static_cast<std::uint32_t>(bytes_[base + 2]) << 16) |
           (static_cast<std::uint32_t>(bytes_[base + 3]) << 24);
  }

  void write32(std::uint32_t address, std::uint32_t value,
               std::uint8_t mask) {
    const std::size_t base = address & ~std::uint32_t{3};
    if (base + 3 >= bytes_.size())
      return;
    for (unsigned lane = 0; lane < 4; ++lane) {
      if ((mask >> lane) & 1u)
        bytes_[base + lane] =
            static_cast<std::uint8_t>(value >> (8 * lane));
    }
  }

 private:
  std::vector<std::uint8_t> bytes_;
};

bool is_ebreak(std::uint32_t instruction) {
  return instruction == 0x00100073u || (instruction & 0xffffu) == 0x9002u;
}

unsigned instruction_length(std::uint32_t instruction) {
  return (instruction & 3u) == 3u ? 4u : 2u;
}

bool is_memory_instruction(std::uint32_t instruction) {
  if (instruction_length(instruction) == 4) {
    const std::uint32_t opcode = instruction & 0x7fu;
    return opcode == 0x03u || opcode == 0x23u;
  }
  const std::uint32_t quadrant = instruction & 3u;
  const std::uint32_t funct3 = (instruction >> 13) & 7u;
  return (quadrant == 0u || quadrant == 2u) &&
         (funct3 == 2u || funct3 == 6u);
}

bool is_store_instruction(std::uint32_t instruction) {
  if (instruction_length(instruction) == 4)
    return (instruction & 0x7fu) == 0x23u;
  const std::uint32_t quadrant = instruction & 3u;
  const std::uint32_t funct3 = (instruction >> 13) & 7u;
  return (quadrant == 0u || quadrant == 2u) && funct3 == 6u;
}

void write_trace_header(std::ostream &stream, const Options &options) {
  stream << "{\"type\":\"start\","
         << "\"commit_schema_id\":\"RISCV-FORMAL-RVFI-IBEX-V1\","
         << "\"backend\":\"" << kOfficialBackend << "\","
         << "\"upstream_commit\":"
            "\"7b5df75a041affe56e8c235260f98a09b3319008\","
         << "\"config\":\"" << kOfficialConfig << "\","
         << "\"iterations\":" << options.iterations << "}\n";
}

void write_commit(std::ostream &stream, const OfficialIbexDut &dut,
                  std::uint64_t cycle, std::uint64_t normalized_order) {
  const bool wb_valid = dut.rvfi_rd_addr_o != 0;
  // At this upstream commit rvfi_mem_{r,w}mask are derived from the LSU data
  // type without an explicit instruction-valid gate.  Classify the raw RVFI
  // instruction so validity is not inferred from stale don't-care mask bits.
  const bool mem_valid = is_memory_instruction(dut.rvfi_insn_o);
  const bool is_store = is_store_instruction(dut.rvfi_insn_o);
  const unsigned mem_rmask = mem_valid && !is_store ? dut.rvfi_mem_rmask_o : 0;
  const unsigned mem_wmask = mem_valid && is_store ? dut.rvfi_mem_wmask_o : 0;
  const std::uint32_t trap_cause =
      dut.rvfi_trap_o && is_ebreak(dut.rvfi_insn_o) ? 3u : 0u;
  stream << "{\"cycle\":" << cycle
         << ",\"order\":" << normalized_order
         << ",\"rvfi_order_raw\":" << dut.rvfi_order_o
         << ",\"pc\":" << dut.rvfi_pc_rdata_o
         << ",\"insn\":" << dut.rvfi_insn_o
         << ",\"len\":" << instruction_length(dut.rvfi_insn_o)
         << ",\"next_pc\":" << dut.rvfi_pc_wdata_o
         << ",\"wb_valid\":" << wb_valid
         << ",\"wb_rd\":" << unsigned(dut.rvfi_rd_addr_o)
         << ",\"wb_data\":" << dut.rvfi_rd_wdata_o
         << ",\"mem_valid\":" << mem_valid
         << ",\"mem_is_store\":" << is_store
         << ",\"mem_addr\":" << dut.rvfi_mem_addr_o
         << ",\"mem_wdata\":" << dut.rvfi_mem_wdata_o
         << ",\"mem_rdata\":" << dut.rvfi_mem_rdata_o
         << ",\"mem_rmask\":" << mem_rmask
         << ",\"mem_wmask\":" << mem_wmask
         << ",\"trap_valid\":" << unsigned(dut.rvfi_trap_o)
         << ",\"trap_cause\":" << trap_cause << "}\n";
}

int run(const Options &options) {
  Memory memory;
  memory.load_memh(options.image);
  memory.write32(kIterationsAddress, options.iterations, 0xf);

  std::ofstream trace;
  if (options.trace_enabled) {
    trace.open(options.trace, std::ios::out | std::ios::trunc);
    if (!trace)
      throw std::runtime_error("cannot open trace: " + options.trace);
    write_trace_header(trace, options);
  }

  OfficialIbexDut dut;
  dut.clk_i = 0;
  dut.rst_ni = 0;
  dut.instr_gnt_i = 1;
  dut.instr_rvalid_i = 0;
  dut.instr_rdata_i = 0;
  dut.instr_err_i = 0;
  dut.data_gnt_i = 1;
  dut.data_rvalid_i = 0;
  dut.data_rdata_i = 0;
  dut.data_err_i = 0;
  dut.eval();

  for (unsigned cycle = 0; cycle < 3; ++cycle) {
    dut.clk_i = 1;
    dut.eval();
    dut.clk_i = 0;
    dut.eval();
  }
  dut.rst_ni = 1;

  bool instr_pending = false;
  std::uint32_t instr_pending_address = 0;
  bool data_pending = false;
  std::uint32_t data_pending_address = 0;
  std::uint32_t data_pending_read = 0;
  std::uint64_t records = 0;
  std::uint64_t final_cycle = 0;
  bool trapped = false;

  const auto begin = std::chrono::steady_clock::now();
  for (std::uint64_t model_cycle = 1; model_cycle <= options.max_cycles;
       ++model_cycle) {
    dut.instr_rvalid_i = instr_pending;
    dut.instr_rdata_i = memory.read32(instr_pending_address);
    dut.instr_err_i = instr_pending && !memory.valid_word(instr_pending_address);
    dut.data_rvalid_i = data_pending;
    dut.data_rdata_i = data_pending_read;
    dut.data_err_i = data_pending && !memory.valid_word(data_pending_address);

    dut.clk_i = 0;
    dut.eval();

    const bool instr_accept = dut.instr_req_o && dut.instr_gnt_i;
    const std::uint32_t instr_address = dut.instr_addr_o;
    const bool data_accept = dut.data_req_o && dut.data_gnt_i;
    const std::uint32_t data_address = dut.data_addr_o;
    const std::uint32_t data_before_write = memory.read32(data_address);
    if (data_accept && dut.data_we_o)
      memory.write32(data_address, dut.data_wdata_o, dut.data_be_o);

    if (model_cycle <= options.debug_cycles) {
      std::cerr << "DEBUG pre cycle=" << model_cycle
                << " i_req=" << unsigned(dut.instr_req_o)
                << " i_gnt=" << unsigned(dut.instr_gnt_i)
                << " i_rvalid=" << unsigned(dut.instr_rvalid_i)
                << " i_addr=0x" << std::hex << dut.instr_addr_o
                << " d_req=" << unsigned(dut.data_req_o)
                << " d_gnt=" << unsigned(dut.data_gnt_i)
                << " d_rvalid=" << unsigned(dut.data_rvalid_i)
                << " d_we=" << unsigned(dut.data_we_o)
                << " d_addr=0x" << dut.data_addr_o << std::dec << "\n";
    }

    dut.clk_i = 1;
    dut.eval();
    if (dut.rvfi_valid_o) {
      if (options.trace_enabled)
        write_commit(trace, dut, model_cycle, records);
      ++records;
      if (dut.rvfi_trap_o) {
        trapped = true;
        final_cycle = model_cycle;
      }
    }
    if (model_cycle <= options.debug_cycles) {
      std::cerr << "DEBUG post cycle=" << model_cycle
                << " rvfi_valid=" << unsigned(dut.rvfi_valid_o)
                << " rvfi_order=" << dut.rvfi_order_o
                << " rvfi_pc=0x" << std::hex << dut.rvfi_pc_rdata_o
                << " rvfi_rmask=0x" << unsigned(dut.rvfi_mem_rmask_o)
                << " rvfi_wmask=0x" << unsigned(dut.rvfi_mem_wmask_o)
                << std::dec << "\n";
    }

    dut.clk_i = 0;
    dut.eval();

    instr_pending = instr_accept;
    instr_pending_address = instr_address;
    data_pending = data_accept;
    data_pending_address = data_address;
    data_pending_read = data_before_write;

    if (trapped)
      break;
  }
  const auto end = std::chrono::steady_clock::now();
  const double seconds = std::chrono::duration<double>(end - begin).count();

  if (options.trace_enabled)
    trace.flush();
  const std::uint32_t signature = memory.read32(kSignatureAddress);
  const std::uint64_t expected_records = 9ull * options.iterations + 12ull;
  if (!trapped) {
    std::cerr << "error: timeout without RVFI trap\n";
    return 2;
  }
  if (!is_ebreak(dut.rvfi_insn_o)) {
    std::cerr << "error: terminal trap is not EBREAK, insn=0x" << std::hex
              << dut.rvfi_insn_o << std::dec << "\n";
    return 3;
  }
  if (signature != kSignatureValue) {
    std::cerr << "error: signature mismatch: got=0x" << std::hex << signature
              << " expected=0x" << kSignatureValue << std::dec << "\n";
    return 4;
  }
  if (records != expected_records) {
    std::cerr << "error: RVFI record mismatch: got=" << records
              << " expected=" << expected_records << "\n";
    return 5;
  }

  const double cycles_per_second =
      seconds > 0.0 ? static_cast<double>(final_cycle) / seconds : 0.0;
  const double instructions_per_second =
      seconds > 0.0 ? static_cast<double>(records) / seconds : 0.0;
  std::cout << std::fixed << std::setprecision(3)
            << "RESULT backend=" << kOfficialBackend
            << " cycles=" << final_cycle << " commits=" << records
            << " seconds=" << seconds
            << " cycles_per_second=" << cycles_per_second
            << " instructions_per_second=" << instructions_per_second
            << " signature=" << signature
            << " mcycle=" << dut.rvfi_mcycle_o << "\n";
  return 0;
}

}  // namespace

int main(int argc, char **argv) {
  try {
    Verilated::commandArgs(argc, argv);
    return run(parse_options(argc, argv));
  } catch (const std::exception &error) {
    std::cerr << "error: " << error.what() << "\n";
    return 1;
  }
}
