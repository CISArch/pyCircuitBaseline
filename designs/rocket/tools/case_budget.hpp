// Wall-clock simulation budget shared by the C++ drivers and Verilator tbs.
// The counter reports throughput for a partial run instead of dropping it.
#pragma once

#include <algorithm>
#include <chrono>
#include <cstdlib>

struct CaseBudget {
  long budget_ms = 60000;
  long warmup_ms = 5000;
  std::chrono::steady_clock::time_point t0;
  bool warm_recorded = false;
  long long warm_cycles = 0;
  double warm_s = 0.0;

  static long env_long(const char *name, long fallback) {
    const char *value = std::getenv(name);
    if (!value || !*value) return fallback;
    return std::atol(value);
  }

  void init() {
    budget_ms = env_long("PYC_CASE_BUDGET_MS", 60000);
    warmup_ms = env_long("PYC_CASE_WARMUP_MS", 5000);
    if (budget_ms <= 0) budget_ms = 60000;
    if (warmup_ms < 0) warmup_ms = 0;
    if (warmup_ms > budget_ms) warmup_ms = budget_ms;
    t0 = std::chrono::steady_clock::now();
  }

  double elapsed_s() const {
    return std::chrono::duration<double>(
               std::chrono::steady_clock::now() - t0)
        .count();
  }

  // Called every few hundred simulated cycles; true means the budget is spent.
  bool tick(long long cycles) {
    const double elapsed = elapsed_s();
    if (!warm_recorded && elapsed >= warmup_ms / 1000.0) {
      warm_recorded = true;
      warm_cycles = cycles;
      warm_s = elapsed;
    }
    return elapsed >= budget_ms / 1000.0;
  }

  double warmup_used_s() const { return warm_recorded ? warm_s : 0.0; }

  // Steady-state throughput after the warmup window (whole run when it ended
  // before warmup finished), so both backends use the same rule.
  double cps(long long cycles) const {
    const double elapsed = elapsed_s();
    double span = elapsed;
    long long count = cycles;
    if (warm_recorded && elapsed > warm_s + 1e-9) {
      span = elapsed - warm_s;
      count = cycles - warm_cycles;
    }
    return span > 0.0 && count > 0 ? static_cast<double>(count) / span : 0.0;
  }
};
