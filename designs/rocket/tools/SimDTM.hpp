#pragma once
#include <cpp/pyc_bits.hpp>

// Hooks used while the HTIF loads the program image. A null read/write pair
// leaves the fesvr dtm_t path untouched, so the image is loaded with DMI
// abstract commands exactly like the rocket-chip Verilator testbench.
struct SimDTMPreload {
  void (*read)(unsigned long long addr, unsigned len, void *dst);
  void (*write)(unsigned long long addr, unsigned len, const void *src);
};

void simdtm_start(int argc, char **argv, SimDTMPreload preload);
int simdtm_exit_code();
unsigned long long simdtm_done_cycle();

struct SimDTM {
  pyc::cpp::Wire<1> clk;
  pyc::cpp::Wire<1> reset;
  pyc::cpp::Wire<1> debug_req_ready;
  pyc::cpp::Wire<1> debug_resp_valid;
  pyc::cpp::Wire<32> debug_resp_bits_data;
  pyc::cpp::Wire<2> debug_resp_bits_resp;

  pyc::cpp::Wire<1> debug_req_valid;
  pyc::cpp::Wire<7> debug_req_bits_addr;
  pyc::cpp::Wire<32> debug_req_bits_data;
  pyc::cpp::Wire<2> debug_req_bits_op;
  pyc::cpp::Wire<1> debug_resp_ready;
  pyc::cpp::Wire<32> exit;

  void eval() {}
  void tick_sample() {}
  void tick_commit();

  bool last_clk = false;
  long cycle = 0;
};
