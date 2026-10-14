#include <exception>
#include <iostream>

#include "ibex_harness.hpp"
#include "ibex_maxperf_handwritten.hpp"

namespace {

class HandwrittenAdapter {
public:
  void drive(const ibex_baseline::Inputs &inputs) { model_.drive(inputs); }
  void settle() { model_.settle(); }
  void posedge() { model_.posedge(); }
  void negedge() { model_.negedge(); }
  const ibex_baseline::Outputs &sample() const { return model_.sample(); }

private:
  ibex_baseline::HandwrittenIbexMaxperf model_{};
};

} // namespace

int main(int argc, char **argv) {
  try {
    HandwrittenAdapter adapter;
    return ibex_baseline::run(adapter, "handwritten-cpp",
                              ibex_baseline::parse_options(argc, argv));
  } catch (const std::exception &error) {
    std::cerr << "error: " << error.what() << "\n";
    return 1;
  }
}
