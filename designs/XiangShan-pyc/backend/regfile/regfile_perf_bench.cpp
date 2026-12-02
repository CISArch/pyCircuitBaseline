// Differential and performance harness for the native XiangShan-pyc
// 224-entry, 14-read-port, 8-write-port physical register file.
//
// The generated model is provided by pycc as regfile.hpp.  The handwritten
// model below preserves the *currently lowered C++ behavior*: combinational
// reads observe current state, writes commit on the rising edge, register zero
// is hardwired to zero, and out-of-range reads return zero.  The native source
// assigns each state next-wire once per write port.  Current C++ scheduling
// therefore lets the final assignment replace every earlier assignment, so
// only write port 7 can update state.  This is intentionally reproduced here
// so the performance comparison remains behaviorally exact; it is separately
// reported as a semantic defect in the historical benchmark.

#include <array>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef PYC_RF_VERILATOR
#include "Vregfile.h"
#else
#include "regfile.hpp"
#include <cpp/pyc_bits.hpp>
#endif

namespace {

constexpr std::size_t kEntries = 224;
constexpr std::size_t kReadPorts = 14;
constexpr std::size_t kWritePorts = 8;
#ifdef PYC_RF_VERILATOR
constexpr const char *kGeneratedModelName = "verilator";
#else
using pyc::cpp::Wire;
constexpr const char *kGeneratedModelName = "generated";
#endif

struct Stimulus {
  std::array<std::uint8_t, kReadPorts> read_addr{};
  std::array<std::uint8_t, kWritePorts> write_enable{};
  std::array<std::uint8_t, kWritePorts> write_addr{};
  std::array<std::uint64_t, kWritePorts> write_data{};
};

using ReadData = std::array<std::uint64_t, kReadPorts>;

std::uint64_t splitmix64(std::uint64_t &state) {
  state += 0x9e3779b97f4a7c15ULL;
  std::uint64_t value = state;
  value = (value ^ (value >> 30)) * 0xbf58476d1ce4e5b9ULL;
  value = (value ^ (value >> 27)) * 0x94d049bb133111ebULL;
  return value ^ (value >> 31);
}

std::vector<Stimulus> make_stimuli(std::size_t period) {
  if (period == 0)
    throw std::invalid_argument("stimulus period must be positive");

  std::vector<Stimulus> result(period);
  std::uint64_t rng = 0x8d26f41d59c37ab1ULL;
  for (std::size_t cycle = 0; cycle < period; ++cycle) {
    Stimulus &stimulus = result[cycle];
    for (std::size_t lane = 0; lane < kReadPorts; ++lane)
      stimulus.read_addr[lane] = static_cast<std::uint8_t>(splitmix64(rng));

    for (std::size_t lane = 0; lane < kWritePorts; ++lane) {
      const std::uint64_t control = splitmix64(rng);
      stimulus.write_enable[lane] =
          static_cast<std::uint8_t>((control >> 8) & 1U);
      stimulus.write_addr[lane] = static_cast<std::uint8_t>(control);
      stimulus.write_data[lane] = splitmix64(rng);
    }

    // Directed coverage is mixed into the steady-state stream.  The first
    // 224 cycles touch every legal entry, including r0, while later periodic
    // collisions exercise the last-writer-wins contract.
    if (cycle < kEntries) {
      stimulus.read_addr[0] = static_cast<std::uint8_t>(cycle);
      stimulus.write_enable[0] = 1;
      stimulus.write_addr[0] =
          static_cast<std::uint8_t>((cycle + 1) % kEntries);
      stimulus.write_data[0] =
          0x1000000000000000ULL ^ static_cast<std::uint64_t>(cycle);
    }
    if ((cycle % 127) == 0) {
      const auto collision_addr =
          static_cast<std::uint8_t>(1 + ((cycle / 127) % (kEntries - 1)));
      for (std::size_t lane = 0; lane < kWritePorts; ++lane) {
        stimulus.write_enable[lane] = 1;
        stimulus.write_addr[lane] = collision_addr;
        stimulus.write_data[lane] = 0xc0111de000000000ULL |
                                    (static_cast<std::uint64_t>(cycle) << 8) |
                                    static_cast<std::uint64_t>(lane);
      }
      stimulus.read_addr[1] = collision_addr;
    }
  }
  return result;
}

#define PYC_RF_READ_PORTS(M)                                                   \
  M(0) M(1) M(2) M(3) M(4) M(5) M(6) M(7) M(8) M(9) M(10) M(11) M(12) M(13)

#define PYC_RF_WRITE_PORTS(M) M(0) M(1) M(2) M(3) M(4) M(5) M(6) M(7)

class GeneratedModel {
public:
#ifdef PYC_RF_VERILATOR
  void reset() {
    const Stimulus zero{};
    dut_.clk = 0;
    dut_.rst = 1;
    drive(zero);
    dut_.eval();
    for (unsigned cycle = 0; cycle < 2; ++cycle) {
      posedge();
      negedge();
    }
    dut_.rst = 0;
    dut_.eval();
  }

