// Bench-case reporting for the BOOM drivers: a wall-clock budget and the
// AUTO_PERF_RESULT line the bench flow consumes.
#pragma once

#include <cstdio>

#include "../../rocket/tools/case_budget.hpp"

struct BenchCase {
  CaseBudget budget;
  const char *name = "bench";
  const char *backend = "cpp";
  bool spent = false;

  void init(const char *case_name, const char *backend_name) {
    budget.init();
    name = case_name;
    backend = backend_name;
  }

  // Bench programs end by jumping to a halt address; the fetch of that address shows
  // on the memory read channel. Returns 0 (no halt fetch), 1 (pass) or 2 (fail).
  static unsigned halt(bool arvalid, unsigned long long araddr) {
    if (!arvalid) return 0;
    return araddr == 0x80007F00ull ? 1u : araddr == 0x80007E00ull ? 2u : 0u;
  }

  // Called once per simulated cycle; true once the wall-clock budget is spent.
  bool tick(long long cycles) {
    if (!spent && (cycles & 255) == 0 && budget.tick(cycles)) spent = true;
    return spent;
  }

  // cycles: cycles after reset release; ended: the program wrote its verdict.
  void report(long long cycles, bool ended, bool passed) const {
    const double seconds = budget.elapsed_s();
    std::printf(
        "AUTO_PERF_RESULT {\"case\":\"%s\",\"backend\":\"%s\",\"status\":\"%s\","
        "\"cycles\":%lld,\"seconds\":%.3f,\"cycles_per_s\":%.1f,\"verdict\":\"%s\","
        "\"elapsed_s\":%.3f,\"completed\":%s,\"warmup_s\":%.3f}\n",
        name, backend, ended ? (passed ? "pass" : "fail") : "timeout", cycles, seconds,
        budget.cps(cycles),
        ended ? (passed ? "halt_ok" : "halt_fail") : (spent ? "budget_exhausted" : "max_cycles"),
        seconds, ended ? "true" : "false", budget.warmup_used_s());
  }
};
