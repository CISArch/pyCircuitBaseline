#pragma once

#include "ibex_small_handwritten.hpp"

namespace cv32e40p_baseline {

// Independent allocation-free C++ cycle model for the four-stage CV32E40P
// common-ISA profile.  The reusable handwritten RV32IMC engine implements
// IF/ID/EX/WB state; this profile adds CV32E40P's explicit post-WB retirement
// observation without depending on pyCircuit runtime or generated code.
class HandwrittenCV32E40P {
public:
  void drive(const ibex_baseline::Inputs &inputs) {
    inputs_ = inputs;
    core_.drive(inputs);
  }

  void settle() {
    core_.settle();
    compose(core_.sample());
  }

  void posedge() {
    core_.posedge();
    const ibex_baseline::Outputs current = core_.sample();
    if (inputs_.rst) {
      pending_ = {};
      visible_ = {};
    } else {
      visible_ = pending_;
      pending_ = current;
    }
    compose(current);
  }

  void negedge() {
    core_.negedge();
    compose(core_.sample());
  }

  const ibex_baseline::Outputs &sample() const { return outputs_; }

private:
  static void copy_retirement(ibex_baseline::Outputs &target,
                              const ibex_baseline::Outputs &source) {
    target.commit_valid = source.commit_valid;
    target.commit_order = source.commit_order;
    target.commit_pc = source.commit_pc;
    target.commit_insn = source.commit_insn;
    target.commit_len = source.commit_len;
    target.commit_next_pc = source.commit_next_pc;
    target.wb_valid = source.wb_valid;
    target.wb_rd = source.wb_rd;
    target.wb_data = source.wb_data;
    target.mem_valid = source.mem_valid;
    target.mem_is_store = source.mem_is_store;
    target.mem_addr = source.mem_addr;
    target.mem_wdata = source.mem_wdata;
    target.mem_rdata = source.mem_rdata;
    target.mem_size = source.mem_size;
    target.mem_rmask = source.mem_rmask;
    target.mem_wmask = source.mem_wmask;
    target.trap_valid = source.trap_valid;
    target.trap_cause = source.trap_cause;
  }

  void compose(const ibex_baseline::Outputs &current) {
    outputs_ = current;
    copy_retirement(outputs_, visible_);
  }

  ibex_baseline::Inputs inputs_{};
  ibex_baseline::HandwrittenIbex<true> core_{};
  ibex_baseline::Outputs pending_{};
  ibex_baseline::Outputs visible_{};
  ibex_baseline::Outputs outputs_{};
};

} // namespace cv32e40p_baseline
