#pragma once

#include <chrono>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace ibex_baseline {

struct Inputs {
  bool rst = false;
  std::uint32_t boot_addr = 0;
  bool fetch_enable = false;
  bool instr_gnt = true;
  bool instr_rvalid = false;
  std::uint32_t instr_rdata = 0;
  bool instr_err = false;
  bool data_gnt = true;
  bool data_rvalid = false;
  std::uint32_t data_rdata = 0;
  bool data_err = false;
};

struct Outputs {
  bool instr_req = false;
  std::uint32_t instr_addr = 0;
  bool data_req = false;
  bool data_we = false;
  std::uint8_t data_be = 0;
  std::uint32_t data_addr = 0;
  std::uint32_t data_wdata = 0;
  bool commit_valid = false;
  std::uint64_t commit_order = 0;
  std::uint32_t commit_pc = 0;
  std::uint32_t commit_insn = 0;
  std::uint8_t commit_len = 0;
  std::uint32_t commit_next_pc = 0;
  bool wb_valid = false;
  std::uint8_t wb_rd = 0;
  std::uint32_t wb_data = 0;
  bool mem_valid = false;
  bool mem_is_store = false;
  std::uint32_t mem_addr = 0;
  std::uint32_t mem_wdata = 0;
  std::uint32_t mem_rdata = 0;
  std::uint8_t mem_size = 0;
  std::uint8_t mem_rmask = 0;
  std::uint8_t mem_wmask = 0;
  bool trap_valid = false;
  std::uint32_t trap_cause = 0;
  std::uint64_t cycle_count = 0;
};

struct Options {
  std::string image;
  std::string trace;
  std::uint64_t max_cycles = 10000;
  std::uint32_t signature_addr = 0x404;
  std::uint32_t signature_value = 42;
  std::uint32_t expected_trap_cause = 3;
  std::uint32_t iterations = 0;
  std::uint32_t iterations_addr = 0x408;
  bool trace_enabled = true;
};

inline std::uint64_t parse_integer(const std::string &text) {
  std::size_t used = 0;
  std::uint64_t value = std::stoull(text, &used, 0);
  if (used != text.size())
    throw std::runtime_error("invalid integer: " + text);
  return value;
}

inline Options parse_options(int argc, char **argv) {
  Options options;
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    auto value = [&](const char *name) -> std::string {
      if (++i >= argc)
        throw std::runtime_error(std::string("missing value for ") + name);
      return argv[i];
    };
    if (arg == "--image")
      options.image = value("--image");
    else if (arg == "--trace")
      options.trace = value("--trace");
    else if (arg == "--max-cycles")
      options.max_cycles = parse_integer(value("--max-cycles"));
    else if (arg == "--signature-address")
      options.signature_addr = static_cast<std::uint32_t>(parse_integer(value("--signature-address")));
    else if (arg == "--signature-value")
      options.signature_value = static_cast<std::uint32_t>(parse_integer(value("--signature-value")));
    else if (arg == "--expected-trap-cause")
      options.expected_trap_cause = static_cast<std::uint32_t>(parse_integer(value("--expected-trap-cause")));
    else if (arg == "--iterations")
      options.iterations = static_cast<std::uint32_t>(parse_integer(value("--iterations")));
    else if (arg == "--iterations-address")
      options.iterations_addr = static_cast<std::uint32_t>(parse_integer(value("--iterations-address")));
    else if (arg == "--no-trace")
      options.trace_enabled = false;
    else
      throw std::runtime_error("unknown argument: " + arg);
  }
  if (options.image.empty() || (options.trace_enabled && options.trace.empty()))
    throw std::runtime_error(
        "usage: --image program.memh (--trace commits.jsonl | --no-trace) [--max-cycles N]");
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
          address = static_cast<std::size_t>(std::stoull(token.substr(1), nullptr, 16));
          continue;
        }
        if (address >= bytes_.size())
          throw std::runtime_error("image exceeds modeled memory");
        bytes_[address++] = static_cast<std::uint8_t>(std::stoul(token, nullptr, 16));
      }
    }
  }

  bool valid_word(std::uint32_t address) const {
    const std::size_t base = static_cast<std::size_t>(address & ~std::uint32_t{3});
    return base + 3 < bytes_.size();
  }

  std::uint32_t read32(std::uint32_t address) const {
    const std::size_t base = static_cast<std::size_t>(address & ~std::uint32_t{3});
    if (base + 3 >= bytes_.size())
      return 0;
    return static_cast<std::uint32_t>(bytes_[base]) |
           (static_cast<std::uint32_t>(bytes_[base + 1]) << 8) |
           (static_cast<std::uint32_t>(bytes_[base + 2]) << 16) |
           (static_cast<std::uint32_t>(bytes_[base + 3]) << 24);
  }

  void write32(std::uint32_t address, std::uint32_t value, std::uint8_t mask) {
    const std::size_t base = static_cast<std::size_t>(address & ~std::uint32_t{3});
    if (base + 3 >= bytes_.size())
      return;
    for (unsigned lane = 0; lane < 4; ++lane) {
      if ((mask >> lane) & 1u)
        bytes_[base + lane] = static_cast<std::uint8_t>(value >> (lane * 8));
    }
  }