  void drive(const Stimulus &stimulus) {
#define PYC_RF_SET_READ(LANE) dut_.rf_rd_addr_##LANE = stimulus.read_addr[LANE];
    PYC_RF_READ_PORTS(PYC_RF_SET_READ)
#undef PYC_RF_SET_READ

#define PYC_RF_SET_WRITE(LANE)                                                 \
  dut_.rf_wr_en_##LANE = stimulus.write_enable[LANE];                          \
  dut_.rf_wr_addr_##LANE = stimulus.write_addr[LANE];                          \
  dut_.rf_wr_data_##LANE = stimulus.write_data[LANE];
    PYC_RF_WRITE_PORTS(PYC_RF_SET_WRITE)
#undef PYC_RF_SET_WRITE
  }

  void comb() { dut_.eval(); }

  void posedge() {
    dut_.clk = 1;
    dut_.eval();
  }

  void negedge() {
    dut_.clk = 0;
    dut_.eval();
  }

  ReadData sample() const {
    return {
#define PYC_RF_GET_READ(LANE)                                                  \
  static_cast<std::uint64_t>(dut_.rf_rd_data_##LANE),
        PYC_RF_READ_PORTS(PYC_RF_GET_READ)
#undef PYC_RF_GET_READ
    };
  }

private:
  Vregfile dut_{};
#else
  GeneratedModel() : dut_(std::make_unique<pyc::gen::regfile>()) {}

  void reset() {
    const Stimulus zero{};
    dut().clk = Wire<1>(0);
    dut().rst = Wire<1>(1);
    drive(zero);
    dut().comb();
    for (unsigned cycle = 0; cycle < 2; ++cycle) {
      posedge();
      dut().comb();
      negedge();
    }
    dut().rst = Wire<1>(0);
    dut().comb();
  }

  void drive(const Stimulus &stimulus) {
#define PYC_RF_SET_READ(LANE)                                                  \
  dut().rf_rd_addr_##LANE = Wire<8>(stimulus.read_addr[LANE]);
    PYC_RF_READ_PORTS(PYC_RF_SET_READ)
#undef PYC_RF_SET_READ

#define PYC_RF_SET_WRITE(LANE)                                                 \
  dut().rf_wr_en_##LANE = Wire<1>(stimulus.write_enable[LANE]);                \
  dut().rf_wr_addr_##LANE = Wire<8>(stimulus.write_addr[LANE]);                \
  dut().rf_wr_data_##LANE = Wire<64>(stimulus.write_data[LANE]);
    PYC_RF_WRITE_PORTS(PYC_RF_SET_WRITE)
#undef PYC_RF_SET_WRITE
  }

  void comb() { dut().comb(); }

  void posedge() {
    dut().clk = Wire<1>(1);
    dut().tick_sample();
    dut().tick_commit();
  }

  void negedge() {
    dut().clk = Wire<1>(0);
    dut().tick_sample();
    dut().tick_commit();
  }

  ReadData sample() const {
    return {
#define PYC_RF_GET_READ(LANE)                                                  \
  static_cast<std::uint64_t>(dut().rf_rd_data_##LANE.value()),
        PYC_RF_READ_PORTS(PYC_RF_GET_READ)
#undef PYC_RF_GET_READ
    };
  }

private:
  pyc::gen::regfile &dut() { return *dut_; }
  const pyc::gen::regfile &dut() const { return *dut_; }

  std::unique_ptr<pyc::gen::regfile> dut_;
#endif
};

class HandwrittenModel {
public:
  void reset() {
    state_.fill(0);
    input_ = Stimulus{};
    output_.fill(0);
  }

  void drive(const Stimulus &stimulus) { input_ = stimulus; }

  void comb() {
    for (std::size_t lane = 0; lane < kReadPorts; ++lane) {
      const std::size_t address = input_.read_addr[lane];
      output_[lane] =
          (address == 0 || address >= kEntries) ? 0 : state_[address];
    }
  }

  void posedge() {
    constexpr std::size_t lane = kWritePorts - 1;
    const std::size_t address = input_.write_addr[lane];
    if (input_.write_enable[lane] != 0 && address != 0 && address < kEntries)
      state_[address] = input_.write_data[lane];
  }

  void negedge() {}

  ReadData sample() const { return output_; }

private:
  std::array<std::uint64_t, kEntries> state_{};
  Stimulus input_{};
  ReadData output_{};
};

std::uint64_t rotate_left(std::uint64_t value, unsigned amount) {
  amount &= 63U;
  if (amount == 0)
    return value;
  return (value << amount) | (value >> (64U - amount));
}

std::uint64_t fold_outputs(std::uint64_t checksum, const ReadData &values) {
  for (std::size_t lane = 0; lane < values.size(); ++lane) {
    checksum ^= rotate_left(values[lane] + 0x9e3779b97f4a7c15ULL + lane,
                            static_cast<unsigned>((lane * 7 + 1) & 63));
    checksum *= 0x100000001b3ULL;
  }
  return checksum;
}

template <typename Model>
std::uint64_t run_cycle(Model &model, const Stimulus &stimulus,
                        std::uint64_t checksum) {
  model.drive(stimulus);
  model.comb();
  checksum = fold_outputs(checksum, model.sample());
  model.posedge();
  model.comb();
  checksum = fold_outputs(checksum, model.sample());
  model.negedge();
  return checksum;
}

void require_equal(const ReadData &generated, const ReadData &handwritten,
                   std::size_t cycle, const char *phase) {
  for (std::size_t lane = 0; lane < kReadPorts; ++lane) {
    if (generated[lane] == handwritten[lane])
      continue;
    std::cerr << "mismatch cycle=" << cycle << " phase=" << phase
              << " lane=" << lane << " generated=0x" << std::hex
              << generated[lane] << " handwritten=0x" << handwritten[lane]
              << std::dec << "\n";
    throw std::runtime_error("generated/handwritten register-file mismatch");
  }
}

std::uint64_t verify(const std::vector<Stimulus> &stimuli,
                     std::uint64_t cycles) {
  GeneratedModel generated;
  HandwrittenModel handwritten;
  generated.reset();
  handwritten.reset();

  std::uint64_t checksum = 0xcbf29ce484222325ULL;
  for (std::uint64_t cycle = 0; cycle < cycles; ++cycle) {
    const Stimulus &stimulus = stimuli[cycle % stimuli.size()];
    generated.drive(stimulus);
    handwritten.drive(stimulus);

    generated.comb();
    handwritten.comb();
    require_equal(generated.sample(), handwritten.sample(), cycle, "tick");
    checksum = fold_outputs(checksum, generated.sample());

    generated.posedge();
    handwritten.posedge();
    generated.comb();
    handwritten.comb();
    require_equal(generated.sample(), handwritten.sample(), cycle, "xfer");
    checksum = fold_outputs(checksum, generated.sample());

    generated.negedge();
    handwritten.negedge();
  }
  return checksum;
}

void audit_current_write_semantics() {
  GeneratedModel generated;
  generated.reset();

  constexpr std::uint64_t lane_data_base = 0xabc0000000000000ULL;
  for (std::size_t lane = 0; lane < kWritePorts; ++lane) {
    Stimulus write{};
    write.write_enable[lane] = 1;
    write.write_addr[lane] = static_cast<std::uint8_t>(lane + 1);
    write.write_data[lane] = lane_data_base | lane;
    run_cycle(generated, write, 0);
  }

  Stimulus probe{};
  for (std::size_t lane = 0; lane < kWritePorts; ++lane)
    probe.read_addr[lane] = static_cast<std::uint8_t>(lane + 1);
  generated.drive(probe);
  generated.comb();
  const ReadData lane_values = generated.sample();
  unsigned active_mask = 0;
  for (std::size_t lane = 0; lane < kWritePorts; ++lane) {
    if (lane_values[lane] == (lane_data_base | lane))
      active_mask |= 1U << lane;
  }

  constexpr std::uint8_t collision_address = 32;
  constexpr std::uint64_t collision_data_base = 0xc0111de000000000ULL;
  Stimulus collision{};
  collision.read_addr[0] = collision_address;
  for (std::size_t lane = 0; lane < kWritePorts; ++lane) {
    collision.write_enable[lane] = 1;
    collision.write_addr[lane] = collision_address;
    collision.write_data[lane] = collision_data_base | lane;
  }
  run_cycle(generated, collision, 0);

  Stimulus collision_probe{};
  collision_probe.read_addr[0] = collision_address;
  generated.drive(collision_probe);
  generated.comb();
  const std::uint64_t collision_value = generated.sample()[0];
  const int collision_winner =
      (collision_value & ~std::uint64_t{7}) == collision_data_base
          ? static_cast<int>(collision_value & 7)
          : -1;
  constexpr unsigned intended_mask = (1U << kWritePorts) - 1U;
  const bool intended = active_mask == intended_mask &&
                        collision_winner == static_cast<int>(kWritePorts - 1);

  std::cout << "SEMANTIC_AUDIT status="
            << (intended ? "pass" : "defect-confirmed")
            << " backend=" << kGeneratedModelName << " active_write_mask=0x"
            << std::hex << active_mask << std::dec
            << " collision_winner=" << collision_winner
            << " intended_write_mask=0x" << std::hex << intended_mask
            << std::dec << " intended_collision_winner=" << (kWritePorts - 1)
            << " cause=repeated-next-wire-assignment\n";
}

struct Measurement {
  double seconds = 0.0;
  double cycles_per_second = 0.0;
  std::uint64_t checksum = 0;
};

template <typename Model>
Measurement benchmark(const std::vector<Stimulus> &stimuli,
                      std::uint64_t cycles, std::uint64_t warmup_cycles) {
  Model model;
  model.reset();
  std::uint64_t warmup_checksum = 0xcbf29ce484222325ULL;
  for (std::uint64_t cycle = 0; cycle < warmup_cycles; ++cycle)
    warmup_checksum =
        run_cycle(model, stimuli[cycle % stimuli.size()], warmup_checksum);

  model.reset();
  std::uint64_t checksum = 0xcbf29ce484222325ULL ^ warmup_checksum;
  const auto begin = std::chrono::steady_clock::now();
  for (std::uint64_t cycle = 0; cycle < cycles; ++cycle)
    checksum = run_cycle(model, stimuli[cycle % stimuli.size()], checksum);
  const auto end = std::chrono::steady_clock::now();

  const double seconds = std::chrono::duration<double>(end - begin).count();
  return Measurement{
      seconds, seconds > 0.0 ? static_cast<double>(cycles) / seconds : 0.0,
      checksum};
}

struct Options {
  std::string model = "verify";
  std::uint64_t cycles = 100000;
  std::uint64_t warmup_cycles = 512;
  std::uint64_t verify_cycles = 8192;
  std::size_t stimulus_period = 4096;
};

std::uint64_t parse_u64(const std::string &text, const char *option) {
  std::size_t consumed = 0;
  const std::uint64_t value = std::stoull(text, &consumed, 0);
  if (consumed != text.size())
    throw std::invalid_argument(std::string("invalid value for ") + option +
                                ": " + text);
  return value;
}

Options parse_options(int argc, char **argv) {
  Options options;
  for (int index = 1; index < argc; ++index) {
    const std::string argument = argv[index];
    auto next = [&](const char *name) -> std::string {
      if (index + 1 >= argc)
        throw std::invalid_argument(std::string("missing value for ") + name);
      return argv[++index];
    };
    if (argument == "--model")
      options.model = next("--model");
    else if (argument == "--cycles")
      options.cycles = parse_u64(next("--cycles"), "--cycles");
    else if (argument == "--warmup-cycles")
      options.warmup_cycles =
          parse_u64(next("--warmup-cycles"), "--warmup-cycles");
    else if (argument == "--verify-cycles")
      options.verify_cycles =
          parse_u64(next("--verify-cycles"), "--verify-cycles");
    else if (argument == "--stimulus-period")
      options.stimulus_period = static_cast<std::size_t>(
          parse_u64(next("--stimulus-period"), "--stimulus-period"));
    else if (argument == "--help") {
      std::cout << "usage: regfile_perf_bench --model "
                   "verify|audit|generated|verilator|handwritten "
                   "[--cycles N] [--warmup-cycles N] [--verify-cycles N] "
                   "[--stimulus-period N]\n";
      std::exit(0);
    } else {
      throw std::invalid_argument("unknown option: " + argument);
    }
  }
  if (options.cycles == 0 || options.verify_cycles == 0 ||
      options.stimulus_period == 0)
    throw std::invalid_argument(
        "cycles, verify-cycles and stimulus-period must be positive");
  return options;
}

void print_measurement(const char *model, const Options &options,
                       const Measurement &measurement) {
  std::cout << std::fixed << std::setprecision(9) << "RESULT model=" << model
            << " cycles=" << options.cycles
            << " seconds=" << measurement.seconds
            << " cycles_per_second=" << measurement.cycles_per_second
            << " checksum=0x" << std::hex << measurement.checksum << std::dec
            << "\n";
}

} // namespace

int main(int argc, char **argv) {
  try {
    const Options options = parse_options(argc, argv);
    const auto stimuli = make_stimuli(options.stimulus_period);
    if (options.model == "verify") {
      const std::uint64_t checksum = verify(stimuli, options.verify_cycles);
      std::cout << "VERIFY status=pass cycles=" << options.verify_cycles
                << " observations=" << (options.verify_cycles * 2 * kReadPorts)
                << " checksum=0x" << std::hex << checksum << std::dec << "\n";
      return 0;
    }
    if (options.model == "audit") {
      audit_current_write_semantics();
      return 0;
    }
    if (options.model == kGeneratedModelName) {
      print_measurement(kGeneratedModelName, options,
                        benchmark<GeneratedModel>(stimuli, options.cycles,
                                                  options.warmup_cycles));
      return 0;
    }
    if (options.model == "handwritten") {
      print_measurement("handwritten", options,
                        benchmark<HandwrittenModel>(stimuli, options.cycles,
                                                    options.warmup_cycles));
      return 0;
    }
    throw std::invalid_argument("unsupported model: " + options.model);
  } catch (const std::exception &error) {
    std::cerr << "error: " << error.what() << "\n";
    return 1;
  }
}
