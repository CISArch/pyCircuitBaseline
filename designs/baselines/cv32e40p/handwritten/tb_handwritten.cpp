#include <exception>
#include <iostream>

#include "cv32e40p_handwritten.hpp"
#include "ibex_harness.hpp"

int main(int argc, char **argv) {
  try {
    cv32e40p_baseline::HandwrittenCV32E40P model;
    return ibex_baseline::run(model, "handwritten-cpp",
                              ibex_baseline::parse_options(argc, argv));
  } catch (const std::exception &error) {
    std::cerr << "error: " << error.what() << "\n";
    return 1;
  }
}