private:
  std::vector<std::uint8_t> bytes_;
};

inline void write_trace_header(std::ostream &stream, const std::string &backend, const std::string &image) {
  stream << "{\"type\":\"start\",\"commit_schema_id\":\"LC-COMMIT-BUNDLE-V2\","
         << "\"backend\":\"" << backend << "\",\"image\":\"" << image << "\"}\n";
}

inline void write_commit(std::ostream &stream, const Outputs &out) {
  stream << "{\"cycle\":" << out.cycle_count
         << ",\"order\":" << out.commit_order
         << ",\"pc\":" << out.commit_pc
         << ",\"insn\":" << out.commit_insn
         << ",\"len\":" << unsigned(out.commit_len)
         << ",\"next_pc\":" << out.commit_next_pc
         << ",\"wb_valid\":" << unsigned(out.wb_valid)
         << ",\"wb_rd\":" << unsigned(out.wb_rd)
         << ",\"wb_data\":" << out.wb_data
         << ",\"mem_valid\":" << unsigned(out.mem_valid)
         << ",\"mem_is_store\":" << unsigned(out.mem_is_store)
         << ",\"mem_addr\":" << out.mem_addr
         << ",\"mem_wdata\":" << out.mem_wdata
         << ",\"mem_rdata\":" << out.mem_rdata
         << ",\"mem_size\":" << unsigned(out.mem_size)
         << ",\"mem_rmask\":" << unsigned(out.mem_rmask)
         << ",\"mem_wmask\":" << unsigned(out.mem_wmask)
         << ",\"trap_valid\":" << unsigned(out.trap_valid)
         << ",\"trap_cause\":" << out.trap_cause << "}\n";
}

template <typename Adapter>
int run(Adapter &dut, const std::string &backend, const Options &options) {
  Memory memory;
  memory.load_memh(options.image);
  if (options.iterations != 0)
    memory.write32(options.iterations_addr, options.iterations, 0xF);
  std::ofstream trace;
  if (options.trace_enabled) {
    trace.open(options.trace, std::ios::out | std::ios::trunc);
    if (!trace)
      throw std::runtime_error("cannot open trace: " + options.trace);
    write_trace_header(trace, backend, options.image);
  }

  Inputs inputs;
  inputs.rst = true;
  for (unsigned i = 0; i < 3; ++i) {
    dut.drive(inputs);
    dut.settle();
    dut.posedge();
    dut.negedge();
  }

  inputs.rst = false;
  inputs.fetch_enable = true;
  std::uint64_t commits = 0;
  bool trapped = false;
  auto begin = std::chrono::steady_clock::now();

  for (std::uint64_t model_cycle = 0; model_cycle < options.max_cycles; ++model_cycle) {
    dut.drive(inputs);
    dut.settle();
    const Outputs pre = dut.sample();
    const bool instr_accept = pre.instr_req && inputs.instr_gnt;
    const bool data_accept = pre.data_req && inputs.data_gnt;
    const std::uint32_t instr_addr = pre.instr_addr;
    const std::uint32_t data_addr = pre.data_addr;
    const std::uint32_t data_before_write = memory.read32(data_addr);
    if (data_accept && pre.data_we)
      memory.write32(data_addr, pre.data_wdata, pre.data_be);

    dut.posedge();
    const Outputs post = dut.sample();
    if (post.commit_valid) {
      if (options.trace_enabled)
        write_commit(trace, post);
      ++commits;
      if (post.trap_valid) {
        trapped = true;
        dut.negedge();
        break;
      }
    }
    dut.negedge();

    inputs.instr_rvalid = instr_accept;
    inputs.instr_rdata = memory.read32(instr_addr);
    inputs.instr_err = instr_accept && !memory.valid_word(instr_addr);
    inputs.data_rvalid = data_accept;
    inputs.data_rdata = data_before_write;
    inputs.data_err = data_accept && !memory.valid_word(data_addr);
  }

  const auto end = std::chrono::steady_clock::now();
  const double seconds = std::chrono::duration<double>(end - begin).count();
  const Outputs final = dut.sample();
  const std::uint32_t signature = memory.read32(options.signature_addr);
  if (options.trace_enabled)
    trace.flush();

  if (!trapped) {
    std::cerr << "error: timeout without architectural trap\n";
    return 2;
  }
  if (signature != options.signature_value) {
    std::cerr << "error: signature mismatch: got=0x" << std::hex << signature
              << " expected=0x" << options.signature_value << std::dec << "\n";
    return 3;
  }
  if (final.trap_cause != options.expected_trap_cause) {
    std::cerr << "error: expected trap cause " << options.expected_trap_cause
              << ", got " << final.trap_cause << "\n";
    return 4;
  }

  const double cps = seconds > 0.0 ? static_cast<double>(final.cycle_count) / seconds : 0.0;
  const double ips = seconds > 0.0 ? static_cast<double>(commits) / seconds : 0.0;
  std::cout << std::fixed << std::setprecision(3)
            << "RESULT backend=" << backend
            << " cycles=" << final.cycle_count
            << " commits=" << commits
            << " seconds=" << seconds
            << " cycles_per_second=" << cps
            << " instructions_per_second=" << ips << "\n";
  return 0;
}

} // namespace ibex_baseline
